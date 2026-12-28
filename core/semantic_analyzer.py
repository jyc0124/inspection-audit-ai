"""의미 분석(T1) — 외부 API 없이 한국어 점검 용어 사전으로 문장의 모순을 찾는다.

- A-01 상태–조치내용 모순 : 상태가 '완료'인데 조치내용에 미완료 신호어가 있다
- A-02 실질 조치 여부     : 조치내용의 서술이 행정 처리(요청·보고 등)에서 끝난다

오프라인(로컬)에서 100% 동작하며, 하이라이트할 매칭 표현을 함께 돌려준다.
"""
from __future__ import annotations

import re
from typing import List, Tuple

from .findings import Finding
from .schema import normalize_status

# 완료를 부인/유보하는 신호어 (문장의 시간·태도를 나타내는 표현)
INCOMPLETION_SIGNALS: List[str] = [
    "예정", "예정임", "계획", "예상", "추후", "차기", "차후",
    "입고 후", "입고후", "입고 대기", "대기", "보류", "협의", "검토",
    "의뢰", "상신", "미정", "요청", "보고", "연락", "필요",
    "미조치", "미시행", "확인 중", "진행 중", "작업 중", "검토 중", "협의 중", "조치 중",
]

# 정규식으로 잡는 유보 표현
_INCOMPLETION_PATTERNS = [
    re.compile(r"(할|될)\s*(것|예정)"),
    re.compile(r"(교체|보수|정비|도색|조치|수리|점검)\s*(예정|계획)"),
]

# A-02: 서술이 행정 행위로 끝나는지
_ADMIN_TAIL = re.compile(
    r"(요청|의뢰|보고|연락|상신|검토)\s*(드림|함|중|완료|예정|바람)?\s*[\.\s]*$"
)

_ADMIN_WORDS = ("요청", "의뢰", "보고", "연락", "상신", "검토")


def matched_signals(text: str) -> List[str]:
    """조치 내용에서 미완료 신호어를 찾는다 (중복 제거, 등장 순 유지)."""
    if not text:
        return []
    found: List[Tuple[int, str]] = []
    for phrase in INCOMPLETION_SIGNALS:
        idx = text.find(phrase)
        if idx >= 0:
            found.append((idx, phrase))
    for pat in _INCOMPLETION_PATTERNS:
        m = pat.search(text)
        if m:
            found.append((m.start(), m.group(0).strip()))
    # 더 긴 표현이 있으면 중복되는 짧은 표현 제거 (예: "입고 후"가 있으면 "후" 관련 신호만 남김)
    found.sort(key=lambda x: (x[0], -len(x[1])))
    result: List[str] = []
    for _, phrase in found:
        if phrase in result:
            continue
        # 이미 잡힌 더 긴 표현에 포함되면 생략
        if any(phrase != other and phrase in other for other in result):
            continue
        result.append(phrase)
    return result


def is_administrative_only(text: str) -> bool:
    """조치 내용이 '~ 요청/보고'처럼 행정 처리에서 끝나는지."""
    if not text:
        return False
    return bool(_ADMIN_TAIL.search(text.strip()))


def analyze_row(row: dict) -> List[Finding]:
    """한 행에 대해 A-01 / A-02를 판정."""
    row_id = str(row.get("점검ID", "")).strip() or "(ID 없음)"
    status_raw = str(row.get("조치상태", "")).strip()
    status, _ = normalize_status(status_raw)
    content = str(row.get("조치내용", "")).strip()
    findings: List[Finding] = []

    # A-01 상태–조치내용 모순
    if status == "완료":
        signals = matched_signals(content)
        if signals:
            shown = " / ".join(f"'{s}'" for s in signals[:3])
            findings.append(
                Finding(
                    row_id=row_id,
                    code="A-01",
                    title="상태–조치내용 모순",
                    verdict="검토",
                    severity="상" if str(row.get("중요도", "")).strip() == "상" else "중",
                    evidence=f"조치상태 '완료' / 조치내용 \"{content}\" → 신호어 {shown}",
                    reason=(
                        f"조치 상태는 완료로 기록되어 있으나, 조치 내용에 완료를 의미하지 않는 "
                        f"표현({shown})이 포함되어 있습니다."
                    ),
                    question="실제 조치가 완료되었는지 확인해 주세요. 완료라면 완료일과 완료 후 사진을 제출해 주세요.",
                    matched_terms=signals,
                    confidence=0.9 if len(signals) == 1 else 0.95,
                    engine="semantic",
                )
            )

    # A-02 실질 조치 여부
    if is_administrative_only(content):
        tail = _ADMIN_TAIL.search(content.strip())
        admin_word = next((w for w in _ADMIN_WORDS if w in content), "요청")
        findings.append(
            Finding(
                row_id=row_id,
                code="A-02",
                title="실질 조치 아닌 행정 처리",
                verdict="검토",
                severity="중",
                evidence=f"조치내용 \"{content}\" (서술 끝: '{tail.group(0).strip() if tail else admin_word}')",
                reason=(
                    f"조치 내용이 '{admin_word}' 수준의 행정 처리에서 끝나 있습니다. "
                    "실제 조치(교체·정비·보수 등)가 이루어졌는지 확인이 필요합니다."
                ),
                question="요청 이후 실제 조치가 진행되었는지, 진행 중이라면 완료 예정일을 알려주세요.",
                matched_terms=[tail.group(0).strip() if tail else admin_word],
                confidence=0.8,
                engine="semantic",
            )
        )

    return findings