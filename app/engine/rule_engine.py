"""依外部 Rule Registry 執行正規化、規則與結果彙整。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping

from app.data.canonical_mapping import CanonicalIdentityMap
from app.data.context import DataContext
from app.data.normalizer import NormalizationResult, derive_ds05_identities

from .dependency_checker import ensure_rule_dependencies
from .models import RuleContext, RuleRunResult
from .result_aggregator import AggregatedResult, aggregate_results
from .rule_loader import RuleConfig, load_rule_callable


@dataclass(frozen=True)
class EngineResult:
    context: DataContext
    rule_results: Mapping[str, RuleRunResult]
    aggregated: AggregatedResult


ProgressCallback = Callable[[str, int, int, str | None], None]


def run_enabled_rules(
    context: DataContext,
    rule_configs: Mapping[str, RuleConfig],
    canonical_identity_map: CanonicalIdentityMap,
    progress_callback: ProgressCallback | None = None,
) -> EngineResult:
    """先依 Registry 正規化，再動態載入並執行所有啟用 Rule。"""

    ensure_rule_dependencies(context, rule_configs)
    normalize_total = max(1, len(context.get("DS05")))
    _report(progress_callback, "NORMALIZE", 0, normalize_total, None)
    normalization = _normalize(context, rule_configs)
    _report(progress_callback, "NORMALIZE", normalize_total, normalize_total, None)

    rule_results: dict[str, RuleRunResult] = {}
    enabled_configs = tuple(
        (rule_id, config) for rule_id, config in rule_configs.items() if config.enabled
    )
    rule_row_count = max(1, len(context.get("DS01")))
    rule_total = max(1, rule_row_count * len(enabled_configs))
    _report(progress_callback, "RULE", 0, rule_total, None)
    rule_current = 0
    for rule_id, config in enabled_configs:
        rule_context = RuleContext(normalization.context, canonical_identity_map)
        rule_results[rule_id] = load_rule_callable(config)(rule_context)
        rule_current += rule_row_count
        _report(progress_callback, "RULE", rule_current, rule_total, rule_id)

    aggregate_total = sum(
        len(result.findings) + len(result.system_errors)
        for result in rule_results.values()
    ) + len(normalization.system_errors)
    aggregate_total = max(1, aggregate_total)
    _report(progress_callback, "AGGREGATE", 0, aggregate_total, None)
    aggregated = aggregate_results(
        rule_results,
        rule_configs,
        additional_system_errors=normalization.system_errors,
    )
    _report(progress_callback, "AGGREGATE", aggregate_total, aggregate_total, None)
    return EngineResult(normalization.context, rule_results, aggregated)


def _report(
    progress_callback: ProgressCallback | None,
    stage: str,
    current: int,
    total: int,
    detail: str | None,
) -> None:
    if progress_callback is not None:
        progress_callback(stage, current, total, detail)


def _normalize(
    context: DataContext,
    rule_configs: Mapping[str, RuleConfig],
) -> NormalizationResult:
    r001 = rule_configs.get("R001")
    if r001 is None:
        return NormalizationResult(context, ())
    identity_map = r001.derivation.get("disability_identity_map", {})
    if not isinstance(identity_map, dict):
        raise ValueError("R001.derivation.disability_identity_map 必須是物件。")
    return derive_ds05_identities(context, identity_map)
