"""검토 처분(review_disposition): 교차확인 결과로 '우선 육안' vs '자동승인 후보' 분류.

autoverification을 이미 하는 검사실에서, 델타경보 전수 육안 부담을 줄이기 위해
교차확인(단일·경계, 정합성·논리, WBIT, 보호항목)이 깨끗한 저위험 델타를 자동승인 후보로 표시.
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


def _row(df, cfg):
    return run_pipeline(df, cfg)[lambda d: d["sample_id"] == "S2"].iloc[0]


def test_single_borderline_is_autoverify_candidate():
    """단일항목(정합성과 무관한 WBC)이 한계를 살짝 넘고 교차확인 깨끗 → 자동승인 후보."""
    cfg = load_config()
    r = _row(_pair({"WBC": 10.5}), cfg)        # +50%, 한계 45% → 초과비 ~1.1(경계), 단일·정합성 무관
    assert int(r["n_exceed"]) == 1
    assert bool(r["borderline"])
    assert r["review_disposition"] == "자동승인 후보"


def test_lone_index_change_breaking_consistency_is_priority_review():
    """단일항목이라도 지표 항등식을 깨면(예: MCV만 이동) 정합성 교차확인이 잡아 우선 육안."""
    cfg = load_config()
    r = _row(_pair({"MCV": 95}), cfg)          # MCV만 +5.5% → Hct=RBC×MCV/10 항등식 위배
    assert int(r["n_exceed"]) == 1
    assert int(r["consistency_violations"]) >= 1
    assert r["review_disposition"] == "우선 육안"


def test_multi_analyte_is_priority_review():
    """여러 항목 동시 이탈 → 교차확인이 잡음 → 우선 육안."""
    cfg = load_config()
    r = _row(_pair({"MCV": 70, "MCH": 21, "MCHC": 30.0, "Hct": 31.7, "RBC": 4.53}), cfg)
    assert int(r["n_exceed"]) >= 2
    assert r["review_disposition"] == "우선 육안"


def test_protected_analyte_forces_priority_review():
    """보호 항목(중요)은 단일·경계·정합성 깨끗해도 자동승인 후보에서 제외 → 우선 육안."""
    cfg = load_config()
    cfg.protected_analytes = ["WBC"]
    r = _row(_pair({"WBC": 10.5}), cfg)        # 경계 단일·정합성 무관이지만 WBC가 보호 항목
    assert bool(r["borderline"])
    assert bool(r["protected_hit"])
    assert r["review_disposition"] == "우선 육안"


def test_no_delta_is_not_in_review_pool():
    """델타경보가 없으면 기존 자동검증 대상('델타없음')."""
    cfg = load_config()
    r = _row(_pair({"MCV": 90.2}), cfg)        # 사실상 변화 없음
    assert not bool(r["delta_alarm"])
    assert r["review_disposition"] == "델타없음"
