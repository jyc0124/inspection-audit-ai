"""엑셀/CSV 로딩 및 컬럼 자동 매핑."""
from __future__ import annotations

from typing import Any, Dict, Tuple

import pandas as pd

from .schema import (
    CANONICAL_COLUMNS,
    auto_map_columns,
    is_blank,
)


def load_table(source: Any) -> pd.DataFrame:
    """파일 경로 또는 업로드 객체에서 표를 읽는다."""
    name = getattr(source, "name", str(source))
    name_low = name.lower()
    if name_low.endswith((".xlsx", ".xlsm")):
        df = pd.read_excel(source, dtype=str)
    elif name_low.endswith(".csv"):
        df = pd.read_csv(source, dtype=str, encoding="utf-8-sig")
    else:
        # 확장자를 알 수 없으면 엑셀로 시도 후 CSV로 폴백
        try:
            df = pd.read_excel(source, dtype=str)
        except Exception:
            if hasattr(source, "seek"):
                source.seek(0)
            df = pd.read_csv(source, dtype=str, encoding="utf-8-sig")
    df.columns = [str(c).strip() for c in df.columns]
    return df


def standardize(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str]]:
    """컬럼을 표준 이름으로 바꾸고, 없는 선택 컬럼은 빈 값으로 채운다."""
    mapping = auto_map_columns(list(df.columns))
    out = df.rename(columns=mapping).copy()

    # 중복 매핑 방지: 표준 컬럼만 남긴다
    keep = [c for c in CANONICAL_COLUMNS if c in out.columns]
    out = out[keep]

    for col in CANONICAL_COLUMNS:
        if col not in out.columns:
            out[col] = ""
    out = out[CANONICAL_COLUMNS]
    out = out.reset_index(drop=True)
    out = out.fillna("")
    for col in out.columns:
        out[col] = out[col].map(lambda v: "" if is_blank(v) else str(v).strip())
    return out, mapping