"""전체 진단혈액 설정(analytes_hemato.yaml: CBC+감별+응고) 검증."""
import os

import pandas as pd
import pytest

from deltatriage.config import load_config
from deltatriage.delta import compute_deltas

_CFG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "config", "analytes_hemato.yaml")


def test_hemato_loads_all_domains():
    cfg = load_config(_CFG)
    names = set(cfg.analyte_names)
    # CBC + 감별 + 응고 대표 항목이 모두 존재
    assert {"WBC", "RBC", "Hb", "MCV", "PLT"} <= names
    assert {"Seg_Neut", "Lymphocyte", "Reti", "ESR"} <= names          # 감별
    assert {"PT_sec", "PT_pct", "APTT", "Fibrinogen", "AT_III", "PFA_P2Y12"} <= names  # 응고
    assert set(cfg.stable_analytes) == {"MCV", "MCH", "MCHC"}


def test_hemato_coag_percent_delta_without_bv():
    """CVA/CVI 미제공 응고 항목도 percent 델타가 정상 동작(rcv 불필요)."""
    cfg = load_config(_CFG)
    df = pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00",
         "APTT": 30.0, "Lymphocyte": 20.0},
        {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T08:00:00",
         "APTT": 45.0, "Lymphocyte": 35.0},
    ])
    out = compute_deltas(df, cfg)
    r = out[out.sample_id == "S2"].iloc[0]
    assert float(r["exc_ratio_APTT"]) == pytest.approx(50.0 / 40.0, rel=1e-3)      # +50%, 한계 40
    assert float(r["exc_ratio_Lymphocyte"]) == pytest.approx(75.0 / 50.0, rel=1e-3)  # +75%, 한계 50


def test_hemato_stable_indices_tightest_delta():
    """검사실 델타표에서 안정 지표(MCV/MCH/MCHC)에 가장 좁은 ±5%가 부여됨."""
    cfg = load_config(_CFG)
    for a in ("MCV", "MCH", "MCHC"):
        assert cfg.analytes[a].delta == {"method": "percent", "limit": 5}
    # 변동이 큰 항목은 훨씬 넓은 한계
    assert cfg.analytes["WBC"].delta["limit"] == 45
    assert cfg.analytes["Lymphocyte"].delta["limit"] == 50
