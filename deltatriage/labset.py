"""임상화학 검사종목 엑셀 → DeltaTriage 검사실 설정(YAML) 변환기.

검사실의 '검사종목표'에는 실제로 운영 중인 값이 이미 들어 있다:
  · Delta Low / Delta High  → 항목별 델타체크 한계(%, 방향별: 하강/상승)
  · Panic Low / Panic High  → 위험치
  · CVA(장비 실측), CVI/CVG(EFLM 생물학적변이), RCV, 현재 Delta(%)

이 값들을 그대로 읽어 analytes_*.yaml 로 변환한다. 코드는 건드리지 않고
검사실 기준을 100% 반영하는 것이 목적. 두 시트를 항목명으로 조인한다.

  시트 A (예: 'C702_e801') : 종목 카탈로그(코드·단위·Panic·Delta·검체종류)
  시트 B (예: 'TEa_RCV')   : 장비 CVA + 생물학적변이(CVI/CVG) + 현재 Delta%

개인 내 '안정 지표'(검체 바뀜 감별의 강한 신호)는 검사실 자체 BV로 판정한다:
  개체변이지수 II = CVI/CVG.  II 가 낮을수록 개인 특이성이 커서 판별력이 높다.
  → II <= INDIVIDUALITY_STABLE_MAX 인 항목을 stable_analytes 로 표시하고 가중치를 높인다.
"""
from __future__ import annotations

import re
from typing import Optional

import pandas as pd
import yaml

INDIVIDUALITY_STABLE_MAX = 0.6      # II=CVI/CVG 가 이 값 이하면 '안정 지표'로 취급
STABLE_WEIGHT = 2.0                  # 안정 지표 가중치
DEFAULT_WEIGHT = 1.0

# 시트 B(생물학적변이) 항목명 → 시트 A 항목명의 예외 매핑(정규화 후 키 기준).
_ALIAS = {
    "hdlc": "hdl", "ldlc": "ldl", "estradiol": "e2", "totalco2": "co2",
    "magnesium": "mg", "totalt3": "t3", "tpsa": "psa", "anticcp": "accp",
    "vitaminb12": "vitb12", "procalcitonin": "pct", "myoglobin": "myo",
    "homocysteine": "hcy", "complement3": "c3", "complement4": "c4",
    "dbilirubin": "dbil", "tbilirubin": "tbil", "microalbumin": "malbu",
    "hscrp": "hscrp",
}


def _norm(s) -> str:
    """항목명 정규화: 소문자·괄호내용 제거·공백/기호 제거."""
    s = str(s).strip().lower()
    s = re.sub(r"\([^)]*\)", "", s)                 # (Serum)/(Urine)/(정밀) 등 제거
    s = s.replace("immunoglobulin", "ig")
    s = re.sub(r"[ \.\-\*/]", "", s)
    return s


def _num(x) -> Optional[float]:
    """숫자면 float, '미적용'·공란·비숫자면 None."""
    if x is None or (isinstance(x, float) and pd.isna(x)):
        return None
    try:
        return float(str(x).replace(",", "").strip())
    except (ValueError, TypeError):
        return None


def _find_col(rows: pd.DataFrame, *needles: str) -> Optional[int]:
    """헤더 영역(상위 몇 행)에서 needle 문자열을 모두 포함하는 셀의 열 인덱스."""
    for c in range(rows.shape[1]):
        joined = " ".join(str(rows.iat[r, c]) for r in range(len(rows))).lower()
        joined = joined.replace("\n", " ")
        if all(n.lower() in joined for n in needles):
            return c
    return None


