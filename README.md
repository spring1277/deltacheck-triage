# DeltaTriage — 다항목·패널간 교차확인 기반 델타 육안 트리아지

> **한 줄 요약**: 결과 보고 전에 다항목·패널간 교차확인으로 한 번 더 보는 **독립적 이중 체크**.
> 그 결과를 '우선 육안'과 '자동승인 후보'로 나누고 *왜 그런지 근거와 함께* 표시해 검토 순서를
> 세우는 의사결정 지원 도구. 검체 바뀜(WBIT)은 그 교차확인이 잡는 대표 사례.
>
> **자동검증(autoverification) 도입 여부와 무관하게 적용됩니다.** 자동검증을 쓰는 검사실에서는
> 델타·패닉 전수 육안의 부담을 줄이는 트리아지로, 쓰지 않는 검사실에서는 전건 육안에 더해지는
> 안전망이자 우선순위화로 동작합니다(후자는 승인 자동화 없이 이중 체크만 추가).

[![tests](https://img.shields.io/badge/tests-74%20passed-brightgreen)](tests) [![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

---

## 왜 이 도구인가 (문제)

결과 검토·승인의 본질은 보고 전에 오류를 걸러내는 것이고, 델타체크는 그 마지막 관문에 놓인
**검사 후 검증 도구**입니다. 문제는 그 관문이 대부분 사람의 육안 한 겹에 의존한다는 점입니다.

- **육안 검토는 이중 체크로서 구조적 한계가 있습니다.** 사람은 결과를 대개 항목별·검체별로 보게
  되고, 같은 환자의 혈액(EDTA관)·화학(SST관)처럼 다른 바코드·다른 시간대로 접수된 검체를 묶어
  대조하기 어렵습니다. 전 항목을 과거값과 빠짐없이 대조하는 일도 대량에서는 현실적이지 않습니다.
  같은 검사실 안에서도 당직·저연차·피로에 따라 판단의 일관성이 흔들립니다.
- **검체 바뀜이 대표적 사각지대입니다.** 개별 결과만 보면 그럴듯하기 때문입니다.
- 한편 기존 LIS의 단일항목 델타체크는 "한 항목이라도 크게 변하면 경보"라서, 출혈·감염·항암치료처럼
  양성이지만 큰 변화에 무더기로 걸려(오탐) 경보 피로(alarm fatigue)를 만듭니다.

필요한 것은 사람의 검토를 대체하는 자동화가 아닙니다. 사람이 놓치기 쉬운 축 — 다항목·패널간·전이력
대조 — 을 기계가 일관되게 한 번 더 보는 **독립적 이중 체크**입니다.

**핵심 강점은 다항목 판정을 검토 "전에" 자동·일관 적용한다는 점입니다.** 숙련 병리사도 패널을 함께
보고 판정하지만 그건 검토 *중에* 일어나 건수를 줄이지 못합니다. 이 도구는 같은 판정을 검토 전에 돌려
각 델타경보를 '우선 육안 / 자동승인 후보'로 미리 나누고, 흩어진 혈액·화학(다른 바코드·시간)을 자동으로
묶어 전 항목을 과거값과 대조하며, 하루 수백 건을 일관·감사가능하게 적용합니다. 검토하는 건에서
병리사를 능가하려는 게 아니라 안 봐도 되는 걸 골라내는 관문입니다.

기저 통찰은 이렇습니다. 검체 바뀜은 *다른 사람의 값*이라 무관한 여러 항목이, 특히 안정 지표
MCV·MCH·MCHC까지 동시에 벗어납니다. 진짜 병태 변화는 소수 항목만 움직입니다.

## 무엇을 하는가 (해결)

1. LIS/장비에서 export한 CSV를 입력받아
2. 환자별 시간순으로 다항목 델타(변화율/RCV 초과비)를 계산하고, 정합성·논리·draw(접수시간대) 혈액·화학
   통합 WBIT 교차확인을 수행합니다
3. 각 델타경보를 **두 라벨로 분류**합니다 — 우선 육안(교차확인이 잡음) vs 자동승인 후보(교차확인
   깨끗·저위험, 보호항목 제외)
4. 우선 육안 안에서 위험점수·3단계 등급으로 정렬하고, 각 검체에 왜 그런지 설명을 붙입니다
   (예: `MCV +29%(한계×6.4), MCH +18%...`)
5. 의심 원인범주 태그(검체바뀜/오식별 vs 분석·입력·간섭 vs 병태변화)를 달아 HTML/CSV 보고서로 출력합니다

> ⚠️ **자동 승인·자동 거부·재채혈 지시를 하지 않습니다.** '자동승인 후보'는 *제안*이며 실제 자동승인
> 확대와 그 검증은 검사실 몫입니다. 검체 바뀜도 *의심*일 뿐이며, 확정은 재채혈·환자확인 등 검사실
> 표준절차로 판단합니다. (의료기기 아님)

## 진단혈액 + 임상화학 통합 (draw 단위 교차확인)

실제 검사실은 같은 환자의 혈액(EDTA관)·화학(SST관)을 다른 바코드로 유사 시간대에 접수합니다.
DeltaTriage는 이를 **draw(접수시간대) 단위로 묶어 두 패널을 통합** 판정합니다. 혈액만 또는 화학만
따로 볼 때 놓치는 검체 바뀜(WBIT)을, 혈액·화학 항목을 함께 봐서 잡습니다. `integrated-demo`로
재현할 수 있습니다(합성):

- 환자 200명 · 혈액 618 + 화학 618 검체 · 접수시간대 618 draw
- 두 환자의 draw 전체(혈액+화학)를 교환한 WBIT: **6건 전부 포착(민감도 100%) · 정상 draw 오탐 0**
- 검토 처분: 우선 육안 273 / 자동승인 후보 159 / 델타없음 804

> 통합 설정은 `config/analytes_integrated.yaml`(일반 예시값)입니다. 각 검사실은 `labset`으로 자기
> 혈액·화학 델타표를 넣어 통합 설정을 만듭니다. simulated WBIT이며 실제 임상 성능이 아닙니다
> (성능 절·model_card 참조).

## 상용 미들웨어와의 관계 · 대형병원에서도 활용

다항목 델타가 단일항목보다 검체 바뀜에 우수하다는 것은 여러 독립연구로 이미 입증돼 있습니다.
Rosenbaum·Baron(AJCP 2018, 11항목 AUC 0.97 vs 단일항목 0.84), 다기관·외부검증 연구(Clin Chem 2024,
3개 독립 검사실에서 0.834–0.903 vs 전통법 0.705–0.816), 딥러닝(CCLM 2022, AUC 0.977), 설명가능
ML(CCLM 2020, AUC 0.998)이 그렇습니다. 상용 미들웨어(Data Innovations Instrument Manager 등)도
다항목 자동검증 룰을 지원합니다. **이 도구의 신규성은 방법이 아니라, 그 원리를 결정론적·설명가능한
규칙으로 무료·오픈소스·오프라인·벤더중립으로 패키징한 데 있습니다.** 미들웨어가 없거나 감당하기
어려운 개인·중소 검사실이 1차 타깃입니다.

> ⚠️ 위 AUC들은 인용 연구(기계학습)의 성능이며 **이 도구의 성능이 아닙니다.** 이 도구는 딥러닝을
> 쓰지 않습니다. 이 도구의 합성데이터 기준 수치는 아래 "성능" 절에 있습니다.

**연구 성과가 아직 상용 제품에 들어와 있지 않다는 점이 이 도구의 자리입니다.** 2026년 종설(CCLM,
PMID 41091119)은 연구모델이 WBIT 검출 ~98%까지 달성했음에도 상용 솔루션의 명시적 AI 구현은 제한적
이고, 상용은 신뢰성·확장성을 위해 결정론적 제어·바코딩·센서 기반을 우선한다고 정리합니다. 상용화
장벽으로는 단일기관·후향 설계의 한계, LIS 통합의 어려움, 규제 준수 프레임워크, 그리고 통계적 성능이
아닌 운영 결과 중심의 평가지표 필요를 꼽습니다. 이 도구는 정확히 그 지점에 맞춰 설계됐습니다 —
결정론적·설명가능, 운영지표 중심 보고(AUROC 아닌 PPV@K·경보량), 후향→silent prospective 검증 로드맵
명시, LIS 어댑터로 통합 부담 최소화.

> 인용 문헌 전체 목록과 각 문헌이 어떤 설계 선택을 뒷받침하는지는
> [docs/model_card.md](docs/model_card.md) "관련 연구" 절을 참조하십시오(전건 PubMed 대조 검증).

**대형병원 검사실도 보완적으로 활용**: ① export에 독립 실행하는 shadow 2차 확인(단일항목 델타가 놓치는
크로스패널 검체바뀜 포착), ② 고가 미들웨어에 룰을 넣기 전 자기 데이터로 다항목·크로스패널 규칙 무료
프로토타이핑, ③ 처분 근거가 남는 감사·교육·자체 자동검증 룰 검증, ④ 다항목 WBIT 접근의 QI 연구 플랫폼.

## 빠른 시작

```bash
pip install -r requirements.txt
python -m deltatriage.cli integrated-demo  # 진단혈액+임상화학 통합: draw 단위 혈액·화학 교차확인 + 두 라벨
python -m deltatriage.cli demo             # CBC 단독 데모
python -m deltatriage.cli hemato-demo      # 진단혈액 전체(CBC+감별+응고) 데모
```

개별 단계:

```bash
# 1) 합성 CBC 데이터 생성(검체 바뀜 + 양성 임상이벤트 라벨 포함)
python -m deltatriage.cli synth --out data/demo.csv --patients 500

# 2) CSV → 검토 워크리스트(HTML + CSV)
python -m deltatriage.cli run --csv data/demo.csv --html reports/worklist.html --out reports/worklist.csv

# 3) 라벨 데이터로 성능 평가(다항목 vs 단일항목 비교)
python -m deltatriage.cli evaluate --csv data/demo.csv --top-k 20
```

Docker:

```bash
docker build -t deltatriage . && docker run --rm deltatriage
```

## 성능 (예시 실행 · `demo --patients 500 --seed 42`, simulated WBIT)

기본 설정(`config/analytes.yaml`)에 **실제 검사실 진단혈액 델타표**(WBC ±45%, RBC ±40%,
HGB/HCT ±20%, MCV/MCH/MCHC ±5%, PLT ±40%)를 적용한 결과:

| 지표 | 다항목 델타(제안) | 단일항목 델타(기존) |
|---|---:|---:|
| PR-AUC | **0.805** | 0.418 |
| PPV @ top-20 | **65.0%** | 40.0% |
| 민감도 @ top-20 | **81.2%** | 50.0% |
| 동일 워크로드 추가 검출 | **+5건** | — |

경보/1000검체 ≈ 20. 검사실이 안정 지표(MCV/MCH/MCHC)에 **가장 좁은 ±5%**를 준 덕에
단일항목 델타의 성능도 함께 올라가지만(그 자체가 안정 지표 가중의 근거), 여러 무관 항목이
동시에 벗어나는 검체 바뀜은 **다항목 점수가 더 확실히 상위로 분리**합니다.
(임상화학 패널 LIS 연동 데모는 PR-AUC 0.649 vs 0.356, PPV@20 75% vs 45% — 아래 참조.)

**진단혈액 전체(CBC+감별+응고) 데모** `hemato-demo`: PR-AUC **0.666** vs 0.581.
전체 패널·실제 델타에서는 단일항목 델타의 성능도 함께 오르지만(여러 항목이 동시 이탈),
다항목 점수가 안정 지표(MCV/MCH/MCHC ±5%)를 근거로 검체 바뀜을 더 정확히 상위 분리합니다.

> **정직성 고지**: 위 수치는 **합성(simulated) WBIT** 기준이며 **실제 임상 성능이 아닙니다**.
> 실제 검증은 후향(정정보고·재채혈·incident log 사례) → silent prospective 순으로 필요합니다.
> [docs/model_card.md](docs/model_card.md) 참조.

## 저장소 구조

```
deltatriage/            # 패키지
  config.py             # 설정·RCV 계산
  delta.py              # 환자별 시간순 델타/초과비 (baseline: prior·이동평균·delta-delta)
  consistency.py        # 단일검체 내부 정합성(지표 항등식)
  logic.py              # 항목 간 논리검사(생리학적 모순 조합)
  score.py              # 다항목 위험점수 + 3단계 등급 + 원인범주 + 설명 + 워크리스트
  synth.py              # 합성 CBC(환자군 다양성) + 검체바뀜/임상이벤트 주입
  hematosynth.py        # 합성 진단혈액 전체(CBC+감별+응고) + 전체행 검체바뀜 주입
  chemsynth.py          # 합성 임상화학 패널(아형 다양성) + 검체바뀜 주입
  integratedsynth.py    # 통합: 혈액+화학을 같은 환자·다른 바코드·같은 접수시간대로 + draw 전체 교환 WBIT
  labset.py             # 검사종목 엑셀 → 검사실 설정(YAML) 변환기(델타·CVA/CVI·안정지표)
  lis.py                # LIS 연결 계층(추상 어댑터 + SQLite 모의 백엔드)
  evaluate.py           # PR-AUC·PPV@K·워크로드 비교
  report.py             # HTML 워크리스트(우선검토/주의/관찰 3단계)
  deid.py               # 비식별화(환자ID 가명화 + 식별자 제거, 기관 salt)
  ingest.py             # 검사항목별 엑셀 폴더 → 검체 단위 wide + 비식별화(등록번호 해시)
  calibrate.py          # 임계값별 경보량 제시(추후 델타 기준 조정 보조)
  cli.py                # synth/run/evaluate/demo/hemato-demo/integrated-demo/labset/mock-lis/lis-run/wbit/calibrate/deid/ingest
config/analytes.yaml        # CBC 데모 설정(합성기와 짝) — 실제 진단혈액 델타 반영
config/analytes_hemato.yaml # 진단혈액 전체 lab-set(CBC+감별+응고, 실제 델타)
config/analytes_integrated.yaml      # 통합(진단혈액+임상화학) — draw 교차확인·두 라벨 데모용(일반 예시값)
config/analytes_labset_example.yaml  # 임상화학 지정 델타 예시
tests/                  # pytest (74 tests)
docs/                   # MVP 명세·데이터사전·모델카드
```

## 델타값은 검사실이 정한다 (설정 반영)

델타 임계값은 검사실마다 다르므로, **항목별로 검사실 규칙을 `config/analytes.yaml`에 지정**합니다.
지정한 한계는 **초과비(= 관측 델타 / 지정 한계)**로 환산되어 동일한 위험점수 로직에 그대로 들어갑니다.

| 방식 | 설정 예 | 의미 |
|---|---|---|
| RCV(기본) | `default_method: rcv` | 생물학적 변이 기반 참조변화값(항목 미지정 시) |
| 퍼센트 | `delta: {method: percent, limit: 15}` | \|Δ%\| > 15% |
| 절대차 | `delta: {method: absolute, limit: 1.0}` | \|Δ절대\| > 1.0 (해당 단위) |
| OR 결합 | `delta: {method: max, percent: 10, absolute: 6}` | 둘 중 하나라도 초과 |
| 방향별 | `delta: {method: percent, limit_up: 40, limit_down: 30}` | 상승/하강 다른 한계(예: AKI 감시) |
| **농도구간별** | `delta: {method: percent, tiers: [{below: 1.0, limit: 30}, {limit: 20}]}` | **저농도(<1.0)면 30%, 그 외 20%** |
| 시간창 | `max_interval_hours: 720` | 이전값이 30일 초과면 델타 무효 |

**비교 기준(baseline)** — 검사실이 쓰는 델타 방식(전역 기본, 항목별 override 가능):

| baseline | 설정 | 의미 |
|---|---|---|
| `prior`(기본) | `baseline: prior` | 직전 1개 검체 대비 |
| `moving_average` | `baseline: moving_average` + `moving_average_window: 3` | 직전 N개 이동평균 대비 |
| `delta_delta` | `baseline: delta_delta` | 직전 2개 선형 외삽 예측값과의 편차(추세 이탈 탐지) |

임상화학 항목의 검사실 지정 예시는 [config/analytes_labset_example.yaml](config/analytes_labset_example.yaml) 참고.
→ 즉 **RCV·prior는 "검사실 규칙이 아직 없을 때의 기본값"**일 뿐, 검사실 델타표·비교방식이 있으면 그대로 넣습니다.

## 실제 검사실에 적용하기 (엑셀 → 설정, LIS 연결)

> 도입 5단계(shadow→SOP)·개인정보/규제 체크리스트·검증 프로토콜은
> **[docs/deployment.md](docs/deployment.md)** 에 정리돼 있습니다.

### 1) 검사종목 엑셀 → 검사실 설정 자동 변환 (`labset`)

검사실의 **검사종목표 엑셀**에는 이미 운영 중인 값이 들어 있습니다 —
Delta Low/High(하강·상승 한계 %), Panic Low/High, 장비 CVA, 생물학적변이(CVI/CVG).
이를 코드 수정 없이 설정으로 변환합니다:

```bash
python -m deltatriage.cli labset --xlsx "검사종목표.xlsx" --out config/analytes_mylab.yaml
```

- Delta Low=Delta High → `{method: percent, limit}`, 다르면 방향별 `{limit_down, limit_up}`, 둘 다 미적용이면 제외.
- **개체변이지수 II = CVI/CVG** 가 낮은(≤0.6) 항목은 개인 특이성이 커 검체 바뀜 신호가 강함
  → `stable_analytes`로 표시하고 가중치를 높입니다(검사실 자체 BV에 근거한 데이터 기반 가중).
- 두 시트(종목 카탈로그 + 생물학적변이)를 항목명으로 조인. 시트명은 `--catalog-sheet`/`--bv-sheet`로 지정.

> 생성된 `analytes_mylab.yaml`은 기관 내부값이라 **공개 저장소에 커밋하지 않습니다**(.gitignore).
> 각 검사실이 자기 엑셀로 로컬에서 생성해 사용합니다.

### 2) "LIS에 연결됐다고 가정" — 어댑터 계층 (`lis.py`)

> ⚠️ **현재 공개 구현의 범위**: 일회성 CSV 처리와 **모의 SQLite 어댑터**까지입니다.
> **상시 감시(폴더 워처)나 실제 병원 DB·HL7 연결은 포함돼 있지 않습니다.** 아래 `lis-run`은
> LIS 결과 테이블을 흉내낸 SQLite를 읽는 것으로, 실제 LIS 연동 데모가 아닙니다.

파이프라인이 정적 CSV 대신 LIS 결과 소스에서 읽도록, 추상 어댑터(`LISAdapter`) 하나에
"현재+과거 결과를 내보내는" 계약만 두고 백엔드를 갈아끼우는 구조입니다. 오프라인 데모·파일럿은
LIS 결과 테이블을 흉내낸 **SQLite 모의본**을 사용합니다. 파이프라인·스코어링 코드는 백엔드가 바뀌어도
그대로이지만, 실제 전환이 "한 클래스 교체로 끝난다"는 뜻은 아닙니다(아래 참조).

```bash
# 임상화학 패널로 LIS 결과 테이블(long) 모의본 생성
python -m deltatriage.cli --config config/analytes_mylab.yaml mock-lis --db data/mocklis.sqlite --patients 500

# LIS(SQLite)에서 읽어 검토 워크리스트 생성 (+정답 라벨로 성능 평가)
python -m deltatriage.cli --config config/analytes_mylab.yaml lis-run --db data/mocklis.sqlite \
    --html reports/lis_worklist.html --top-k 20 --evaluate

# 진단혈액 패널로도 동일한 LIS 경로(--source hemato)
python -m deltatriage.cli --config config/analytes_hemato.yaml mock-lis --source hemato --db data/hemato_lis.sqlite
python -m deltatriage.cli --config config/analytes_hemato.yaml lis-run --db data/hemato_lis.sqlite --evaluate
```

실전에서는 병원 LIS의 **DB view / HL7 ORU / 정기 CSV export** 중 하나에 맞춰 `LISAdapter.fetch()`를
구현하면 동일 파이프라인이 그대로 동작하도록 설계돼 있습니다. 다만 코드 관점의 접점이 좁다는 뜻일 뿐,
**실제 연동은 전산팀·벤더 협의와 기관별 어댑터 구현·검증이 필요한 별도 프로젝트**입니다.

자동화 수준은 다음 3단계로 올릴 수 있습니다: **①수동 CSV**(현재 공개 구현) → **②폴더 감시
배치**(분 단위 준실시간, 작업 스케줄러로 구성 — 저장소에 구현체는 없음) → **③DB view 조회 또는
HL7 ORU 수신**(실시간·준실시간, 별도 연동·검증 프로젝트).

## 재현성·확장성

- 모든 결과는 `seed`로 재현. 합성데이터·설정(YAML)·테스트·Docker 포함.
- 항목·가중치·RCV 파라미터는 `config/analytes.yaml`에서 **기관별로 조정**.
- CBC(진단혈액)·임상화학 모두 지원. 진단혈액 전체(CBC+감별+응고 19항목)는 [config/analytes_hemato.yaml](config/analytes_hemato.yaml),
  임상화학은 검사종목 엑셀을 `labset`으로 변환하면 78항목이 자동 반영.

## WBIT 전용 트리아지 워크플로

일반 위험도 워크리스트와 별도로 WBIT 후보만 검토하려면 다음 명령을 사용합니다.

```bash
deltatriage wbit --csv data/demo.csv \
  --html reports/wbit_worklist.html \
  --out reports/wbit_worklist.csv
```

전용 큐는 유효한 이전값 대비 안정지표 동시이탈을 결정론적으로 분류합니다.

- `P1 / WBIT 의심`: 설정된 동시이탈 기준 충족(기본 CBC는 3/3)
- `P2 / 경계 검토`: 기준 바로 아래(기본 CBC는 2/3). WBIT 의심 플래그는 켜지지 않음
- `P3 / WBIT 비시사`: 단일 임상이벤트 등 안정지표 동시이탈이 기준보다 낮음
- `평가 불가`: 유효한 이전 결과가 없거나 시간창 밖이어서 델타 비교 불가

HTML/CSV에는 `wbit_reason`, 안정지표 동시이탈 수와 비율, 이전값 유효성,
우선순위, 구조화 설명, 행별 권장 검토 절차가 포함됩니다. 기본 전용 큐에는 P1/P2만
표시합니다. 권장 절차는 **환자/검체 식별 재확인 → 채혈정보/인접 검체 확인 →
이전 결과·임상상황 대조 → 기관 SOP에 따른 재채혈/보고 여부 판단** 순서이며,
시스템은 자동 승인·거부 또는 재채혈 지시를 하지 않습니다.

## 라이선스

MIT. 자세한 고지는 [LICENSE](LICENSE).
