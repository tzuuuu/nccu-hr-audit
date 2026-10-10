"""共用身分證字號標準化與格式驗證。"""

from __future__ import annotations

import re
from typing import Any

import pandas as pd


DESTROYED_ID_MARKER = "#N/A"
IDENTITY_PATTERN = re.compile(r"^[A-Za-z0-9]+$")


class InvalidIdentityError(ValueError):
    """身分證字號不是空白、已銷毀標記或有效格式。"""

    def __init__(self, value: str) -> None:
        super().__init__(f"身分證字號格式錯誤：{value}")
        self.value = value


def clean_identity(value: Any) -> str:
    """清理身分證字號的空白與缺失值。"""

    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def normalize_identity(value: Any) -> str | None:
    """將身分證字號轉為可關聯值；空白與 ``#N/A`` 回傳 ``None``。

    英文字母大小寫不影響身分識別，統一以大寫形式作為內部關聯鍵。
    """

    cleaned = clean_identity(value)
    if cleaned == "" or cleaned == DESTROYED_ID_MARKER:
        return None
    if not IDENTITY_PATTERN.fullmatch(cleaned):
        raise InvalidIdentityError(cleaned)
    return cleaned.upper()
