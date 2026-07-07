"""정직한 성능 평가.

라벨(is_swap)이 있는 검체(직전 검체가 있어 델타 계산 가능한 것)만 대상으로:
- PR-AUC (average precision) — 희소사건이므로 ROC-AUC 대신 PR 계열을 주지표로.
- 실제 유병률 반영 PPV@top-K, 고정 워크로드 민감도.
- 경보/1000검체.
- 기존 단일항목 델타(baseline_score) 대비 '동일 경보량에서 추가로 잡은 실제 바뀜 수'.

⚠️ 여기 수치는 simulated WBIT 기준이며 실제 임상 성능이 아니다.
"""
from __future__ import annotations

from typing import Dict

import numpy as np
import pandas as pd


def _average_precision(y_true: np.ndarray, scores: np.ndarray) -> float:
    order = np.argsort(-scores, kind="mergesort")
    y = y_true[order]
    tp = np.cumsum(y)
    fp = np.cumsum(1 - y)
    precision = tp / np.maximum(tp + fp, 1)
    recall = tp / max(int(y.sum()), 1)
    # recall 증가 구간의 precision 가중합
    rec_prev = 0.0
    ap = 0.0
    for p, r in zip(precision, recall):
        ap += p * (r - rec_prev)
        rec_prev = r
    return float(ap)


def _true_positives_at_k(y_true: np.ndarray, scores: np.ndarray, k: int) -> int:
    order = np.argsort(-scores, kind="mergesort")
    return int(y_true[order][:k].sum())


def evaluate(scored: pd.DataFrame, labels: pd.DataFrame,
             top_k: int = 20) -> Dict[str, float]:
    df = scored.merge(labels, on="sample_id", how="left")
    valid_col = "delta_valid" if "delta_valid" in df.columns else "has_prior"
    df = df[df[valid_col].fillna(False)].copy()
    df["is_swap"] = df["is_swap"].fillna(0).astype(int)

    y = df["is_swap"].to_numpy()
    n = len(df)
    n_pos = int(y.sum())
    risk = df["risk_score"].to_numpy(dtype=float)
    base = df["baseline_score"].to_numpy(dtype=float)

    top_k = min(top_k, n)
    tp_multi = _true_positives_at_k(y, risk, top_k)
    tp_base = _true_positives_at_k(y, base, top_k)

    return {
        "n_evaluable": n,
        "n_true_swaps": n_pos,
        "prevalence": round(n_pos / n, 4) if n else 0.0,
        "pr_auc_multi": round(_average_precision(y, risk), 4),
        "pr_auc_baseline": round(_average_precision(y, base), 4),
        "top_k": top_k,
        "ppv_at_k_multi": round(tp_multi / top_k, 4) if top_k else 0.0,
        "ppv_at_k_baseline": round(tp_base / top_k, 4) if top_k else 0.0,
        "sensitivity_at_k_multi": round(tp_multi / n_pos, 4) if n_pos else 0.0,
        "sensitivity_at_k_baseline": round(tp_base / n_pos, 4) if n_pos else 0.0,
        "additional_swaps_vs_baseline_at_k": tp_multi - tp_base,
        "alerts_per_1000": round(top_k / n * 1000, 1) if n else 0.0,
    }


def format_report(m: Dict[str, float]) -> str:
    return (
        "=== DeltaTriage 성능 평가 (simulated WBIT) ===\n"
        f"평가 대상 검체(직전값 존재): {m['n_evaluable']}\n"
        f"실제 바뀜(라벨): {m['n_true_swaps']}  유병률: {m['prevalence']:.2%}\n"
        f"상위 검토 건수(top-K): {m['top_k']}  (경보/1000검체: {m['alerts_per_1000']})\n"
        "--------------------------------------------\n"
        f"PR-AUC        다항목 {m['pr_auc_multi']:.3f}  vs  단일항목 {m['pr_auc_baseline']:.3f}\n"
        f"PPV@K         다항목 {m['ppv_at_k_multi']:.1%}  vs  단일항목 {m['ppv_at_k_baseline']:.1%}\n"
        f"민감도@K      다항목 {m['sensitivity_at_k_multi']:.1%}  vs  단일항목 {m['sensitivity_at_k_baseline']:.1%}\n"
        f"동일 워크로드 추가 검출: +{m['additional_swaps_vs_baseline_at_k']}건\n"
        "--------------------------------------------\n"
        "※ simulated 성능이며 실제 임상 성능이 아님. prospective 검증 필요.\n"
    )
