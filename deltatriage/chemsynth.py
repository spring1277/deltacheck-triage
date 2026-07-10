"""합성 임상화학 패널 데이터 + 검체 바뀜(WBIT) 시뮬레이션.

임상화학 WBIT 감별의 핵심은 '개인 특이성(individuality)'이 큰 항목이다:
  · Na·K·Cl·Ca 처럼 강하게 조절되는 항목은 사람마다 비슷 → 바뀜 신호 약함.
  · Creatinine·Albumin·효소(GGT·ALP·AST·ALT)·지질은 사람마다 크게 달라 → 강한 신호.
아형(정상/신부전/간세포성/담즙정체/대사증후군)을 섞어 환자 간 이질성을 만들고,
무작위 두 환자 검체를 통째로 교환해 WBIT를 주입한다(실제 WBIT는 무작위 타인).

⚠️ simulated WBIT 성능 ≠ 실제 임상 WBIT 성능. 평가 시 반드시 명시.
"""
from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np
import pandas as pd

_LABEL_COLS = ["is_swap", "swap_group", "event_type"]
_BASE_DATE = datetime(2026, 1, 1, 8, 0, 0)

# 항목: (config 키, 단위, 인구평균, 환자간 SD, 환자내 CV%, 소수자릿수)
_PANEL = [
    ("Na (Serum)", 140.0, 2.5, 0.6, 0), ("K (Serum)", 4.2, 0.4, 4.6, 1),
    ("Cl (Serum)", 103.0, 2.5, 1.2, 0), ("Total CO2", 26.0, 2.5, 4.0, 0),
    ("BUN (Serum)", 15.0, 5.0, 12.0, 0), ("Creatinine", 0.9, 0.22, 4.4, 2),
    ("Glucose", 100.0, 18.0, 5.7, 0), ("Calcium (Serum)", 9.4, 0.4, 1.9, 1),
    ("Phosphorus (Serum)", 3.5, 0.55, 8.0, 1), ("Magnesium", 2.0, 0.18, 3.6, 1),
    ("Uric acid (Serum)", 5.0, 1.3, 8.0, 1), ("Protein", 7.0, 0.45, 2.75, 1),
    ("Albumin (Serum)", 4.3, 0.33, 3.2, 1), ("T-bilirubin", 0.7, 0.3, 21.8, 1),
    ("D-bilirubin", 0.2, 0.08, 36.0, 2), ("AST", 22.0, 7.0, 12.0, 0),
    ("ALT", 22.0, 9.0, 19.0, 0), ("ALP", 70.0, 20.0, 6.5, 0),
    ("GGT", 30.0, 18.0, 14.0, 0), ("LDH", 200.0, 42.0, 8.6, 0),
    ("Amylase", 70.0, 24.0, 8.7, 0), ("Lipase", 30.0, 11.0, 32.0, 0),
    ("CK", 110.0, 55.0, 22.8, 0), ("Cholesterol", 190.0, 34.0, 6.0, 0),
    ("Triglyceride", 130.0, 65.0, 20.0, 0), ("HDL-C", 55.0, 14.0, 7.3, 0),
    ("LDL-C", 110.0, 28.0, 7.8, 0), ("CRP", 2.5, 3.5, 42.0, 1),
]

# 아형별 환자평균 배수(해당 항목만). 실제 병원 인구의 이질성 반영.
_SUBTYPES = {
    "normal":        (0.50, {}),
    "ckd":           (0.15, {"BUN (Serum)": 3.0, "Creatinine": 3.2, "K (Serum)": 1.12,
                             "Phosphorus (Serum)": 1.4, "Calcium (Serum)": 0.9,
                             "Uric acid (Serum)": 1.4, "Cystatin C": 2.0}),
    "hepatocellular": (0.12, {"AST": 5.0, "ALT": 6.0, "LDH": 1.5, "T-bilirubin": 3.0,
                              "D-bilirubin": 4.0, "Albumin (Serum)": 0.85}),
    "cholestatic":   (0.10, {"ALP": 3.2, "GGT": 5.0, "T-bilirubin": 4.0,
                             "D-bilirubin": 6.0}),
    "metabolic":     (0.13, {"Glucose": 1.8, "Triglyceride": 2.6, "Cholesterol": 1.3,
                             "LDL-C": 1.3, "HDL-C": 0.8, "Uric acid (Serum)": 1.3}),
}


