"""통합(진단혈액 + 임상화학) 합성 데이터 + draw 단위 검체 바뀜(WBIT).

실제 검사실은 같은 환자의 혈액(EDTA관)·화학(SST관)을 **서로 다른 바코드**로, **유사 시간대**에
접수한다. 이 합성기는 환자마다 매 방문(draw)에 진단혈액 검체와 임상화학 검체를 각각(다른
바코드·같은 접수시간대) 생성하고, 두 환자의 **draw 전체(혈액+화학 모두)를 통째 교환**해 WBIT를
주입한다 — draw 단위 혈액·화학 통합 교차확인을 공개 데이터로 재현·평가하기 위함.

각 행은 한 검체(바코드)이며 해당 패널 항목만 값을 갖는다(다른 패널 항목은 NaN) — 실제 다중
바코드 wide 포맷과 동일. `config/analytes_integrated.yaml` 과 키가 일치한다.

⚠️ simulated WBIT 성능 ≠ 실제 임상 WBIT 성능. 평가 시 반드시 명시.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import chemsynth
from .hematosynth import _EXTRA, _extra_means
from .synth import _ANALYTES, _PRIMARY_CV, _derive, _patient_means as _cbc_means

_LABEL_COLS = ["is_swap", "swap_group", "panel", "draw"]


def hemato_panel() -> list:
    """진단혈액 항목 키(CBC + 감별 + 응고)."""
    return list(_ANALYTES) + [e[0] for e in _EXTRA]


def chem_panel() -> list:
    """임상화학 항목 키."""
    return chemsynth.default_panel()


def _swap_draw(df: pd.DataFrame, da: int, db: int, hpanel: list, cpanel: list, group: int) -> None:
    """두 draw(방문) 전체를 패널별로 통째 교환 — 혈액↔혈액, 화학↔화학."""
    for cols in (hpanel, cpanel):
        ia = df.index[(df["draw"] == da) & (df[cols[0]].notna())]
        ib = df.index[(df["draw"] == db) & (df[cols[0]].notna())]
        if len(ia) == 1 and len(ib) == 1:
            ia, ib = int(ia[0]), int(ib[0])
            va = df.loc[ia, cols].copy()
            vb = df.loc[ib, cols].copy()
            df.loc[ia, cols] = vb.to_numpy()
            df.loc[ib, cols] = va.to_numpy()
            for ix in (ia, ib):
                df.at[ix, "is_swap"] = 1
                df.at[ix, "swap_group"] = group


def generate(n_patients: int = 200, swap_rate: float = 0.03,
             min_visits: int = 2, max_visits: int = 4, seed: int = 42) -> pd.DataFrame:
    """환자별 (혈액+화학) 검체 시계열 + draw 단위 WBIT 라벨이 붙은 DataFrame."""
    rng = np.random.default_rng(seed)
    hcvw = {e[0]: e[3] for e in _EXTRA}
    hrnd = {e[0]: e[4] for e in _EXTRA}
    hmn = {e[0]: e[5] for e in _EXTRA}
    ccvw = {p[0]: p[3] for p in chemsynth._PANEL}
    crnd = {p[0]: p[4] for p in chemsynth._PANEL}

    rows = []
    hsid = csid = draw = 0
    base = np.datetime64("2026-01-01T08:00:00")
    for pid in range(n_patients):
        sex = "M" if rng.random() < 0.5 else "F"
        age = int(np.clip(rng.normal(58, 18), 1, 98))
        ward = rng.choice(["내과", "외과", "응급", "중환자", "외래"])
        cbc_means = _cbc_means(rng, sex)
        ext_means = _extra_means(rng)
        chem_means = chemsynth._patient_means(rng)
        n_visits = int(rng.integers(min_visits, max_visits + 1))
        t = base + np.timedelta64(int(rng.integers(0, 20)), "D")
        for _ in range(n_visits):
            meta = {"patient_id": f"P{pid:04d}", "sex": sex, "age": age, "ward": ward, "draw": draw}
            # 진단혈액 검체(EDTA관)
            hrec = {**meta, "sample_id": f"H{hsid:06d}",
                    "collected_at": np.datetime_as_string(t, unit="s"), "panel": "hemato"}
            p = {k: cbc_means[k] * (1.0 + rng.normal(0, cv / 100.0)) for k, cv in _PRIMARY_CV.items()}
            hrec.update(_derive(p["RBC"], p["Hb"], p["MCV"], p["RDW"], p["PLT"], p["WBC"]))
            for k in ext_means:
                hrec[k] = round(max(ext_means[k] * (1.0 + rng.normal(0, hcvw[k] / 100.0)), hmn[k]), hrnd[k])
            hrec["is_swap"] = 0
            hrec["swap_group"] = -1
            rows.append(hrec)
            hsid += 1
            # 임상화학 검체(SST관) — 같은 draw, 몇 분 뒤(다른 바코드·유사 시간대)
            tc = t + np.timedelta64(int(rng.integers(3, 40)), "m")
            crec = {**meta, "sample_id": f"C{csid:06d}",
                    "collected_at": np.datetime_as_string(tc, unit="s"), "panel": "chem"}
            for key, val in chem_means.items():
                crec[key] = round(max(val * (1.0 + rng.normal(0, ccvw[key] / 100.0)), 0.01), crnd[key])
            crec["is_swap"] = 0
            crec["swap_group"] = -1
            rows.append(crec)
            csid += 1
            draw += 1
            t = t + np.timedelta64(int(rng.integers(12, 96)), "h")

    df = pd.DataFrame(rows)
    hpanel, cpanel = hemato_panel(), chem_panel()

    # draw 단위 WBIT: 두 환자의 '최신 draw' 전체(혈액+화학 모두)를 통째 교환.
    latest = (df.sort_values("collected_at").groupby("patient_id")["draw"].last().to_numpy())
    shuffled = list(rng.permutation(latest))
    n_swaps = int(round(len(latest) * swap_rate / 2)) * 2
    n_swaps = min(n_swaps, len(shuffled) - (len(shuffled) % 2))
    for j in range(0, n_swaps, 2):
        _swap_draw(df, int(shuffled[j]), int(shuffled[j + 1]), hpanel, cpanel, group=j // 2)

    return df.sort_values(["patient_id", "collected_at"]).reset_index(drop=True)


def split_labels(df: pd.DataFrame):
    """(무라벨 입력용 df, 라벨 df) 분리. 파이프라인은 무라벨을 받는다."""
    label_cols = [c for c in _LABEL_COLS if c in df.columns]
    unlabeled = df.drop(columns=label_cols)
    labels = df[["sample_id"] + label_cols] if label_cols else None
    return unlabeled, labels


__all__ = ["generate", "split_labels", "hemato_panel", "chem_panel"]
