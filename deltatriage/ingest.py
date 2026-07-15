"""검사항목별 엑셀(원내 export) → 검체 단위 wide + 비식별화 CSV.

실제 LIS export는 흔히 '검사항목별로 파일이 따로'이고 환자 식별정보를 포함한다. 이 모듈은
그 폴더를 통째로 읽어 (1) 검체(바코드) 단위로 항목을 합쳐 wide로 만들고 (2) 등록번호를
해시 가명화하며 (3) 성명·의뢰의사 등 직접식별자를 제거한다. 전 과정 로컬·오프라인.

컬럼은 한국어 헤더 별칭으로 자동 인식하며, 못 찾으면 그 파일의 컬럼 목록을 출력해 알려준다.
항목명(analyte)은 기본적으로 '파일명'에서 얻는다(AST.xlsx → AST). 값 컬럼은 별칭 자동탐지
또는 --value-col로 지정한다.
"""
from __future__ import annotations

import glob
import os
import re
from typing import Optional

import pandas as pd

from .deid import load_or_create_salt, pseudonymize

# 한국어 헤더 별칭 → 표준 필드. (공백 제거 후 비교)
_ALIASES = {
    "collected_at": ["접수일시", "채취일시", "검사시간", "보고일시", "접수일자", "검사일시"],
    "sample_id": ["바코드번호", "바코드", "검체번호", "검체바코드"],
    "patient_raw": ["등록번호", "환자번호", "환자등록번호", "등록번호id"],
    "sex": ["성별", "sex"],
    "age": ["나이", "연령", "age"],
    "ward": ["병동/병실", "병동", "병실", "병동병실"],
    "dept": ["진료과", "진료과목"],
}
_DROP_PII = ["성명", "환자명", "이름", "의뢰의사", "처방의", "의사명", "주민번호", "연락처"]
_VALUE_ALIASES = ["결과값", "결과", "수치결과", "수치", "검사결과", "value", "값"]
_META = ["patient_raw", "sample_id", "collected_at", "sex", "age", "ward", "dept"]


def _norm(s) -> str:
    return re.sub(r"\s+", "", str(s)).lower()


def _find(cols, names):
    nmap = {_norm(c): c for c in cols}
    for n in names:
        if _norm(n) in nmap:
            return nmap[_norm(n)]
    return None


def _analyte_from_filename(path: str) -> str:
    base = os.path.splitext(os.path.basename(path))[0]
    # 흔한 접두/일자 제거는 하지 않음(검사실 파일명 그대로 항목명으로).
    return base.strip()


def _is_indexish(col) -> bool:
    """엑셀 저장 시 딸려오는 인덱스 열(빈 헤더·'Unnamed*'·'0' 같은 순수 숫자 헤더)."""
    cn = _norm(col)
    return cn == "" or cn.startswith("unnamed") or re.fullmatch(r"\d+", cn) is not None


def _guess_value_col(df, cols, meta_cols):
    """지정·별칭·항목명 매칭 실패 시: 메타/인덱스가 아닌 '유일한 수치 컬럼'을 값으로."""
    skip = set(meta_cols) | {c for c in cols if _is_indexish(c)}
    skip |= {c for c in cols if _norm(c) in {_norm(x) for x in _DROP_PII + ["검체명", "진료과"]}}
    cand = []
    for c in cols:
        if c in skip:
            continue
        if pd.to_numeric(df[c], errors="coerce").notna().mean() >= 0.6:
            cand.append(c)
    return cand[0] if len(cand) == 1 else None


def _common_prefix(paths) -> str:
    """파일명(확장자 제외)들의 공통 접두사. 예: '검사항목별결과관리-'."""
    stems = [os.path.splitext(os.path.basename(p))[0] for p in paths]
    if len(stems) < 2:
        return ""
    pre = os.path.commonprefix(stems)
    # 실제 접두사만 인정: 마지막 구분자(-, _, 공백)까지로 제한.
    #   'AST'·'ALT'의 공통 'A' 같은 우연한 겹침은 구분자가 없어 제거되지 않음.
    m = re.search(r"^.*[-_ ]", pre)
    pre = m.group(0) if m else ""
    if not pre or any(s == pre for s in stems):
        return ""
    return pre


