"""R003：健保眷屬人數不一致。"""

from __future__ import annotations

from typing import Any

import pandas as pd

from app.data.identity import InvalidIdentityError, normalize_identity
from app.engine.models import FindingRecord, RuleContext, RuleRunResult


RULE_ID = "R003"


def run(ctx: RuleContext) -> RuleRunResult:
    """比較 DS05 有效眷屬數與 DS02 本人列後的空白身分別列數。"""

    ds01 = ctx["DS01"]
    ds02 = ctx["DS02"]
    ds05 = ctx["DS05"]

    ds05_by_employee: dict[str, list[pd.Series]] = {}
    for _, row in ds05.iterrows():
        employee_id = _linkable_identity(row.get("員工身分證號"))
        if employee_id is not None:
            ds05_by_employee.setdefault(employee_id, []).append(row)

    ds02_rows = list(ds02.iterrows())
    person_positions: dict[str, list[int]] = {}
    for position, (_, row) in enumerate(ds02_rows):
        identity = _linkable_identity(row.get("身分證號"))
        if identity is not None and _clean(row.get("身分別")) == "2":
            person_positions.setdefault(identity, []).append(position)

    findings: list[FindingRecord] = []
    for _, employee_row in ds01.iterrows():
        if _clean(employee_row.get("健自比對結果")) != "5.金額錯誤":
            continue

        employee_id = _linkable_identity(employee_row.get("身分證號"))
        person_rows = person_positions.get(employee_id, [])
        if employee_id is None or not person_rows:
            continue

        dependent_ids = {
            dependent_id
            for dependent_id in (
                _linkable_identity(row.get("眷屬身分證號"))
                for row in ds05_by_employee.get(employee_id, [])
            )
            if dependent_id is not None
        }
        billing_dependent_count = _count_blank_dependents_after_person(
            ds02_rows, person_rows[0]
        )
        if len(dependent_ids) == billing_dependent_count:
            continue

        findings.append(
            FindingRecord(
                rule_id=RULE_ID,
                employee_id=employee_id,
                employee_name=_clean(employee_row.get("姓名")),
                dependent_id=None,
                source_row_number=_source_row(employee_row),
            )
        )

    return RuleRunResult(tuple(findings), ())


def _count_blank_dependents_after_person(
    rows: list[tuple[Any, pd.Series]], person_position: int
) -> int:
    count = 0
    for _, row in rows[person_position + 1 :]:
        identity_type = _clean(row.get("身分別"))
        if identity_type == "2":
            break
        if not identity_type and _linkable_identity(row.get("身分證號")) is not None:
            count += 1
    return count


def _source_row(row: pd.Series) -> int:
    value = row.get("__source_row_number")
    return int(value) if value is not None and not pd.isna(value) else 0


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
