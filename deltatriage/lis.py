"""LIS(검사정보시스템) 연결 계층.

DeltaTriage 파이프라인은 '넓은(wide) 형태' DataFrame을 입력받는다:
    patient_id, sample_id, collected_at, [sex, age, ward], <항목1>, <항목2>, ...

실제 검사실에서 결과는 LIS의 결과 테이블(대개 long 형태: 검체·항목·값)에 쌓인다.
이 모듈은 그 사이를 잇는 어댑터를 정의한다. 추상 인터페이스 하나(LISAdapter)에
'현재+과거 결과를 wide 로 내보내는' 계약만 두고, 백엔드는 갈아끼운다:

  · SQLiteLISAdapter  — LIS 결과 테이블을 흉내낸 SQLite(오프라인 데모/파일럿).
  · (실전) 병원 LIS   — 같은 fetch() 만 구현하면 됨(DB view / HL7 ORU / CSV export).

즉 '실제 LIS에 연결됐다고 가정'은 이 어댑터를 SQLite 모의본에 물린 것이며,
실전 전환은 어댑터 한 클래스 교체로 끝난다(파이프라인·스코어링은 그대로).

결과 테이블 스키마(long):
    results(patient_id, sample_id, collected_at, test_code, analyte, value, unit,
            sex, age, ward)
라벨(is_swap)은 실제 LIS엔 없다 → 별도 labels 테이블에 두고 fetch()는 반환하지 않는다
(평가 시에만 fetch_labels 로 사용).
"""
from __future__ import annotations

import sqlite3
from abc import ABC, abstractmethod
from typing import List, Optional

import pandas as pd

_META_COLS = ["patient_id", "sample_id", "collected_at", "sex", "age", "ward"]


class LISAdapter(ABC):
    """검사실 결과 소스 계약. 실전에서는 이 클래스만 새로 구현하면 된다."""

    @abstractmethod
    def fetch(self, analytes: Optional[List[str]] = None) -> pd.DataFrame:
        """검토 대상 결과를 wide DataFrame으로 반환(현재+환자 과거 포함)."""
        raise NotImplementedError

    def fetch_labels(self) -> Optional[pd.Series]:
        """평가용 정답 라벨(is_swap). 실제 LIS엔 없음 → 기본 None."""
        return None


class SQLiteLISAdapter(LISAdapter):
    """LIS 결과 테이블을 흉내낸 SQLite 백엔드(오프라인·벤더 비종속)."""

    def __init__(self, db_path: str):
        self.db_path = db_path

    def fetch(self, analytes: Optional[List[str]] = None) -> pd.DataFrame:
        with sqlite3.connect(self.db_path) as con:
            long = pd.read_sql_query("SELECT * FROM results", con)
        if analytes:
            long = long[long["analyte"].isin(analytes)]
        meta = (long[[c for c in _META_COLS if c in long.columns]]
                .drop_duplicates("sample_id").set_index("sample_id"))
        wide = long.pivot_table(index="sample_id", columns="analyte",
                                values="value", aggfunc="first")
        out = meta.join(wide).reset_index()
        # 컬럼 순서: 메타 먼저, 그다음 항목.
        cols = [c for c in _META_COLS if c in out.columns] + \
               [c for c in out.columns if c not in _META_COLS and c != "sample_id"]
        return out[["sample_id"] + [c for c in cols if c != "sample_id"]] \
            if "sample_id" not in cols else out[cols]

    def fetch_labels(self) -> Optional[pd.Series]:
        with sqlite3.connect(self.db_path) as con:
            try:
                lab = pd.read_sql_query("SELECT sample_id, is_swap FROM labels", con)
            except pd.errors.DatabaseError:
                return None
        return lab.set_index("sample_id")["is_swap"]


def build_mock_lis(df_wide: pd.DataFrame, db_path: str, analytes: List[str],
                   codes: Optional[dict] = None, units: Optional[dict] = None) -> int:
    """wide 합성 데이터를 LIS 결과 테이블(long)로 변환해 SQLite에 적재.

    반환: 적재한 결과(행) 수. labels 테이블도 함께 기록(평가용).
    """
    codes = codes or {}
    units = units or {}
    present = [a for a in analytes if a in df_wide.columns]
    id_cols = [c for c in _META_COLS if c in df_wide.columns]
    long = df_wide.melt(id_vars=id_cols + (["is_swap"] if "is_swap" in df_wide else []),
                        value_vars=present, var_name="analyte", value_name="value")
    long = long.dropna(subset=["value"])
    long["test_code"] = long["analyte"].map(lambda a: codes.get(a, ""))
    long["unit"] = long["analyte"].map(lambda a: units.get(a, ""))
    result_cols = ["patient_id", "sample_id", "collected_at", "test_code",
                   "analyte", "value", "unit", "sex", "age", "ward"]
    results = long[[c for c in result_cols if c in long.columns]]

    with sqlite3.connect(db_path) as con:
        con.execute("DROP TABLE IF EXISTS results")
        con.execute("DROP TABLE IF EXISTS labels")
        results.to_sql("results", con, index=False)
        if "is_swap" in df_wide.columns:
            df_wide[["sample_id", "is_swap"]].drop_duplicates("sample_id") \
                .to_sql("labels", con, index=False)
    return len(results)


__all__ = ["LISAdapter", "SQLiteLISAdapter", "build_mock_lis"]
