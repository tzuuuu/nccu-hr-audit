"""Data Source Registry 的讀取與資料契約。

Registry 是 Raw Data 結構的唯一設定來源。載入器只依 source ID 取得
設定，不依賴使用者選擇的檔名。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class SourceRegistryError(ValueError):
    """Registry 不存在、格式錯誤或內容不符合資料契約。"""


@dataclass(frozen=True)
class SourceSpec:
    """單一 Raw Data 的載入契約。

    `header_rows`、`data_start_row` 與 `source_row` 都使用 Excel 的 1-based
    列號，讓設定可以直接對照原始檔案。`file_extensions` 定義該來源允許的
    副檔名，未特別設定時預設為 `.xlsx`。
    """

    source_id: str
    display_name: str
    header_rows: tuple[int, ...]
    data_start_row: int
    required_fields: tuple[str, ...]
    text_fields: tuple[str, ...] = ()
    identifier_fields: tuple[str, ...] = ()
    file_extensions: tuple[str, ...] = (".xlsx",)
    csv_row_width_policy: str = "strict"
    csv_trailing_summary_rows: int = 0
    csv_trailing_summary_extra_columns: int = 0


def _parse_registry_text(text: str) -> dict[str, Any]:
    """解析 Registry。

    正式環境使用 PyYAML。開發環境若尚未安裝 PyYAML，允許讀取同時也是
    YAML 的 JSON 子集，讓資料載入核心可以先被離線測試。
    """

    try:
        import yaml  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise SourceRegistryError(
                "需要安裝 PyYAML，或提供可由 JSON 解析的 Registry。"
            ) from exc
    else:
        parsed = yaml.safe_load(text)

    if not isinstance(parsed, dict):
        raise SourceRegistryError("source_registry.yaml 必須是物件格式。")
    return parsed


def load_source_registry(path: str | Path) -> dict[str, SourceSpec]:
    """讀取並驗證 Data Source Registry。"""

    registry_path = Path(path)
    if not registry_path.is_file():
        raise SourceRegistryError(f"找不到 Data Source Registry：{registry_path}")

    try:
        raw_registry = _parse_registry_text(registry_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SourceRegistryError(f"無法讀取 Data Source Registry：{registry_path}") from exc

    specs: dict[str, SourceSpec] = {}
    for source_id, raw_config in raw_registry.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise SourceRegistryError("Data Source ID 不得為空白。")
        if not isinstance(raw_config, dict):
            raise SourceRegistryError(f"{source_id} 的 Registry 設定必須是物件。")

        try:
            display_name = str(raw_config["name"]).strip()
            header_rows = tuple(int(row) for row in raw_config["header_rows"])
            data_start_row = int(raw_config["data_start_row"])
            required_fields = tuple(str(field).strip() for field in raw_config["required_fields"])
            text_fields = tuple(
                str(field).strip() for field in raw_config.get("text_fields", [])
            )
            identifier_fields = tuple(
                str(field).strip() for field in raw_config.get("identifier_fields", [])
            )
            file_extensions = tuple(
                str(extension).strip().lower()
                for extension in raw_config.get("file_extensions", [".xlsx"])
            )
            csv_row_width_policy = str(
                raw_config.get("csv_row_width_policy", "strict")
            ).strip()
            csv_trailing_summary_rows = int(
                raw_config.get("csv_trailing_summary_rows", 0)
            )
            csv_trailing_summary_extra_columns = int(
                raw_config.get("csv_trailing_summary_extra_columns", 0)
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise SourceRegistryError(f"{source_id} 的 Registry 設定不完整。") from exc

        if not display_name:
            raise SourceRegistryError(f"{source_id} 的顯示名稱不得為空白。")
        if not header_rows or any(row < 1 for row in header_rows):
            raise SourceRegistryError(f"{source_id} 的 header_rows 必須是正整數。")
        if data_start_row < max(header_rows):
            raise SourceRegistryError(
                f"{source_id} 的 data_start_row 必須晚於所有標題列。"
            )
        if len(set(required_fields)) != len(required_fields):
            raise SourceRegistryError(f"{source_id} 的 required_fields 不得重複。")
        if len(set(identifier_fields)) != len(identifier_fields):
            raise SourceRegistryError(f"{source_id} 的 identifier_fields 不得重複。")
        if (
            not file_extensions
            or any(not extension.startswith(".") for extension in file_extensions)
            or any(len(extension) <= 1 for extension in file_extensions)
            or len(set(file_extensions)) != len(file_extensions)
        ):
            raise SourceRegistryError(
                f"{source_id} 的 file_extensions 必須是包含點號且不得重複的副檔名。"
            )
        if csv_row_width_policy not in {"strict", "trailing_summary"}:
            raise SourceRegistryError(
                f"{source_id} 的 csv_row_width_policy 只支援 strict 或 trailing_summary。"
            )
        if csv_trailing_summary_rows < 0 or csv_trailing_summary_extra_columns < 0:
            raise SourceRegistryError(
                f"{source_id} 的 CSV 統計列設定不得是負數。"
            )
        if csv_row_width_policy == "trailing_summary" and (
            csv_trailing_summary_rows == 0 or csv_trailing_summary_extra_columns == 0
        ):
            raise SourceRegistryError(
                f"{source_id} 使用 trailing_summary 時，必須設定統計列數與額外欄位數。"
            )

        specs[source_id] = SourceSpec(
            source_id=source_id,
            display_name=display_name,
            header_rows=header_rows,
            data_start_row=data_start_row,
            required_fields=required_fields,
            text_fields=text_fields,
            identifier_fields=identifier_fields,
            file_extensions=file_extensions,
            csv_row_width_policy=csv_row_width_policy,
            csv_trailing_summary_rows=csv_trailing_summary_rows,
            csv_trailing_summary_extra_columns=csv_trailing_summary_extra_columns,
        )

    if not specs:
        raise SourceRegistryError("source_registry.yaml 不得是空設定。")
    return specs
