"""학회 발표 반영 기능: 논리검사·중앙값 baseline·3단계 등급·원인범주."""
import os

import pandas as pd
import pytest

from deltatriage.config import load_config
from deltatriage.delta import compute_deltas
from deltatriage.logic import check_logic
from deltatriage.pipeline import run_pipeline
from deltatriage.score import worklist

_LABSET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "config", "analytes_labset_example.yaml")


def _cbc(mchc):
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00",
         "Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": mchc,
         "RDW": 13, "PLT": 250, "WBC": 7.0},
    ])


def test_logic_rule_flags_impossible_mchc():
    cfg = load_config()
    out = check_logic(_cbc(40.0), cfg)          # MCHC 40 > 37 → 위반
    assert out["logic_violations"].iloc[0] >= 1
    assert "MCHC" in out["logic_detail"].iloc[0]


def test_logic_ok_for_normal_mchc():
    cfg = load_config()
    out = check_logic(_cbc(33.3), cfg)
    assert out["logic_violations"].iloc[0] == 0


def _kseries(values):
    t = pd.Timestamp("2026-01-01T08:00:00")
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": f"S{i}",
         "collected_at": (t + pd.Timedelta(hours=24 * i)).isoformat(), "K": v}
        for i, v in enumerate(values)
    ])


def test_median_baseline_robust_to_outlier():
    cfg = load_config(_LABSET)
    cfg.baseline = "moving_average"
    cfg.moving_average_window = 3
    cfg.moving_average_stat = "median"
    # 직전 3개 [4.0, 10.0(이상치), 4.0] → median 4.0 (mean이면 6.0), 현재 4.5
    out = compute_deltas(_kseries([4.0, 10.0, 4.0, 4.5]), cfg)
    exc = out[out.sample_id == "S3"]["exc_ratio_K"].iloc[0]
    assert exc == pytest.approx(0.5, rel=1e-3)   # |4.5-4.0|/1.0, 이상치 무시됨


def _swap():
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00",
         "Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": 33.3,
         "RDW": 13, "PLT": 250, "WBC": 7.0},
        # 다른 사람 검체(WBIT): 안정 지표 MCV/MCH/MCHC가 모두 ±5% 크게 이탈(내부정합적).
        {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T08:00:00",
         "Hb": 9.5, "Hct": 31.7, "RBC": 4.53, "MCV": 70, "MCH": 21, "MCHC": 30.0,
         "RDW": 17, "PLT": 480, "WBC": 12.0},
    ])


def test_risk_level_and_category_on_swap():
    cfg = load_config()
    scored = run_pipeline(_swap(), cfg)
    row = scored[scored.sample_id == "S2"].iloc[0]
    assert row["risk_level"] in ("주의", "우선검토")     # 3단계 등급 부여
    assert "검체 바뀜" in row["category"]                # 원인범주 태그
    wl = worklist(scored)
    assert "risk_level" in wl.columns and "category" in wl.columns
