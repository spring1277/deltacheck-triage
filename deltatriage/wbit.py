"""Deterministic WBIT-specific triage, explanations, and review actions.

This module deliberately supports human review only.  It never approves, rejects,
or orders recollection of a specimen.
"""
from __future__ import annotations

import pandas as pd

from .config import Config


RECOMMENDED_REVIEW_ACTION = (
    "1) 환자/검체 식별정보를 재확인한다 → "
    "2) 채혈정보와 인접 검체를 확인한다 → "
    "3) 이전 결과와 임상상황을 대조한다 → "
    "4) 기관 SOP에 따라 재채혈 또는 보고 여부를 판단한다"
)

_PRIORITY_ORDER = {"P1": 1, "P2": 2, "P3": 3, "평가 불가": 4}


def _prior_valid(row: pd.Series) -> bool:
    value = row.get("delta_valid", row.get("has_prior", False))
    return bool(value) if pd.notna(value) else False


def _triage_row(row: pd.Series, cfg: Config) -> dict:
    """우선순위·설명·조치만 부여. 안정지표 이탈 판정은 score.py가 단일 산출한 것을 소비한다.

    (score.py: n_stable_exceed / n_stable_total / wbit_suspect / wbit_stable_hits)
    """
    valid = _prior_valid(row)
    # WBIT 판정은 draw(접수시간대) 통합 기준(같은 환자의 혈액·화학을 묶어 봄).
    count = int(row.get("draw_n_stable_exceed", row.get("n_stable_exceed", 0)) or 0)
    total = int(row.get("n_stable_total", 0) or 0)
    threshold = cfg.wbit_min_stable_exceed
    signal = f"{count}/{total}"
    names = row.get("wbit_stable_hits") or "없음"

    if bool(row.get("wbit_suspect", False)):            # score.py의 draw 단위 WBIT 판정 신뢰
        priority, tier = "P1", "WBIT 의심"
        clauses = []
        if int(count) >= threshold:
            clauses.append(f"draw 통합 안정지표 {count}개 동시이탈; 기관 설정 기준 {threshold}개 이상 충족")
        if bool(row.get("wbit_broad", False)):
            n_ex = int(row.get("draw_n_exceed", 0) or 0)
            bmin = int(row.get("wbit_broad_min", 0) or 0)
            clauses.append(f"draw 통합 광범위 다항목 이탈({n_ex}개 항목 델타 초과; 기준 {bmin}개 이상)")
        explanation = ("유효한 이전 결과 대비 " + " / ".join(clauses)
                       + " → WBIT 우선 검토 대상.")
    elif not valid:
        priority, tier = "평가 불가", "이전값 없음/무효"
        explanation = (
            f"유효한 이전 결과가 없어 안정지표 동시이탈({signal})을 평가할 수 없음. "
            "현재 결과만으로 WBIT를 판단하지 않음."
        )
    elif total >= threshold and count == threshold - 1:
        priority, tier = "P2", "경계 검토"
        explanation = (
            f"유효한 이전 결과 대비 안정지표 {signal} 동시이탈({names}); "
            f"기관 설정 기준 {threshold}개에 미달하여 WBIT 의심으로 분류하지 않음."
        )
    else:
        priority, tier = "P3", "WBIT 비시사"
        explanation = (
            f"유효한 이전 결과 대비 안정지표 동시이탈은 {signal}({names})로 "
            f"기관 설정 기준 {threshold}개에 미달함. 단일/비안정 항목 변화만으로 WBIT를 시사하지 않음."
        )

    return {
        "wbit_priority": priority,
        "wbit_triage": tier,
        "stable_exceedance": signal,
        "stable_exceedance_count": count,
        "stable_analyte_count": total,
        "prior_result_valid": valid,
        "wbit_explanation": explanation,
        "recommended_action": RECOMMENDED_REVIEW_ACTION,
    }


def add_wbit_triage(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """점수 산출 결과에 WBIT 우선순위/설명/조치를 부착(안정지표 판정은 score.py 소비)."""
    out = df.copy()
    records = [_triage_row(row, cfg) for _, row in out.iterrows()]
    triage = pd.DataFrame(records, index=out.index)
    for column in triage.columns:
        out[column] = triage[column]
    return out


def wbit_worklist(df: pd.DataFrame, top_k: int | None = None,
                  include_non_candidates: bool = False) -> pd.DataFrame:
    """Return the WBIT review queue (P1 suspects and P2 near-threshold rows).

    ``include_non_candidates`` is intended for audit/testing exports and retains
    P3 and non-assessable rows without changing their classification.
    """
    required = {"wbit_priority", "wbit_triage", "wbit_explanation"}
    missing = required.difference(df.columns)
    if missing:
        raise ValueError(f"WBIT 트리아지 컬럼 누락: {sorted(missing)}")

    out = df.copy()
    if not include_non_candidates:
        out = out[out["wbit_priority"].isin(["P1", "P2"])]
    out["_wbit_order"] = out["wbit_priority"].map(_PRIORITY_ORDER).fillna(99)
    sort_cols = ["_wbit_order"]
    ascending = [True]
    if "risk_score" in out.columns:
        sort_cols.append("risk_score")
        ascending.append(False)
    out = out.sort_values(sort_cols, ascending=ascending, kind="stable")

    cols = [
        "patient_id", "sample_id", "collected_at", "wbit_priority", "wbit_triage",
        "wbit_suspect", "wbit_reason", "stable_exceedance",
        "stable_exceedance_count", "stable_analyte_count", "prior_result_valid",
        "prior_sample_id", "hours_since_prior", "risk_score", "wbit_explanation",
        "recommended_action",
    ]
    for opt in ("sex", "age", "ward"):
        if opt in out.columns:
            cols.insert(3, opt)
    out = out[[c for c in cols if c in out.columns]].reset_index(drop=True)
    return out.head(top_k) if top_k is not None else out


__all__ = ["RECOMMENDED_REVIEW_ACTION", "add_wbit_triage", "wbit_worklist"]
