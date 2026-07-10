# 모델 카드 (Model Card)

## 용도

- **의도된 사용**: 검사결과 검토·승인 시 **검토 우선순위 보조** 및 **검체 바뀜(WBIT) 의심 검체 선별**.
- **사용자**: 임상병리사·진단검사의학 전문의(검토 담당).
- **의도되지 않은 사용**: 결과의 **자동 승인/거부**, **자동 재채혈 지시**, 진단 확정. ❌
  본 도구는 **의료기기가 아니며**, 최종 판단은 사람과 검사실 표준절차의 책임입니다.

## 작동 원리

규칙 기반 다항목 델타점수(RCV 초과비 가중합) + 내부 정합성 점검. 딥러닝 미사용, 결정론적·설명가능.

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
  테이블을 흉내낸 SQLite 모의본(`lis.py`)을 사용. 실전은 어댑터 한 클래스(DB view/HL7/CSV) 교체로 전환.

## 성능과 한계 (⚠️ 반드시 고지)

- 보고 성능(PR-AUC·PPV 등)은 **simulated WBIT** 기준으로, **실제 임상 성능이 아닙니다.**
- **정답 라벨 부족**은 이 분야 전반의 현실적 제약입니다(실제 검체 바뀜은 희소·확정 어려움).
  simulated 성능을 실제 성능으로 **주장하지 않습니다.**
- **낮은 유병률**에서는 false positive가 많아질 수 있어 **AUROC 단독 보고는 부적절**합니다.
  실제 유병률 반영 PPV·경보량 설계가 핵심입니다.
- 수혈·투석·수술 직후 등 **정상적으로 급변하는 환자군**은 오탐이 늘 수 있어 별도 층화/제외 권장.
- 직전 검체가 없는 초회 검체는 델타 기반 위험을 산출할 수 없습니다(정합성만 반영).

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
