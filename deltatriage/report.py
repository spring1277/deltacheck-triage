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
.score{font-weight:700;font-variant-numeric:tabular-nums}
.reason{color:#444;font-size:12px}
.note{margin-top:18px;padding:10px 12px;background:#f0f4ff;border-left:4px solid #4666d6;font-size:12px;color:#333}
"""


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
    header = "".join(f"<th>{html.escape(str(c))}</th>" for c in cols)
    body_rows = []
    for _, r in worklist_df.iterrows():
        cls = _row_class(r, hi_threshold, md_threshold)
        cells = []
        for c in cols:
            v = r[c]
            v = "" if pd.isna(v) else v
            if c == "risk_score":
                cells.append(f'<td class="score">{v}</td>')
            elif c == "reason":
                cells.append(f'<td class="reason">{html.escape(str(v))}</td>')
            else:
                cells.append(f"<td>{html.escape(str(v))}</td>")
        body_rows.append(f'<tr class="{cls}">' + "".join(cells) + "</tr>")

    generated = datetime.now().strftime("%Y-%m-%d %H:%M")
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<title>{html.escape(title)}</title><style>{_CSS}</style></head><body>
<h1>{html.escape(title)}</h1>
<div class="sub">생성: {generated} · 위험도 내림차순 · <b>우선검토</b>(붉은)·<b>주의</b>(노란)·<b>관찰</b> 3단계 · category=의심 원인범주</div>
<table><thead><tr>{header}</tr></thead><tbody>{''.join(body_rows)}</tbody></table>
<div class="note">본 목록은 <b>검토 우선순위 보조</b>입니다. 결과의 자동 승인·거부·재채혈 지시를
하지 않습니다. 검체 바뀜(WBIT)은 <b>의심</b>일 뿐이며, 확정은 재채혈·환자확인 등
검사실 표준절차로 판단하십시오.</div>
</body></html>"""


def save_html(worklist_df: pd.DataFrame, path: str, **kwargs) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render_html(worklist_df, **kwargs))
