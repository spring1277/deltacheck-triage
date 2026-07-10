# 데이터 사전 (Data Dictionary)

## 입력 CSV 스키마

한 행 = 한 검체(sample). 와이드 포맷(항목이 열).

| 컬럼 | 타입 | 필수 | 설명 |
|---|---|---|---|
| `patient_id` | str | ✅ | 비식별 환자 키(가명화된 ID) |
| `sample_id` | str | ✅ | 검체 고유 ID |
| `collected_at` | ISO datetime | ✅ | 채취/접수 시각 (예: `2026-01-02T08:00:00`) |
| `sex` | str | ⬜ | `M`/`F` (있으면 워크리스트에 표시) |
| `age` | int | ⬜ | 나이(년) |
| `ward` | str | ⬜ | 병동/구분 |
| `Hb` | float | ○ | 혈색소 g/dL |
| `Hct` | float | ○ | 헤마토크릿 % |
| `RBC` | float | ○ | 적혈구수 10^6/µL |
| `MCV` | float | ○ | 평균적혈구용적 fL (안정 지표) |
| `MCH` | float | ○ | 평균적혈구혈색소량 pg (안정 지표) |
| `MCHC` | float | ○ | 평균적혈구혈색소농도 g/dL (안정 지표) |
| `RDW` | float | ○ | 적혈구분포폭 % |
| `PLT` | float | ○ | 혈소판 10^3/µL |
| `WBC` | float | ○ | 백혈구 10^3/µL |

- `○` 항목: `config/analytes.yaml`에 정의된 항목 중 **CSV에 존재하는 것만** 사용(최소 1개 필수).
- 항목을 추가/변경하려면 YAML에 항목명·단위·CVa·CVi·가중치를 등록하고 CSV 컬럼명을 일치시킵니다.
- 인코딩은 `utf-8` 또는 `utf-8-sig`(엑셀 호환) 권장.

## 라벨 컬럼(합성데이터 전용, 평가에만 사용)

| 컬럼 | 설명 |
|---|---|
| `is_swap` | 1=주입된 검체 바뀜, 0=정상/양성이벤트 |
| `swap_group` | 교환 쌍 그룹 ID(-1=해당없음) |
| `event_type` | `bleed`/`infection`/`hemoconc`/`cytopenia`/`""`(양성 임상이벤트 종류) |

> 스코어링 파이프라인(`run`)은 라벨 컬럼을 **자동 제거 후** 처리합니다(`split_labels`).
> 즉 실전 무라벨 CSV와 동일하게 동작합니다.

## LIS 결과 테이블 스키마 (long, SQLite 모의본 / 실전 어댑터 대상)

`lis.py`의 어댑터가 읽는 원천은 **long 포맷**(한 행 = 한 검체·한 항목)으로, 실제 LIS 결과
테이블 형태에 가깝습니다. `SQLiteLISAdapter.fetch()`가 이를 위 CSV와 동일한 **wide 포맷**으로
피벗해 파이프라인에 넘깁니다.

| 컬럼 | 설명 |
|---|---|
| `patient_id` | 비식별 환자 키 |
| `sample_id` | 검체 ID |
| `collected_at` | 채취/접수 시각(ISO) |
| `test_code` | 검사실 검사코드(예: LCR178) |
| `analyte` | 항목명(설정 키와 일치) |
| `value` | 측정값 |
| `unit` | 단위 |
| `sex`/`age`/`ward` | (선택) 환자 메타 |

- `labels(sample_id, is_swap)` 테이블은 **평가 전용**(실제 LIS엔 없음). `fetch()`는 반환하지 않음.
- 실전 전환: 병원 LIS의 DB view/HL7 ORU/정기 CSV export 중 하나에 맞춰 `LISAdapter.fetch()`만 구현.

## 파생 지표(출력)

| 컬럼 | 설명 |
|---|---|
| `delta_pct_<항목>` | 직전 검체 대비 변화율(%) |
| `exc_ratio_<항목>` | 초과비 = \|관측 델타\| / 검사실 지정 한계(percent·absolute·RCV 등) |
| `has_prior` | 직전 검체 존재 여부 |
| `consistency_violations` | 내부 정합성 위반 건수 |
| `logic_violations` / `logic_detail` | 항목 간 논리검사 위반 건수 / 위반 규칙명 |
| `risk_score` | 다항목 위험점수(높을수록 우선검토) |
| `baseline_score` | 단일항목 델타 근사(max 초과비) — 비교용 |
| `n_exceed` | 한계 초과 항목 수 |
| `borderline` | 회색지대(경계 초과비, 판단 애매) 여부 |
| `risk_level` | 3단계 등급(우선검토/주의/관찰) |
| `category` | 의심 원인범주(검체바뀜/오식별·분석입력간섭·병태변화) |
| `reason` | 상위 기여 항목 설명(사람이 읽는 근거) |
