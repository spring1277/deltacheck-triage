import pandas as pd

from deltatriage.config import load_config
from deltatriage.delta import compute_deltas


def _df():
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00",
         "Hb": 14.0, "Hct": 42.0, "RBC": 4.7, "MCV": 90, "MCH": 30, "MCHC": 33.3,
         "RDW": 13, "PLT": 250, "WBC": 7.0},
        {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T08:00:00",
         "Hb": 14.2, "Hct": 42.5, "RBC": 4.72, "MCV": 90.2, "MCH": 30.1, "MCHC": 33.4,
         "RDW": 13.1, "PLT": 255, "WBC": 7.1},
    ])


def test_rcv_positive():
    cfg = load_config()
    assert cfg.rcv("MCV") > 0
    # 안정 지표 MCV의 RCV는 변동 큰 WBC보다 작아야 한다
    assert cfg.rcv("MCV") < cfg.rcv("WBC")


def test_first_sample_has_no_prior():
    cfg = load_config()
    out = compute_deltas(_df(), cfg)
    first = out[out["sample_id"] == "S1"].iloc[0]
    second = out[out["sample_id"] == "S2"].iloc[0]
    assert not bool(first["has_prior"])
    assert bool(second["has_prior"])


def test_small_change_low_exceedance():
    cfg = load_config()
    out = compute_deltas(_df(), cfg)
    second = out[out["sample_id"] == "S2"].iloc[0]
    # 안정한 후속 검체: MCV 초과비는 1 미만
    assert second["exc_ratio_MCV"] < 1.0
