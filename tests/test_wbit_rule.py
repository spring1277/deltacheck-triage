"""WBIT 규칙(안정지표 동시이탈) + 워크리스트 2신호 분리 검증."""
import pandas as pd

from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline
from deltatriage.score import worklist


def _pair(s2: dict) -> pd.DataFrame:
    base = {"Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": 33.3,
            "RDW": 13, "PLT": 250, "WBC": 7.0}
    r1 = {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00", **base}
    r2 = {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T08:00:00",
          **{**base, **s2}}
    return pd.DataFrame([r1, r2])


def _row(df):
    scored = run_pipeline(df, load_config())   # 기본 CBC 설정(min_stable_exceed=3)
    return scored[scored.sample_id == "S2"].iloc[0]


def test_wbit_flag_on_all_stable_shift():
    """안정지표 3개(MCV/MCH/MCHC) 모두 크게 이탈 → WBIT 의심 + 근거 표기."""
    r = _row(_pair({"MCV": 70, "MCH": 21, "MCHC": 30.0, "Hct": 31.7, "RBC": 4.53}))
    assert bool(r["wbit_suspect"]) is True
    assert r["n_stable_exceed"] == 3
    assert "검체 바뀜" in r["category"]
    assert "안정지표 동시이탈" in r["wbit_reason"]


def test_no_wbit_when_only_two_stable_shift():
    """안정지표 2개만 이탈(3/3 규칙 미달) → WBIT 의심 아님."""
    # MCHC는 거의 그대로(±5% 이내), MCV·MCH만 이탈
    r = _row(_pair({"MCV": 70, "MCH": 23, "MCHC": 33.0, "Hct": 32.6, "RBC": 4.66}))
    assert r["n_stable_exceed"] < 3
    assert bool(r["wbit_suspect"]) is False
    assert "검체 바뀜" not in r["category"]


def test_single_analyte_change_is_delta_not_wbit():
    """한 항목(WBC)만 급변(임상이벤트류) → 델타 경보만, WBIT 아님."""
    r = _row(_pair({"WBC": 22.0}))
    assert bool(r["delta_alarm"]) is True      # 델타 경보는 뜬다(결과 확인 필요)
    assert bool(r["wbit_suspect"]) is False    # 그러나 검체바뀜은 아님


def test_worklist_has_two_signal_columns():
    df = _pair({"MCV": 70, "MCH": 21, "MCHC": 30.0, "Hct": 31.7, "RBC": 4.53})
    wl = worklist(run_pipeline(df, load_config()))
    assert "delta_alarm" in wl.columns and "wbit_suspect" in wl.columns
