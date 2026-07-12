"""위험점수 산출 + 3단계 등급 + 원인범주 + 설명 생성.

다항목 델타 점수 = Σ_a weight_a · min(exc_ratio_a, cap)   (exc_ratio_a >= 1 인 항목만)
              + consistency_penalty · (정합성 위반 수)
              + logic_penalty · (논리검사 위반 수)

검체 바뀜은 무관한 여러 항목(특히 MCV/MCH/MCHC 안정 지표)을 동시에 크게 벗어나게
하므로 다항목 가중합이 높다. 반면 실제 병태 변화(예: 혈소판 급감)는 소수 항목만
움직여 점수가 낮게 나오는 경향 — 이것이 단일항목 델타 대비 차별점이다.

baseline_score = max_a exc_ratio_a  (기존 단일항목 델타체크 근사) — 비교용.
"""
from __future__ import annotations

from typing import List, Tuple

import numpy as np
import pandas as pd

from .config import Config

_STABLE_DEFAULT = {"MCV", "MCH", "MCHC"}   # CBC 기본 안정 지표


def _stable_set(cfg: Config) -> set:
    """개인 내 안정 지표 집합. 설정(stable_analytes)이 있으면 그것을, 없으면 CBC 기본값.

    임상화학에서는 개체변이지수(CVI/CVG)가 낮은 항목(예: Creatinine·Albumin·GGT)이
    개인 특이성이 커서 검체 바뀜 감별에 강한 신호가 된다.
    """
    return set(cfg.stable_analytes) if getattr(cfg, "stable_analytes", None) else _STABLE_DEFAULT


def _explain_row(row: pd.Series, cfg: Config, top_n: int = 4) -> str:
    contribs: List[Tuple[float, str]] = []
    for a in cfg.analyte_names:
        col = f"exc_ratio_{a}"
        if col not in row or pd.isna(row[col]):
            continue
        r = float(row[col])
        if r >= 1.0:
            dp = row.get(f"delta_pct_{a}", np.nan)
            dp_txt = f"{dp:+.0f}%" if pd.notna(dp) else "?"
            contribs.append((cfg.analytes[a].weight * min(r, cfg.scoring["exceedance_cap"]),
                             f"{a} {dp_txt}(한계×{r:.1f})"))
    contribs.sort(reverse=True)
    parts = [txt for _, txt in contribs[:top_n]]
    if row.get("consistency_violations", 0):
        parts.append(f"정합성위반[{row.get('consistency_detail', '')}]")
    if row.get("logic_violations", 0):
        parts.append(f"논리검사[{row.get('logic_detail', '')}]")
    if not parts:
        return "특이 소견 없음"
    return ", ".join(parts)


def _wbit_parts(row: pd.Series, cfg: Config) -> tuple:
    """WBIT 근거 산출 — (reason, hits).

    reason: 이탈 안정지표를 델타%와 함께("안정지표 동시이탈: MCV +24%, ...") — 워크리스트 표시용.
    hits:   이탈 안정지표 이름만("MCV, MCH, MCHC") — wbit 트리아지 설명이 재사용(재계산 없음).
    이 함수가 '어떤 안정지표가 이탈했는가'의 단일 판정 지점이다.
    """
    stable = _stable_set(cfg)
    names, labeled = [], []
    for a in cfg.analyte_names:
        if a not in stable:
            continue
        v = row.get(f"exc_ratio_{a}", np.nan)
        if pd.notna(v) and float(v) >= 1.0:
            names.append(a)
            dp = row.get(f"delta_pct_{a}", np.nan)
            dp_txt = f"{dp:+.0f}%" if pd.notna(dp) else "?"
            labeled.append(f"{a} {dp_txt}")
    reason = "안정지표 동시이탈: " + ", ".join(labeled) if labeled else ""
    return reason, ", ".join(names)


def _category(row: pd.Series, cfg: Config) -> str:
    """의심 원인 범주 태그 — 검토자가 바로 조치 방향을 잡도록.

    우선순위: 검체바뀜(WBIT 규칙) > 분석/입력·간섭(정합성·논리) > 병태변화.
    """
    if row.get("wbit_suspect", False):
        return "검체 바뀜/오식별 의심(pre-analytical)"
    if row.get("logic_violations", 0) or row.get("consistency_violations", 0):
        return "분석/입력·간섭 의심"
    if row.get("n_exceed", 0) >= 1:
        return "실제 병태 변화 가능"
    return "특이 없음"


def _risk_level(score_val: float, levels: dict) -> str:
    red = levels.get("red", 8.0)
    yellow = levels.get("yellow", 4.0)
    if score_val >= red:
        return "우선검토"
    if score_val >= yellow:
        return "주의"
    return "관찰"


