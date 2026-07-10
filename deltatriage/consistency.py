"""단일 검체 내부 정합성 점검(CBC 지표 항등식).

분석기 오류·입력 오류를 잡는 보조 신호. 완전한 검체 바뀜은 내부적으로
정합적인 값이라 여기서는 대개 통과한다(그건 델타가 잡는다).
"""
from __future__ import annotations

from typing import List

import pandas as pd

from .config import Config


def _rel_err(a: pd.Series, b: pd.Series) -> pd.Series:
    return (a - b).abs() / b.abs()


def check_consistency(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """검체별 정합성 위반 건수와 위반 항목 리스트를 붙여 반환."""
    df = df.copy()
    tol = cfg.consistency
    cols = df.columns
    violations: List[List[str]] = [[] for _ in range(len(df))]

    def flag(mask: pd.Series, label: str) -> None:
        for i, bad in enumerate(mask.fillna(False).to_numpy()):
            if bad:
                violations[i].append(label)

    # 규칙은 관련 컬럼이 있고 해당 허용치가 설정된 경우에만 적용(미설정 시 건너뜀).
    # Hct(%) ≈ RBC(10^6/uL) * MCV(fL) / 10
    if {"Hct", "RBC", "MCV"}.issubset(cols) and "hct_from_rbc_mcv_tol" in tol:
        est = df["RBC"] * df["MCV"] / 10.0
        flag(_rel_err(df["Hct"], est) > tol["hct_from_rbc_mcv_tol"], "Hct≠RBC·MCV/10")

    # Hb(g/dL) ≈ RBC(10^6/uL) * MCH(pg) / 10
    if {"Hb", "RBC", "MCH"}.issubset(cols) and "hb_from_rbc_mch_tol" in tol:
        est = df["RBC"] * df["MCH"] / 10.0
        flag(_rel_err(df["Hb"], est) > tol["hb_from_rbc_mch_tol"], "Hb≠RBC·MCH/10")

    # MCHC ≈ Hb / Hct * 100
    if {"MCHC", "Hb", "Hct"}.issubset(cols) and "mchc_from_hb_hct_tol" in tol:
        est = df["Hb"] / df["Hct"] * 100.0
        flag(_rel_err(df["MCHC"], est) > tol["mchc_from_hb_hct_tol"], "MCHC≠Hb/Hct·100")

    df["consistency_violations"] = [len(v) for v in violations]
    df["consistency_detail"] = ["; ".join(v) for v in violations]
    return df
