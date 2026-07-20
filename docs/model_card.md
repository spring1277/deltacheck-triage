# 모델 카드 (Model Card)

## 용도

- **의도된 사용**: 검사결과 검토·승인 시 검토 우선순위 보조 및 검체 바뀜(WBIT) 의심 검체 선별.
- **사용자**: 임상병리사·진단검사의학 전문의(검토 담당).
- **의도되지 않은 사용**: 결과의 자동 승인/거부, 자동 재채혈 지시, 진단 확정. ❌
  본 도구는 **의료기기가 아니며**, 최종 판단은 사람과 검사실 표준절차의 책임이다.

## 작동 원리

규칙 기반 다항목 델타점수(RCV 초과비 가중합)에 내부 정합성 점검을 더한 구조다. 딥러닝을 쓰지 않으며
결정론적·설명가능하다. **차별점은 다항목 판정을 검토 "전에" 자동·일관 적용한다는 데 있다.** 판정 능력
자체가 아니다 — 병리사도 패널을 함께 본다. 같은 판정을 검토 전 관문으로 돌려 저위험(자동승인 후보)과
검체 바뀜을 미리 가르고, 흩어진 혈액·화학(다른 바코드·시간)을 자동으로 묶어 전 항목을 과거값과
대조하며, 대량을 일관·감사가능하게 적용한다. 검토하는 건에서 숙련 병리사를 능가하려는 것이 아니다.

**검토 처분(review disposition).** 각 델타경보를 교차확인 결과로 우선 육안 / 자동승인 후보 /
델타없음으로 분류한다. 이 분류는 자동검증(autoverification) 도입 여부와 무관하게 산출되며, 쓰임만
달라진다. 자동검증을 쓰는 검사실에서는 델타·패닉 전수 육안의 부담을 줄이는 트리아지로, 쓰지 않는
검사실에서는 전건 육안에 더해지는 독립적 이중 체크이자 검토 순서로 쓴다(후자는 '자동승인 후보'를
승인 축소에 쓰지 않고 우선순위 정보로만 사용한다).
- **자동승인 후보**: 단일항목이 경계 수준만 넘고 교차확인(정합성·논리·WBIT)이 모두 깨끗하며 보호
  항목이 아닌 저위험 → 육안 축소 후보(제안). 보호 항목(심근표지자·전해질 등)은 단일·경계여도 항상
  우선 육안.
- **우선 육안**: 다항목 동시이탈·정합성/논리 위반·WBIT 의심·보호 항목 포함 등 교차확인이 잡은 경우.
- 실데이터 파일럿에서는 델타경보의 ≈21%가 자동승인 후보, ≈79%가 우선 육안이었다. 다만 **실제 자동승인
  확대는 안전 검증(후향→silent prospective)으로 "안 봐도 놓치는 것이 없음"을 입증한 뒤 검사실이
  판단한다.** 도구는 제안만 한다.

## 데이터

- 데모/평가는 **합성(synthetic) 데이터**. 실제 환자정보 없음. 두 도메인을 모두 지원:
  - **CBC(진단혈액)**: 측정 primary(RBC·Hb·MCV 등)에서 지표(Hct·MCH·MCHC)를 유도해 실제 분석기처럼
    **내부 정합성이 항상 성립**. 정상/철결핍/거대적혈구/백혈구증가/혈소판감소 아형을 섞어 다양화.
  - **임상화학**: 신부전/간세포성/담즙정체/대사증후군 아형을 섞은 패널(`chemsynth.py`). 개인 특이성이
    큰 항목(Creatinine·Albumin·효소·지질)이 검체 바뀜의 강한 신호가 되도록 환자 간 이질성을 부여.
- 검체 바뀜은 **무작위 다른 환자와 측정값 통째 교환**으로 모사(실제 WBIT처럼 무작위 짝, simulated).
- (CBC) 양성 임상이벤트(출혈·감염·혈액농축·골수억제)를 hard negative로 주입(primary 조정 후 지표 재유도).
- **델타값은 실제 검사실 값 적용**: 기본 CBC 설정은 실제 진단혈액 델타표(WBC±45·RBC±40·HGB/HCT±20·
  MCV/MCH/MCHC±5·PLT±40 %)를, 임상화학은 검사종목 엑셀을 `labset`으로 변환해 반영. 기관 내부값이라
  변환 결과(analytes_mylab.yaml)는 공개 저장소에 포함하지 않음.
