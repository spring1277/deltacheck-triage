from deltatriage.config import load_config
from deltatriage.evaluate import evaluate
from deltatriage.pipeline import run_pipeline
from deltatriage.synth import generate, split_labels


def test_synth_has_swaps():
    df = generate(n_patients=200, swap_rate=0.04, seed=1)
    assert df["is_swap"].sum() > 0
    # 내부 정합성: 정상 검체는 항등식을 만족해야 함(swap도 다른 사람의 정합값이라 통과)
    assert set(["Hb", "Hct", "RBC", "MCV", "MCH", "MCHC"]).issubset(df.columns)


def test_multi_analyte_pr_auc_beats_baseline():
    cfg = load_config()
    df = generate(n_patients=400, swap_rate=0.04, seed=7)
    unlabeled, labels = split_labels(df)
    scored = run_pipeline(unlabeled, cfg)
    m = evaluate(scored, labels, top_k=20)
    # 다항목 델타가 단일항목 대비 PR-AUC에서 우위여야 한다(핵심 차별점)
    assert m["pr_auc_multi"] >= m["pr_auc_baseline"]
    assert m["n_true_swaps"] > 0
