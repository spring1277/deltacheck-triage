"""설정 로딩."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Optional

import yaml

_DEFAULT_CONFIG = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "analytes.yaml"
)


@dataclass
class AnalyteSpec:
    name: str
    unit: str
    cva: float
    cvi: float
    weight: float
    # 검사실 지정 델타 규칙(선택). 없으면 기본(RCV) 사용.
    #   {method: rcv}
    #   {method: percent, limit: 15}                 # |Δ%| > 15%
    #   {method: absolute, limit: 1.0}               # |Δ절대| > 1.0 (unit)
    #   {method: max, percent: 10, absolute: 6}      # 둘 중 하나라도 초과(OR)
    #   방향별: limit_up / limit_down (percent·absolute에서 limit 대신)
    delta: Optional[dict] = None

    def rcv(self, z: float) -> float:
        """참조변화값(%) = sqrt(2) * z * sqrt(CVa^2 + CVi^2)."""
        return (2.0 ** 0.5) * z * ((self.cva ** 2 + self.cvi ** 2) ** 0.5)


@dataclass
class Config:
    z_score: float
    analytes: Dict[str, AnalyteSpec]
    consistency: Dict[str, float]
    scoring: Dict[str, float]
    delta_default_method: str = "rcv"
    max_interval_hours: Optional[float] = None   # 이보다 오래된 이전값은 델타 무효
    baseline: str = "prior"                       # prior | moving_average | delta_delta
    moving_average_window: int = 3                # baseline=moving_average 일 때 창 크기
    moving_average_stat: str = "mean"             # mean | median (이상치에 강함)
    logic_rules: list = field(default_factory=list)   # 항목 간 논리검사 규칙
    risk_levels: Dict[str, float] = field(default_factory=dict)  # 3단계 플래그 임계
    # 개인 내 '안정 지표'(검체 바뀜 감별의 강한 신호). CBC=MCV/MCH/MCHC,
    # 임상화학=개체변이지수(CVI/CVG)가 낮은 항목. 비면 CBC 기본값 사용.
    stable_analytes: list = field(default_factory=list)
    # WBIT 규칙: 안정 지표 몇 개가 동시에 델타 한계를 넘으면 '검체 바뀜 의심'으로 표시할지.
    #   설명가능한 규칙 — 큰 가중합 점수 대신 검토자가 바로 이해하는 신호.
    #   기본 3(CBC는 MCV/MCH/MCHC 전부). 실측상 정상 오탐 ~0%로 특이도가 높다.
    wbit_min_stable_exceed: int = 3
    # 보조 WBIT 신호(광범위 다항목 이탈): draw(접수시간대) 통합 기준, 서로 다른 항목 N개 이상이
    #   델타 한계를 동시에 넘으면 '검체 전체가 의심스러움'(WBIT/전분석)으로 표시. 안정지표가 두
    #   환자에서 닮아 3/3 규칙을 못 채우는 유사환자 교환도 폭으로 포착. 0=비활성(특이도 우선 기본).
    wbit_broad_min_exceed: int = 0
    # draw(접수시간대) 시간창(시간): 같은 환자의 검체를 이 간격 이내면 하나의 draw로 묶어
    #   혈액·화학 등 여러 패널의 항목을 통합해 WBIT를 판정(실제 검사실의 '유사시간대 교차확인').
    #   0=검체(바코드) 단위(묶지 않음). 다중 패널 검사실은 4시간 등으로 설정.
    wbit_draw_window_hours: float = 0.0
    # '자동승인 후보'에서 항상 제외할 중요 항목(단일항목·경계라도 우선 육안). 심근표지자·전해질 등
    #   즉시 조치가 필요한 항목·패닉 연관 항목. 안전 가드 — 비면 보호 항목 없음.
    protected_analytes: list = field(default_factory=list)
    _rcv_cache: Dict[str, float] = field(default_factory=dict)

    def rcv(self, analyte: str) -> float:
        if analyte not in self._rcv_cache:
            self._rcv_cache[analyte] = self.analytes[analyte].rcv(self.z_score)
        return self._rcv_cache[analyte]

    @property
    def analyte_names(self):
        return list(self.analytes.keys())


def load_config(path: str | None = None) -> Config:
    path = path or _DEFAULT_CONFIG
    with open(path, "r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    def _num(a, key):
        v = a.get(key)
        return float(v) if v is not None else 0.0

    analytes = {
        name: AnalyteSpec(name=name, unit=a.get("unit", ""), cva=_num(a, "cva"),
                          cvi=_num(a, "cvi"), weight=float(a.get("weight", 1.0)),
                          delta=a.get("delta"))
        for name, a in raw["analytes"].items()
    }
    delta_section = raw.get("delta", {}) or {}
    max_iv = delta_section.get("max_interval_hours")
    return Config(
        z_score=float(raw["z_score"]),
        analytes=analytes,
        consistency={k: float(v) for k, v in (raw.get("consistency") or {}).items()},
        scoring={k: float(v) for k, v in raw["scoring"].items()},
        delta_default_method=str(delta_section.get("default_method", "rcv")),
        max_interval_hours=float(max_iv) if max_iv is not None else None,
        baseline=str(delta_section.get("baseline", "prior")),
        moving_average_window=int(delta_section.get("moving_average_window", 3)),
        moving_average_stat=str(delta_section.get("moving_average_stat", "mean")),
        logic_rules=list(raw.get("logic_rules", []) or []),
        risk_levels={k: float(v) for k, v in (raw.get("risk_levels") or {}).items()},
        stable_analytes=list(raw.get("stable_analytes", []) or []),
        wbit_min_stable_exceed=int((raw.get("wbit_rule", {}) or {})
                                   .get("min_stable_exceed", 3)),
        wbit_broad_min_exceed=int((raw.get("wbit_rule", {}) or {})
                                  .get("broad_min_exceed", 0)),
        wbit_draw_window_hours=float((raw.get("wbit_rule", {}) or {})
                                     .get("draw_window_hours", 0) or 0),
        protected_analytes=list(raw.get("protected_analytes", []) or []),
    )