- **LIS 연결**: 파이프라인은 CSV 외에 `LISAdapter`(추상)로도 입력받으며, 오프라인 데모는 LIS 결과
  테이블을 흉내낸 SQLite 모의본(`lis.py`)을 사용. **현재 공개 구현은 CSV와 모의 SQLite까지이며,
  상시 감시나 실제 DB·HL7 연결은 포함하지 않는다** — 실전 전환은 기관별 어댑터 구현·검증이 필요한
  별도 프로젝트다.
- **통합(진단혈액+임상화학) 데모**: `integratedsynth.py`는 같은 환자의 혈액·화학을 **다른 바코드·같은
  접수시간대**로 생성하고 두 환자의 draw 전체를 교환한 WBIT를 주입 → `config/analytes_integrated.yaml`
  (일반 예시값)로 **draw 단위 혈액·화학 통합 교차확인**을 재현(`integrated-demo`). 실 검사실은 `labset`으로
  자기 혈액·화학 델타표를 넣어 통합 설정을 만든다(기관 내부값은 gitignore).

## 성능과 한계 (⚠️ 반드시 고지)

- 보고 성능(PR-AUC·PPV 등)은 simulated WBIT 기준으로, **실제 임상 성능이 아니다.**
- 정답 라벨 부족은 이 분야 전반의 현실적 제약이다(실제 검체 바뀜은 희소하고 확정도 어렵다).
  simulated 성능을 실제 성능으로 주장하지 않는다.
- 낮은 유병률에서는 false positive가 많아질 수 있어 AUROC 단독 보고는 부적절하다. 실제 유병률을
  반영한 PPV·경보량 설계가 핵심이다.
- 수혈·투석·수술 직후 등 정상적으로 급변하는 환자군은 오탐이 늘 수 있어 별도 층화나 제외를 권장한다.
- 직전 검체가 없는 초회 검체는 델타 기반 위험을 산출할 수 없다(정합성만 반영).

## 실데이터 파일럿 (집계 관찰 — 성능 주장 아님)

소규모 검사실의 약 1주 export(검체 단위 wide·오프라인 비식별)로 파이프라인 타당성을 점검했다.
**환자값은 로컬에만 두고 집계 수치·비율만 확인**했으며, 아래는 실제 임상 성능이 아니다.

- **설정 대조**: 검사실 실제 델타표(진단혈액 PDF·임상화학 검사종목표)와 설정을 항목별로 대조해
  임상화학·혈액 델타 한계가 전 항목 일치함을 확인했다(전사 오류 없음).
- **운영 관찰(비율, 기관 비식별)**: 델타경보는 평가가능 검체의 ~14%였다(관리 가능한 검토 풀).
  WBIT P1(안정지표 3/3 동시이탈)은 0건, P2(2/3)는 이전값 보유 CBC의 ~1%였다.
  WBIT의 희소성과 낮은 오탐을 보여주는 관찰이며, **검출 민감도(실제 성능)는 아니다.**
- **데이터 엔지니어링 반영**: 다중 바코드(CBC·화학이 서로 다른 채혈관) 데이터에서는 델타 기준값을
  '같은 환자의 그 항목 직전 비결측 값'으로 계산해야 한다. 단일 바코드를 가정하면 직전 행이 타 검체라
  CBC 델타가 소실된다. baseline·시간창을 항목별로 재정의하고 교차 시나리오 회귀 테스트를 추가했다.
- **정답(ground-truth) 교환 검증 → draw 단위 2신호 WBIT로 확장**: 두 환자 값을 서로 교환한 WBIT를
  주입해 점검했더니 기존 '검체 단위 CBC 안정지표 3/3' 규칙은 이를 놓쳤다. 원인은 세 가지였다.
  (1) 화학 검체가 WBIT 평가에서 빠졌고(안정지표가 CBC 지수뿐), (2) 두 환자가 안정지표에서도 닮아
  3/3에 미달했으며, (3) 검체(바코드)를 독립 평가해 혈액·화학을 묶어 보지 못했다. 실제 검사실은
  유사시간대에 접수된 같은 환자의 혈액·화학을 교차확인해 WBIT를 잡는다. 이를 반영해 WBIT를
  draw(접수시간대) 단위·2신호로 확장했다. 같은 환자의 검체를 시간창(예: 4h) 안에서 하나의 draw로
  묶어 여러 패널 항목을 통합한 뒤, ①안정지표 동시이탈(CBC 지수 + 임상화학 고개인성 항목)과
  ②광범위 다항목 이탈(draw 통합 이탈 항목수 ≥ 기준)로 판정하고, draw의 한 검체라도 걸리면 그 draw
  전체를 우선검토(P1)로 올린다. 확장 후 주입한 교환의 두 draw(혈액+화학 모두)를 포착했고, 한 draw는
  통합 안정지표 3/3까지 충족했다. **여전한 한계**로, 화학·혈액 한쪽만 바뀐 경우나 매우 닮은 두 환자
  간 교환은 원리적으로 어렵다.