def _parse_catalog(xl: pd.ExcelFile, sheet: str) -> pd.DataFrame:
    """종목 카탈로그 시트 → code/name/unit/panic/delta/specimen 표."""
    raw = xl.parse(sheet, header=None)
    head = raw.head(3)
    col = {
        "code": _find_col(head, "검사코드") or _find_col(head, "코드"),
        "name": _find_col(head, "검사명") or _find_col(head, "검", "사", "명"),
        "unit": _find_col(head, "단", "위"),
        "panic_lo": _find_col(head, "panic low"),
        "panic_hi": _find_col(head, "panic high"),
        "delta_lo": _find_col(head, "delta low"),
        "delta_hi": _find_col(head, "delta high"),
        "specimen": _find_col(head, "검체종류"),
    }
    missing = [k for k in ("name", "delta_lo", "delta_hi") if col[k] is None]
    if missing:
        raise ValueError(f"[{sheet}] 필수 헤더를 못 찾음: {missing} (col map={col})")
    recs = []
    for i in range(len(raw)):
        name = raw.iat[i, col["name"]]
        if pd.isna(name) or str(name).strip() in ("", "검 사 명", "검사명"):
            continue
        recs.append({
            "name": str(name).strip(),
            "code": None if col["code"] is None else raw.iat[i, col["code"]],
            "unit": "" if col["unit"] is None else str(raw.iat[i, col["unit"]]).strip(),
            "panic_lo": _num(raw.iat[i, col["panic_lo"]]) if col["panic_lo"] else None,
            "panic_hi": _num(raw.iat[i, col["panic_hi"]]) if col["panic_hi"] else None,
            "delta_lo": _num(raw.iat[i, col["delta_lo"]]),
            "delta_hi": _num(raw.iat[i, col["delta_hi"]]),
            "specimen": "" if col["specimen"] is None else str(raw.iat[i, col["specimen"]]).strip(),
        })
    df = pd.DataFrame(recs)
    return df[df["code"].notna() | df["delta_lo"].notna() | df["delta_hi"].notna()]


def _parse_bv(xl: pd.ExcelFile, sheet: str) -> dict:
    """생물학적변이 시트 → {정규화항목명: {cva, cvi, cvg}}."""
    raw = xl.parse(sheet, header=None)
    # 헤더 행: 0열이 '종목' 인 행을 찾는다.
    hdr = None
    for i in range(min(6, len(raw))):
        if str(raw.iat[i, 0]).strip() == "종목":
            hdr = i
            break
    if hdr is None:
        return {}
    head = raw.iloc[hdr:hdr + 2]
    c_cva = _find_col(head, "cva")
    c_cvi = _find_col(head, "cvi")
    c_cvg = _find_col(head, "cvg")
    out: dict = {}
    for i in range(hdr + 2, len(raw)):
        name = raw.iat[i, 0]
        if pd.isna(name):
            continue
        key = _norm(name)
        if not key or key.startswith("*") or key in ("abbreviation",):
            continue
        rec = {
            "cva": _num(raw.iat[i, c_cva]) if c_cva is not None else None,
            "cvi": _num(raw.iat[i, c_cvi]) if c_cvi is not None else None,
            "cvg": _num(raw.iat[i, c_cvg]) if c_cvg is not None else None,
        }
        if key not in out:                       # 첫 등장 우선(중복 방지)
            out[key] = rec
    return out


def _delta_rule(lo: Optional[float], hi: Optional[float]) -> Optional[dict]:
    """Delta Low(하강)/High(상승) → percent 델타 규칙. 둘 다 없으면 None(델타 미적용)."""
    lo = None if lo is None or pd.isna(lo) else float(lo)   # DataFrame이 None→NaN 변환하므로 방어
    hi = None if hi is None or pd.isna(hi) else float(hi)
    if lo is None and hi is None:
        return None
    if lo is not None and hi is not None:
        if abs(lo - hi) < 1e-9:
            return {"method": "percent", "limit": lo}
        return {"method": "percent", "limit_down": lo, "limit_up": hi}
    if hi is not None:
        return {"method": "percent", "limit_up": hi}
    return {"method": "percent", "limit_down": lo}


def _bv_lookup(bv: dict, name: str) -> dict:
    key = _norm(name)
    if key in bv:
        return bv[key]
    if key in _ALIAS and _ALIAS[key] in bv:
        return bv[_ALIAS[key]]
    return {}


