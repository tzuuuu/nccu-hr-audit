"""Raw Data Loader。

此模組是 Raw Data 與 DataContext 之間的 Adapter。上層只需提供 source ID
與檔案路徑，不需知道工作表、標題列或 DS03 多層標題的細節。
"""

from __future__ import annotations

import csv
import io
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .source_registry import SourceSpec


class SourceLoadError(ValueError):
    """Raw Data 無法載入。"""


@dataclass(frozen=True)
class HeaderMapping:
    """單一來源欄位的原始名稱、實例識別與內部名稱對照。"""

    source_id: str
    source_column_number: int
    original_name: str
    field_reference: str
    internal_name: str


@dataclass(frozen=True)
class LoadedSource:
    """已載入的單一 Raw Data 與其追溯資訊。"""

    spec: SourceSpec
    path: Path
    sheet_name: str
    raw_headers: tuple[str, ...]
    columns: tuple[str, ...]
    frame: pd.DataFrame
    header_mappings: tuple[HeaderMapping, ...] = ()

    @property
    def duplicate_headers(self) -> tuple[str, ...]:
        counts = Counter(header for header in self.raw_headers if header)
        return tuple(sorted(header for header, count in counts.items() if count > 1))

    @property
    def original_headers(self) -> tuple[str, ...]:
        """取得輸出時應還原的原始欄位名稱順序。"""

        if self.header_mappings:
            return tuple(mapping.original_name for mapping in self.header_mappings)
        return self.raw_headers

    def resolve_field_reference(self, field_reference: str) -> str | None:
        """將 Rule Registry 的欄位參照解析為 DataFrame 內部欄名。

        唯一欄位可直接使用原欄名；重複欄位則必須使用
        ``欄位名稱-1``、``欄位名稱-2`` 等欄位實例參照，避免 Rule
        在未指定欄位發生順序時自行猜測。
        """

        reference = str(field_reference).strip()
        if not reference:
            return None

        if self.header_mappings:
            exact_match = next(
                (
                    mapping.internal_name
                    for mapping in self.header_mappings
                    if mapping.field_reference == reference
                ),
                None,
            )
            if exact_match is not None:
                return exact_match

            original_matches = [
                mapping.internal_name
                for mapping in self.header_mappings
                if mapping.original_name == reference
            ]
            return original_matches[0] if len(original_matches) == 1 else None

        if reference not in self.columns or self.raw_headers.count(reference) != 1:
            return None
        return reference

    def is_ambiguous_field_reference(self, field_reference: str) -> bool:
        """判斷欄位參照是否未指定重複欄位的實例。"""

        reference = str(field_reference).strip()
        if not reference:
            return False

        if self.header_mappings:
            if any(mapping.field_reference == reference for mapping in self.header_mappings):
                return False
            return sum(
                mapping.original_name == reference for mapping in self.header_mappings
            ) > 1

        return self.raw_headers.count(reference) > 1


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


def _build_header_mappings(
    source_id: str,
    headers: list[str],
    positions: list[int],
) -> tuple[HeaderMapping, ...]:
    """依欄位原始順序建立欄位實例與內部唯一名稱。"""

    totals = Counter(headers)
    occurrences: Counter[str] = Counter()
    mappings: list[HeaderMapping] = []
    for header, position in zip(headers, positions):
        occurrences[header] += 1
        occurrence = occurrences[header]
        is_duplicate = totals[header] > 1
        field_reference = f"{header}-{occurrence}" if is_duplicate else header
        internal_name = header if occurrence == 1 else f"{header}__{occurrence}"
        mappings.append(
            HeaderMapping(
                source_id=source_id,
                source_column_number=position + 1,
                original_name=header,
                field_reference=field_reference,
                internal_name=internal_name,
            )
        )
    return tuple(mappings)


def _nonblank_row_mask(frame: pd.DataFrame) -> pd.Series:
    return frame.apply(lambda column: column.map(lambda value: not _is_blank(value))).any(axis=1)


