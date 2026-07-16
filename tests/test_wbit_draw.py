"""draw(접수시간대) 단위 WBIT 통합.

실제 검사실은 유사시간대에 접수된 같은 환자의 혈액·화학을 묶어 교차확인해 WBIT를 잡는다.
draw_window_hours>0이면 같은 환자의 검체를 시간창 안에서 하나의 draw로 묶고, 이탈 항목수를
통합해 판정한다 — 검체 단위로는 각각 임계 미달이어도 통합하면 잡힐 수 있다.
"""
import pandas as pd

from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline


def _three_specimens():
    """P1: 기준(S0) → 같은 접수시간대(1h 간격)의 S1·S2. 각각 2개씩 이탈, 통합 4개."""
    base = {"Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": 33.3,
            "RDW": 13, "PLT": 250, "WBC": 7.0}
    s0 = {"patient_id": "P1", "sample_id": "S0", "collected_at": "2026-01-01T08:00:00", **base}
    # S1: Hb·WBC 이탈(2개). 안정지표는 그대로.
    s1 = {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-02T08:00:00",
          **{**base, "Hb": 18.0, "WBC": 11.0}}
    # S2: S1로부터 1h 뒤(같은 draw). PLT·RBC 이탈(2개), Hb·WBC는 S1과 동일(델타 0).
    s2 = {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T09:00:00",
          **{**base, "Hb": 18.0, "WBC": 11.0, "PLT": 380.0, "RBC": 6.6}}
    return pd.DataFrame([s0, s1, s2])


def test_draw_combines_specimens_within_window():
    """4h 창: S1·S2가 한 draw로 묶여 통합 이탈수=4 → broad(기준4) 발화. 검체 단위론 각 2개(미달)."""
    cfg = load_config()
    cfg.wbit_draw_window_hours = 4
    cfg.wbit_broad_min_exceed = 4
    out = run_pipeline(_three_specimens(), cfg)
    s1 = out[out["sample_id"] == "S1"].iloc[0]
    s2 = out[out["sample_id"] == "S2"].iloc[0]
    assert s1["draw_id"] == s2["draw_id"]                 # 같은 접수시간대로 묶임
    assert int(s1["n_exceed"]) == 2 and int(s2["n_exceed"]) == 2   # 검체 단위론 각 2개
    assert int(s1["draw_n_exceed"]) == 4                  # draw 통합 4개
    assert bool(s1["wbit_broad"]) and bool(s1["wbit_suspect"])
    assert bool(s2["wbit_suspect"])                       # draw의 다른 검체도 함께 대상
    assert s1["wbit_priority"] == "P1"


def test_no_draw_grouping_when_window_zero():
    """창=0(검체 단위): S1·S2가 따로 → 통합 안 됨 → broad(기준4) 미발화."""
    cfg = load_config()
    cfg.wbit_draw_window_hours = 0
    cfg.wbit_broad_min_exceed = 4
    out = run_pipeline(_three_specimens(), cfg)
    s1 = out[out["sample_id"] == "S1"].iloc[0]
    s2 = out[out["sample_id"] == "S2"].iloc[0]
    assert s1["draw_id"] != s2["draw_id"]
    assert int(s1["draw_n_exceed"]) == 2                  # 자기 검체만
    assert not bool(s1["wbit_suspect"])
    assert not bool(s2["wbit_suspect"])
