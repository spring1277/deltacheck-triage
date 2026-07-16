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


def _draw_ids(df: pd.DataFrame, window_h: float) -> np.ndarray:
    """접수시간대(draw) id — 같은 환자에서 직전 검체와 간격이 window_h 이내면 같은 draw.

    실제 검사실은 '유사시간대에 접수된 같은 환자의 혈액·화학'을 묶어 교차확인해 WBIT를 잡는다.
    window_h<=0 이면 검체(바코드) 단위(각 행이 독립 draw).
    """
    if window_h <= 0 or "collected_at" not in df.columns:
        return np.arange(len(df))
    t = pd.to_datetime(df["collected_at"])
    tmp = pd.DataFrame({"pid": df["patient_id"].to_numpy(), "t": t.to_numpy()},
                       index=df.index).sort_values(["pid", "t"], kind="stable")
    gap = tmp.groupby("pid")["t"].diff().dt.total_seconds() / 3600.0
    draw = (gap.isna() | (gap > window_h)).cumsum()
    return draw.reindex(df.index).to_numpy()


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

    # ── 신호들(검토자가 취할 조치가 다름) ─────────────────────────────
    # delta_alarm : 단일항목 델타체크 경보(한 항목이라도 한계 초과) → "이 결과를 확인하라".
    # WBIT 판정은 draw(접수시간대) 단위 — 같은 환자의 혈액·화학 등 여러 패널을 통합해 본다.
    #   wbit_stable: draw 통합 안정지표가 min_stable_exceed개 이상 동시 초과 → 고특이도 WBIT 서명.
    #   wbit_broad : draw 통합 항목 이탈수가 broad_min_exceed개 이상 → 검체 전체 이상(WBIT/전분석).
    #                안정지표가 닮은 유사환자 교환을 '폭'으로 포착(특이도 낮음, 0=비활성).
    #   wbit_suspect: 두 신호의 합집합(draw의 한 검체라도 걸리면 그 draw 전체가 대상).
    df["delta_alarm"] = df["n_exceed"] >= 1

    win = float(getattr(cfg, "wbit_draw_window_hours", 0) or 0)
    df["draw_id"] = _draw_ids(df, win)
    df["draw_n_exceed"] = df.groupby("draw_id")["n_exceed"].transform("sum").astype(int)
    df["draw_n_stable_exceed"] = (df.groupby("draw_id")["n_stable_exceed"]
                                  .transform("sum").astype(int))

    wbit_stable = df["draw_n_stable_exceed"] >= cfg.wbit_min_stable_exceed
    broad_min = int(getattr(cfg, "wbit_broad_min_exceed", 0) or 0)
    wbit_broad = ((df["draw_n_exceed"] >= broad_min) if broad_min > 0
                  else pd.Series(False, index=df.index))
    df["wbit_stable"] = wbit_stable
    df["wbit_broad"] = wbit_broad
    df["wbit_broad_min"] = broad_min
    df["wbit_suspect"] = wbit_stable | wbit_broad

    levels = cfg.risk_levels or {}
    df["risk_level"] = [_risk_level(s, levels) for s in df["risk_score"]]
    df["category"] = [_category(df.iloc[i], cfg) for i in range(len(df))]
    df["reason"] = [_explain_row(df.iloc[i], cfg) for i in range(len(df))]
    _parts = [_wbit_parts(df.iloc[i], cfg) for i in range(len(df))]
    df["wbit_stable_hits"] = [p[1] for p in _parts]
    # wbit_reason: (이 검체의) 안정지표 근거 + draw 통합 근거를 결합해 표시.
    reasons = []
    for i in range(len(df)):
        stable_reason = _parts[i][0]
        parts = [stable_reason] if stable_reason else []
        if bool(wbit_stable.iloc[i]) and not stable_reason:
            dns = int(df["draw_n_stable_exceed"].iloc[i])
            parts.append(f"draw 통합 안정지표 {dns}개 동시이탈")
        if bool(wbit_broad.iloc[i]):
            dne = int(df["draw_n_exceed"].iloc[i])
            parts.append(f"광범위 다항목 이탈: {dne}개 항목 델타 한계 초과"
                         if not stable_reason else f"+광범위 {dne}개 이탈")
        reasons.append("; ".join(parts))
    df["wbit_reason"] = reasons

    # ── 검토 처분(review disposition): 교차확인 결과로 육안/자동승인 후보 분류 ──────
    # 델타없음      : 델타경보 아님 → 기존 자동검증 대상(도구 개입 없음).
    # 자동승인 후보  : 델타경보지만 교차확인이 모두 깨끗 — 단일항목·경계, 정합성·논리 위반 없음,
    #                 WBIT 아님, 중요(보호) 항목 아님 → 육안 축소 후보(안전 검증 전엔 '후보'로만).
    # 우선 육안      : 델타경보 + 교차확인이 무언가 잡음(다항목/WBIT/정합성·논리/중요항목).
    protected = set(getattr(cfg, "protected_analytes", []) or [])
    prot_hit = np.zeros(len(df), dtype=bool)
    for a in analytes:
        if a in protected:
            v = df[f"exc_ratio_{a}"].to_numpy(dtype=float)
            prot_hit |= np.where(np.isnan(v), 0.0, v) >= 1.0
    df["protected_hit"] = prot_hit

    cons = df.get("consistency_violations", pd.Series(0.0, index=df.index)).to_numpy(dtype=float)
    logv = df.get("logic_violations", pd.Series(0.0, index=df.index)).to_numpy(dtype=float)
    alarm = df["delta_alarm"].to_numpy(dtype=bool)
    clean = (df["borderline"].to_numpy(dtype=bool)              # 단일항목·경계(한계 1.0~1.3배)
             & ~df["wbit_suspect"].to_numpy(dtype=bool)          # draw 교차확인 깨끗
             & (cons == 0) & (logv == 0)                         # 정합성·논리 위반 없음
             & ~prot_hit)                                        # 중요(보호) 항목 아님
    df["review_disposition"] = np.where(
        ~alarm, "델타없음",
        np.where(clean, "자동승인 후보", "우선 육안"))
    return df


def worklist(df: pd.DataFrame, top_k: int | None = None) -> pd.DataFrame:
    """위험도 내림차순 검토 워크리스트.

    두 신호를 별도 열로 분리해 조치를 구분한다:
      delta_alarm(델타 경보) — 결과 자체를 확인. wbit_suspect(WBIT 의심) — 환자 바뀜 확인.
    """
    cols = ["patient_id", "sample_id", "collected_at", "review_disposition",
            "risk_score", "risk_level", "delta_alarm", "wbit_suspect", "wbit_reason",
            "n_exceed", "category", "reason"]
    for opt in ("sex", "age", "ward"):
        if opt in df.columns:
            cols.insert(3, opt)
    out = df.sort_values("risk_score", ascending=False)
    out = out[[c for c in cols if c in out.columns]].reset_index(drop=True)
    if top_k is not None:
        out = out.head(top_k)
    return out
