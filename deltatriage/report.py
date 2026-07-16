"""HTML 검토 워크리스트 보고서 생성(외부 의존성 없음)."""
from __future__ import annotations

import html
from datetime import datetime

import pandas as pd

_CSS = """
body{font-family:'Segoe UI','Malgun Gothic',sans-serif;margin:24px;color:#1a1a1a}
h1{font-size:20px;margin-bottom:2px} .sub{color:#666;font-size:13px;margin-bottom:16px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid #ddd;padding:6px 8px;text-align:left;vertical-align:top}
th{background:#f4f6f8;position:sticky;top:0}
tr:nth-child(even){background:#fafbfc}
.risk-hi{background:#fde8e8!important} .risk-md{background:#fff6e5!important}
.wbit-row td:first-child{border-left:4px solid #c0392b}
.score{font-weight:700;font-variant-numeric:tabular-nums}
.reason{color:#444;font-size:12px}
.badge{display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:700;white-space:nowrap}
.badge-delta{background:#fde8a8;color:#7a5b00}
.badge-wbit{background:#c0392b;color:#fff}
.badge-review{background:#ffe0e0;color:#a11}
.badge-auto{background:#e3f6e5;color:#1e7d34}
.muted{color:#bbb}
.note{margin-top:18px;padding:10px 12px;background:#f0f4ff;border-left:4px solid #4666d6;font-size:12px;color:#333}
.legend{margin:8px 0 14px;font-size:12px;color:#444}
"""

# 화면 표시용 한글 헤더 라벨.
_LABELS = {
    "patient_id": "환자ID", "sample_id": "검체ID", "collected_at": "채취시각",
    "sex": "성별", "age": "나이", "ward": "병동",
    "review_disposition": "검토 처분",
    "risk_score": "위험점수", "risk_level": "등급",
    "delta_alarm": "델타경보", "wbit_suspect": "WBIT의심",
    "n_exceed": "초과항목", "category": "원인범주", "reason": "근거",
    "wbit_priority": "우선순위", "wbit_triage": "WBIT 트리아지",
    "wbit_reason": "WBIT 근거", "stable_exceedance": "안정지표 동시이탈",
    "stable_exceedance_count": "이탈 안정지표 수", "stable_analyte_count": "안정지표 수",
    "prior_result_valid": "이전값 유효", "prior_sample_id": "이전 검체ID",
    "hours_since_prior": "이전값 간격(시간)", "wbit_explanation": "구조화 설명",
    "recommended_action": "권장 검토 절차",
}


def _is_true(v) -> bool:
    return bool(v) and str(v).lower() not in ("false", "0", "nan", "")


def _row_class(r: pd.Series, hi: float, md: float) -> str:
    level = r.get("risk_level")
    if level == "우선검토":
        return "risk-hi"
    if level == "주의":
        return "risk-md"
    if level == "관찰":
        return ""
    # risk_level 컬럼이 없으면 점수 임계로 폴백
    score = float(r.get("risk_score", 0))
    return "risk-hi" if score >= hi else ("risk-md" if score >= md else "")


def render_html(worklist_df: pd.DataFrame, title: str = "결과검토 트리아지 워크리스트",
                hi_threshold: float = 8.0, md_threshold: float = 4.0) -> str:
    cols = list(worklist_df.columns)
    header = "".join(f"<th>{html.escape(_LABELS.get(c, c))}</th>" for c in cols)
    body_rows = []
    for _, r in worklist_df.iterrows():
        cls = _row_class(r, hi_threshold, md_threshold)
        if "wbit_suspect" in worklist_df.columns and _is_true(r.get("wbit_suspect")):
            cls = (cls + " wbit-row").strip()
        cells = []
        for c in cols:
            v = r[c]
            v = "" if pd.isna(v) else v
            if c == "risk_score":
                cells.append(f'<td class="score">{v}</td>')
            elif c == "reason":
                cells.append(f'<td class="reason">{html.escape(str(v))}</td>')
            elif c == "delta_alarm":
                cells.append('<td>' + ('<span class="badge badge-delta">델타</span>'
                                       if _is_true(v) else '<span class="muted">—</span>') + '</td>')
            elif c == "wbit_suspect":
                cells.append('<td>' + ('<span class="badge badge-wbit">⚠ WBIT</span>'
                                       if _is_true(v) else '<span class="muted">—</span>') + '</td>')
            elif c == "review_disposition":
                if str(v) == "우선 육안":
                    badge = '<span class="badge badge-review">우선 육안</span>'
                elif str(v) == "자동승인 후보":
                    badge = '<span class="badge badge-auto">자동승인 후보</span>'
                else:
                    badge = '<span class="muted">델타없음</span>'
                cells.append(f'<td>{badge}</td>')
            else:
                cells.append(f"<td>{html.escape(str(v))}</td>")
        body_rows.append(f'<tr class="{cls}">' + "".join(cells) + "</tr>")

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>{html.escape(title)}</title><style>{_CSS}</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="sub">생성: {generated} · 위험도 내림차순 · <b>우선검토</b>(붉은)·<b>주의</b>(노란)·<b>관찰</b> 3단계</div>
<div class="legend"><b>검토 처분</b> — 델타경보를 교차확인 결과로 나눕니다:
<span class="badge badge-review">우선 육안</span> 다항목·정합성·WBIT·중요항목 등이 잡혀 <b>사람 확인 필요</b>,
<span class="badge badge-auto">자동승인 후보</span> 단일·경계+교차확인 깨끗한 <b>저위험(자동승인 확대 후보)</b>.
신호: <span class="badge badge-delta">델타</span> 결과 확인 · <span class="badge badge-wbit">⚠ WBIT</span> 환자 바뀜 의심(왼쪽 붉은 띠).</div>
<table><thead><tr>{header}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>
<div class="note">본 목록은 <b>검토 보조</b>입니다. 결과의 자동 승인·거부·재채혈 지시를 하지 않습니다.
<b>'자동승인 후보'는 제안</b>이며 실제 자동승인 확대·검증은 검사실의 판단입니다. 검체 바뀜(WBIT)은
<b>의심</b>일 뿐이며, 확정은 재채혈·환자확인 등 검사실 표준절차로 판단하십시오.</div>
</body></html>"""


def save_html(worklist_df: pd.DataFrame, path: str, **kwargs) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_html(worklist_df, **kwargs))


def render_wbit_html(worklist_df: pd.DataFrame,
                     title: str = "WBIT 전용 트리아지 워크리스트") -> str:
    """Render the dedicated WBIT queue with an explicit human-review disclaimer."""
    rendered = render_html(worklist_df, title=title)
    disclaimer = (
        '<div class="note"><b>중요:</b> 이 목록은 WBIT 검토 우선순위 보조 자료입니다. '
        '자동 승인·거부 또는 재채혈 지시를 하지 않으며, 최종 조치는 환자/검체 식별, '
        '채혈정보와 인접 검체, 이전 결과와 임상상황을 확인한 뒤 기관 SOP에 따라 판단합니다.'
        '</div>'
    )
    return rendered.replace("</body>", disclaimer + "</body>")


def save_wbit_html(worklist_df: pd.DataFrame, path: str, **kwargs) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_wbit_html(worklist_df, **kwargs))
