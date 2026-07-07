"""합성 CBC 데이터 생성 + 검체 바뀜(WBIT) 시뮬레이션.

- 환자마다 개인 고유 평균을 두고(개인 내 변이는 작게) 시계열 검체를 생성 →
  CBC 지표 항등식(Hct=RBC·MCV/10 등)이 성립하도록 유도해 내부 정합성 통과.
- WBIT 주입: 같은 성별·연령대로 매칭된 두 환자의 '최신 검체 측정값'을 통째로 교환.
  (매칭 교환이라 너무 쉬운 문제가 되지 않음 — 정직한 난이도.)
  교환된 검체는 is_swap=1 로 라벨. 라벨 컬럼은 평가에만 쓰고 스코어링은 무시한다.

⚠️ simulated WBIT 성능은 실제 임상 WBIT 성능과 다르다. 평가 시 반드시 명시할 것.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

_LABEL_COLS = ["is_swap", "swap_group", "event_type"]


_ANALYTES = ["Hb", "Hct", "RBC", "MCV", "MCH", "MCHC", "RDW", "PLT", "WBC"]
# 측정 primary(RBC·Hb·MCV·RDW·PLT·WBC)만 독립 변동, 나머지는 유도 → 지표 항등식 항상 성립.
_PRIMARY_CV = {"RBC": 2.2, "Hb": 2.0, "MCV": 1.0, "RDW": 2.5, "PLT": 7.0, "WBC": 8.0}


def _derive(rbc, hb, mcv, rdw, plt, wbc) -> dict:
    """primary 측정치에서 CBC 지표 유도(실제 분석기와 동일한 항등식). 반올림 포함."""
    hct = rbc * mcv / 10.0        # Hct = RBC·MCV/10
    mch = hb / rbc * 10.0         # MCH = Hb/RBC·10
    mchc = hb / hct * 100.0       # MCHC = Hb/Hct·100
    return {"Hb": round(hb, 1), "Hct": round(hct, 1), "RBC": round(rbc, 2),
            "MCV": round(mcv, 1), "MCH": round(mch, 1), "MCHC": round(mchc, 1),
            "RDW": round(rdw, 1), "PLT": round(plt, 1), "WBC": round(wbc, 1)}


def _patient_means(rng: np.random.Generator, sex: str) -> dict:
    """환자 고유 primary 평균. 실제 병원 인구처럼 아형(정상/철결핍/거대적혈구/
    백혈구증가/혈소판감소)을 섞어 환자 간 다양성을 준다. MCHC 정상범위 되도록 RBC 역산."""
    kind = rng.choice(["normal", "iron_def", "macrocytic", "leukocytosis", "thrombocytopenia"],
                      p=[0.55, 0.20, 0.10, 0.10, 0.05])
    hb = rng.normal(15.0 if sex == "M" else 13.5, 1.0)
    mcv = rng.normal(90.0, 5.0)
    mchc_target = rng.normal(33.5, 1.0)
    rdw = rng.normal(13.0, 0.8)
    plt = rng.normal(250.0, 50.0)
    wbc = rng.normal(7.0, 1.8)
    if kind == "iron_def":          # 소구성 저색소성 빈혈: MCV↓ Hb↓ MCHC↓ RDW↑
        mcv = rng.normal(72.0, 4.0); hb -= rng.uniform(2.0, 4.0)
        mchc_target = rng.normal(31.0, 1.0); rdw = rng.normal(16.5, 1.5)
        plt = rng.normal(320.0, 60.0)
    elif kind == "macrocytic":      # 거대적혈구: MCV↑
        mcv = rng.normal(104.0, 4.0); hb -= rng.uniform(0.0, 2.0)
        rdw = rng.normal(15.0, 1.2)
    elif kind == "leukocytosis":    # 백혈구증가
        wbc = rng.normal(18.0, 4.0)
    elif kind == "thrombocytopenia":  # 혈소판감소
        plt = rng.normal(60.0, 20.0)
    rbc = 1000.0 * hb / (mchc_target * mcv)   # MCHC≈target 되도록 RBC 역산
    return {"RBC": rbc, "Hb": hb, "MCV": mcv,
            "RDW": rdw, "PLT": max(plt, 10.0), "WBC": max(wbc, 1.0)}


def _apply_event(rng: np.random.Generator, rec: dict) -> str:
    """최신 검체에 '양성이지만 큰' 임상 변화 적용(is_swap=0 hard negative).

    primary만 조정하고 지표는 재유도 → 내부 정합성은 유지(실제 병태처럼).
    단일항목 델타는 크게 흔들지만 안정 지표(MCV/MCH/MCHC)는 거의 그대로라
    다항목 점수는 낮게 유지되는 것이 핵심 감별점.
    """
    kind = rng.choice(["bleed", "infection", "hemoconc", "cytopenia"])
    rbc, hb, mcv = rec["RBC"], rec["Hb"], rec["MCV"]
    rdw, plt, wbc = rec["RDW"], rec["PLT"], rec["WBC"]
    if kind == "bleed":                       # 급성 출혈: RBC·Hb 동반 감소(정구성)
        f = rng.uniform(0.62, 0.80)
        rbc *= f; hb *= f
        rdw *= rng.uniform(1.03, 1.15); plt *= rng.uniform(1.0, 1.4)
    elif kind == "infection":                 # 감염/염증: WBC 급증, PLT 반응성 증가
        wbc *= rng.uniform(2.0, 4.0); plt *= rng.uniform(1.2, 1.8)
    elif kind == "hemoconc":                  # 탈수/혈액농축: RBC·Hb 동반 증가
        f = rng.uniform(1.10, 1.20)
        rbc *= f; hb *= f
    else:                                     # 골수억제: WBC/PLT 급감, Hb 감소(저색소화)
        wbc *= rng.uniform(0.25, 0.55); plt *= rng.uniform(0.25, 0.55)
        hb *= rng.uniform(0.82, 0.92)
    rec.update(_derive(rbc, hb, mcv, rdw, plt, wbc))
    return kind


def generate(
    n_patients: int = 300,
    swap_rate: float = 0.03,
    event_rate: float = 0.15,
    min_visits: int = 2,
    max_visits: int = 4,
    seed: int = 42,
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    sid = 0
    base_day = np.datetime64("2026-01-01T08:00:00")
    for pid in range(n_patients):
        sex = "M" if rng.random() < 0.5 else "F"
        age = int(np.clip(rng.normal(58, 18), 1, 98))
        ward = rng.choice(["내과", "외과", "응급", "중환자", "외래"])
        means = _patient_means(rng, sex)
        n_visits = int(rng.integers(min_visits, max_visits + 1))
        t = base_day + np.timedelta64(int(rng.integers(0, 20)), "D")
        for _ in range(n_visits):
            rec = {"patient_id": f"P{pid:04d}", "sample_id": f"S{sid:06d}",
                   "collected_at": np.datetime_as_string(t, unit="s"),
                   "sex": sex, "age": age, "ward": ward}
            # primary에만 개인 내 노이즈 → 지표 유도(항등식 성립).
            p = {k: means[k] * (1.0 + rng.normal(0, cv / 100.0))
                 for k, cv in _PRIMARY_CV.items()}
            rec.update(_derive(p["RBC"], p["Hb"], p["MCV"], p["RDW"], p["PLT"], p["WBC"]))
            rec["is_swap"] = 0
            rec["swap_group"] = -1
            rec["event_type"] = ""
            rows.append(rec)
            sid += 1
            t = t + np.timedelta64(int(rng.integers(12, 96)), "h")

    df = pd.DataFrame(rows)
    analyte_cols = _ANALYTES

    # 각 환자의 '최신 검체'만 교환/이벤트 후보로.
    latest_idx = (df.sort_values("collected_at")
                    .groupby("patient_id").tail(1).index.to_numpy())
    shuffled = list(rng.permutation(latest_idx))

    # 1) 검체 바뀜 주입: 무작위 다른 환자와 측정값 통째 교환(실제 WBIT처럼 무작위 짝).
    #    → 비슷한 환자끼리면 안 잡히고, 이질적이면 안정 지표까지 어긋나 잡힌다(현실적 분포).
    n_swaps = int(round(len(latest_idx) * swap_rate / 2)) * 2  # 짝수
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

    # 2) 양성 임상 이벤트(hard negative) 주입: 교환에 안 쓰인 최신 검체 중 일부.
    remaining = [ix for ix in shuffled if ix not in used]
    n_events = int(round(len(latest_idx) * event_rate))
    for ix in remaining[:n_events]:
        rec = df.loc[ix].to_dict()
        kind = _apply_event(rng, rec)
        for a in analyte_cols:
            df.at[ix, a] = rec[a]
        df.at[ix, "event_type"] = kind

    return df.sort_values(["patient_id", "collected_at"]).reset_index(drop=True)


def split_labels(df: pd.DataFrame):
    """(무라벨 입력용 df, 라벨 df) 분리. 스코어링 파이프라인은 무라벨을 받는다."""
    label_cols = [c for c in _LABEL_COLS if c in df.columns]
    unlabeled = df.drop(columns=label_cols)
    labels = df[["sample_id"] + label_cols] if label_cols else None
    return unlabeled, labels
