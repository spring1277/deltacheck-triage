"""비식별화 헬퍼(deid) 검증."""
import pandas as pd

from deltatriage import deid
from deltatriage.cli import main


def _df():
    return pd.DataFrame([
        {"patient_id": 1001, "sample_id": "S1", "name": "홍길동", "Hb": 14.0},
        {"patient_id": 1001, "sample_id": "S2", "name": "홍길동", "Hb": 14.2},
        {"patient_id": 1002, "sample_id": "S3", "name": "김철수", "Hb": 9.0},
    ])


def test_pseudonym_is_stable_and_salt_dependent():
    a = deid.pseudonymize(1001, "saltA")
    assert a == deid.pseudonymize("1001", "saltA")       # 정수/문자열 동일 정규화
    assert a == deid.pseudonymize(1001.0, "saltA")       # 정수형 float도 동일
    assert a != deid.pseudonymize(1001, "saltB")         # salt 다르면 다른 값
    assert len(a) == 16


def test_same_patient_maps_consistently_delta_preserved():
    df = deid.deidentify_frame(_df(), "s", id_cols=["patient_id"], drop_cols=["name"])
    # 같은 원환자(1001) → 같은 가명 (델타 그룹핑 유지)
    p = df.loc[df["sample_id"] == "S1", "patient_id"].iloc[0]
    q = df.loc[df["sample_id"] == "S2", "patient_id"].iloc[0]
    assert p == q
    r = df.loc[df["sample_id"] == "S3", "patient_id"].iloc[0]
    assert r != p                                        # 다른 환자 → 다른 가명
    assert "name" not in df.columns                      # 직접식별자 제거
    assert "홍길동" not in df.to_csv()                    # 원문 흔적 없음


def test_salt_file_created_and_reused(tmp_path):
    sf = tmp_path / "s.salt"
    s1 = deid.load_or_create_salt(str(sf))
    assert sf.exists()
    s2 = deid.load_or_create_salt(str(sf))               # 재사용(동일 salt)
    assert s1 == s2


def test_deidentify_csv_and_mapping(tmp_path):
    src = tmp_path / "raw.csv"; out = tmp_path / "deid.csv"
    mp = tmp_path / "map.csv"; sf = tmp_path / "s.salt"
    _df().to_csv(src, index=False)
    stats = deid.deidentify_csv(str(src), str(out), id_cols=["patient_id"],
                                drop_cols=["name"], salt_file=str(sf), map_out=str(mp))
    assert stats["rows"] == 3 and stats["hashed_cols"] == ["patient_id"]
    m = pd.read_csv(mp)
    assert set(m["original"].astype(str)) == {"1001", "1002"}   # 고유 원ID 2개
    # 매핑의 가명이 실제 출력 가명과 일치(재식별 가능)
    o = pd.read_csv(out)
    assert set(o["patient_id"].astype(str)) == set(m["pseudonym"].astype(str))


def test_cli_deid(tmp_path):
    src = tmp_path / "raw.csv"; out = tmp_path / "deid.csv"; sf = tmp_path / "s.salt"
    _df().to_csv(src, index=False)
    main(["deid", "--in", str(src), "--out", str(out),
          "--drop", "name", "--salt-file", str(sf)])
    o = pd.read_csv(out)
    assert "name" not in o.columns and "patient_id" in o.columns
