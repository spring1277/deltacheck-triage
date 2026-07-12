# MVP 기능 명세

## 목표(스코프)

검사결과 검토·승인 과정에서 **검토 우선순위 워크리스트**를 만들고, **검체 바뀜 의심분**을
설명과 함께 상위에 노출한다. **자동 승인/거부는 하지 않는다.**

- 대상 항목: CBC 9종(Hb, Hct, RBC, MCV, MCH, MCHC, RDW, PLT, WBC). 확장은 YAML로.
- 입력: LIS/장비 CSV export(무라벨). 
- 출력: 위험도순 워크리스트(HTML + CSV) + 성능 리포트(라벨 있을 때).

## 처리 파이프라인

1. **로딩·검증** (`delta._validate`): 필수 컬럼·항목 존재 확인.
2. **델타 계산** (`delta.compute_deltas`): 환자별 시간정렬 → 직전 검체 대비 델타 →
   **검사실 지정 한계 기준 초과비**(= 관측 델타 / 지정 한계). 지정 방식:
   - 한계 방식: `rcv`(기본) / `percent` / `absolute` / `max`(OR) / 방향별(`limit_up`·`limit_down`)
     / **농도구간별 `tiers`**(저농도에서 더 넓은 % 허용 등).
   - **비교 기준(baseline)**: `prior`(직전 1개, 기본) / `moving_average`(직전 N개 이동평균)
     / `delta_delta`(직전 2개 선형 외삽 예측값과의 편차 → 추세 이탈 탐지). 전역·항목별 지정.
   - `max_interval_hours`: 이전값이 시간창을 넘으면 델타 무효(`delta_valid=False`).
   임계값·비교방식을 무엇으로 잡든 **초과비**로 환산되므로 이후 점수 로직은 동일. (`config/analytes.yaml`)
3. **내부 정합성** (`consistency.check_consistency`): CBC 지표 항등식 3종
   (Hct≈RBC·MCV/10, Hb≈RBC·MCH/10, MCHC≈Hb/Hct·100) 위반 검출 → 분석기/입력오류 신호.
4. **항목 간 논리검사** (`logic.check_logic`): 생리학적 모순 조합 규칙(config `logic_rules`,
   예: MCHC>37 간섭 의심) 위반 검출 → 정합성이 못 잡는 임상적 모순 보완.
5. **위험점수** (`score.score`):
   - `risk = Σ_a weight_a · min(exc_ratio_a, cap)` (초과비 ≥ 1인 항목만)
     `+ consistency_penalty · 정합성위반수 + logic_penalty · 논리위반수`
   - 안정 지표(MCV·MCH·MCHC) 가중치를 높여 검체 바뀜 신호를 강조.
   - 유효 델타가 없으면 델타 위험 미정의 → 정합성·논리 위반만 반영.
   - **3단계 등급**(risk_levels: 우선검토/주의/관찰) + **회색지대**(경계 초과비) 표시.
   - **원인범주 태그**: 검체바뀜/오식별(다항목·안정지표 동반) vs 분석/입력·간섭(정합성·논리위반) vs 병태변화.
6. **워크리스트/보고서** (`score.worklist`, `report.render_html`): 위험도순 + 등급색 + 근거(`reason`) + 범주.

## 감별 논리(핵심 차별점)

| 상황 | 초과 항목 | 안정 지표(MCV/MCH/MCHC) | 다항목 점수 | 단일항목(max) |
|---|---|---|---|---|
| 검체 바뀜(다른 사람) | 다수 | 크게 변함 | **높음** | 높음 |
| 급성 출혈(정구성) | Hb/Hct/RBC | 거의 불변 | 중 | 높음(오탐) |
| 감염(WBC 급증) | WBC(±PLT) | 불변 | 낮음 | 높음(오탐) |
| 안정 추적검사 | 없음 | 불변 | 낮음 | 낮음 |

→ 단일항목은 양성 변화에 오탐이 많고, 다항목은 검체 바뀜을 분리한다.

## 성능 평가(`evaluate`)

- 주지표: **PR-AUC**(희소사건이라 ROC-AUC 대신), **PPV@top-K**(실제 유병률 반영), **경보/1000검체**,
  **동일 워크로드 추가 검출**, 고정 워크로드 민감도.
- 기존 단일항목 델타(baseline)와 항상 병기 비교.

## WBIT 전용 트리아지·설명·조치

`pipeline.run_pipeline`은 일반 점수 산출 후 `wbit.add_wbit_triage`를 적용한다.
이 계층은 모델 확률이 아닌 설정된 안정지표와 델타 유효성만 사용하므로 같은 입력과
설정에서 항상 같은 결과를 낸다.

| 우선순위 | 조건(기본 CBC) | 의미 | 전용 큐 |
|---|---|---|---|
| P1 | 유효 이전값 + 안정지표 3/3 이탈 | WBIT 의심 | 포함 |
| P2 | 유효 이전값 + 안정지표 2/3 이탈 | 규칙 미달 경계 검토 | 포함 |
| P3 | 유효 이전값 + 0~1/3 이탈 | WBIT 비시사 | 제외 |
| 평가 불가 | 이전값 없음/무효 | WBIT 델타 평가 불가 | 제외 |

`wbit_worklist`는 `wbit_reason`, `stable_exceedance`, 안정지표 수,
`prior_result_valid`, 우선순위, 설명과 권장 검토 절차를 내보낸다. CLI 계약은
`deltatriage wbit --csv INPUT --html OUTPUT.html --out OUTPUT.csv`이다.

행별 권장 검토 절차는 환자/검체 식별정보 재확인 → 채혈정보와 인접 검체 확인 →
이전 결과와 임상상황 대조 → 기관 SOP에 따른 재채혈 또는 보고 여부 판단 순서다.
이는 검토 보조이며 자동 승인·거부 또는 재채혈 지시가 아니다.

## 향후 확장(로드맵)

1. 임상화학 항목(Na·Cr·TP 등) 추가 — 서로 다른 검체타입/논리검사.
2. 설명가능 ML 모델(logistic/gradient boosting) 옵션 — 규칙 점수와 병기.
3. **reagent lot-to-lot verification & QC target 재설정**(별도 프로젝트) — 데이터·검증 체계가 달라 분리.
4. silent prospective 검증 모듈(결과 비차단, 상위 N건만 검토 기록).
