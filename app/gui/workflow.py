"""GUI 使用的檢核工作流程協調器。

這一層只協調既有 Data Source、Validation、Rule Engine 與 Export，
不在 GUI 元件內直接實作任何 Rule 判斷。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from app.data.canonical_mapping import CanonicalMappingError, load_canonical_identity_map
from app.data.context import DataContext, DataContextError
from app.data.loader import LoadedSource, SourceLoadError, load_source
from app.data.normalizer import DS07ConfigurationError
from app.data.source_registry import SourceRegistryError, SourceSpec, load_source_registry
from app.data.validator import (
    SchemaValidationReport,
    format_data_quality_issue,
    validate_loaded_source,
)
from app.engine.dependency_checker import RuleDependencyError
from app.engine.rule_engine import EngineResult, run_enabled_rules
from app.engine.rule_loader import RuleRegistryError, load_rule_registry
from app.export.excel_exporter import ExportError, export_results


SOURCE_ORDER = ("DS01", "DS02", "DS03", "DS04", "DS05", "DS06", "DS07")


class WorkflowError(ValueError):
    """提供給 GUI 顯示的可理解工作流程錯誤。"""


@dataclass(frozen=True)
class ProgressUpdate:
    stage: str
    current: int
    total: int
    percent: int
    detail: str | None = None


@dataclass(frozen=True)
class WorkflowResult:
    engine_result: EngineResult
    uploaded_files: Mapping[str, Path]


ProgressListener = Callable[[ProgressUpdate], None]


def run_workflow(
    uploaded_files: Mapping[str, str | Path],
    *,
    project_root: str | Path,
    progress_listener: ProgressListener | None = None,
) -> WorkflowResult:
    """執行一次完整檢核，但不在此函式覆寫或輸出 Raw Data。"""

    root = Path(project_root)
    registry_path = root / "data" / "source_registry.yaml"
    rule_registry_path = root / "rules" / "registry.yaml"
    canonical_map_path = root / "data" / "health_insurance_identity_map.yaml"

    try:
        registry = load_source_registry(registry_path)
    except SourceRegistryError as exc:
        raise WorkflowError(str(exc)) from exc

    missing = [source_id for source_id in SOURCE_ORDER if not uploaded_files.get(source_id)]
    if missing:
        names = [registry[source_id].display_name for source_id in missing]
        raise WorkflowError("資料尚未完整：" + "、".join(names))

    loaded: dict[str, LoadedSource] = {}
    for source_id in SOURCE_ORDER:
        spec = registry[source_id]
        path = Path(uploaded_files[source_id])
        try:
            loaded[source_id] = load_source(source_id, path, spec)
        except SourceLoadError as exc:
            raise WorkflowError(f"{spec.display_name}：{exc}") from exc

    import_total = sum(len(source.frame) for source in loaded.values())
    import_current = 0
    for source_id in SOURCE_ORDER:
        import_current += len(loaded[source_id].frame)
        _report(progress_listener, "IMPORT", import_current, import_total, source_id)

    validate_total = import_total
    validate_current = 0
    for source_id in SOURCE_ORDER:
        report = validate_loaded_source(loaded[source_id])
        if not report.valid:
            raise WorkflowError(_format_validation_error(registry[source_id], report))
        validate_current += len(loaded[source_id].frame)
        _report(progress_listener, "VALIDATE", validate_current, validate_total, source_id)

    try:
        context = DataContext.from_loaded_sources(loaded)
        rule_configs = load_rule_registry(rule_registry_path)
        _report(progress_listener, "CONFIG", 1, 3, "source_registry")
        canonical_map = load_canonical_identity_map(canonical_map_path)
        _report(progress_listener, "CONFIG", 2, 3, "canonical_mapping")
        _report(progress_listener, "CONFIG", 3, 3, "rule_registry")
    except (CanonicalMappingError, DataContextError, RuleRegistryError) as exc:
        raise WorkflowError(str(exc)) from exc

    def engine_progress(stage: str, current: int, total: int, detail: str | None) -> None:
        _report(progress_listener, stage, current, total, detail)

    try:
        engine_result = run_enabled_rules(
            context,
            rule_configs,
            canonical_map,
            progress_callback=engine_progress,
        )
    except Exception as exc:
        if isinstance(
            exc,
            (DS07ConfigurationError, RuleDependencyError, RuleRegistryError, WorkflowError),
        ):
            raise WorkflowError(str(exc)) from exc
        raise WorkflowError(_friendly_engine_error(exc)) from exc

    return WorkflowResult(engine_result=engine_result, uploaded_files=dict(uploaded_files))


def export_workflow_result(
    result: WorkflowResult,
    output_path: str | Path,
    *,
    progress_listener: ProgressListener | None = None,
) -> Path:
    """輸出固定兩個工作表，並回報 EXPORT 階段進度。"""

    export_total = len(result.engine_result.context.get("DS01"))
    _report(progress_listener, "EXPORT", 0, export_total, None)
    try:
        output = export_results(
            output_path,
            result.engine_result.context,
            result.engine_result.aggregated,
        )
    except ExportError as exc:
        raise WorkflowError(str(exc)) from exc
    _report(progress_listener, "EXPORT", export_total, export_total, None)
    return output


def _report(
    listener: ProgressListener | None,
    stage: str,
    current: int,
    total: int,
    detail: str | None,
) -> None:
    if listener is None:
        return
    safe_total = max(1, total)
    safe_current = min(max(0, current), safe_total)
    listener(
        ProgressUpdate(
            stage=stage,
            current=safe_current,
            total=safe_total,
            percent=round(safe_current / safe_total * 100),
            detail=detail,
        )
    )


def _format_validation_error(spec: SourceSpec, report: SchemaValidationReport) -> str:
    parts: list[str] = [f"{spec.display_name}：資料格式錯誤"]
    if report.missing_fields:
        parts.append("缺少欄位：" + "、".join(report.missing_fields))
    if report.blocking_duplicate_fields:
        parts.append("欄位標題重複：" + "、".join(report.blocking_duplicate_fields))
    if report.invalid_identifier_rows:
        rows = "、".join(str(row[0]) for row in report.invalid_identifier_rows)
        parts.append(f"身分證字號格式錯誤（來源列號：{rows}）")
    if report.data_quality_errors:
        parts.append(
            "資料品質錯誤："
            + "；".join(format_data_quality_issue(issue) for issue in report.data_quality_errors)
        )
    return "；".join(parts)


def _friendly_engine_error(error: Exception) -> str:
    return "資料檢核無法完成，請確認輸入資料與設定檔。"
