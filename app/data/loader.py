"""Excel Raw Data Loader。

此模組是 Excel 與 DataContext 之間的 Adapter。上層只需提供 source ID
與檔案路徑，不需知道 Sheet、標題列或 DS03 多層標題的細節。
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .source_registry import SourceSpec


class SourceLoadError(ValueError):
    """Raw Data 無法載入。"""


@dataclass(frozen=True)
class LoadedSource:
    """已載入的單一 Raw Data 與其追溯資訊。"""

    spec: SourceSpec
    path: Path
    sheet_name: str
    raw_headers: tuple[str, ...]
    columns: tuple[str, ...]
    frame: pd.DataFrame

    @property
    def duplicate_headers(self) -> tuple[str, ...]:
        counts = Counter(header for header in self.raw_headers if header)
        return tuple(sorted(header for header, count in counts.items() if count > 1))


def _is_blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    try:
        return bool(pd.isna(value))
    except (TypeError, ValueError):
        return False


def _clean_header(value: Any) -> str:
    if _is_blank(value):
        return ""
    return " ".join(str(value).replace("\n", "").replace("\r", "").split())


def _build_headers(raw: pd.DataFrame, spec: SourceSpec) -> tuple[list[str], list[int]]:
    header_indexes = [row - 1 for row in spec.header_rows]
    if max(header_indexes) >= len(raw):
        raise SourceLoadError(
            f"{spec.source_id} 的標題列超出工作表範圍：{spec.header_rows}"
        )

    if len(header_indexes) == 1:
        header_row = raw.iloc[header_indexes[0]]
        labels = [_clean_header(value) for value in header_row.tolist()]
        positions = [index for index, label in enumerate(labels) if label]
        return [labels[index] for index in positions], positions

    # 第一層標題可能由 Excel merge 跨欄延伸，使用最近的非空父層標題。
    first_row = raw.iloc[header_indexes[0]].tolist()
    second_row = raw.iloc[header_indexes[1]].tolist()
    labels: list[str] = []
    positions: list[int] = []
    parent = ""
    for index in range(max(len(first_row), len(second_row))):
        first = _clean_header(first_row[index] if index < len(first_row) else None)
        second = _clean_header(second_row[index] if index < len(second_row) else None)
        if first:
            parent = first
        if not first and not second:
            continue
        label = f"{parent}_{second}" if parent and second else (first or second)
        labels.append(label)
        positions.append(index)
    return labels, positions


def _nonblank_row_mask(frame: pd.DataFrame) -> pd.Series:
    return frame.apply(lambda column: column.map(lambda value: not _is_blank(value))).any(axis=1)


def load_source(source_id: str, path: str | Path, spec: SourceSpec) -> LoadedSource:
    """依指定 SourceSpec 載入一份 `.xlsx` Raw Data。"""

    source_path = Path(path)
    if source_path.suffix.lower() != ".xlsx":
        raise SourceLoadError(f"{source_id} 只支援 .xlsx 檔案：{source_path.name}")
    if source_path.name.startswith("~$"):
        raise SourceLoadError(f"不得選取 Excel 暫存檔：{source_path.name}")
    if not source_path.is_file():
        raise SourceLoadError(f"找不到 {source_id} 檔案：{source_path}")

    try:
        with pd.ExcelFile(source_path, engine="openpyxl") as excel_file:
            sheet_name = str(excel_file.sheet_names[0])
            raw = pd.read_excel(
                excel_file,
                sheet_name=0,
                header=None,
                dtype=object,
            )
    except Exception as exc:  # pandas/openpyxl 的錯誤需轉成可理解訊息。
        raise SourceLoadError(f"無法讀取 {source_id}：{source_path.name}") from exc

    if raw.empty:
        raise SourceLoadError(f"{source_id} 的工作表沒有資料。")

    headers, positions = _build_headers(raw, spec)
    if not headers:
        raise SourceLoadError(f"{source_id} 找不到有效欄位標題。")

    data_start_index = spec.data_start_row - 1
    if data_start_index > len(raw):
        raise SourceLoadError(f"{source_id} 的資料起始列超出工作表範圍。")

    selected = raw.iloc[data_start_index:, positions].copy()
    row_mask = _nonblank_row_mask(selected)
    source_rows = [int(index) + 1 for index in selected.index[row_mask]]
    selected = selected.loc[row_mask].reset_index(drop=True)

    selected.columns = headers
    selected.insert(0, "__source_row_number", source_rows)

    # 代號是身份查找鍵，載入時即保留為文字，不讓 Excel 的數值型別破壞前導零。
    for text_field in spec.text_fields:
        matching = [column for column in headers if column == text_field]
        for column in matching:
            selected[column] = selected[column].map(
                lambda value: "" if _is_blank(value) else str(value).strip()
            )

    return LoadedSource(
        spec=spec,
        path=source_path,
        sheet_name=sheet_name,
        raw_headers=tuple(headers),
        columns=tuple(headers),
        frame=selected,
    )
