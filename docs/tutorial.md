# DeltaTriage 튜토리얼 (실행법 · 5분 시연)

이 문서만 따라 하면 설치→시연→해석까지 5분 안에 됩니다. 실제 환자데이터 없이 **합성데이터**로
전 기능을 재현합니다(성능 수치는 simulated 기준 — 실제 임상 성능 아님, `docs/model_card.md` 참조).

## 0. 준비

- Python 3.10+ (Windows/macOS/Linux 공통)
- 설치:
  ```bash
  git clone https://github.com/spring1277/deltacheck-triage
  cd deltacheck-triage
  pip install -r requirements.txt
  ```
- (선택) Docker: `docker build -t deltatriage . && docker run --rm deltatriage`

## 1. 한 번에 보기 — `demo` (약 10초)

```bash
python -m deltatriage.cli demo --patients 500 --seed 42 --top-k 20
```

합성 CBC 데이터 생성 → 스코어 → 성능평가 → HTML 워크리스트를 한 번에 만듭니다.
터미널에 다음과 같은 성능 비교가 출력됩니다(재현 가능, seed 고정):

```
PR-AUC        다항목 0.805  vs  단일항목 0.418
PPV@K         다항목 65.0%  vs  단일항목 40.0%
민감도@K      다항목 81.2%  vs  단일항목 50.0%
동일 워크리스트 추가 검출: +5건
```

> 해석: 같은 "하루 20건 검토" 작업량에서, 다항목 점수가 단일항목 델타체크보다 검체 바뀜을
> 상위로 더 많이/정확히 올립니다. (기본 설정에 실제 진단혈액 델타표 ±%가 반영돼 있습니다.)

**산출물**: `reports/worklist.html`(위험도순 워크리스트) · `data/demo.csv`(합성데이터).

## 2. 워크리스트 열어보기

`reports/worklist.html`을 브라우저로 엽니다. 각 행이 검체 하나이고, 두 신호가 **별도 열**로 나뉩니다:

- 🟡 **델타경보**: 결과가 크게 변함 → 결과 자체를 확인(재검·이전값 대조).
- 🔴 **⚠ WBIT**: 사람이 바뀐 것 같음(안정지표 동시이탈) → 검체ID·채혈 재확인. (행 왼쪽 붉은 띠)

`근거` 열에 "왜 상위인지"가 사람 언어로 적힙니다 (예: `MCV −22%(한계×4.4), MCH −30%, MCHC −13%`).

## 3. WBIT 전용 큐 — `wbit`

검체 바뀜 의심분만 우선순위(P1~평가불가)로 보려면:

```bash
python -m deltatriage.cli wbit --csv data/demo.csv --html reports/wbit_worklist.html --top-k 10
```

상위는 이렇게 나옵니다(실제 출력 예):

```
환자    검체       우선순위  트리아지     안정지표동시이탈  근거                          권장 검토절차
P0006  S000022    P1       WBIT 의심    3/3            MCV +22%,MCH +48%,MCHC +21%   1) 환자/검체 식별 재확인 → 2) 채혈정보·인접검체 → 3) 이전결과·임상 대조 → 4) SOP 판단
```

- **P1(의심)**: 안정지표 3개 모두 델타 한계 초과 → 합성 기준 정상 오탐 매우 낮음(특이도 높음).
- **P2(경계)**: 기준 바로 아래. **P3/평가불가**: 비시사/이전값 없음.
- 각 행에 **권장 검토절차**가 붙지만 자동 승인·거부·재채혈은 하지 않습니다.

## 4. 우리 검사실 검토량에 맞추기 — `calibrate`

"하루 몇 건 검토 가능?"으로 위험점수 컷오프를 정합니다:

```bash
python -m deltatriage.cli calibrate --csv data/demo.csv --capacity-per-day 10
```

검토량별 컷오프·경보량·(라벨 있으면)PPV/민감도 표와 권장 컷오프, 그리고 **WBIT(P1) 부하(건/일)**를
보여줍니다. 실데이터에선 컷오프·임계값을 이 도구로 잡습니다.

## 5. 우리 검사실 실제 델타값 적용 — `labset` (임상화학)

검사종목표 엑셀(Delta Low/High·CVA·CVI 포함)을 코드 수정 없이 설정으로 변환:

```bash
python -m deltatriage.cli labset --xlsx "검사종목표.xlsx" --out config/analytes_mylab.yaml
```

(진단혈액은 `config/analytes.yaml`·`config/analytes_hemato.yaml`의 델타·가중치를 직접 조정.)

## 6. 개인정보 보호 — `deid`

원본 CSV의 환자ID를 해시 가명화하고 이름 등 식별자를 제거(오프라인):

```bash
python -m deltatriage.cli deid --in 원본.csv --out deid.csv --drop 이름,연락처
```

같은 환자는 같은 가명으로 매핑돼 델타는 유지되고, salt 없이는 역추적 불가.

## 7. "LIS에 연결됐다고 가정" — 어댑터 데모

정적 CSV 대신 LIS 결과 테이블(모의 SQLite)에서 읽는 흐름:

```bash
# 임상화학 패널
python -m deltatriage.cli --config config/analytes_mylab.yaml mock-lis --db data/mocklis.sqlite --patients 500
python -m deltatriage.cli --config config/analytes_mylab.yaml lis-run --db data/mocklis.sqlite --evaluate

# 진단혈액 전체(CBC+감별+응고)
python -m deltatriage.cli hemato-demo --patients 500 --seed 42
```

실전 전환은 `deltatriage/lis.py`의 `LISAdapter.fetch()`만 병원 LIS(DB view/HL7/CSV)에 맞춰 구현.

## 8. 검증(테스트)

```bash
python -m pytest -q      # 53개 통과
```

## 확인 포인트 (시연 시 볼 것)
1. `demo` 성능표에서 다항목 > 단일항목 (PPV·민감도·추가검출).
2. `reports/worklist.html`에서 델타경보 / ⚠WBIT 2신호 분리 + 근거.
3. `wbit` 큐에서 진짜 바뀜이 P1 상위에 집중, 권장 절차 표기.
4. `calibrate`로 검토량 기반 운영점 산출.

## 정직한 한계 (반드시 함께 볼 것)
- 성능은 **합성데이터** 기준 → 실제 도입 전 후향·silent prospective 검증 필수.
- 초회·이전값 없는 검체는 델타 불가. 유사환자 간 교환은 원리적으로 놓침(→ 바코드·PPID가 근본책).
- 안정지표 동시이탈은 간섭(한랭응집소 등)으로도 발생 → 확정은 검사실 절차로 판단.
- 자세한 도입·검증·개인정보 체크리스트: `docs/deployment.md`.
