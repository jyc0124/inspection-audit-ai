"""규칙 엔진 — 공란·날짜·상태값처럼 로직으로 확정되는 누락을 잡는다."""
from __future__ import annotations

import datetime as dt
from typing import List, Optional

import pandas as pd

from .findings import Finding
from .schema import has_evidence, is_blank, normalize_status

RULE_TITLES = {
    "R-01": "조치 기한 초과",
    "R-02": "완료 조치 증빙 누락",
    "R-03": "담당자 미지정",
    "R-04": "조치 상태값 이상",
    "R-05": "조치 기한 미설정",
}


def _to_date(value) -> Optional[dt.date]:
    if is_blank(value):
        return None
    try:
        ts = pd.to_datetime(value, errors="coerce")
    except Exception:
        return None
    if pd.isna(ts):
        return None
    return ts.date()


def _importance(row: pd.Series) -> str:
    imp = str(row.get("중요도", "")).strip()
    return imp if imp in ("상", "중", "하") else ""


def _severity(code: str, row: pd.Series) -> str:
    imp = _importance(row)
    if code == "R-01":
        return "상" if imp != "하" else "중"
    if code in ("R-02", "R-03"):
        if imp == "상":
            return "상"
        return "중" if imp != "하" else "하"
    if code == "R-05":
        return "중" if imp != "하" else "하"
    if code == "R-04":
        return "중" if imp != "하" else "하"
    return "중"


def run_rules(row: pd.Series, today: dt.date) -> List[Finding]:
    """한 행에 대해 V1 규칙(R-01~R-05)을 수행."""
    row_id = str(row.get("점검ID", "")).strip() or "(ID 없음)"
    status_raw = str(row.get("조치상태", "")).strip()
    status, is_standard = normalize_status(status_raw)
    due = _to_date(row.get("조치기한"))
    evidence_ok = has_evidence(row.get("증빙사진"))
    findings: List[Finding] = []

    # R-01 기한 초과: 기한 < 기준일 AND 상태 != 완료
    if status != "완료" and due is not None and due < today:
        over = (today - due).days
        findings.append(
            Finding(
                row_id=row_id,
                code="R-01",
                title=RULE_TITLES["R-01"],
                verdict="확정",
                severity=_severity("R-01", row),
                evidence=f"조치기한 {due.isoformat()} (기준일 {today.isoformat()}, {over}일 경과) / 조치상태 '{status_raw or '공란'}'",
                reason=f"조치 기한이 {over}일 지났는데 상태가 완료가 아닙니다.",
                question=f"조치 기한({due.isoformat()})이 경과했습니다. 현재 진행 상황과 완료 예정일을 알려주세요.",
                confidence=1.0,
                engine="rule",
            )
        )

    # R-02 완료 증빙 누락
    if status == "완료" and not evidence_ok:
        ev = str(row.get("증빙사진", "")).strip() or "공란"
        findings.append(
            Finding(
                row_id=row_id,
                code="R-02",
                title=RULE_TITLES["R-02"],
                verdict="확정",
                severity=_severity("R-02", row),
                evidence=f"조치상태 '완료' / 증빙사진 '{ev}'",
                reason="조치 상태는 완료로 기록되어 있으나 증빙 파일이 등록되지 않았습니다.",
                question="완료 조치에 대한 증빙 사진(조치 전·후)을 제출해 주세요.",
                confidence=1.0,
                engine="rule",
            )
        )

    # R-03 담당자 미지정
    if is_blank(row.get("담당자", "")):
        findings.append(
            Finding(
                row_id=row_id,
                code="R-03",
                title=RULE_TITLES["R-03"],
                verdict="확정",
                severity=_severity("R-03", row),
                evidence="담당자 공란",
                reason="조치 담당자가 지정되지 않았습니다.",
                question="조치 담당자를 지정해 주세요.",
                confidence=1.0,
                engine="rule",
            )
        )

    # R-04 상태값 이상: 허용값(완료/조치중/미조치) 외 또는 공란
    if not is_standard:
        shown = status_raw if status_raw else "(공란)"
        findings.append(
            Finding(
                row_id=row_id,
                code="R-04",
                title=RULE_TITLES["R-04"],
                verdict="확정",
                severity=_severity("R-04", row),
                evidence=f"조치상태 '{shown}'",
                reason=(
                    "조치 상태가 허용값(완료/조치중/미조치)이 아닙니다."
                    + (f" '{status}'으로 해석되어 검사에는 '{status}' 기준을 적용했습니다." if status else "")
                ),
                question="조치 상태를 '완료 / 조치중 / 미조치' 중 하나로 정정해 주세요.",
                confidence=1.0,
                engine="rule",
            )
        )

    # R-05 기한 미설정: 상태 != 완료 AND 기한 공란
    if status != "완료" and due is None:
        findings.append(
            Finding(
                row_id=row_id,
                code="R-05",
                title=RULE_TITLES["R-05"],
                verdict="확정",
                severity=_severity("R-05", row),
                evidence=f"조치상태 '{status_raw or '공란'}' / 조치기한 공란",
                reason="조치가 완료되지 않았는데 완료 기한이 입력되지 않았습니다.",
                question="조치 완료 기한(예정일)을 입력해 주세요.",
                confidence=1.0,
                engine="rule",
            )
        )

    return findings