> **운영 모델 명확화.** 델타 경보의 **총량은 검사실이 설정·검증하는 델타 한계값**이 결정한다.
> 도구는 경보량을 대신 조정하지 않으며, 델타 플래그는 전량 검토 대상이다. 도구의 역할은 (1) 그 풀
> 안에서의 **위험도순 우선순위**, (2) **WBIT 다항목 트리아지**(단일항목 한계 튜닝으로는 얻을 수 없는
> 신호), (3) `calibrate`로 임계값별 경보량을 제시해 **추후 델타 기준 조정을 돕는 것**이다.

## 권장 검증 경로(도입 전)

1. **기술 검증**: 매칭된 simulated WBIT(같은 성별·연령·병동·시간대)로 과대평가 방지.
2. **후향 검증**: 정정보고·재채혈·incident log 등 확인된 사례로 검증.
3. **silent prospective**: 결과 비차단, 4–8주간 상위 N건만 전문가 검토로 실사용 성능 확인.

## 참고 표준 (2026-07 웹 검증 완료)

- **CLSI AUTO10-A** — *Autoverification of Clinical Laboratory Test Results; Approved Guideline* (2006, FDA 인정).
- **CLSI AUTO15** — *Autoverification of Medical Laboratory Results for Specific Disciplines* (2019, 2025-06 재확인). 화학·응고·혈액 등 대상, 수혈/미생물/분자/해부병리/POCT 제외.
- **CLSI EP26-Ed2** — *User Evaluation of Between-Reagent Lot Variation* (2nd ed., 2022; 구판 EP26-A 2013 대체). 공식 Implementation Guide Excel workbook(EP26-Ed2-IG:2022) 제공. (확장: reagent lot 평가)
- **CLSI C24** — *Statistical Quality Control for Quantitative Measurement Procedures: Principles and Definitions* (현행 4th ed.). (확장: 통계적 QC)
- **생물학적 변이(CVi)**: Coskun/Aarsand 등 **EFLM 혈액학 BV 메타분석**(*Systematic review and meta-analysis of within-subject and between-subject biological variation estimates of 20 haematological parameters*, Clin Chem Lab Med 2019)의 통합 CVI. 원문 표 값과 일치 확인:
  RBC 3.20 · Hb 2.85 · Hct 2.70 · MCV 1.40 · MCH 1.40 · MCHC 1.06 · RDW 3.5 · PLT 9.10 · WBC 11.40 (%).
  Ricós *Desirable BV Database*와도 동일. RDW는 RDW-SD 기준치 → RDW-CV 보고 검사실은 확인 권장.

> CLSI 표준 4종·CVi 값 모두 2026-07 웹/원문 검증 완료. 최초 오차(MCHC 1.7→1.06)는 교정함.
> CVa(분석변이)만 기관·장비 실측치로 조정하면 됨.

## 관련 연구 (WBIT·다항목 델타체크 근거 · 2026-07 PubMed 검증)

본 도구의 설계·포지셔닝은 아래 문헌 근거 위에 있다. **단, DeltaTriage는 규칙 기반·결정론적 도구이며,
아래 ML 연구들의 성능(AUC 등)은 DeltaTriage의 성능이 아니다.** 이들은 "다항목 델타가 단일항목보다
검체 바뀜 검출에 우수하다"는 **방법의 원리**와 **개별 설계 선택의 근거**로 인용한다. (모든 PMID는
2026-07 PubMed에서 저자·저널·연도·제목 대조 확인.)

**WBIT 역학·중대성**
- Dunbar NM, Kaufman RM 외(BEST Collaborative). *Factors associated with wrong blood in tube errors:
  an international case series.* Transfusion 2022;62(1):44–50. PMID 34726274. — 11개국 36개 기관 331건
  분석. WBIT는 약 **1/1,300–3,500 검체**로 드물지만 **검사실 관련 환자안전사고의 35%**를 차지하며,
  전자환자식별(ePPID)이 있어도 미사용·부적절 사용이 흔하다 → 예방을 빠져나간 WBIT를 사후 포착하는
  보조망의 필요성.

