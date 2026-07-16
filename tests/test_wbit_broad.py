"""보조 WBIT 신호: 광범위 다항목 이탈(broad) + 안정지표 집합 설정가능성.

안정지표가 두 환자에서 닮아 3/3 규칙을 못 채우는 유사환자 교환은, '서로 다른 항목이
여러 개 동시에 델타 한계를 넘는다'는 폭(breadth)으로 포착할 수 있다. 이 신호는 특이도가
낮아 기본 비활성이며(broad_min_exceed=0), 설정으로 켠다.
"""
import pandas as pd

from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline


def _pair(s2: dict) -> pd.DataFrame:
    base = {"Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30, "MCHC": 33.3,
            "RDW": 13, "PLT": 250, "WBC": 7.0}
    r1 = {"patient_id": "P1", "sample_id": "S1", "collected_at": "2026-01-01T08:00:00", **base}
    r2 = {"patient_id": "P1", "sample_id": "S2", "collected_at": "2026-01-02T08:00:00",
          **{**base, **s2}}
    return pd.DataFrame([r1, r2])


# 안정지표(MCV/MCH/MCHC)는 거의 그대로, 비안정 항목 5개가 한계 초과 → 폭 신호 전용 케이스.
_BROAD_CASE = {"Hb": 18.0, "Hct": 52.0, "RBC": 6.6, "PLT": 360.0, "WBC": 11.0,
               "MCV": 91, "MCH": 30.2, "MCHC": 33.5}


def _row(df, cfg):
    return run_pipeline(df, cfg)[lambda d: d["sample_id"] == "S2"].iloc[0]


def test_broad_disabled_by_default():
    """기본 설정(broad_min_exceed=0)에선 항목 여러 개가 이탈해도 WBIT 의심 아님."""
    cfg = load_config()
    r = _row(_pair(_BROAD_CASE), cfg)
    assert int(r["n_exceed"]) >= 5
    assert int(r["n_stable_exceed"]) < 3          # 안정지표는 안 움직임
    assert not bool(r["wbit_broad"])
    assert not bool(r["wbit_suspect"])            # 폭 신호 꺼져 있으면 의심 아님


def test_broad_fires_when_enabled():
    """broad_min_exceed=5로 켜면 안정지표 미충족이라도 폭으로 WBIT 의심."""
    cfg = load_config()
    cfg.wbit_broad_min_exceed = 5
    r = _row(_pair(_BROAD_CASE), cfg)
    assert int(r["n_stable_exceed"]) < 3
    assert bool(r["wbit_broad"])
    assert bool(r["wbit_suspect"])
    assert "광범위" in r["wbit_reason"]
    assert r["wbit_priority"] == "P1"
    assert "광범위 다항목 이탈" in r["wbit_explanation"]


def test_broad_not_triggered_below_threshold():
    """이탈 항목 수가 임계 미만이면 폭 신호는 뜨지 않는다."""
    cfg = load_config()
    cfg.wbit_broad_min_exceed = 5
    r = _row(_pair({"Hb": 18.0, "WBC": 11.0}), cfg)   # 2개만 이탈
    assert int(r["n_exceed"]) < 5
    assert not bool(r["wbit_broad"])
    assert not bool(r["wbit_suspect"])


def test_stable_set_is_configurable_not_hardcoded_cbc():
    """안정지표 집합은 설정값을 따른다(임상화학 고개인성 항목 추가의 근거).

    CBC 지수가 아닌 항목을 stable_analytes로 지정하면 그 항목들의 동시이탈로 WBIT가 뜬다.
    """
    cfg = load_config()
    cfg.stable_analytes = ["WBC", "PLT", "RBC"]        # 임의의 3항목을 안정지표로 지정
    r = _row(_pair({"WBC": 11.0, "PLT": 360.0, "RBC": 6.6}), cfg)
    assert int(r["n_stable_exceed"]) == 3
    assert bool(r["wbit_stable"])
    assert bool(r["wbit_suspect"])