def _read_one(path: str, value_col: Optional[str], analyte_col: Optional[str],
              prefix: str = "") -> pd.DataFrame:
    df = pd.read_excel(path)
    cols = list(df.columns)
    m = {k: _find(cols, v) for k, v in _ALIASES.items()}
    if not m["sample_id"] or not m["collected_at"] or not m["patient_raw"]:
        raise ValueError(
            f"[{os.path.basename(path)}] 필수 컬럼(등록번호/바코드번호/접수일시)을 못 찾음.\n"
            f"  파일 컬럼: {cols}\n  --value-col 등으로 지정하거나 헤더명을 확인하세요.")
    # 항목명 먼저 결정(값 컬럼 탐지에 씀). 파일명 공통 접두사는 제거.
    if analyte_col and _find(cols, [analyte_col]):
        ac = _find(cols, [analyte_col])
        analyte = str(df[ac].dropna().iloc[0]) if df[ac].notna().any() else _analyte_from_filename(path)
    else:
        analyte = _analyte_from_filename(path)
    if prefix and analyte.startswith(prefix):
        analyte = analyte[len(prefix):].strip(" -_")

    # 값 컬럼: ①지정 → ②'결과값' 별칭 → ③항목명과 같은 헤더(예: Cholesterol.xlsx의 'Cholesterol' 열)
    #          → ④메타/인덱스 아닌 유일 수치 컬럼
    vcol = (value_col or _find(cols, _VALUE_ALIASES) or _find(cols, [analyte])
            or _guess_value_col(df, cols, [c for c in m.values() if c]))
    if vcol is None:
        raise ValueError(
            f"[{os.path.basename(path)}] 결과값 컬럼을 못 찾음. --value-col 로 지정하세요.\n"
            f"  파일 컬럼: {cols}")

    out = pd.DataFrame()
    for k in _META:
        out[k] = df[m[k]] if m[k] else pd.NA
    out["analyte"] = analyte
    out["value"] = pd.to_numeric(df[vcol], errors="coerce")  # 비수치(<0.1 등)→NaN
    return out.dropna(subset=["value"])


def ingest_dir(xlsx_dir: str, out_path: str, value_col: Optional[str] = None,
               analyte_col: Optional[str] = None, salt_file: str = ".deid_salt",
               map_out: Optional[str] = None, strip_prefix: Optional[str] = None) -> dict:
    """폴더 내 검사항목별 엑셀 → 검체 단위 wide + 비식별화 CSV로 저장."""
    files = sorted(glob.glob(os.path.join(xlsx_dir, "*.xls*")))
    if not files:
        raise SystemExit(f"[ingest] {xlsx_dir} 에 엑셀 파일이 없습니다.")
    prefix = strip_prefix if strip_prefix is not None else _common_prefix(files)
    longs = [_read_one(f, value_col, analyte_col, prefix) for f in files]
    long = pd.concat(longs, ignore_index=True)

    meta = long.groupby("sample_id", as_index=False).agg(
        {k: "first" for k in _META if k != "sample_id"})
    wide = long.pivot_table(index="sample_id", columns="analyte",
                            values="value", aggfunc="first").reset_index()
    merged = meta.merge(wide, on="sample_id", how="left")

    # 가명화 + PII 제거
    salt = load_or_create_salt(salt_file)
    merged["patient_id"] = merged["patient_raw"].map(lambda v: pseudonymize(v, salt))
    analytes = [c for c in wide.columns if c != "sample_id"]
    ordered = ["patient_id", "sample_id", "collected_at", "sex", "age", "ward", "dept"]
    ordered = [c for c in ordered if c in merged.columns] + analytes
    result = merged[ordered]
    result.to_csv(out_path, index=False, encoding="utf-8-sig")

    stats = {"files": len(files), "analytes": analytes, "samples": len(result),
             "patients": int(merged["patient_id"].nunique()), "out": out_path,
             "map_out": None, "prefix": prefix}
    if map_out:
        mp = merged[["patient_raw", "patient_id"]].drop_duplicates()
        mp.columns = ["original", "pseudonym"]
        mp.to_csv(map_out, index=False, encoding="utf-8-sig")
        stats["map_out"] = map_out
    return stats


__all__ = ["ingest_dir"]
