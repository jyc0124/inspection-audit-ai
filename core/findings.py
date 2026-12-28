"""판정 결과(Finding) 데이터 구조."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import List


@dataclass
class Finding:
    row_id: str          # 점검ID
    code: str            # 룰 코드 (R-01 / A-01 ...)
    title: str           # 사람이 읽는 제목
    verdict: str         # "확정" | "검토"
    severity: str        # "상" | "중" | "하"
    evidence: str        # 판단 근거(원문 인용/값)
    reason: str          # 판단 이유
    question: str        # 담당자에게 물을 질문 문구
    matched_terms: List[str] = field(default_factory=list)
    confidence: float = 1.0
    engine: str = "rule"  # "rule" | "semantic"

    def to_dict(self) -> dict:
        return asdict(self)