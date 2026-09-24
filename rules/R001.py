"""R001：眷屬減免身份異常。"""

from __future__ import annotations

from typing import Any

import pandas as pd

from app.data.identity import InvalidIdentityError, normalize_identity
from app.data.normalizer import STANDARDIZED_IDENTITY_COLUMN
from app.engine.models import FindingRecord, RuleContext, RuleRunResult


RULE_ID = "R001"


def run(ctx: RuleContext) -> RuleRunResult:
    """比對保費比對金額錯誤員工之眷屬身份與健保帳單計費註記。"""

    ds01 = ctx["DS01"]
    ds02 = ctx["DS02"]
    ds05 = ctx["DS05"]

    ds02_by_id: dict[str, list[pd.Series]] = {}
    for _, row in ds02.iterrows():
        identity_number = _linkable_identity(row.get("身分證號"))
        if identity_number is not None:
            ds02_by_id.setdefault(identity_number, []).append(row)

    ds05_by_employee: dict[str, list[pd.Series]] = {}
    for _, row in ds05.iterrows():
        employee_id = _linkable_identity(row.get("員工身分證號"))
        if employee_id is not None:
            ds05_by_employee.setdefault(employee_id, []).append(row)

    findings: list[FindingRecord] = []
    for _, employee_row in ds01.iterrows():
        if _clean(employee_row.get("健自比對結果")) != "5.金額錯誤":
            continue

        employee_id = _linkable_identity(employee_row.get("身分證號"))
        employee_name = _clean(employee_row.get("姓名"))
        if employee_id is None:
            continue

        for dependent_row in ds05_by_employee.get(employee_id, []):
            if _clean(dependent_row.get("健保")) != "1":
                continue

            dependent_id = _linkable_identity(dependent_row.get("眷屬身分證號"))
            if dependent_id is None:
                continue

            ds05_identity = _clean(
                dependent_row.get(
                    STANDARDIZED_IDENTITY_COLUMN,
                    dependent_row.get("健保計費身份"),
                )
            )
            if not ds05_identity:
                continue

            for billing_row in ds02_by_id.get(dependent_id, []):
                ds02_identity = _clean(billing_row.get("計費註記"))
                if not ds02_identity:
                    continue

                ds05_canonical = ctx.canonical_identity_map.resolve_ds05(ds05_identity)
                ds02_canonical = ctx.canonical_identity_map.resolve_ds02(ds02_identity)
                # 兩邊皆非空白時，未對照值也代表無法確認相同身份，直接列為 R001；
                # canonical mapping 僅負責已確認配對，不在執行期間自動寫回設定。
                if (
                    ds05_canonical is None
                    or ds02_canonical is None
                    or ds05_canonical != ds02_canonical
                ):
                    findings.append(
                        FindingRecord(
                            rule_id=RULE_ID,
                            employee_id=employee_id,
                            employee_name=employee_name,
                            dependent_id=dependent_id,
                            source_row_number=_source_row(employee_row),
                        )
                    )

    return RuleRunResult(tuple(findings), ())


def _source_row(row: pd.Series) -> int | None:
    value = row.get("__source_row_number")
    if value is None or pd.isna(value):
        return None
    return int(value)


def _clean(value: Any) -> str:
    if value is None:
        return ""
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _linkable_identity(value: Any) -> str | None:
    try:
        return normalize_identity(value)
    except InvalidIdentityError:
        return None