def convert(xlsx_path: str, catalog_sheet: Optional[str] = None,
            bv_sheet: Optional[str] = None) -> dict:
    """엑셀을 읽어 DeltaTriage 설정 dict 를 만든다(파일 저장은 write_yaml)."""
    xl = pd.ExcelFile(xlsx_path)
    catalog_sheet = catalog_sheet or xl.sheet_names[0]
    bv_sheet = bv_sheet or (xl.sheet_names[1] if len(xl.sheet_names) > 1 else None)

    cat = _parse_catalog(xl, catalog_sheet)
    bv = _parse_bv(xl, bv_sheet) if bv_sheet else {}

    analytes: dict = {}
    stable: list = []
    skipped: list = []
    for _, r in cat.iterrows():
        name = r["name"]
        rule = _delta_rule(r["delta_lo"], r["delta_hi"])
        if rule is None:
            skipped.append(name)                 # 델타 미적용 항목은 제외
            continue
        vb = _bv_lookup(bv, name)
        cva, cvi, cvg = vb.get("cva"), vb.get("cvi"), vb.get("cvg")
        weight = DEFAULT_WEIGHT
        is_stable = False
        if cvi and cvg and cvg > 0:
            ii = cvi / cvg
            if ii <= INDIVIDUALITY_STABLE_MAX:
                weight = STABLE_WEIGHT
                is_stable = True
        spec: dict = {
            "code": None if r["code"] is None else str(r["code"]).strip(),
            "unit": r["unit"],
            "cva": round(cva, 3) if cva is not None else 0.0,
            "cvi": round(cvi, 3) if cvi is not None else 0.0,
            "weight": weight,
            "delta": rule,
        }
        p_lo = r["panic_lo"] if pd.notna(r["panic_lo"]) else None
        p_hi = r["panic_hi"] if pd.notna(r["panic_hi"]) else None
        if p_lo is not None or p_hi is not None:
            spec["panic"] = {"low": p_lo, "high": p_hi}
        if r["specimen"]:
            spec["specimen"] = r["specimen"]
        analytes[name] = spec
        if is_stable:
            stable.append(name)

    config = {
        "z_score": 1.96,
        "delta": {
            "default_method": "rcv",
            "max_interval_hours": 168,
            "baseline": "prior",
            "moving_average_window": 3,
            "moving_average_stat": "mean",
        },
        "analytes": analytes,
        "stable_analytes": stable,
        "wbit_rule": {"min_stable_exceed": 3},
        "consistency": {},
        "logic_rules": [],
        "risk_levels": {"yellow": 4.0, "red": 8.0},
        "scoring": {
            "exceedance_cap": 5.0,
            "consistency_penalty": 2.0,
            "logic_penalty": 2.0,
            "top_k_per_day": 10,
        },
        "_meta": {
            "source_file": xlsx_path,
            "catalog_sheet": catalog_sheet,
            "bv_sheet": bv_sheet,
            "n_analytes": len(analytes),
            "n_stable": len(stable),
            "n_skipped_no_delta": len(skipped),
        },
    }
    return config


def write_yaml(config: dict, out_path: str) -> None:
    header = (
        "# DeltaTriage 검사실 설정 — 검사종목표 엑셀에서 자동 생성.\n"
        "#   생성: python -m deltatriage.cli labset --xlsx <파일> --out <이 파일>\n"
        f"#   원본: {config['_meta']['source_file']}\n"
        f"#   항목 {config['_meta']['n_analytes']}개(델타 적용), "
        f"안정지표 {config['_meta']['n_stable']}개, "
        f"델타 미적용 제외 {config['_meta']['n_skipped_no_delta']}개.\n"
        "# Delta Low=하강 한계(%), Delta High=상승 한계(%). CVA/CVI는 검사실 실측·EFLM.\n"
        "# stable_analytes: 개체변이지수(CVI/CVG)가 낮아 개인 특이성이 큰 항목(검체 바뀜 신호).\n\n"
    )
    body = yaml.safe_dump(config, allow_unicode=True, sort_keys=False, default_flow_style=False)
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(header + body)


__all__ = ["convert", "write_yaml"]
