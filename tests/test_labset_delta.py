"""검사실 지정 델타 규칙(절대/퍼센트/OR/방향별/시간창) 반영 검증."""
import os

import numpy as np
import pandas as pd
import pytest

from deltatriage.config import load_config
from deltatriage.delta import compute_deltas

_CFG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "config", "analytes_labset_example.yaml")


def _pair(analyte, prior, cur, hours=24):
    t0 = "2026-01-01T08:00:00"
    t1 = pd.Timestamp(t0) + pd.Timedelta(hours=hours)
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1", "collected_at": t0, analyte: prior},
        {"patient_id": "P1", "sample_id": "S2",
         "collected_at": t1.isoformat(), analyte: cur},
    ])


def test_absolute_rule_K():
    cfg = load_config(_CFG)
    out = compute_deltas(_pair("K", 4.0, 5.2), cfg)   # Δ절대=1.2, 한계 1.0
    exc = out[out.sample_id == "S2"]["exc_ratio_K"].iloc[0]
    assert exc == pytest.approx(1.2, rel=1e-3)


def test_max_rule_Na_absolute_dominates():
    cfg = load_config(_CFG)
    out = compute_deltas(_pair("Na", 140, 147), cfg)  # Δ%=5%(÷5=1.0), Δ절대=7(÷6=1.167)
    exc = out[out.sample_id == "S2"]["exc_ratio_Na"].iloc[0]
    assert exc == pytest.approx(7.0 / 6.0, rel=1e-3)   # OR → 큰 초과비 채택


def test_directional_Cr_rise_vs_drop():
    cfg = load_config(_CFG)
    rise = compute_deltas(_pair("Cr", 1.0, 1.5), cfg)  # +50%, 상승한계 40 → 1.25
    drop = compute_deltas(_pair("Cr", 1.0, 0.6), cfg)  # -40%, 하강한계 30 → 1.333
    r = rise[rise.sample_id == "S2"]["exc_ratio_Cr"].iloc[0]
    d = drop[drop.sample_id == "S2"]["exc_ratio_Cr"].iloc[0]
    assert r == pytest.approx(50.0 / 40.0, rel=1e-3)
    assert d == pytest.approx(40.0 / 30.0, rel=1e-3)


def test_time_window_invalidates_old_prior():
    cfg = load_config(_CFG)                             # max_interval_hours=168(7일)
    out = compute_deltas(_pair("Glu", 90, 200, hours=24 * 10), cfg)  # 10일 경과
    row = out[out.sample_id == "S2"].iloc[0]
    assert not bool(row["delta_valid"])
    assert np.isnan(row["exc_ratio_Glu"])              # 시간창 초과 → 델타 무효


def test_concentration_tiers_Bil():
    cfg = load_config(_CFG)
    # 저농도(prior<1.0): 한계 30%. Δ%=40% → 40/30=1.333
    low = compute_deltas(_pair("Bil", 0.5, 0.7), cfg)
    # 고농도(prior≥1.0): 한계 20%. Δ%=20% → 20/20=1.0
    high = compute_deltas(_pair("Bil", 5.0, 6.0), cfg)
    lo = low[low.sample_id == "S2"]["exc_ratio_Bil"].iloc[0]
    hi = high[high.sample_id == "S2"]["exc_ratio_Bil"].iloc[0]
    assert lo == pytest.approx(40.0 / 30.0, rel=1e-3)   # 저농도 30% 한계 적용
    assert hi == pytest.approx(20.0 / 20.0, rel=1e-3)   # 고농도 20% 한계 적용


def _series(analyte, values, hours=24):
    rows = []
    t = pd.Timestamp("2026-01-01T08:00:00")
    for i, v in enumerate(values):
        rows.append({"patient_id": "P1", "sample_id": f"S{i}",
                     "collected_at": (t + pd.Timedelta(hours=hours * i)).isoformat(),
                     analyte: v})
    return pd.DataFrame(rows)


def test_moving_average_baseline():
    cfg = load_config(_CFG)
    cfg.baseline = "moving_average"
    cfg.moving_average_window = 3
    # 직전 3개 [4.0,4.2,3.8] 평균=4.0, 현재 5.0 → Δ절대 1.0, K한계 1.0 → 1.0
    out = compute_deltas(_series("K", [4.0, 4.2, 3.8, 5.0]), cfg)
    exc = out[out.sample_id == "S3"]["exc_ratio_K"].iloc[0]
    assert exc == pytest.approx(1.0, rel=1e-3)


def test_delta_delta_baseline():
    cfg = load_config(_CFG)
    cfg.baseline = "delta_delta"
    # 추세 유지(4.0→4.5→5.0): 예측 5.0, 현재 5.0 → 편차 0 → 초과비 0
    on_trend = compute_deltas(_series("K", [4.0, 4.5, 5.0]), cfg)
    r_on = on_trend[on_trend.sample_id == "S2"]["exc_ratio_K"].iloc[0]
    assert r_on == pytest.approx(0.0, abs=1e-6)
    # 추세 이탈(4.0→4.5→6.5): 예측 5.0, 편차 1.5, K한계 1.0 → 1.5
    off = compute_deltas(_series("K", [4.0, 4.5, 6.5]), cfg)
    r_off = off[off.sample_id == "S2"]["exc_ratio_K"].iloc[0]
    assert r_off == pytest.approx(1.5, rel=1e-3)
