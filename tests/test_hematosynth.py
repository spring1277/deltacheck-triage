"""진단혈액 전체 합성기(hematosynth) + hemato 데모 파이프라인 검증."""
import os

from deltatriage import hematosynth
from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline
from deltatriage.score import worklist

_CFG = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "config", "analytes_hemato.yaml")


def test_panel_covers_cbc_diff_coag():
    panel = set(hematosynth.default_panel())
    assert {"WBC", "RBC", "Hb", "MCV", "MCH", "MCHC", "PLT"} <= panel      # CBC
    assert {"Seg_Neut", "Lymphocyte", "Reti", "ESR"} <= panel             # 감별
    assert {"PT_sec", "PT_pct", "APTT", "Fibrinogen", "AT_III", "PFA_P2Y12"} <= panel  # 응고


def test_generate_shape_and_swaps():
    df = hematosynth.generate(n_patients=60, swap_rate=0.05, seed=1)
    assert df["is_swap"].sum() >= 1
    for a in hematosynth.default_panel():
        assert a in df.columns
    # 첫 검체는 바뀜 라벨 없음(델타 불가)
    ordered = df.sort_values(["patient_id", "collected_at"])
    first = ~ordered["patient_id"].duplicated()
    assert int(ordered[first.values]["is_swap"].sum()) == 0


def test_cbc_identities_hold():
    """primary→지표 유도라 CBC 항등식이 성립 → 내부 정합성 위반이 거의 없어야."""
    df = hematosynth.generate(n_patients=80, swap_rate=0.03, seed=2)
    cfg = load_config(_CFG)
    unlabeled, _ = hematosynth.split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    assert scored["consistency_violations"].mean() < 0.05


def test_full_panel_swap_is_consistent():
    """WBIT 검체는 CBC와 감별·응고가 '같은 기증자'로 함께 교환된다."""
    df = hematosynth.generate(n_patients=100, swap_rate=0.06, seed=7)
    swapped = df[df["is_swap"] == 1]
    assert len(swapped) >= 2
    # 교환된 검체에도 감별·응고 값이 결측 없이 존재
    for col in ["APTT", "Fibrinogen", "Seg_Neut", "ESR"]:
        assert swapped[col].notna().all()


def test_hemato_pipeline_flags_swaps_high():
    df = hematosynth.generate(n_patients=300, swap_rate=0.04, seed=42)
    cfg = load_config(_CFG)
    unlabeled, labels = hematosynth.split_labels(df)
    scored = run_pipeline(unlabeled, cfg).merge(labels, on="sample_id")
    wl = worklist(scored, top_k=20)
    top_ids = set(wl["sample_id"])
    true_swaps = set(scored[scored["is_swap"] == 1]["sample_id"])
    # 상위 20건에 실제 바뀜이 유병률보다 훨씬 집중(정밀도)
    assert len(top_ids & true_swaps) >= 5
