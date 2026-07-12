"""스코어링 파이프라인(로딩→델타→정합성→점수)."""
from __future__ import annotations

import pandas as pd

from .config import Config, load_config
from .consistency import check_consistency
from .delta import compute_deltas
from .logic import check_logic
from .score import score, worklist
from .wbit import add_wbit_triage, wbit_worklist


def run_pipeline(df: pd.DataFrame, cfg: Config | None = None) -> pd.DataFrame:
    cfg = cfg or load_config()
    df = compute_deltas(df, cfg)
    df = check_consistency(df, cfg)
    df = check_logic(df, cfg)
    df = score(df, cfg)
    df = add_wbit_triage(df, cfg)
    return df


def run_from_csv(csv_path: str, cfg: Config | None = None) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    return run_pipeline(df, cfg)


__all__ = ["run_pipeline", "run_from_csv", "worklist", "wbit_worklist"]
