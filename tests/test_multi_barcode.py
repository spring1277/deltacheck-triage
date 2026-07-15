"""다중 바코드(항목별 검체 분리) 회귀 테스트.

실검사실 wide 데이터는 CBC(EDTA관)와 임상화학(SST관)이 서로 다른 바코드로 들어와,
한 환자의 검체가 시간상 CBC↔화학으로 번갈아 배열된다. 델타 baseline이 '직전 행(검체)'을
쓰면 CBC 검체의 직전이 화학 검체(CBC 항목 NaN)라 CBC 델타가 통째로 소실된다.
compute_deltas는 '항목별 직전 비결측 값'을 써야 한다. (단일 패널 데이터엔 영향 없음.)
"""
import numpy as np
import pandas as pd

from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline
from deltatriage.delta import compute_deltas


def _interleaved():
    """P1: CBC → (화학) → CBC. 두 CBC 사이에 CBC 항목이 NaN인 화학 검체가 낀다."""
    return pd.DataFrame([
        # 1차 CBC
        {"patient_id": "P1", "sample_id": "C1", "collected_at": "2026-01-01T08:00:00",
         "MCV": 90.0, "MCH": 30.0, "MCHC": 33.0, "Hb": 14.0},
        # 사이에 낀 임상화학 검체(다른 바코드) — CBC 항목 없음
        {"patient_id": "P1", "sample_id": "X1", "collected_at": "2026-01-01T12:00:00",
         "MCV": np.nan, "MCH": np.nan, "MCHC": np.nan, "Hb": np.nan},
        # 2차 CBC: 세 안정지표 모두 +10%(한계 5% → 초과비 2.0) → WBIT 후보
        {"patient_id": "P1", "sample_id": "C2", "collected_at": "2026-01-02T08:00:00",
         "MCV": 99.0, "MCH": 33.0, "MCHC": 36.3, "Hb": 14.2},
    ])


def test_cbc_delta_survives_interleaved_chem():
    """직전 행이 화학 검체여도 CBC 델타는 직전 CBC 기준으로 계산돼야 한다."""
    cfg = load_config()
    out = compute_deltas(_interleaved(), cfg)
    c2 = out[out["sample_id"] == "C2"].iloc[0]
    # 직전 행(X1)은 화학이지만, MCV 델타는 C1(90→99, +10%) 기준으로 잡혀야 한다.
    assert not pd.isna(c2["exc_ratio_MCV"]), "직전 화학검체 때문에 CBC 델타가 소실되면 안 됨"
    assert c2["exc_ratio_MCV"] >= 1.0            # +10% / 한계 5% = 2.0
    assert c2["delta_pct_MCV"] == 90.0 or abs(c2["delta_pct_MCV"] - 10.0) < 1e-6


def test_wbit_fires_across_interleaved_chem():
    """중간에 화학 검체가 껴도 안정지표 3/3 동시이탈이면 WBIT 의심이 떠야 한다."""
    cfg = load_config()
    s = run_pipeline(_interleaved(), cfg)
    c2 = s[s["sample_id"] == "C2"].iloc[0]
    assert int(c2["n_stable_exceed"]) == 3
    assert bool(c2["wbit_suspect"])


def test_per_analyte_time_window_uses_prior_cbc_time():
    """시간창은 '직전 CBC 시각' 기준. 최근 화학 검체가 있어도 직전 CBC가 오래되면 무효."""
    cfg = load_config()   # max_interval_hours = 720 (30일)
    df = pd.DataFrame([
        # 1차 CBC — 40일 전
        {"patient_id": "P2", "sample_id": "C1", "collected_at": "2026-01-01T08:00:00",
         "MCV": 90.0, "MCH": 30.0, "MCHC": 33.0, "Hb": 14.0},
        # 최근 화학 검체(직전 '검체'는 시간창 이내지만 CBC 항목 없음)
        {"patient_id": "P2", "sample_id": "X1", "collected_at": "2026-02-10T06:00:00",
         "MCV": np.nan, "MCH": np.nan, "MCHC": np.nan, "Hb": np.nan},
        # 2차 CBC — 1차로부터 40일 후(>720h)
        {"patient_id": "P2", "sample_id": "C2", "collected_at": "2026-02-10T08:00:00",
         "MCV": 110.0, "MCH": 36.0, "MCHC": 40.0, "Hb": 14.5},
    ])
    out = compute_deltas(df, cfg)
    c2 = out[out["sample_id"] == "C2"].iloc[0]
    # 직전 CBC가 40일 전 → 항목별 시간창 초과 → 델타 무효(NaN).
    assert pd.isna(c2["exc_ratio_MCV"])
