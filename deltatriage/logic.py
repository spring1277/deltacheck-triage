"""항목 간 논리검사 (cross-analyte logic).

단일 검체 안에서 '생리학적으로 모순되거나 불가능한 조합'을 규칙으로 잡는다.
정합성 항등식(consistency.py)이 잡지 못하는 임상적 모순을 보완.
(예: 요검사의 '고단백 + 혈뇨 음성', CBC의 'MCHC 과높음' 등)

규칙은 설정(config.logic_rules)에 안전한 구조로 기술 — 임의 코드 실행 없음:
  - {name: "...", all: [{analyte: MCHC, op: gt, value: 37}, ...]}
    → all 안의 모든 조건이 참이면 위반. op: gt|ge|lt|le|eq|ne
"""
from __future__ import annotations

from typing import List

import numpy as np
import pandas as pd

from .config import Config

_OPS = {
    "gt": lambda s, v: s > v,
    "ge": lambda s, v: s >= v,
    "lt": lambda s, v: s < v,
    "le": lambda s, v: s <= v,
    "eq": lambda s, v: s == v,
    "ne": lambda s, v: s != v,
}


def check_logic(df: pd.DataFrame, cfg: Config) -> pd.DataFrame:
    """검체별 논리검사 위반 건수와 위반 규칙명을 붙여 반환."""
    df = df.copy()
    n = len(df)
    violations: List[List[str]] = [[] for _ in range(n)]

    for rule in cfg.logic_rules:
        conds = rule.get("all", [])
        if not conds:
            continue
        mask = pd.Series(True, index=df.index)
        applicable = True
        for c in conds:
            a = c["analyte"]
            if a not in df.columns:
                applicable = False
                break
            op = _OPS.get(c.get("op", "gt"))
            if op is None:
                raise ValueError(f"알 수 없는 op: {c.get('op')} (규칙 {rule.get('name')})")
            col = pd.to_numeric(df[a], errors="coerce")
            cond = op(col, float(c["value"])).fillna(False)
            mask = mask & cond
        if not applicable:
            continue
        name = rule.get("name", "logic")
        for i, bad in enumerate(mask.to_numpy()):
            if bad:
                violations[i].append(name)

    df["logic_violations"] = [len(v) for v in violations]
    df["logic_detail"] = ["; ".join(v) for v in violations]
    return df
