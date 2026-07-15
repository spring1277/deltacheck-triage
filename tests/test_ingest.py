"""검사항목별 엑셀 → 검체 단위 wide + 비식별화(ingest) 검증."""
import pandas as pd

from deltatriage.ingest import ingest_dir


def _mk(d, analyte, vals):
    cols = ["접수일시", "바코드번호", "등록번호", "성명", "성별", "나이",
            "병동/병실", "의뢰의사", "검체명", "검사항목", "결과값"]
    base = [
        ("2026-05-01T09:00:00", "B001", "M100", "홍길동", "M", 60, "71/12", "김의사", "Serum"),
        ("2026-05-03T09:00:00", "B002", "M100", "홍길동", "M", 60, "71/12", "김의사", "Serum"),
        ("2026-05-01T10:00:00", "B003", "M200", "이순신", "F", 45, "52/03", "박의사", "Serum"),
    ]
    rows = [list(b) + [analyte, v] for b, v in zip(base, vals)]
    pd.DataFrame(rows, columns=cols).to_excel(d / f"{analyte}.xlsx", index=False)


def test_ingest_merges_wide_and_deidentifies(tmp_path):
    xd = tmp_path / "x"; xd.mkdir()
    _mk(xd, "AST", [22, 180, 30])
    _mk(xd, "ALT", [25, 210, 32])
    out = tmp_path / "w.csv"
    stats = ingest_dir(str(xd), str(out), salt_file=str(tmp_path / ".salt"))

    d = pd.read_csv(out)
    # 검체 단위 wide (항목이 열)
    assert {"patient_id", "sample_id", "collected_at", "AST", "ALT"}.issubset(d.columns)
    # PII 제거
    for pii in ("성명", "의뢰의사", "등록번호"):
        assert pii not in d.columns
    # 같은 등록번호 → 같은 가명(델타 그룹핑 유지)
    p1 = d.loc[d.sample_id == "B001", "patient_id"].iloc[0]
    p2 = d.loc[d.sample_id == "B002", "patient_id"].iloc[0]
    p3 = d.loc[d.sample_id == "B003", "patient_id"].iloc[0]
    assert p1 == p2 and p1 != p3
    # 값 병합 정확
    assert int(d.loc[d.sample_id == "B001", "AST"].iloc[0]) == 22
    assert int(d.loc[d.sample_id == "B002", "ALT"].iloc[0]) == 210
    assert stats["patients"] == 2 and set(stats["analytes"]) == {"AST", "ALT"}


def test_ingest_value_col_error_lists_columns(tmp_path):
    # 결과값 별칭이 없는 파일 → 명확한 에러(컬럼 목록 안내)
    xd = tmp_path / "x"; xd.mkdir()
    pd.DataFrame([["2026-05-01", "B001", "M100", 22]],
                 columns=["접수일시", "바코드번호", "등록번호", "측정치XYZ"]).to_excel(
        xd / "AST.xlsx", index=False)
    try:
        ingest_dir(str(xd), str(tmp_path / "w.csv"), salt_file=str(tmp_path / ".salt"))
        assert False, "결과값 컬럼 부재 시 에러가 나야 함"
    except ValueError as e:
        assert "결과값" in str(e) and "측정치XYZ" in str(e)  # 컬럼 목록을 알려줌
