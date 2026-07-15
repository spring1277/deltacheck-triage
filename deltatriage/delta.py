"""환자별 시간순 델타 계산.

각 검체(현재)에 대해 같은 환자의 '비교 기준값(baseline)'과의 차이를 구하고,
검사실 지정 한계(절대/퍼센트/OR/방향별/농도구간별 tiers) 기준 초과비로 환산한다.

비교 기준(baseline) 3가지:
  - prior         : 직전 1개 값 (기본, 대부분 검사실)
  - moving_average: 직전 N개 값의 이동평균
  - delta_delta   : 직전 2개로 선형 외삽한 예측값(prior + (prior - prior2))과의 편차
                    (추세에서 벗어나는 변화를 잡음. 정의는 검사실마다 다를 수 있어 명시적으로 채택)

**항목별(per-analyte) 기준.** wide 데이터는 검체(바코드)마다 실린 항목이 다르다
(CBC는 EDTA관, 임상화학은 SST관 → 서로 다른 바코드). 따라서 baseline은 '직전 행(검체)'이
아니라 '같은 환자에서 그 항목의 직전 비결측 값'을 쓴다. 직전 행 기준이면 CBC 검체의 직전이
임상화학 검체(그 항목 NaN)라 델타가 통째로 소실된다. 시간창(max_interval_hours)도 항목별
직전 값의 시각으로 판정한다. 단일 패널(한 검체에 전 항목) 데이터에서는 '직전 행'과 동일하다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import Config

REQUIRED_META = ["patient_id", "sample_id", "collected_at"]


def _validate(df: pd.DataFrame, cfg: Config) -> None:
    missing = [c for c in REQUIRED_META if c not in df.columns]
    if missing:
        raise ValueError(f"필수 컬럼 누락: {missing}")
    have = [a for a in cfg.analyte_names if a in df.columns]
    if not have:
        raise ValueError(
            f"설정에 정의된 분석 항목이 CSV에 하나도 없습니다. 기대: {cfg.analyte_names}"
        )


def _baseline_series(g, a: str, mode: str, window: int, stat: str = "mean") -> pd.Series:
    """항목 a의 비교 기준값 시리즈. (환자 그룹 g 기준, 항목별 직전 '비결측' 값 사용)

    NaN 행(그 검체에 항목 a 없음)은 건너뛰고 계산한다 — 다중 바코드에서 델타 소실 방지.
    단일 패널 데이터에서는 결측이 없어 '직전 행' 기준과 정확히 동일하다.
    """
    if mode == "prior":
        # 직전 비결측 값 = ffill로 마지막 유효값을 끌어온 뒤 한 칸 밀기.
        return g[a].transform(lambda s: s.ffill().shift(1))
    if mode == "moving_average":
        def _ma(s: pd.Series) -> pd.Series:
            v = s.dropna()                                  # 유효값만
            roll = v.rolling(window, min_periods=1)
            m = roll.median() if stat == "median" else roll.mean()
            return m.shift(1).reindex(s.index)              # 현재 제외 → 원래 위치로 복원
        return g[a].transform(_ma)
    if mode == "delta_delta":
        def _dd(s: pd.Series) -> pd.Series:
            v = s.dropna()
            prior = v.shift(1)
            prior2 = v.shift(2)
            predicted = (2.0 * prior - prior2).where(prior2.notna(), prior)  # prior2 없으면 prior 폴백
            return predicted.reindex(s.index)
        return g[a].transform(_dd)
    raise ValueError(f"알 수 없는 baseline: {mode}")


def _prior_valid_time(df: pd.DataFrame, a: str) -> pd.Series:
    """각 행에서, 같은 환자의 항목 a '직전 비결측 값'이 측정된 시각(staleness 판정용)."""
    t_at = df["collected_at"].where(df[a].notna())
    return t_at.groupby(df["patient_id"], sort=False).transform(lambda s: s.ffill().shift(1))


def compute_deltas(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """검체 단위 델타 지표가 붙은 DataFrame을 반환.

    반환 컬럼(검체별): has_prior, prior_sample_id, hours_since_prior, delta_valid,
    각 항목 a에 대해 delta_pct_a, exc_ratio_a (초과비, 무효/무이전은 NaN).
    """
    _validate(df, cfg)
    df = df.copy()
    df["collected_at"] = pd.to_datetime(df["collected_at"])
    df = df.sort_values(["patient_id", "collected_at"]).reset_index(drop=True)

    analytes = [a for a in cfg.analyte_names if a in df.columns]
    g = df.groupby("patient_id", sort=False)

    # 검체(specimen) 단위 직전 정보 — 표시·전체 위험 게이트용(하위호환).
    #   delta_valid = '직전 검체가 있고 시간창 이내'. 항목별 유효성은 아래서 개별 판정한다.
    df["prior_sample_id"] = g["sample_id"].shift(1)
    prior_time = g["collected_at"].shift(1)
    df["has_prior"] = df["prior_sample_id"].notna()
    df["hours_since_prior"] = (df["collected_at"] - prior_time).dt.total_seconds() / 3600.0
    delta_valid = df["has_prior"].to_numpy(dtype=bool)
    if cfg.max_interval_hours is not None:
        within = (df["hours_since_prior"] <= cfg.max_interval_hours).fillna(False).to_numpy()
        delta_valid = delta_valid & within
    df["delta_valid"] = delta_valid

    max_h = cfg.max_interval_hours
    for a in analytes:
        spec = cfg.analytes[a]
        rule = spec.delta or {}
        mode = rule.get("baseline", cfg.baseline)
        window = int(rule.get("window", cfg.moving_average_window))
        stat = rule.get("moving_average_stat", cfg.moving_average_stat)
        base = _baseline_series(g, a, mode, window, stat)

        # 항목별 유효성: 그 항목의 직전 비결측 값이 있고, 그 값이 시간창 이내여야 델타를 쓴다.
        base_time = _prior_valid_time(df, a)
        gap_h = (df["collected_at"] - base_time).dt.total_seconds() / 3600.0
        a_valid = base.notna() & df[a].notna()
        if max_h is not None:
            a_valid = a_valid & (gap_h <= max_h).fillna(False)

        delta_abs = df[a] - base
        delta_pct = (delta_abs / base.abs() * 100.0).replace([np.inf, -np.inf], np.nan)
        df[f"delta_pct_{a}"] = delta_pct.where(a_valid, other=np.nan)
        # 농도구간 판정 기준 = 비교 기준값(base). 저농도에서 더 넓은 한계 허용 등.
        exc = _exceedance_ratio(cfg, spec, delta_abs, delta_pct, conc=base)
        df[f"exc_ratio_{a}"] = exc.where(a_valid, other=np.nan)

    return df


def _tier_limit(tiers: list, conc: pd.Series) -> pd.Series:
    """농도구간별 한계. 첫 매칭 tier가 우선. tier: {below?: 농도경계, limit: 값}.

    below가 있으면 conc < below 인 행에 적용, 없으면(catch-all) 나머지 전부.
    저농도 규칙을 앞에, catch-all을 뒤에 둘 것.
    """
    lim = pd.Series(np.nan, index=conc.index, dtype=float)
    for tier in tiers:
        below = tier.get("below")
        cond = pd.Series(True, index=conc.index) if below is None else (conc.abs() < float(below))
        fill = cond & lim.isna()
        lim = lim.mask(fill, float(tier["limit"]))
    return lim


def _resolve_limit(rule: dict, key: str, conc: pd.Series, delta_abs: pd.Series) -> pd.Series:
    """한계 시리즈 결정: 농도구간(tiers) > 방향별(limit_up/down) > 단일(limit)."""
    if "tiers" in rule:
        return _tier_limit(rule["tiers"], conc)
    up, down = rule.get("limit_up"), rule.get("limit_down")
    if up is not None or down is not None:
        base = float(rule.get(key, rule.get("limit", np.nan)))
        lim = pd.Series(base, index=delta_abs.index, dtype=float)
        if up is not None:
            lim = lim.where(delta_abs < 0, float(up))
        if down is not None:
            lim = lim.where(delta_abs >= 0, float(down))
        return lim
    return pd.Series(float(rule.get(key, rule.get("limit"))), index=delta_abs.index)


def _exceedance_ratio(cfg, spec, delta_abs: pd.Series, delta_pct: pd.Series,
                      conc: pd.Series) -> pd.Series:
    """초과비 = |관측 델타| / 검사실 지정 한계. method=max면 방식 간 OR(최대 초과비)."""
    rule = spec.delta or {}
    method = rule.get("method", cfg.delta_default_method)
    abs_d = delta_abs.abs()
    pct_d = delta_pct.abs()

    if method == "rcv":
        return pct_d / cfg.rcv(spec.name)
    if method == "percent":
        return pct_d / _resolve_limit(rule, "percent", conc, delta_abs)
    if method == "absolute":
        return abs_d / _resolve_limit(rule, "absolute", conc, delta_abs)
    if method == "max":
        ratios = []
        if "percent" in rule:
            ratios.append(pct_d / _resolve_limit(rule, "percent", conc, delta_abs))
        if "absolute" in rule:
            ratios.append(abs_d / _resolve_limit(rule, "absolute", conc, delta_abs))
        if not ratios:
            return pct_d / cfg.rcv(spec.name)
        return pd.concat(ratios, axis=1).max(axis=1, skipna=True)
    raise ValueError(f"알 수 없는 델타 방식: {method} (항목 {spec.name})")
