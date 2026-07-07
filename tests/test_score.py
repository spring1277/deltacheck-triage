import pandas as pd

from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline
from deltatriage.score import worklist


def _swap_case():
    # P1: 안정 환자, 마지막 검체가 전혀 다른 사람 값으로 교체된 상황(WBIT 모사)
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00",
         "Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": 33.3,
         "RDW": 13, "PLT": 250, "WBC": 7.0},
        {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T08:00:00",
         # 다른 사람: 소구성 빈혈 패턴 — MCV/MCH 등 안정지표까지 크게 다름
         "Hb": 9.5, "Hct": 30.0, "RBC": 4.3, "MCV": 70, "MCH": 22, "MCHC": 31.7,
         "RDW": 17, "PLT": 480, "WBC": 12.0},
    ])


def _benign_case():
    # 단일 항목(PLT)만 임상적으로 급감 — 안정지표는 그대로
    return pd.DataFrame([
        {"patient_id": "P2", "sample_id": "T1", "collected_at": "2026-01-01T08:00:00",
         "Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": 33.3,
         "RDW": 13, "PLT": 250, "WBC": 7.0},
        {"patient_id": "P2", "sample_id": "T2", "collected_at": "2026-01-02T08:00:00",
         "Hb": 13.9, "Hct": 41.8, "RBC": 4.66, "MCV": 90.1, "MCH": 30.0, "MCHC": 33.3,
         "RDW": 13.1, "PLT": 90, "WBC": 7.1},
    ])


def test_swap_scores_higher_than_benign():
    cfg = load_config()
    swap = run_pipeline(_swap_case(), cfg)
    benign = run_pipeline(_benign_case(), cfg)
    swap_score = swap[swap["sample_id"] == "S2"]["risk_score"].iloc[0]
    benign_score = benign[benign["sample_id"] == "T2"]["risk_score"].iloc[0]
    assert swap_score > benign_score


def test_multi_analyte_beats_single_on_swap():
    # 다항목 위험점수가 검체바뀜에서 여러 항목 초과를 반영하는지
    cfg = load_config()
    swap = run_pipeline(_swap_case(), cfg)
    row = swap[swap["sample_id"] == "S2"].iloc[0]
    assert row["n_exceed"] >= 4
    assert "MCV" in row["reason"]


def test_worklist_sorted_desc():
    cfg = load_config()
    scored = run_pipeline(_swap_case(), cfg)
    wl = worklist(scored)
    scores = wl["risk_score"].tolist()
    assert scores == sorted(scores, reverse=True)
