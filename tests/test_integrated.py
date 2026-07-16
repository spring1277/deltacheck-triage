"""통합(진단혈액 + 임상화학) 설정·합성기 + draw 단위 혈액·화학 통합 WBIT.

같은 환자의 혈액·화학을 다른 바코드·유사 시간대로 생성하고, 두 환자의 draw 전체를
교환한 WBIT를 draw 단위로 묶어 잡는지 검증(검체 단위로는 놓치는 교차패턴).
"""
from deltatriage.config import load_config
from deltatriage.pipeline import run_pipeline
from deltatriage import integratedsynth as isyn

_CFG = "config/analytes_integrated.yaml"


def test_config_covers_both_panels():
    cfg = load_config(_CFG)
    names = set(cfg.analyte_names)
    assert {"MCV", "MCH", "MCHC"} <= names            # 진단혈액
    assert {"Creatinine", "Albumin (Serum)", "Na (Serum)"} <= names   # 임상화학
    assert "Creatinine" in set(cfg.stable_analytes)   # 화학 고개인성 안정지표
    assert cfg.wbit_draw_window_hours > 0             # draw 통합 켜짐


def test_synth_produces_both_panels_as_separate_specimens():
    df = isyn.generate(n_patients=40, seed=1)
    assert set(df["panel"]) == {"hemato", "chem"}
    # 각 검체(행)는 한 패널 항목만 값을 가진다(다른 바코드).
    hemato = df[df["panel"] == "hemato"].iloc[0]
    assert hemato["MCV"] == hemato["MCV"]             # not NaN
    assert hemato["Creatinine"] != hemato["Creatinine"]  # NaN (화학 항목 없음)


def test_draw_level_catches_full_draw_swap():
    """두 환자의 draw 전체(혈액+화학) 교환을 draw 통합 교차확인으로 포착(민감도 100%·오탐 0)."""
    cfg = load_config(_CFG)
    df = isyn.generate(n_patients=200, swap_rate=0.03, seed=42)
    unlabeled, labels = isyn.split_labels(df)
    scored = run_pipeline(unlabeled, cfg).merge(
        labels[["sample_id", "is_swap", "draw"]], on="sample_id")

    swap = set(scored.groupby("draw")["is_swap"].max().pipe(lambda x: x[x == 1].index))
    susp = set(scored.groupby("draw")["wbit_suspect"].max().pipe(lambda x: x[x].index))
    assert len(swap) >= 4                              # 교환 draw가 실제로 생성됨
    assert swap <= susp                                # 전부 포착(민감도 100%)
    assert len(susp - swap) == 0                       # 정상 draw 오탐 0
    assert "review_disposition" in scored.columns
