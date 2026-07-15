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


def test_ingest_value_col_named_by_analyte(tmp_path):
    """실제 export처럼 값 열 헤더가 항목명(Cholesterol.xlsx의 'Cholesterol' 열) + 인덱스열 무시."""
    xd = tmp_path / "x"; xd.mkdir()
    df = pd.DataFrame([
        [0, "2026-05-01T09:00:00", "B001", "M100", "홍", "M", 60, "71", 190],
        [1, "2026-05-05T09:00:00", "B002", "M100", "홍", "M", 60, "71", 205],
    ], columns=["0", "접수일시", "바코드번호", "등록번호", "성명", "성별", "나이",
                "병동/병실", "Cholesterol"])
    df.to_excel(xd / "Cholesterol.xlsx", index=True)   # index=True → 빈 헤더 인덱스열 생성
    out = tmp_path / "w.csv"
    ingest_dir(str(xd), str(out), salt_file=str(tmp_path / ".salt"))
    d = pd.read_csv(out)
    assert "Cholesterol" in d.columns          # 항목명 = 값 열로 인식
    assert "0" not in d.columns and "Unnamed: 0" not in d.columns  # 인덱스열 무시
    assert int(d.loc[d.sample_id == "B001", "Cholesterol"].iloc[0]) == 190


def test_ingest_ambiguous_value_raises(tmp_path):
    """메타/인덱스가 아닌 수치 컬럼이 둘 이상이면 자동 결정 불가 → 컬럼 목록 안내 에러."""
    xd = tmp_path / "x"; xd.mkdir()
    pd.DataFrame([["2026-05-01", "B001", "M100", 22, 33]],
                 columns=["접수일시", "바코드번호", "등록번호", "값A", "값B"]).to_excel(
        xd / "AST.xlsx", index=False)
    try:
        ingest_dir(str(xd), str(tmp_path / "w.csv"), salt_file=str(tmp_path / ".salt"))
        assert False, "값 컬럼 모호 시 에러가 나야 함"
    except ValueError as e:
        assert "값A" in str(e) and "값B" in str(e)   # 컬럼 목록을 알려줌


def test_ingest_strips_common_filename_prefix(tmp_path):
    """파일명 공통 접두사(검사항목별결과관리-)를 자동 제거해 항목명만 남긴다."""
    xd = tmp_path / "x"; xd.mkdir()
    for a, vals in [("ALP", [80, 240]), ("Cholesterol", [190, 205])]:
        pd.DataFrame([
            ["2026-05-01T09:00:00", "B001", "M100", "홍", "M", 60, "71", vals[0]],
            ["2026-05-05T09:00:00", "B002", "M100", "홍", "M", 60, "71", vals[1]],
        ], columns=["접수일시", "바코드번호", "등록번호", "성명", "성별", "나이", "병동/병실", a]).to_excel(
            xd / f"검사항목별결과관리-{a}.xlsx", index=False)
    out = tmp_path / "w.csv"
    s = ingest_dir(str(xd), str(out), salt_file=str(tmp_path / ".salt"))
    d = pd.read_csv(out)
    assert "ALP" in d.columns and "Cholesterol" in d.columns
    assert not any(str(c).startswith("검사항목별결과관리") for c in d.columns)
    assert s["prefix"].startswith("검사항목별결과관리")
