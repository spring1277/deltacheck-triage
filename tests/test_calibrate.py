"""임계값 캘리브레이터 + WBIT 로직 일원화 일관성 검증."""
from deltatriage import synth
from deltatriage.calibrate import calibrate, format_report
from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline


def _scored(seed=42):
    df = synth.generate(n_patients=300, swap_rate=0.04, seed=seed)
    un, lab = synth.split_labels(df)
    return run_pipeline(un, load_config()), lab


def test_calibrate_labeled_has_ppv_and_recommendation():
    scored, lab = _scored()
    r = calibrate(scored, capacity_per_day=10, labels=lab)
    assert r["has_labels"] is True
    assert r["summary"]["n_evaluable"] > 0
    assert r["recommended"] is not None
    assert "ppv_pct" in r["recommended"] and "sensitivity_pct" in r["recommended"]
    # 검토량을 늘리면 민감도는 단조 증가(같거나 큼)
    sens = [row["sensitivity_pct"] for row in r["sweep"] if "sensitivity_pct" in row]
    assert sens == sorted(sens)


def test_calibrate_unlabeled_reports_volume_only():
    scored, _ = _scored()
    r = calibrate(scored, capacity_per_day=10, labels=None)   # 라벨 미제공(실데이터 가정)
    assert r["has_labels"] is False
    assert "ppv_pct" not in r["recommended"]
    assert r["recommended"]["alerts_per_1000"] >= 0
    assert "임계값 캘리브레이션" in format_report(r)


def test_calibrate_wbit_load_is_cutoff_independent():
    scored, _ = _scored()
    r = calibrate(scored, span_days=10)
    # P1(WBIT) 부하는 요약에만 있고 컷오프 sweep과 무관하게 단일 값
    assert "wbit_p1_per_day" in r["summary"]
    assert r["summary"]["wbit_p1_total"] >= 0


def test_wbit_single_source_p1_equals_suspect():
    """일원화: wbit_priority=='P1' ⟺ score.py의 wbit_suspect. (이중 판정 없음)"""
    scored, _ = _scored()
    valid = scored[scored["delta_valid"].fillna(False)]
    p1 = valid["wbit_priority"] == "P1"
    assert (p1 == valid["wbit_suspect"].astype(bool)).all()
    # 신호 문자열 count/total의 count도 score.py n_stable_exceed와 일치
    assert (valid["stable_exceedance_count"] == valid["n_stable_exceed"]).all()
