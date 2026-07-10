"""임상화학 합성기(chemsynth) + LIS 어댑터(lis) 검증."""
from deltatriage import chemsynth
from deltatriage.config import load_config
from deltatriage.lis import SQLiteLISAdapter, build_mock_lis
from deltatriage.pipeline import run_pipeline
from deltatriage.score import worklist


def test_chemsynth_shape_and_swaps():
    df = chemsynth.generate(n_patients=40, swap_rate=0.05, seed=1)
    assert df["is_swap"].sum() >= 1
    for a in ["Na (Serum)", "Creatinine", "ALT", "GGT"]:
        assert a in df.columns
    # 첫 검체는 바뀜 라벨이 붙지 않는다(델타 불가)
    first = ~df.sort_values(["patient_id", "collected_at"])["patient_id"].duplicated()
    assert int(df.sort_values(["patient_id", "collected_at"])[first.values]["is_swap"].sum()) == 0


def test_lis_roundtrip(tmp_path):
    df = chemsynth.generate(n_patients=25, swap_rate=0.05, seed=2)
    panel = chemsynth.default_panel()
    db = str(tmp_path / "m.sqlite")
    n = build_mock_lis(df, db, panel)
    assert n > 0

    ad = SQLiteLISAdapter(db)
    wide = ad.fetch()
    assert wide["sample_id"].nunique() == df["sample_id"].nunique()
    assert "Creatinine" in wide.columns and "Na (Serum)" in wide.columns

    labels = ad.fetch_labels()
    assert labels is not None
    assert int(labels.sum()) == int(df["is_swap"].sum())


def test_lis_analyte_filter(tmp_path):
    df = chemsynth.generate(n_patients=15, swap_rate=0.05, seed=3)
    panel = chemsynth.default_panel()
    db = str(tmp_path / "m.sqlite")
    build_mock_lis(df, db, panel)
    wide = SQLiteLISAdapter(db).fetch(analytes=["Creatinine", "ALT"])
    cols = set(wide.columns)
    assert "Creatinine" in cols and "ALT" in cols
    assert "GGT" not in cols   # 필터로 제외된 항목은 없어야


def test_lis_pipeline_end_to_end(tmp_path):
    """LIS(SQLite) → 파이프라인 → 워크리스트. 바뀜이 상위에 올라오는지."""
    df = chemsynth.generate(n_patients=200, swap_rate=0.04, seed=42)
    panel = chemsynth.default_panel()
    db = str(tmp_path / "m.sqlite")
    build_mock_lis(df, db, panel)

    # 패널 항목만 담은 최소 설정을 즉석 구성(실제 mylab.yaml 없이도 동작)
    analytes = {a: {"unit": "", "cva": 0.0, "cvi": 0.0, "weight": 1.0,
                    "delta": {"method": "percent", "limit": 40}} for a in panel}
    import yaml
    cfg_path = tmp_path / "c.yaml"
    cfg_path.write_text(yaml.safe_dump({
        "z_score": 1.96, "delta": {"default_method": "percent"},
        "analytes": analytes, "consistency": {}, "risk_levels": {"yellow": 4, "red": 8},
        "scoring": {"exceedance_cap": 5.0, "consistency_penalty": 2.0,
                    "logic_penalty": 2.0, "top_k_per_day": 10},
    }, allow_unicode=True), encoding="utf-8")

    cfg = load_config(str(cfg_path))
    scored = run_pipeline(SQLiteLISAdapter(db).fetch(), cfg)
    wl = worklist(scored, top_k=20)
    labels = SQLiteLISAdapter(db).fetch_labels()
    top_ids = set(wl["sample_id"])
    true_swaps = set(labels[labels == 1].index)
    # 상위 20건 중 실제 바뀜이 다수 포함(정밀도 > 유병률)
    hits = len(top_ids & true_swaps)
    assert hits >= 5
