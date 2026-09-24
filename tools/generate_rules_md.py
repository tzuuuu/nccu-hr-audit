"""由 Rule Registry 產生維護人員使用的 docs/RULES.md。"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Mapping

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.data.source_registry import SourceSpec, load_source_registry
from app.engine.rule_loader import RuleConfig, load_rule_registry


def _module_path(module: str) -> str:
    return module.replace(".", "/") + ".py"


def _enabled_label(enabled: bool) -> str:
    return "啟用" if enabled else "停用"


def render_rules_markdown(
    rules: Mapping[str, RuleConfig],
    sources: Mapping[str, SourceSpec],
) -> str:
    """依目前 Registry 內容產生 deterministic Markdown。"""

    lines = [
        "# Rule 對照文件",
        "",
        "> 本文件由 `rules/registry.yaml` 自動產生，請勿直接手動維護 Rule 清單。",
        "",
        "## Rule 總覽",
        "",
        "| ID | 異常名稱 | 使用資料 | 程式檔 | 狀態 | 版本 |",
        "|---|---|---|---|---|---|",
    ]
    for rule_id, config in rules.items():
        source_ids = "、".join(config.required_fields)
        program = _module_path(config.module)
        lines.append(
            f"| {rule_id} | {config.name} | {source_ids} | {program} | "
            f"{_enabled_label(config.enabled)} | {config.version} |"
        )

    lines.extend(["", "## Rule 詳細內容", ""])
    for rule_id, config in rules.items():
        lines.extend(
            [
                f"## {rule_id} {config.name}",
                "",
                config.description,
                "",
                "使用資料：",
                "",
            ]
        )
        for source_id, fields in config.required_fields.items():
            source = sources.get(source_id)
            display_name = source.display_name if source else source_id
            lines.append(f"- {source_id} {display_name}")
            lines.extend(f"  - {field}" for field in fields)
            lines.append("")

        if config.display_fields:
            lines.extend(["顯示欄位：", ""])
            for source_id, fields in config.display_fields.items():
                source = sources.get(source_id)
                display_name = source.display_name if source else source_id
                lines.append(f"- {source_id} {display_name}")
                lines.extend(f"  - {field}" for field in fields)
                lines.append("")

        lines.extend(
            [
                "程式：",
                f"`{_module_path(config.module)}`",
                "",
                "執行函式：",
                f"`{config.function}`",
                "",
                "狀態：",
                _enabled_label(config.enabled),
                "",
                "版本：",
                config.version,
                "",
            ]
        )
    return "\n".join(lines)


def generate_rules_document(
    *,
    rule_registry_path: str | Path,
    source_registry_path: str | Path,
    output_path: str | Path,
) -> Path:
    rules = load_rule_registry(rule_registry_path)
    sources = load_source_registry(source_registry_path)
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render_rules_markdown(rules, sources), encoding="utf-8")
    return output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rule-registry", default="rules/registry.yaml")
    parser.add_argument("--source-registry", default="data/source_registry.yaml")
    parser.add_argument("--output", default="docs/RULES.md")
    args = parser.parse_args()
    generate_rules_document(
        rule_registry_path=args.rule_registry,
        source_registry_path=args.source_registry,
        output_path=args.output,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
