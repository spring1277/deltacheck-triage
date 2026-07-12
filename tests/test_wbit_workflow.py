"""Regression tests for the dedicated WBIT triage and CLI workflow."""
from __future__ import annotations

import pandas as pd

from deltatriage.cli import main
from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline
from deltatriage.report import render_wbit_html
from deltatriage.wbit import RECOMMENDED_REVIEW_ACTION, wbit_worklist


BASE = {
    "Hb": 14.0, "Hct": 42.0, "RBC": 4.67, "MCV": 90, "MCH": 30,
    "MCHC": 33.3, "RDW": 13, "PLT": 250, "WBC": 7.0,
}


def _pair(changes: dict) -> pd.DataFrame:
    return pd.DataFrame([
        {"patient_id": "P1", "sample_id": "S1",
         "collected_at": "2026-01-01T08:00:00", **BASE},
        {"patient_id": "P1", "sample_id": "S2",
         "collected_at": "2026-01-02T08:00:00", **{**BASE, **changes}},
    ])


def _latest(changes: dict) -> pd.Series:
    out = run_pipeline(_pair(changes), load_config())
    return out[out["sample_id"] == "S2"].iloc[0]


def test_three_of_three_is_p1_with_structured_explanation_and_action():
    row = _latest({"MCV": 70, "MCH": 21, "MCHC": 30.0,
                   "Hct": 31.7, "RBC": 4.53})
    assert row["stable_exceedance"] == "3/3"
    assert row["wbit_priority"] == "P1"
    assert row["wbit_triage"] == "WBIT 의심"
    assert bool(row["prior_result_valid"])
    assert "기관 설정 기준 3개 이상" in row["wbit_explanation"]
    assert row["recommended_action"] == RECOMMENDED_REVIEW_ACTION


def test_two_of_three_is_below_rule_but_p2_review():
    row = _latest({"MCV": 70, "MCH": 23, "MCHC": 33.0,
                   "Hct": 32.6, "RBC": 4.66})
    assert row["stable_exceedance"] == "2/3"
    assert not bool(row["wbit_suspect"])
    assert row["wbit_priority"] == "P2"
    assert "기준 3개에 미달" in row["wbit_explanation"]


def test_single_clinical_event_is_not_wbit_suggestive():
    row = _latest({"WBC": 22.0})
    assert bool(row["delta_alarm"])
    assert row["stable_exceedance"] == "0/3"
    assert row["wbit_priority"] == "P3"
    assert row["wbit_triage"] == "WBIT 비시사"


def test_missing_prior_is_not_assessable():
    scored = run_pipeline(_pair({}), load_config())
    row = scored[scored["sample_id"] == "S1"].iloc[0]
    assert not bool(row["prior_result_valid"])
    assert row["wbit_priority"] == "평가 불가"
    assert "유효한 이전 결과가 없어" in row["wbit_explanation"]


def test_wbit_queue_contains_reason_metrics_validity_priority_and_safe_action():
    scored = run_pipeline(_pair({"MCV": 70, "MCH": 21, "MCHC": 30.0,
                                 "Hct": 31.7, "RBC": 4.53}), load_config())
    queue = wbit_worklist(scored)
    expected = {"wbit_reason", "stable_exceedance", "prior_result_valid",
                "wbit_priority", "wbit_explanation", "recommended_action"}
    assert expected.issubset(queue.columns)
    assert queue["sample_id"].tolist() == ["S2"]
    action = queue.iloc[0]["recommended_action"]
    for phrase in ("환자/검체 식별정보", "채혈정보와 인접 검체", "이전 결과와 임상상황", "기관 SOP"):
        assert phrase in action
    assert "자동 승인" not in action and "자동 거부" not in action


def test_wbit_html_and_cli_outputs(tmp_path):
    source = tmp_path / "input.csv"
    html_path = tmp_path / "wbit.html"
    csv_path = tmp_path / "wbit.csv"
    _pair({"MCV": 70, "MCH": 21, "MCHC": 30.0,
           "Hct": 31.7, "RBC": 4.53}).to_csv(source, index=False)

    main(["wbit", "--csv", str(source), "--html", str(html_path),
          "--out", str(csv_path)])

    exported = pd.read_csv(csv_path)
    assert exported["sample_id"].tolist() == ["S2"]
    page = html_path.read_text(encoding="utf-8")
    assert "WBIT 전용 트리아지 워크리스트" in page
    assert "자동 승인·거부 또는 재채혈 지시를 하지 않으며" in page
    assert RECOMMENDED_REVIEW_ACTION in render_wbit_html(exported)
