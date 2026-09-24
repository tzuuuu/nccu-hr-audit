"""Schema Validation 與可理解的資料格式錯誤。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import pandas as pd

from .identity import InvalidIdentityError, normalize_identity
from .loader import LoadedSource


@dataclass(frozen=True)
class DataQualityIssue:
    """可追溯的資料品質錯誤。"""

    source_rows: tuple[int, ...]
    identity: str
    reason: str


@dataclass(frozen=True)
class SchemaValidationReport:
    source_id: str
    valid: bool
    missing_fields: tuple[str, ...] = ()
    duplicate_fields: tuple[str, ...] = ()
    blocking_duplicate_fields: tuple[str, ...] = ()
    invalid_identifier_rows: tuple[tuple[int, str, str], ...] = ()
    data_quality_errors: tuple[DataQualityIssue, ...] = ()
    warnings: tuple[str, ...] = ()


def format_data_quality_issue(issue: DataQualityIssue) -> str:
    """將資料品質錯誤轉為可供 GUI 顯示的中文追溯訊息。"""

    rows = "、".join(str(row) for row in issue.source_rows)
    return f"第 {rows} 列，身分證號 {issue.identity}：{issue.reason}"


def _clean(value: object) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _source_row_number(row: pd.Series) -> int:
    source_row = row.get("__source_row_number")
    if source_row is None or pd.isna(source_row):
        return 0
    return int(source_row)


def _is_ignored_non_record(source_id: str, row: pd.Series) -> bool:
    """排除 DS02 檔尾統計列，避免把統計文字當成身分證字號。"""

    if source_id != "DS02":
        return False
    identity_type = _clean(row.get("身分別"))
    return identity_type not in {"", "2", "6"}


def _invalid_identifier_rows(loaded: LoadedSource) -> tuple[tuple[int, str, str], ...]:
    invalid: list[tuple[int, str, str]] = []
    if not loaded.spec.identifier_fields:
        return ()
    for _, row in loaded.frame.iterrows():
        if _is_ignored_non_record(loaded.spec.source_id, row):
            continue
        row_number = _source_row_number(row)
        for field in loaded.spec.identifier_fields:
            value = _clean(row.get(field))
            try:
                normalize_identity(value)
            except InvalidIdentityError:
                invalid.append((row_number, field, value))
    return tuple(invalid)


def _ds01_data_quality_errors(loaded: LoadedSource) -> tuple[DataQualityIssue, ...]:
    if loaded.spec.source_id != "DS01":
        return ()

    errors: list[DataQualityIssue] = []
    identities: dict[str, list[tuple[int, str]]] = {}
    for _, row in loaded.frame.iterrows():
        raw_identity = _clean(row.get("身分證號"))
        try:
            identity = normalize_identity(raw_identity)
        except InvalidIdentityError:
            continue
        if identity is None:
            continue

        row_number = _source_row_number(row)
        name = _clean(row.get("姓名"))
        identities.setdefault(identity, []).append((row_number, name))
        if not name:
            errors.append(
                DataQualityIssue(
                    source_rows=(row_number,),
                    identity=identity,
                    reason="有效身分證字號的姓名不得為空白。",
                )
            )

    for identity, entries in identities.items():
        names = {name for _, name in entries}
        if len(names) > 1:
            errors.append(
                DataQualityIssue(
                    source_rows=tuple(row_number for row_number, _ in entries),
                    identity=identity,
                    reason="同一身分證號對應到不同姓名。",
                )
            )
    return tuple(errors)


def validate_loaded_source(loaded: LoadedSource) -> SchemaValidationReport:
    """驗證必要欄位。

    重複欄位保留為 warning，不阻止目前 Rule 未使用的欄位繼續載入。
    """

    counts = Counter(loaded.raw_headers)
    missing = tuple(
        field for field in loaded.spec.required_fields if counts.get(field, 0) == 0
    )
    duplicates = tuple(sorted(field for field, count in counts.items() if count > 1))
    blocking_duplicates: tuple[str, ...] = ()
    invalid_identifier_rows = _invalid_identifier_rows(loaded)
    data_quality_errors = _ds01_data_quality_errors(loaded)
    warnings_list = [f"欄位標題重複：{field}" for field in duplicates]
    duplicate_set = set(duplicates)
    warnings_list.extend(
        f"欄位名稱轉換：{mapping.source_id} 第 {mapping.source_column_number} 欄"
        f"「{mapping.original_name}」→「{mapping.internal_name}」"
        for mapping in loaded.header_mappings
        if mapping.original_name in duplicate_set
        and mapping.internal_name != mapping.original_name
    )
    warnings = tuple(warnings_list)
    return SchemaValidationReport(
        source_id=loaded.spec.source_id,
        valid=(
            not missing
            and not blocking_duplicates
            and not invalid_identifier_rows
            and not data_quality_errors
        ),
        missing_fields=missing,
        duplicate_fields=duplicates,
        blocking_duplicate_fields=blocking_duplicates,
        invalid_identifier_rows=invalid_identifier_rows,
        data_quality_errors=data_quality_errors,
        warnings=warnings,
    )
