"""第一版 Excel 結果輸出。"""

from __future__ import annotations

from pathlib import Path
from collections import defaultdict

import pandas as pd

from app.data.context import DataContext
from app.data.identity import InvalidIdentityError, normalize_identity
from app.engine.result_aggregator import AggregatedResult


class ExportError(ValueError):
    """結果檔案無法輸出。"""


def export_results(
    output_path: str | Path,
    context: DataContext,
    aggregated: AggregatedResult,
) -> Path:
    """輸出「保費比對」與「系統錯誤」，不修改任何 Raw Data。"""

    target = Path(output_path)
    if target.suffix.lower() != ".xlsx":
        raise ExportError("輸出檔案必須使用 .xlsx 副檔名。")
    if target.resolve() == context.loaded("DS01").path.resolve():
        raise ExportError("不得覆寫 DS01 原始 Raw Data。")

    ds01 = context.loaded("DS01")
    premium = context.get("DS01").drop(columns=["__source_row_number"], errors="ignore").copy()
    if len(premium.columns) != len(ds01.original_headers):
        raise ExportError("DS01 欄位對照數量與輸出資料不一致。")

    identity_internal_name = next(
        (
            mapping.internal_name
            for mapping in ds01.header_mappings
            if mapping.field_reference == "身分證號"
        ),
        "身分證號",
    )
    employee_ids = premium[identity_internal_name].copy()
    cases_by_employee: dict[str, list[str]] = defaultdict(list)
    for summary in aggregated.employee_summaries:
        for case_name in summary.case_names:
            if case_name not in cases_by_employee[summary.employee_id]:
                cases_by_employee[summary.employee_id].append(case_name)
    premium["異常案例"] = employee_ids.map(
        lambda value: "、".join(cases_by_employee.get(_linkable_identity(value) or "", ()))
    )
    premium.columns = [*ds01.original_headers, "異常案例"]

    error_rows = [
        {
            "資料來源": error.data_source,
            "來源列號": error.source_row_number,
            "員工姓名": error.employee_name,
            "員工身分證號": error.employee_id,
            "原始身份值": error.original_identity,
            "錯誤原因": error.reason,
        }
        for error in aggregated.system_errors
    ]
    errors = pd.DataFrame(
        error_rows,
        columns=["資料來源", "來源列號", "員工姓名", "員工身分證號", "原始身份值", "錯誤原因"],
    )

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with pd.ExcelWriter(target, engine="openpyxl") as writer:
            premium.to_excel(writer, sheet_name="保費比對", index=False)
            errors.to_excel(writer, sheet_name="系統錯誤", index=False)
    except Exception as exc:
        raise ExportError(f"無法輸出結果檔案：{target}") from exc
    return target


def _linkable_identity(value: object) -> str | None:
    try:
        return normalize_identity(value)
    except InvalidIdentityError:
        return None
