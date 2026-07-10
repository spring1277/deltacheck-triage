"""합성 진단혈액 전체 패널(CBC + 감별 + 응고) + 검체 바뀜(WBIT) 시뮬레이션.

CBC 9지표는 synth.py의 검증된 생리(primary 측정→지표 유도로 항등식 성립, 환자군 아형,
임상이벤트)를 그대로 재사용하고, 여기에 감별계산·응고 항목을 얹는다.
WBIT는 CBC뿐 아니라 감별·응고까지 **전체 행을 통째로 교환**해 실제 검체 바뀜을 정확히 모사한다.

⚠️ simulated WBIT 성능 ≠ 실제 임상 WBIT 성능. 평가 시 반드시 명시.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .synth import _ANALYTES, _PRIMARY_CV, _apply_event, _derive, _patient_means

_LABEL_COLS = ["is_swap", "swap_group", "event_type"]

# 감별·응고 패널: (키, 인구평균, 환자간 SD, 환자내 CV%, 소수자릿수, 최소값)
#   config/analytes_hemato.yaml 의 키와 일치. CBC와 달리 유도관계 없이 독립 생성.
_EXTRA = [
    ("Seg_Neut", 60.0, 9.0, 12.0, 0, 1.0),     # 분엽호중구 %
    ("Lymphocyte", 30.0, 8.0, 15.0, 0, 1.0),   # 림프구 %
    ("Reti", 1.2, 0.45, 20.0, 1, 0.1),         # 망상적혈구 %
    ("ESR", 15.0, 12.0, 25.0, 0, 1.0),         # 적혈구침강속도 mm
    ("PT_sec", 12.0, 1.0, 4.0, 1, 5.0),        # PT 초
    ("PT_pct", 100.0, 12.0, 5.0, 0, 10.0),     # PT %
    ("APTT", 30.0, 3.0, 5.0, 1, 10.0),         # APTT 초
    ("Fibrinogen", 300.0, 60.0, 8.0, 0, 50.0), # 피브리노겐 mg/dL
    ("AT_III", 100.0, 12.0, 6.0, 0, 30.0),     # 항트롬빈 III %
    ("PFA_P2Y12", 200.0, 40.0, 10.0, 0, 20.0), # 혈소판기능 %
]


def default_panel() -> list:
    """이 합성기가 생성하는 진단혈액 항목 키(CBC + 감별 + 응고)."""
    return list(_ANALYTES) + [e[0] for e in _EXTRA]


def _extra_means(rng: np.random.Generator) -> dict:
    return {k: max(rng.normal(mu, sd), mn) for k, mu, sd, _cv, _r, mn in _EXTRA}


def generate(n_patients: int = 300, swap_rate: float = 0.03, event_rate: float = 0.15,
             min_visits: int = 2, max_visits: int = 4, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    cvw = {e[0]: e[3] for e in _EXTRA}
    rnd = {e[0]: e[4] for e in _EXTRA}
    mn = {e[0]: e[5] for e in _EXTRA}
    rows = []
    sid = 0
    base_day = np.datetime64("2026-01-01T08:00:00")
    for pid in range(n_patients):
        sex = "M" if rng.random() < 0.5 else "F"
        age = int(np.clip(rng.normal(58, 18), 1, 98))
        ward = rng.choice(["내과", "외과", "응급", "중환자", "외래"])
        means = _patient_means(rng, sex)
        emeans = _extra_means(rng)
        n_visits = int(rng.integers(min_visits, max_visits + 1))
        t = base_day + np.timedelta64(int(rng.integers(0, 20)), "D")
        for _ in range(n_visits):
            rec = {"patient_id": f"P{pid:04d}", "sample_id": f"H{sid:06d}",
                   "collected_at": np.datetime_as_string(t, unit="s"),
                   "sex": sex, "age": age, "ward": ward}
            p = {k: means[k] * (1.0 + rng.normal(0, cv / 100.0))
                 for k, cv in _PRIMARY_CV.items()}
            rec.update(_derive(p["RBC"], p["Hb"], p["MCV"], p["RDW"], p["PLT"], p["WBC"]))
            for k in emeans:
                noisy = emeans[k] * (1.0 + rng.normal(0, cvw[k] / 100.0))
                rec[k] = round(max(noisy, mn[k]), rnd[k])
            rec["is_swap"] = 0
            rec["swap_group"] = -1
            rec["event_type"] = ""
            rows.append(rec)
            sid += 1
            t = t + np.timedelta64(int(rng.integers(12, 96)), "h")

    df = pd.DataFrame(rows)
    analyte_cols = default_panel()

    latest_idx = (df.sort_values("collected_at")
                    .groupby("patient_id").tail(1).index.to_numpy())
    shuffled = list(rng.permutation(latest_idx))

    # 검체 바뀜: 무작위 두 환자 최신 검체를 전체 패널 통째 교환(CBC+감별+응고 동시).
    n_swaps = int(round(len(latest_idx) * swap_rate / 2)) * 2
    n_swaps = min(n_swaps, len(shuffled) - (len(shuffled) % 2))
    group = 0
    used = set()
    for j in range(0, n_swaps, 2):
        a_idx, b_idx = shuffled[j], shuffled[j + 1]
        va = df.loc[a_idx, analyte_cols].copy()
        vb = df.loc[b_idx, analyte_cols].copy()
        df.loc[a_idx, analyte_cols] = vb.to_numpy()
        df.loc[b_idx, analyte_cols] = va.to_numpy()
        for idx in (a_idx, b_idx):
            df.at[idx, "is_swap"] = 1
            df.at[idx, "swap_group"] = group
            used.add(idx)
        group += 1

    # 양성 임상이벤트(hard negative): CBC만 움직이고 감별·응고는 baseline 유지
    #   → '이벤트는 소수 항목, 바뀜은 전체'라는 감별점을 정직하게 드러냄.
    remaining = [ix for ix in shuffled if ix not in used]
    n_events = int(round(len(latest_idx) * event_rate))
    for ix in remaining[:n_events]:
        rec = df.loc[ix].to_dict()
        kind = _apply_event(rng, rec)
        for a in _ANALYTES:
            df.at[ix, a] = rec[a]
        df.at[ix, "event_type"] = kind

    return df.sort_values(["patient_id", "collected_at"]).reset_index(drop=True)


def split_labels(df: pd.DataFrame):
    """(무라벨 입력용 df, 라벨 df) 분리."""
    label_cols = [c for c in _LABEL_COLS if c in df.columns]
    unlabeled = df.drop(columns=label_cols)
    labels = df[["sample_id"] + label_cols] if label_cols else None
    return unlabeled, labels


__all__ = ["generate", "split_labels", "default_panel"]
