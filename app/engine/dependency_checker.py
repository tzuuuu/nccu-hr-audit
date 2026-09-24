"""Rule 執行前的 DataContext／Registry 相依性檢查。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

from app.data.context import DataContext

from .rule_loader import RuleConfig


class RuleDependencyError(ValueError):
    """Rule 所需來源或欄位不存在。"""


@dataclass(frozen=True)
class DependencyIssue:
    rule_id: str
    missing_sources: tuple[str, ...]
    missing_fields: Mapping[str, tuple[str, ...]]
    ambiguous_fields: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class DependencyReport:
    rule_id: str
    valid: bool
    missing_sources: tuple[str, ...] = ()
    missing_fields: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    ambiguous_fields: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def check_rule_dependency(context: DataContext, config: RuleConfig) -> DependencyReport:
    """檢查單一啟用 Rule 的 Registry 欄位是否存在於 DataContext。"""

    missing_sources: list[str] = []
    missing_fields: dict[str, tuple[str, ...]] = {}
    ambiguous_fields: dict[str, tuple[str, ...]] = {}
    available_sources = set(context.source_ids)

    for source_id, required_fields in config.required_fields.items():
        if source_id not in available_sources:
            missing_sources.append(source_id)
            continue
        loaded_source = context._loaded_sources.get(source_id)
        if loaded_source is None:
            actual_fields = set(context.get(source_id).columns)
            missing = tuple(field for field in required_fields if field not in actual_fields)
            ambiguous = ()
        else:
            missing_items: list[str] = []
            ambiguous_items: list[str] = []
            for field in required_fields:
                if loaded_source.resolve_field_reference(field) is not None:
                    continue
                if loaded_source.is_ambiguous_field_reference(field):
                    ambiguous_items.append(field)
                else:
                    missing_items.append(field)
            missing = tuple(missing_items)
            ambiguous = tuple(ambiguous_items)
        if missing:
            missing_fields[source_id] = missing
        if ambiguous:
            ambiguous_fields[source_id] = ambiguous

    return DependencyReport(
        rule_id=config.rule_id,
        valid=not missing_sources and not missing_fields and not ambiguous_fields,
        missing_sources=tuple(missing_sources),
        missing_fields=missing_fields,
        ambiguous_fields=ambiguous_fields,
    )


def ensure_rule_dependencies(
    context: DataContext,
    rule_configs: Mapping[str, RuleConfig],
) -> tuple[DependencyReport, ...]:
    """檢查所有啟用 Rule；失敗時一次回報完整缺漏內容。"""

    reports = tuple(
        check_rule_dependency(context, config)
        for config in rule_configs.values()
        if config.enabled
    )
    invalid = [report for report in reports if not report.valid]
    if invalid:
        details = "; ".join(
            f"{report.rule_id}: missing_sources={report.missing_sources}, "
            f"missing_fields={dict(report.missing_fields)}, "
            f"ambiguous_fields={dict(report.ambiguous_fields)}"
            for report in invalid
        )
        raise RuleDependencyError(f"Rule Dependency Check 失敗：{details}")
    return reports
