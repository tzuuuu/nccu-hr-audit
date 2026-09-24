"""Rule Registry 讀取與 Function-based Rule 動態載入。"""

from __future__ import annotations

import importlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping


class RuleRegistryError(ValueError):
    """Rule Registry 不存在、格式錯誤或規則無法載入。"""


@dataclass(frozen=True)
class RuleConfig:
    rule_id: str
    name: str
    module: str
    function: str
    required_fields: Mapping[str, tuple[str, ...]]
    derivation: Mapping[str, Any]
    enabled: bool
    version: str
    description: str = ""
    display_fields: Mapping[str, tuple[str, ...]] = field(default_factory=dict)


def _parse_text(text: str) -> dict[str, Any]:
    try:
        import yaml  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise RuleRegistryError(
                "需要安裝 PyYAML，或提供可由 JSON 解析的 Rule Registry。"
            ) from exc
    else:
        parsed = yaml.safe_load(text)
    if not isinstance(parsed, dict):
        raise RuleRegistryError("rules/registry.yaml 必須是物件格式。")
    return parsed


def load_rule_registry(path: str | Path) -> dict[str, RuleConfig]:
    registry_path = Path(path)
    if not registry_path.is_file():
        raise RuleRegistryError(f"找不到 Rule Registry：{registry_path}")
    try:
        raw_registry = _parse_text(registry_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RuleRegistryError(f"無法讀取 Rule Registry：{registry_path}") from exc

    configs: dict[str, RuleConfig] = {}
    for rule_id, raw_config in raw_registry.items():
        if not isinstance(rule_id, str) or not rule_id.strip():
            raise RuleRegistryError("Rule ID 不得為空白。")
        if not isinstance(raw_config, dict):
            raise RuleRegistryError(f"{rule_id} 的 Registry 設定必須是物件。")
        try:
            name = str(raw_config["name"]).strip()
            module = str(raw_config["module"]).strip()
            function = str(raw_config["function"]).strip()
            enabled = bool(raw_config["enabled"])
            version = str(raw_config["version"]).strip()
            description = str(raw_config.get("description", "")).strip()
            raw_required = raw_config["required_fields"]
            raw_display = raw_config.get("display_fields", {})
        except (KeyError, TypeError, ValueError) as exc:
            raise RuleRegistryError(f"{rule_id} 的 Registry 設定不完整。") from exc

        if not name or not module or not function or not version:
            raise RuleRegistryError(f"{rule_id} 的基本設定不得為空白。")
        if not isinstance(raw_required, dict):
            raise RuleRegistryError(f"{rule_id}.required_fields 必須是物件。")
        if not isinstance(raw_display, dict):
            raise RuleRegistryError(f"{rule_id}.display_fields 必須是物件。")

        required_fields: dict[str, tuple[str, ...]] = {}
        for source_id, fields in raw_required.items():
            if not isinstance(fields, list):
                raise RuleRegistryError(
                    f"{rule_id}.required_fields.{source_id} 必須是清單。"
                )
            normalized_fields = tuple(str(field).strip() for field in fields)
            if any(not field for field in normalized_fields):
                raise RuleRegistryError(
                    f"{rule_id}.required_fields.{source_id} 不得包含空白欄位。"
                )
            if len(set(normalized_fields)) != len(normalized_fields):
                raise RuleRegistryError(
                    f"{rule_id}.required_fields.{source_id} 不得重複。"
                )
            required_fields[str(source_id)] = normalized_fields

        display_fields: dict[str, tuple[str, ...]] = {}
        for source_id, fields in raw_display.items():
            if not isinstance(fields, list):
                raise RuleRegistryError(
                    f"{rule_id}.display_fields.{source_id} 必須是清單。"
                )
            normalized_fields = tuple(str(field).strip() for field in fields)
            if any(not field for field in normalized_fields):
                raise RuleRegistryError(
                    f"{rule_id}.display_fields.{source_id} 不得包含空白欄位。"
                )
            if len(set(normalized_fields)) != len(normalized_fields):
                raise RuleRegistryError(
                    f"{rule_id}.display_fields.{source_id} 不得重複。"
                )
            display_fields[str(source_id)] = normalized_fields

        derivation = raw_config.get("derivation", {})
        if not isinstance(derivation, dict):
            raise RuleRegistryError(f"{rule_id}.derivation 必須是物件。")

        configs[rule_id] = RuleConfig(
            rule_id=rule_id,
            name=name,
            module=module,
            function=function,
            required_fields=required_fields,
            derivation=derivation,
            enabled=enabled,
            version=version,
            description=description,
            display_fields=display_fields,
        )

    if not configs:
        raise RuleRegistryError("rules/registry.yaml 不得是空設定。")
    return configs


def load_rule_callable(config: RuleConfig) -> Callable[..., Any]:
    """依 Registry 載入規則函式，不在 Engine 內硬編碼 import。"""

    try:
        module = importlib.import_module(config.module)
        rule_function = getattr(module, config.function)
    except (ImportError, AttributeError) as exc:
        raise RuleRegistryError(
            f"無法載入 {config.rule_id}：{config.module}.{config.function}"
        ) from exc
    if not callable(rule_function):
        raise RuleRegistryError(f"{config.rule_id} 的執行項目不是函式。")
    return rule_function