def score(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """risk_score, risk_level, category, baseline_score, n_exceed, borderline, reason 부착.

    delta.compute_deltas + consistency.check_consistency + logic.check_logic 적용 후 기대.
    """
    df = df.copy()
    cap = cfg.scoring["exceedance_cap"]
    pen = cfg.scoring["consistency_penalty"]
    logic_pen = cfg.scoring.get("logic_penalty", pen)
    analytes = [a for a in cfg.analyte_names if f"exc_ratio_{a}" in df.columns]

    exc = df[[f"exc_ratio_{a}" for a in analytes]].to_numpy(dtype=float)
    weights = np.array([cfg.analytes[a].weight for a in analytes], dtype=float)

    exc_ge1 = np.where(np.isnan(exc), 0.0, exc) >= 1.0     # 항목별 한계 초과 여부(bool 행렬)
    ge1 = np.where(np.isnan(exc), 0.0, exc)
    ge1 = np.where(ge1 >= 1.0, np.minimum(ge1, cap), 0.0)  # 초과 항목만, 상한 적용
    risk = ge1 @ weights
    n_exceed = exc_ge1.sum(axis=1)

    # 안정 지표 동시이탈 수(WBIT 규칙의 근거). 안정 지표 = cfg.stable_analytes(없으면 CBC 기본).
    stable = _stable_set(cfg)
    stable_idx = [i for i, a in enumerate(analytes) if a in stable]
    n_stable_total = len(stable_idx)
    n_stable_exceed = (exc_ge1[:, stable_idx].sum(axis=1) if stable_idx
                       else np.zeros(len(df), dtype=int))

    if "consistency_violations" in df.columns:
        risk = risk + pen * df["consistency_violations"].to_numpy(dtype=float)
    if "logic_violations" in df.columns:
        risk = risk + logic_pen * df["logic_violations"].to_numpy(dtype=float)

    baseline = np.nanmax(np.where(np.isnan(exc), -np.inf, exc), axis=1)
    baseline = np.where(np.isfinite(baseline), baseline, 0.0)

    # 유효 델타가 없으면 델타 위험 정의 불가 → 정합성/논리 위반만 반영.
    valid_col = "delta_valid" if "delta_valid" in df.columns else "has_prior"
    zeros = pd.Series(np.zeros(len(df)))
    if valid_col in df.columns:
        no_prior = ~df[valid_col].to_numpy(dtype=bool)
        base_only = (pen * df.get("consistency_violations", zeros).to_numpy(dtype=float)
                     + logic_pen * df.get("logic_violations", zeros).to_numpy(dtype=float))
        risk = np.where(no_prior, base_only, risk)
        baseline = np.where(no_prior, 0.0, baseline)

    # 회색지대(borderline): 최대 초과비가 경계(1.0~1.3) — 판단 애매, 확인 권장.
    max_exc = np.nanmax(np.where(np.isnan(exc), -np.inf, exc), axis=1)
    max_exc = np.where(np.isfinite(max_exc), max_exc, 0.0)
    borderline = (max_exc >= 1.0) & (max_exc < 1.3) & (n_exceed <= 1)

    df["risk_score"] = np.round(risk, 3)
    df["baseline_score"] = np.round(baseline, 3)
    df["n_exceed"] = n_exceed.astype(int)
    df["n_stable_exceed"] = np.asarray(n_stable_exceed).astype(int)
    df["n_stable_total"] = int(n_stable_total)
    df["borderline"] = borderline

    # ── 두 개의 독립 신호(검토자가 취할 조치가 다름) ──────────────────
    # delta_alarm: 기존 단일항목 델타체크 경보(=한 항목이라도 한계 초과) → "이 결과를 확인하라".
    # wbit_suspect: 안정 지표가 min_stable_exceed개 이상 동시 초과 → "환자가 바뀐 것 같다".
    df["delta_alarm"] = df["n_exceed"] >= 1
    df["wbit_suspect"] = df["n_stable_exceed"] >= cfg.wbit_min_stable_exceed

    levels = cfg.risk_levels or {}
    df["risk_level"] = [_risk_level(s, levels) for s in df["risk_score"]]
    df["category"] = [_category(df.iloc[i], cfg) for i in range(len(df))]
    df["reason"] = [_explain_row(df.iloc[i], cfg) for i in range(len(df))]
    _parts = [_wbit_parts(df.iloc[i], cfg) for i in range(len(df))]
    df["wbit_reason"] = [p[0] for p in _parts]
    df["wbit_stable_hits"] = [p[1] for p in _parts]
    return df


def worklist(df: pd.DataFrame, top_k: int | None = None) -> pd.DataFrame:
    """위험도 내림차순 검토 워크리스트.

    두 신호를 별도 열로 분리해 조치를 구분한다:
      delta_alarm(델타 경보) — 결과 자체를 확인. wbit_suspect(WBIT 의심) — 환자 바뀜 확인.
    """
    cols = ["patient_id", "sample_id", "collected_at", "risk_score", "risk_level",
            "delta_alarm", "wbit_suspect", "wbit_reason", "n_exceed", "category", "reason"]
    for opt in ("sex", "age", "ward"):
        if opt in df.columns:
            cols.insert(3, opt)
    out = df.sort_values("risk_score", ascending=False)
    out = out[[c for c in cols if c in out.columns]].reset_index(drop=True)
    if top_k is not None:
        out = out.head(top_k)
    return out
