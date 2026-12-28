"""컬럼·상태값 표준 정의 및 정규화 유틸."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

# 표준 컬럼(순서 고정)
CANONICAL_COLUMNS: List[str] = [
    "점검ID",
    "점검일",
    "조치기한",
    "시설구분",
    "점검대상",
    "점검내용",
    "조치상태",
    "조치내용",
    "담당자",
    "증빙사진",
    "중요도",
]

REQUIRED_COLUMNS: List[str] = ["점검ID", "점검대상", "점검내용", "조치상태", "조치내용"]

# 실제 양식이 조금씩 달라도 자동으로 잡아주기 위한 별칭
COLUMN_ALIASES: Dict[str, List[str]] = {
    "점검ID": ["점검ID", "점검 id", "점검번호", "관리번호", "id", "no", "번호"],
    "점검일": ["점검일", "점검일자", "점검일시", "점검 날짜", "점검날짜"],
    "조치기한": ["조치기한", "기한", "조치기한(예정)", "완료기한", "조치예정일", "조치 예정일"],
    "시설구분": ["시설구분", "시설종류", "시설", "구분", "시설유형"],
    "점검대상": ["점검대상", "설비명", "대상", "설비", "점검설비", "점검 대상"],
    "점검내용": ["점검내용", "발견사항", "점검사항", "지적사항", "이상내용", "점검 내용"],
    "조치상태": ["조치상태", "상태", "조치상태(진행)", "처리상태", "진행상태"],
    "조치내용": ["조치내용", "조치결과", "조치사항", "조치", "조치 내용"],
    "담당자": ["담당자", "담당", "책임자", "조치담당자", "담당자명"],
    "증빙사진": ["증빙사진", "증빙", "증빙유무", "증빙자료", "사진", "증빙여부", "증빙 사진"],
    "중요도": ["중요도", "위험도", "등급", "중요등급"],
}

# 허용 상태값과 흔한 비표준 표기 → 표준 매핑
STANDARD_STATUS: Tuple[str, ...] = ("완료", "조치중", "미조치")
_STATUS_ALIASES: Dict[str, str] = {
    "완료": "완료",
    "완료됨": "완료",
    "조치완료": "완료",
    "조치 완료": "완료",
    "처리완료": "완료",
    "처리 완료": "완료",
    "완": "완료",
    "complete": "완료",
    "조치중": "조치중",
    "조치 중": "조치중",
    "진행중": "조치중",
    "진행 중": "조치중",
    "진행": "조치중",
    "처리중": "조치중",
    "처리 중": "조치중",
    "조치 진행": "조치중",
    "미조치": "미조치",
    "미 조치": "미조치",
    "미완료": "미조치",
    "미시행": "미조치",
    "대기": "미조치",
    "보류": "미조치",
}

# 증빙 '없음'으로 간주하는 표기
_NO_EVIDENCE_TOKENS = {
    "",
    "-",
    "없음",
    "미첨부",
    "미제출",
    "무",
    "x",
    "n",
    "no",
    "해당없음",
    "해당 없음",
    "nan",
    "none",
}

_KEY_STRIP = re.compile(r"[\s_\-\(\)\[\]/·.]+")


def _norm_key(value: Any) -> str:
    return _KEY_STRIP.sub("", str(value)).lower()


def is_blank(value: Any) -> bool:
    """공란/점(.)/대시(-)/NaN 여부."""
    if value is None:
        return True
    try:
        import pandas as pd

        if pd.isna(value):
            return True
    except Exception:
        pass
    return str(value).strip() in ("", "-", "nan", "None")


def auto_map_columns(columns: List[str]) -> Dict[str, str]:
    """원본 컬럼명 → 표준 컬럼명 매핑."""
    lookup: Dict[str, str] = {}
    for canonical, aliases in COLUMN_ALIASES.items():
        for alias in aliases:
            lookup[_norm_key(alias)] = canonical

    mapping: Dict[str, str] = {}
    used = set()
    for col in columns:
        key = _norm_key(col)
        canonical = lookup.get(key)
        if canonical and canonical not in used:
            mapping[col] = canonical
            used.add(canonical)
    return mapping


def normalize_status(value: Any) -> Tuple[str, bool]:
    """원본 상태값 → (표준 상태, 표준 표기인지 여부).

    비표준 표기(예: '진행')는 표준 상태로 추정 변환하되, is_standard=False로
    표시해 R-04(상태값 이상)에서 잡는다.
    """
    if is_blank(value):
        return "", False
    raw = str(value).strip()
    # 띄어쓰기 차이('조치 중' vs '조치중')는 표준으로 인정
    compact = raw.replace(" ", "")
    if compact in STANDARD_STATUS:
        return compact, True
    mapped = _STATUS_ALIASES.get(raw) or _STATUS_ALIASES.get(compact)
    return (mapped or ""), False


def has_evidence(value: Any) -> bool:
    """증빙 표기('있음', 파일명 등)가 있는지."""
    if is_blank(value):
        return False
    return str(value).strip().lower() not in _NO_EVIDENCE_TOKENS