def default_panel() -> list:
    """이 합성기가 생성하는 임상화학 항목 키 목록(config 키와 동일)."""
    return [p[0] for p in _PANEL]


def _patient_means(rng: np.random.Generator) -> dict:
    weights = [w for w, _ in _SUBTYPES.values()]
    kinds = list(_SUBTYPES.keys())
    kind = rng.choice(kinds, p=np.array(weights) / sum(weights))
    _, mods = _SUBTYPES[kind]
    means = {}
    for key, mu, sd_b, _cvw, _r in _PANEL:
        val = rng.normal(mu, sd_b) * mods.get(key, 1.0)
        means[key] = max(val, 0.01)
    return means


def _round_map():
    return {p[0]: p[4] for p in _PANEL}


def generate(n_patients: int = 500, swap_rate: float = 0.03, seed: int = 42) -> pd.DataFrame:
    """임상화학 패널 시계열 + WBIT 라벨이 붙은 DataFrame."""
    rng = np.random.default_rng(seed)
    cvw = {p[0]: p[3] for p in _PANEL}
    rounds = _round_map()
    rows = []
    for pid in range(n_patients):
        means = _patient_means(rng)
        sex = rng.choice(["M", "F"])
        age = int(rng.integers(20, 88))
        ward = rng.choice(["응급", "외래", "병동", "중환자"])
        n_visits = int(rng.integers(2, 7))
        t = _BASE_DATE + timedelta(days=int(rng.integers(0, 20)))
        for v in range(n_visits):
            t = t + timedelta(hours=float(rng.uniform(12, 72)))
            rec = {
                "patient_id": f"P{pid:04d}",
                "sample_id": f"C{pid:04d}{v:02d}",
                "collected_at": t.isoformat(),
                "sex": sex, "age": age, "ward": ward,
            }
            for key, val in means.items():
                noisy = val * (1.0 + rng.normal(0, cvw[key] / 100.0))
                rec[key] = round(max(noisy, 0.01), rounds[key])
            rec["is_swap"] = 0
            rec["swap_group"] = -1
            rec["event_type"] = ""
            rows.append(rec)
    df = pd.DataFrame(rows)

    # WBIT 주입: 첫 검체가 아닌 검체 일부를 무작위 다른 환자의 검체와 통째 교환.
    analytes = [p[0] for p in _PANEL]
    df = df.sort_values(["patient_id", "collected_at"]).reset_index(drop=True)
    is_first = ~df["patient_id"].duplicated(keep="first")
    eligible = df.index[~is_first].to_numpy()
    n_swap = int(round(len(df) * swap_rate))
    if n_swap > 0 and len(eligible) >= 2:
        picks = rng.choice(eligible, size=min(n_swap, len(eligible) // 2), replace=False)
        for gi, idx in enumerate(picks):
            pid = df.at[idx, "patient_id"]
            donors = df.index[(df["patient_id"] != pid)].to_numpy()
            donor = int(rng.choice(donors))
            df.loc[idx, analytes] = df.loc[donor, analytes].to_numpy()
            df.at[idx, "is_swap"] = 1
            df.at[idx, "swap_group"] = gi
    return df


def split_labels(df: pd.DataFrame):
    """(무라벨 입력용 df, 라벨 df) 분리. 파이프라인은 무라벨을 받는다."""
    label_cols = [c for c in _LABEL_COLS if c in df.columns]
    unlabeled = df.drop(columns=label_cols)
    labels = df[["sample_id"] + label_cols] if label_cols else None
    return unlabeled, labels


__all__ = ["generate", "split_labels", "default_panel"]
