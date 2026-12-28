"""결과/담당자별 보완 요청서 내보내기."""
from __future__ import annotations

import io
from typing import Dict, List

import pandas as pd

from .engine import VERDICT_OK


def results_to_excel(results: pd.DataFrame, findings: List[dict]) -> bytes:
    """행 판정표 + finding 상세를 한 엑셀 파일(2시트)로."""
    buf = io.BytesIO()
    fdf = findings_dataframe(findings)
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        results.to_excel(writer, index=False, sheet_name="행별 판정")
        fdf.to_excel(writer, index=False, sheet_name="판정 근거 상세")
    return buf.getvalue()


def findings_dataframe(findings: List[dict]) -> pd.DataFrame:
    cols = [
        ("row_id", "점검ID"),
        ("code", "유형코드"),
        ("title", "유형"),
        ("verdict", "판정"),
        ("severity", "위험도"),
        ("evidence", "근거"),
        ("reason", "판단 이유"),
        ("question", "담당자 확인 질문"),
        ("confidence", "신뢰도"),
    ]
    if not findings:
        return pd.DataFrame(columns=[c[1] for c in cols])
    df = pd.DataFrame(findings)
    return df[[c[0] for c in cols]].rename(columns=dict(cols))


def owner_requests(results: pd.DataFrame, findings: List[dict]) -> Dict[str, List[str]]:
    """담당자별 보완 요청 문구 묶음. 담당자가 공란인 건은 '(미지정)'으로."""
    owner_by_id: Dict[str, str] = {}
    for _, r in results.iterrows():
        owner = str(r.get("담당자", "")).strip() or "(미지정)"
        owner_by_id[r["점검ID"]] = owner
    grouped: Dict[str, Dict[str, List[dict]]] = {}
    for f in findings:
        owner = owner_by_id.get(f["row_id"], "(미지정)")
        grouped.setdefault(owner, {}).setdefault(f["row_id"], []).append(f)

    out: Dict[str, List[str]] = {}
    for owner, items in sorted(grouped.items()):
        lines: List[str] = []
        for rid, fs in items.items():
            lines.append(f"[{rid}]")
            for f in fs:
                lines.append(f"  - ({f['code']} {f['title']}, {f['verdict']}) {f['reason']}")
                lines.append(f"    → 요청: {f['question']}")
            lines.append("")
        out[owner] = lines
    return out


def owner_requests_excel(results: pd.DataFrame, findings: List[dict]) -> bytes:
    """담당자별 보완 요청서(엑셀). 담당자 1명 = 1시트."""
    req = owner_requests(results, findings)
    summary_rows = []
    sheets: Dict[str, List[str]] = {}
    for owner, lines in req.items():
        items = [l for l in lines if l.startswith("[")]
        summary_rows.append({
            "담당자": owner,
            "요청 항목 수": len(items),
            "요청 항목": ", ".join(i.strip("[]") for i in items),
        })
        sheet_name = owner if owner == "(미지정)" else owner[:28]
        sheets[sheet_name] = lines

    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame(summary_rows).to_excel(writer, index=False, sheet_name="요약")
        for sheet_name, lines in sheets.items():
            pd.DataFrame({"보완 요청 내용": lines}).to_excel(writer, index=False, sheet_name=sheet_name)
    return buf.getvalue()