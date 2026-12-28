"""규칙 + 의미 분석 통합 엔진."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List

import pandas as pd

from .rule_engine import run_rules
from .semantic_analyzer import analyze_row

RULE_CODES = {"R-01", "R-02", "R-03", "R-04", "R-05"}
SEMANTIC_CODES = {"A-01", "A-02"}

VERDICT_SEARCH = "검토 필요"
VERDICT_CONFIRMED = "확정 누락"
VERDICT_OK = "정상"

_SEV_ORDER = {"상": 0, "중": 1, "하": 2}


def analyze_rows(df: pd.DataFrame, today: dt.date) -> List[dict]:
    """표준화된 데이터프레임의 모든 행을 검사해 Finding dict 리스트를 돌려준다."""
    findings: List[dict] = []
    for _, row in df.iterrows():
        r = row.to_dict()
        row_findings = run_rules(row, today) + analyze_row(r)
        for f in row_findings:
            d = f.to_dict()
            d["row_index"] = int(row.name) if hasattr(row, "name") else None
            findings.append(d)
    return findings


def _worst_severity(findings: List[dict]) -> str:
    if not findings:
        return "-"
    return sorted({f["severity"] for f in findings}, key=lambda s: _SEV_ORDER.get(s, 9))[0]


def build_results(df: pd.DataFrame, findings: List[dict]) -> pd.DataFrame:
    """행 단위 판정표 생성."""
    by_id: Dict[str, List[dict]] = {}
    for f in findings:
        by_id.setdefault(f["row_id"], []).append(f)

    rows: List[dict] = []
    for _, row in df.iterrows():
        rid = row.get("점검ID", "") or "(ID 없음)"
        rfs = by_id.get(rid, [])
        codes = [f["code"] for f in rfs]
        has_rule = any(c in RULE_CODES for c in codes)
        has_sem = any(c in SEMANTIC_CODES for c in codes)

        if has_sem and has_rule:
            verdict = f"{VERDICT_SEARCH} · {VERDICT_CONFIRMED}"
            short = VERDICT_SEARCH
        elif has_sem:
            verdict = VERDICT_SEARCH
            short = VERDICT_SEARCH
        elif has_rule:
            verdict = VERDICT_CONFIRMED
            short = VERDICT_CONFIRMED
        else:
            verdict = VERDICT_OK
            short = VERDICT_OK

        rows.append(
            {
                "점검ID": rid,
                "판정": short,
                "판정상세": verdict,
                "위험도": _worst_severity(rfs),
                "유형": ", ".join(dict.fromkeys(codes)) if codes else "",
                "finding수": len(rfs),
                "시설구분": row.get("시설구분", ""),
                "점검대상": row.get("점검대상", ""),
                "점검내용": row.get("점검내용", ""),
                "조치상태": row.get("조치상태", ""),
                "조치내용": row.get("조치내용", ""),
                "조치기한": row.get("조치기한", ""),
                "담당자": row.get("담당자", ""),
                "증빙사진": row.get("증빙사진", ""),
                "중요도": row.get("중요도", ""),
            }
        )
    return pd.DataFrame(rows)


def summarize(results: pd.DataFrame, findings: List[dict]) -> Dict[str, Any]:
    """KPI 요약."""
    total = len(results)
    ok = int((results["판정"] == VERDICT_OK).sum())
    search = int((results["판정"] == VERDICT_SEARCH).sum())
    confirmed = int((results["판정"] == VERDICT_CONFIRMED).sum())
    overdue = int(sum(1 for f in findings if f["code"] == "R-01"))
    return {
        "total": total,
        "ok": ok,
        "search": search,          # AI가 의미 모순을 찾은 행
        "confirmed": confirmed,    # 규칙 위반만 있는 행
        "issues": total - ok,      # 보완이 필요한 행(검토 필요 + 확정 누락)
        "overdue": overdue,
        "finding_count": len(findings),
    }


def code_breakdown(findings: List[dict]) -> pd.DataFrame:
    """룰 코드별 건수."""
    if not findings:
        return pd.DataFrame(columns=["유형", "건수"])
    s = pd.Series([f["code"] for f in findings]).value_counts().sort_index()
    return pd.DataFrame({"유형": s.index, "건수": s.values})


def owner_breakdown(results: pd.DataFrame) -> pd.DataFrame:
    """담당자별 보완 필요 건수."""
    issue = results[results["판정"] != VERDICT_OK].copy()
    issue["담당자"] = issue["담당자"].fillna("").replace("", "(미지정)")
    s = issue["담당자"].value_counts()
    return pd.DataFrame({"담당자": s.index, "보완 필요": s.values})