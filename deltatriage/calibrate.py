"""운영 임계값 캘리브레이터.

검사실이 "하루 몇 건 검토 가능한가(capacity)"를 기준으로 위험점수 컷오프를 정하도록 돕는다.
AUC를 좇지 말고 **실제 검토 작업량**에 맞춰 top-K/임계값을 잡는 것이 현장 운영의 핵심이다.

과거(캘리브레이션) 데이터에 대해:
- 여러 검토량(건/일)에서의 위험점수 컷오프·경보량(건/1000검체)을 표로 제시.
- is_swap 라벨이 있으면(합성/검증셋) 각 컷오프의 PPV·민감도도 계산.
- WBIT 전용 큐(P1) 부하는 컷오프와 무관(규칙 기반)하므로 별도 요약.
"""
from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd


def _span_days(df: pd.DataFrame, span_days: Optional[int]) -> int:
    if span_days is not None:
        return max(1, int(span_days))
    if "collected_at" in df.columns:
        t = pd.to_datetime(df["collected_at"], errors="coerce").dropna()
        if len(t) >= 2:
            return max(1, int((t.max() - t.min()).days) + 1)
    return 1


def calibrate(scored: pd.DataFrame, capacity_per_day: Optional[float] = None,
              span_days: Optional[int] = None, labels: Optional[pd.DataFrame] = None,
              capacities=None) -> dict:
    """운영점 캘리브레이션 결과(summary/sweep/recommended)를 반환."""
    df = scored.copy()
    valid_col = "delta_valid" if "delta_valid" in df.columns else "has_prior"
    if valid_col in df.columns:
        df = df[df[valid_col].fillna(False)].copy()
    n = len(df)
    days = _span_days(df, span_days)

    y = None
    if labels is not None and isinstance(labels, pd.DataFrame) and "is_swap" in labels.columns:
        df = df.merge(labels[["sample_id", "is_swap"]], on="sample_id", how="left")
        y = df["is_swap"].fillna(0).astype(int).to_numpy()

    risk = df["risk_score"].to_numpy(dtype=float) if n else np.array([])
    order = np.argsort(-risk, kind="mergesort") if n else np.array([], dtype=int)

    if "wbit_priority" in df.columns:
        p1_total = int((df["wbit_priority"] == "P1").sum())
    else:
        p1_total = int(df.get("wbit_suspect", pd.Series(dtype=bool)).sum())
    delta_alarm_total = int(df.get("delta_alarm", pd.Series(dtype=bool)).sum())

    summary = {
        "n_evaluable": n,
        "span_days": days,
        "per_day_total": round(n / days, 1),
        "delta_alarm_total": delta_alarm_total,
        "delta_alarm_per_day": round(delta_alarm_total / days, 1),
        "wbit_p1_total": p1_total,
        "wbit_p1_per_day": round(p1_total / days, 2),
    }
    if y is not None:
        summary["n_true_swaps"] = int(y.sum())
        summary["prevalence_pct"] = round(y.sum() / n * 100, 2) if n else 0.0

    def _point(cap: float) -> dict:
        top_n = min(int(round(cap * days)), n)
        row = {"capacity_per_day": cap, "flagged_total": top_n,
               "flagged_per_day": round(top_n / days, 1),
               "alerts_per_1000": round(top_n / n * 1000, 1) if n else 0.0}
        if top_n > 0:
            idx = order[:top_n]
            row["risk_cutoff"] = round(float(risk[idx][-1]), 3)
            if y is not None:
                tp = int(y[idx].sum())
                P = int(y.sum())
                row["tp"] = tp
                row["ppv_pct"] = round(tp / top_n * 100, 1)
                row["sensitivity_pct"] = round(tp / max(P, 1) * 100, 1)
        else:
            row["risk_cutoff"] = None
        return row

    caps = capacities or [5, 10, 15, 20, 30, 50]
    sweep = [_point(c) for c in caps]
    recommended = _point(capacity_per_day) if capacity_per_day else None
    return {"summary": summary, "sweep": sweep, "recommended": recommended,
            "has_labels": y is not None}


def format_report(result: dict) -> str:
    s = result["summary"]
    L = ["=== DeltaTriage 임계값 캘리브레이션 ==="]
    L.append(f"평가가능 {s['n_evaluable']}검체 / 기간 {s['span_days']}일 "
             f"(약 {s['per_day_total']}건/일)")
    L.append(f"델타경보 {s['delta_alarm_total']}건(약 {s['delta_alarm_per_day']}/일) / "
             f"WBIT 우선(P1) {s['wbit_p1_total']}건(약 {s['wbit_p1_per_day']}/일, 컷오프 무관)")
    if "prevalence_pct" in s:
        L.append(f"실제 바뀜 {s['n_true_swaps']}건(유병률 {s['prevalence_pct']}%)")
    L.append("-" * 66)
    labeled = result["has_labels"]
    if labeled:
        L.append(f"{'검토량/일':>8} {'컷오프':>8} {'경보/1000':>10} {'PPV':>7} {'민감도':>7}")
    else:
        L.append(f"{'검토량/일':>8} {'컷오프':>8} {'경보/1000':>10} {'상위건수':>8}")
    for r in result["sweep"]:
        if labeled:
            L.append(f"{r['capacity_per_day']:>8} {str(r['risk_cutoff']):>8} "
                     f"{r['alerts_per_1000']:>10} {r.get('ppv_pct','-'):>6}% "
                     f"{r.get('sensitivity_pct','-'):>6}%")
        else:
            L.append(f"{r['capacity_per_day']:>8} {str(r['risk_cutoff']):>8} "
                     f"{r['alerts_per_1000']:>10} {r['flagged_total']:>8}")
    L.append("-" * 66)
    rec = result["recommended"]
    if rec:
        msg = (f"권장: 하루 {rec['capacity_per_day']}건 검토 -> 위험점수 컷오프 "
               f"약 {rec['risk_cutoff']} (상위 {rec['flagged_total']}건, "
               f"경보/1000 {rec['alerts_per_1000']})")
        if labeled and "ppv_pct" in rec:
            msg += f" / PPV {rec['ppv_pct']}% / 민감도 {rec['sensitivity_pct']}%"
        L.append(msg)
        L.append("-> risk_levels(yellow/red)를 이 컷오프 근처로 설정하면 3단계 등급이 검토량과 정렬됨.")
    L.append("[주의] 라벨 없는 실데이터에서는 PPV/민감도 대신 경보량만 제공. 성능은 후향검증으로 확인.")
    return "\n".join(L)


__all__ = ["calibrate", "format_report"]