**다항목 델타가 단일항목보다 우수함 (방법의 근거 — 여러 독립연구가 재확인)**
- Rosenbaum MW, Baron JM. *Using machine learning-based multianalyte delta checks to detect wrong
  blood in tube errors.* Am J Clin Pathol 2018;150(6):555–566. PMID 30169595. — 11항목 다항목(SVM)
  **AUC 0.97 vs 단일항목 0.84**.
- Seok HS 외. *Machine learning-based sample misidentification error detection in clinical laboratory
  tests: a retrospective multicenter study.* Clin Chem 2024;70(10):1256–1267. PMID 39172697. —
  **다기관·외부검증**(3개 독립 검사실), 다항목 ML AUC 0.834–0.903 vs 전통 0.705–0.816.
- Zhou R 외. *A highly accurate delta check method using deep learning for detection of sample mix-up
  in the clinical laboratory.* Clin Chem Lab Med 2022;60(12):1984–1992. PMID 34963042. — 22 혈액학
  항목, AUC 0.977; **절대차가 상대차보다 정확** → 본 도구가 안정지표에 **절대·좁은 한계**를 쓰는 근거.
- Mitani T 외. *Highly accurate and explainable detection of specimen mix-up using a machine learning
  model.* Clin Chem Lab Med 2020;58(3):375–383. PMID 32031970. — 15항목 + sliding-window **시계열**,
  AUC 0.998; **설명가능성**과 **여러 시점 통합**이 검출력을 높인다는 근거 → draw 시간창 통합과 같은 방향.
- Farrell CL, Giannoutsos J. *Machine learning models outperform manual result review for the
  identification of wrong blood in tube errors in complete blood count results.* Int J Lab Hematol
  2022;44(3):497–503. PMID 35274468. — CBC에서 ML이 **수동 검토를 능가**(트리아지의 여지).

**연구–상용 간 격차 (본 도구의 포지셔닝 근거)**
- Çubukçu HC. *The role of AI in pre-analytical phase — use cases.* Clin Chem Lab Med 2026
  (doi:10.1515/cclm-2025-1220). PMID 41091119. — 연구모델은 WBIT 검출 ~98%까지 달성했으나
  **상용 미들웨어의 명시적 AI 구현은 제한적**이고, 상용은 신뢰성·확장성을 위해 결정론적 제어·바코딩·
  센서를 우선한다. 상용화 장벽으로 단일기관·후향 설계, LIS 통합 난이도, 규제 프레임워크, 그리고
  통계지표가 아닌 운영 결과 중심의 평가 필요를 꼽는다. → DeltaTriage가 결정론적·설명가능하고
  운영지표(PPV@K·경보량)와 후향→silent prospective 검증 로드맵을 강조하는 방향과 정확히 일치한다.

**델타 규칙 설정 방법론 (calibrate·설정 근거)**
- Markus C, Tan RZ, Loh TP. *Evidence-based approach to setting delta check rules.* Crit Rev Clin Lab
  Sci 2021;58(1):49–59. PMID 32795201. — 생물학적변이·전문가의견 대신 **시뮬레이션으로 실제 오류
  검출력을 직접 평가**하고, 임상적 위험과 운영 효율의 균형을 권고한다 → 본 도구의 시뮬레이션 데모·
  calibrate 취지.
- Lee J 외. *Usefulness of biological variation in the establishment of delta check limits.* Clin Chim
  Acta 2016;463:18–21. PMID 27524506. — 대량 paired 결과의 **인구 분포 percentile**(0.5/2.5/97.5/99.5th)을
  델타 한계로 사용, BV 계수와 양호한 상관.
- Randell EW, Yenice S. *Delta checks in the clinical laboratory.* Crit Rev Clin Lab Sci
  2019;56(2):75–97. PMID 30632840. — **낮은 개체성 지수**(개체 내<개체 간 변이) 항목이 검체 바뀜
  신호가 강함 → 안정지표(MCV/MCH/MCHC·고개인성 화학항목) 가중의 근거.
- Miller I. *Development and evaluation of a logical delta check for identifying erroneous blood count
  results in a tertiary care hospital.* Arch Pathol Lab Med 2015;139(8):1042–1047. PMID 26230597. —
  논리 델타체크가 적격결과의 **2%만 표시**(MCV의 1/3)하면서 문제결과의 **34%(오라벨 포함)를 식별** →
  좁은 플래그로도 상당분을 잡되 **전부는 못 잡는다**(보조망·트리아지 위치의 근거).
- Cembrowski GS 외. *Average of patient deltas: patient-based quality control utilizing the mean
  within-patient analyte variation.* Clin Chem 2021;67(7):1019–1029. PMID 33993233. — 델타+이동평균을
  결합한 **환자 기반 QC**(보완적 방향).
