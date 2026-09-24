"""Rule 結果的最後去重與員工摘要。"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from typing import Mapping

from app.data.normalizer import SystemErrorRecord

from .models import FindingRecord, RuleRunResult
from .rule_loader import RuleConfig


@dataclass(frozen=True)
class EmployeeSummary:
    rule_id: str
    employee_id: str
    employee_name: str
    case_names: tuple[str, ...]


@dataclass(frozen=True)
class AggregatedResult:
    findings: tuple[FindingRecord, ...]
    employee_summaries: tuple[EmployeeSummary, ...]
    system_errors: tuple[SystemErrorRecord, ...]


def aggregate_results(
    rule_results: Mapping[str, RuleRunResult],
    rule_configs: Mapping[str, RuleConfig],
    additional_system_errors: tuple[SystemErrorRecord, ...] = (),
) -> AggregatedResult:
    """依 Rule＋員工＋眷屬去重，最後再產生員工層級摘要。"""

    deduplicated: OrderedDict[tuple[str, str, str], FindingRecord] = OrderedDict()
    errors: list[SystemErrorRecord] = list(additional_system_errors)
    for rule_id, result in rule_results.items():
        for finding in result.findings:
            key = (finding.rule_id, finding.employee_id, finding.dependent_id or "")
            deduplicated.setdefault(key, finding)
        errors.extend(result.system_errors)

    summaries: OrderedDict[tuple[str, str], tuple[str, list[str]]] = OrderedDict()
    for finding in deduplicated.values():
        case_name = rule_configs.get(finding.rule_id)
        display_name = case_name.name if case_name is not None else finding.rule_id
        summary_key = (finding.rule_id, finding.employee_id)
        existing = summaries.get(summary_key)
        if existing is None:
            summaries[summary_key] = (finding.employee_name, [display_name])
        elif display_name not in existing[1]:
            existing[1].append(display_name)

    employee_summaries = tuple(
        EmployeeSummary(rule_id, employee_id, employee_name, tuple(case_names))
        for (rule_id, employee_id), (employee_name, case_names) in summaries.items()
    )
    return AggregatedResult(tuple(deduplicated.values()), employee_summaries, tuple(errors))