def _validate_csv_row_widths(rows: list[list[str]], spec: SourceSpec) -> None:
    """依來源資料契約驗證 CSV 每列欄位數，允許 DS02 檔尾統計列變寬。"""

    if not rows:
        return

    physical_header_width = len(rows[0])
    named_header_width = sum(1 for value in rows[0] if str(value).strip())
    if spec.csv_row_width_policy == "strict":
        allowed_widths = {physical_header_width}
        summary_start = len(rows) + 1
    else:
        allowed_widths = {named_header_width, physical_header_width}
        summary_start = len(rows) - spec.csv_trailing_summary_rows + 1

    max_summary_width = named_header_width + spec.csv_trailing_summary_extra_columns
    invalid_rows: list[str] = []
    for row_number, row in enumerate(rows, start=1):
        width = len(row)
        if width in allowed_widths:
            continue
        if (
            spec.csv_row_width_policy == "trailing_summary"
            and row_number >= summary_start
            and width == max_summary_width
        ):
            continue
        invalid_rows.append(f"第 {row_number} 列為 {width} 欄")

    if invalid_rows:
        raise ValueError(
            "CSV 欄位數不符合資料契約：" + "、".join(invalid_rows[:20])
        )


def _read_csv(source_path: Path, spec: SourceSpec) -> tuple[pd.DataFrame, str]:
    """讀取常見 Excel 匯出的 CSV，並保留原始空白與 `#N/A` 文字。"""

    last_error: UnicodeDecodeError | None = None
    for encoding in ("utf-8-sig", "cp950", "big5"):
        try:
            with source_path.open("r", encoding=encoding, newline="") as handle:
                reader = csv.reader(io.StringIO(handle.read(), newline=""), strict=True)
                rows = list(reader)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except csv.Error as exc:
            raise ValueError(
                f"CSV 引號或結構錯誤（約第 {reader.line_num} 列）：{exc}"
            ) from exc

        _validate_csv_row_widths(rows, spec)
        if not rows:
            return pd.DataFrame(dtype=object), "(CSV)"

        width = max(len(row) for row in rows)
        padded_rows = [row + [""] * (width - len(row)) for row in rows]
        return pd.DataFrame(padded_rows, dtype=object), "(CSV)"

    if last_error is not None:
        raise last_error
    raise ValueError("CSV 沒有可用的文字編碼。")


def _read_excel(source_path: Path) -> tuple[pd.DataFrame, str]:
    """依副檔名選擇 .xlsx 或 Excel 97–2003 .xls 的讀取引擎。"""

    engine = "xlrd" if source_path.suffix.lower() == ".xls" else "openpyxl"
    with pd.ExcelFile(source_path, engine=engine) as excel_file:
        sheet_name = str(excel_file.sheet_names[0])
        raw = pd.read_excel(
            excel_file,
            sheet_name=0,
            header=None,
            dtype=object,
        )
    return raw, sheet_name


def load_source(source_id: str, path: str | Path, spec: SourceSpec) -> LoadedSource:
    """依指定 SourceSpec 載入一份 Raw Data。"""

    source_path = Path(path)
    extension = source_path.suffix.lower()
    if extension not in spec.file_extensions:
        supported = "、".join(spec.file_extensions)
        raise SourceLoadError(
            f"{source_id} 只支援 {supported} 檔案：{source_path.name}"
        )
    if source_path.name.startswith("~$"):
        raise SourceLoadError(f"不得選取 Excel 暫存檔：{source_path.name}")
    if not source_path.is_file():
        raise SourceLoadError(f"找不到 {source_id} 檔案：{source_path}")

    try:
        if extension == ".csv":
            raw, sheet_name = _read_csv(source_path, spec)
        else:
            raw, sheet_name = _read_excel(source_path)
    except Exception as exc:  # pandas 與各格式引擎的錯誤需轉成可理解訊息。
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

    header_mappings = _build_header_mappings(source_id, headers, positions)
    internal_headers = [mapping.internal_name for mapping in header_mappings]
    selected.columns = internal_headers
    selected.insert(0, "__source_row_number", source_rows)

    # 代號是身份查找鍵，載入時即保留為文字，不讓 Excel 的數值型別破壞前導零。
    for text_field in spec.text_fields:
        matching = [
            mapping.internal_name
            for mapping in header_mappings
            if mapping.original_name == text_field
        ]
        for column in matching:
            selected[column] = selected[column].map(
                lambda value: "" if _is_blank(value) else str(value).strip()
            )

    return LoadedSource(
        spec=spec,
        path=source_path,
        sheet_name=sheet_name,
        raw_headers=tuple(headers),
        columns=tuple(internal_headers),
        frame=selected,
        header_mappings=header_mappings,
    )
