"""검사종목 엑셀 → 검사실 설정 변환기(labset) 검증.

사용자 실제 파일에 의존하지 않도록, 같은 구조의 미니 엑셀을 즉석에서 만든다.
"""
import pandas as pd
import pytest

from deltatriage.config import load_config
from deltatriage.labset import convert, write_yaml


def _make_xlsx(path):
    cat = pd.DataFrame([
        ["검사코드", "검사명", "단위", "Panic Low", "Panic High",
         "Delta Low", "Delta High", "검체종류"],
        ["LC001", "Creatinine", "mg/dL", 0.3, 9.5, 50, 50, "Serum"],
        ["LC002", "BUN", "mg/dL", 3, 50, 70, 100, "Serum"],
        ["LC003", "Sodium (Urine)", "mmol/L", "미적용", "미적용", "미적용", "미적용", "Urine"],
        ["LC004", "GGT", "U/L", 5, 500, 100, 100, "Serum"],
    ])
    bv = pd.DataFrame([
        ["Total Allowable Error", None, None, None, None],
        ["종목", "장비", None, None, None],
        [None, None, "CVA", "CVI", "CVG"],
        ["Creatinine", "c702", 2.55, 4.4, 16.2],   # II=0.27 → 안정
        ["BUN", "c702", 1.49, 13.1, 20.3],         # II=0.645 → 비안정
        ["GGT", "c702", 1.95, 8.3, 45.1],          # II=0.18 → 안정
    ])
    with pd.ExcelWriter(path) as w:
        cat.to_excel(w, sheet_name="CAT", header=False, index=False)
        bv.to_excel(w, sheet_name="BV", header=False, index=False)


def test_convert_applies_real_deltas(tmp_path):
    xlsx = tmp_path / "종목.xlsx"
    _make_xlsx(xlsx)
    cfg = convert(str(xlsx))
    A = cfg["analytes"]

    # 미적용(둘 다) 항목은 제외
    assert "Sodium (Urine)" not in A
    assert cfg["_meta"]["n_skipped_no_delta"] == 1

    # 대칭 델타 → limit 단일
    assert A["Creatinine"]["delta"] == {"method": "percent", "limit": 50.0}
    assert A["GGT"]["delta"] == {"method": "percent", "limit": 100.0}
    # 비대칭 델타 → 방향별(Delta Low=하강, Delta High=상승)
    assert A["BUN"]["delta"] == {"method": "percent", "limit_down": 70.0, "limit_up": 100.0}


def test_convert_bv_join_and_stable(tmp_path):
    xlsx = tmp_path / "종목.xlsx"
    _make_xlsx(xlsx)
    cfg = convert(str(xlsx))
    A = cfg["analytes"]

    # 생물학적변이 조인(CVA/CVI)
    assert A["Creatinine"]["cva"] == pytest.approx(2.55, rel=1e-3)
    assert A["Creatinine"]["cvi"] == pytest.approx(4.4, rel=1e-3)

    # 개체변이지수(CVI/CVG)<=0.6 → 안정 지표 + 가중치 상향
    assert set(cfg["stable_analytes"]) == {"Creatinine", "GGT"}
    assert A["Creatinine"]["weight"] == 2.0
    assert A["GGT"]["weight"] == 2.0
    assert A["BUN"]["weight"] == 1.0    # II=0.645 → 비안정


def test_written_yaml_loads(tmp_path):
    xlsx = tmp_path / "종목.xlsx"
    _make_xlsx(xlsx)
    out = tmp_path / "mylab.yaml"
    write_yaml(convert(str(xlsx)), str(out))
    cfg = load_config(str(out))
    assert set(cfg.analyte_names) == {"Creatinine", "BUN", "GGT"}
    assert set(cfg.stable_analytes) == {"Creatinine", "GGT"}
