"""R002：被保險人投保級距異常。"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

import pandas as pd

from app.data.identity import InvalidIdentityError, normalize_identity
from app.data.normalizer import SystemErrorRecord
from app.engine.models import FindingRecord, RuleContext, RuleRunResult


RULE_ID = "R002"


def run(ctx: RuleContext) -> RuleRunResult:
    """依月支薪對應唯一費率級距，檢查健保帳單投保金額。"""

    ds01 = ctx["DS01"]
    ds02 = ctx["DS02"]
    ds04 = ctx["DS04"]
    ds06 = ctx["DS06"]

    ds04_by_id = _latest_by_id(ds04, "身分證號")
    ds02_by_id = _latest_by_id(ds02, "身分證號")
    rate_rows = [_parse_rate_row(row) for _, row in ds06.iterrows()]

    findings: list[FindingRecord] = []
    system_errors: list[SystemErrorRecord] = []

    for _, employee_row in ds01.iterrows():
        if _clean(employee_row.get("健雇比對結果")) != "5.金額錯誤":
            continue

        employee_id = _linkable_identity(employee_row.get("身分證號"))
        employee_name = _clean(employee_row.get("姓名"))
        salary_row = ds04_by_id.get(employee_id)
        billing_row = ds02_by_id.get(employee_id)
        if employee_id is None or salary_row is None or billing_row is None:
            continue

        salary = _decimal(salary_row.get("月支薪"))
        if salary is None:
            system_errors.append(
                _error(employee_row, employee_name, employee_id, "DS04 月支薪不是有效數值")
            )
            continue

        matches = [rate for rate in rate_rows if rate is not None and rate.contains(salary)]
        if len(matches) == 0:
            system_errors.append(
                _error(employee_row, employee_name, employee_id, "月支薪找不到對應的投保級距")
            )
            continue
        if len(matches) > 1:
            system_errors.append(
                _error(employee_row, employee_name, employee_id, "同一月支薪同時命中多個投保級距")
            )
            continue

        expected_amount = matches[0].insured_amount
        actual_amount = _decimal(billing_row.get("投保金額/平均保險費"))
        if expected_amount is None or actual_amount is None:
            system_errors.append(
                _error(
                    employee_row,
                    employee_name,
                    employee_id,
                    "費率表保額或健保帳單投保金額不是有效數值",
                )
            )
            continue

        if expected_amount != actual_amount:
            findings.append(
                FindingRecord(
                    rule_id=RULE_ID,
                    employee_id=employee_id,
                    employee_name=employee_name,
                    dependent_id=None,
                    source_row_number=_source_row(employee_row),
                )
            )

    return RuleRunResult(tuple(findings), tuple(system_errors))


class _RateRow:
    def __init__(self, lower: Decimal, upper: Decimal, insured_amount: Decimal | None) -> None:
        self.lower = lower
        self.upper = upper
        self.insured_amount = insured_amount

    def contains(self, salary: Decimal) -> bool:
        return self.lower <= salary <= self.upper


def _parse_rate_row(row: pd.Series) -> _RateRow | None:
    lower = _decimal(row.get("下限"))
    upper = _decimal(row.get("上限"))
    if lower is None or upper is None:
        return None
    return _RateRow(lower, upper, _decimal(row.get("保額")))


def _latest_by_id(frame: pd.DataFrame, column: str) -> dict[str, pd.Series]:
    # DS04／DS02 可能保留歷史列；第一版以來源檔中最後一筆資料作為目前資料。
    result: dict[str, pd.Series] = {}
    for _, row in frame.iterrows():
        identity_number = _linkable_identity(row.get(column))
        if identity_number is None:
            continue
        previous = result.get(identity_number)
        if previous is None or _source_row(row) >= _source_row(previous):
            result[identity_number] = row
    return result


def _error(
    employee_row: pd.Series,
    employee_name: str,
    employee_id: str,
    reason: str,
) -> SystemErrorRecord:
    return SystemErrorRecord(
        data_source="DS01",
        source_row_number=_source_row(employee_row),
        employee_name=employee_name or None,
        employee_id=employee_id or None,
        original_identity=None,
        reason=reason,
    )


def _source_row(row: pd.Series) -> int:
    value = row.get("__source_row_number")
    return int(value) if value is not None and not pd.isna(value) else 0


def _decimal(value: Any) -> Decimal | None:
    cleaned = _clean(value).replace(",", "")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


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
