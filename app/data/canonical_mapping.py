"""健保計費身份的外部 canonical 對照層。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class CanonicalMappingError(ValueError):
    """canonical 對照表不存在、格式錯誤或設定衝突。"""


@dataclass(frozen=True)
class IdentityMapping:
    canonical: str
    ds05_aliases: tuple[str, ...]
    ds02_aliases: tuple[str, ...]


@dataclass(frozen=True)
class CanonicalIdentityMap:
    identities: tuple[IdentityMapping, ...]
    _ds05_lookup: dict[str, str]
    _ds02_lookup: dict[str, str]

    def resolve_ds05(self, raw_value: Any) -> str | None:
        """將 DS05 原始或推導身份轉為 canonical。"""

        value = _clean(raw_value)
        return self._ds05_lookup.get(value) if value else None

    def resolve_ds02(self, raw_value: Any) -> str | None:
        """將 DS02 原始計費註記轉為 canonical。"""

        value = _clean(raw_value)
        return self._ds02_lookup.get(value) if value else None


def _clean(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _parse_mapping_text(text: str) -> dict[str, Any]:
    try:
        import yaml  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise CanonicalMappingError(
                "需要安裝 PyYAML，或提供可由 JSON 解析的 canonical 對照表。"
            ) from exc
    else:
        parsed = yaml.safe_load(text)

    if not isinstance(parsed, dict):
        raise CanonicalMappingError("canonical 對照表必須是物件格式。")
    return parsed


def load_canonical_identity_map(path: str | Path) -> CanonicalIdentityMap:
    """載入並驗證外部 canonical identity mapping。"""

    mapping_path = Path(path)
    if not mapping_path.is_file():
        raise CanonicalMappingError(f"找不到 canonical 對照表：{mapping_path}")

    try:
        raw = _parse_mapping_text(mapping_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CanonicalMappingError(f"無法讀取 canonical 對照表：{mapping_path}") from exc

    raw_identities = raw.get("identities")
    if not isinstance(raw_identities, list):
        raise CanonicalMappingError("canonical 對照表必須包含 identities 清單。")

    identities: list[IdentityMapping] = []
    ds05_lookup: dict[str, str] = {}
    ds02_lookup: dict[str, str] = {}

    for index, raw_identity in enumerate(raw_identities, start=1):
        if not isinstance(raw_identity, dict):
            raise CanonicalMappingError(f"第 {index} 筆 identity 設定必須是物件。")

        canonical = _clean(raw_identity.get("canonical"))
        ds05_aliases = _aliases(raw_identity.get("ds05_aliases"), index, "ds05_aliases")
        ds02_aliases = _aliases(raw_identity.get("ds02_aliases"), index, "ds02_aliases")
        if not canonical:
            raise CanonicalMappingError(f"第 {index} 筆 identity 缺少 canonical。")

        identity = IdentityMapping(canonical, ds05_aliases, ds02_aliases)
        identities.append(identity)
        _register_aliases(ds05_lookup, ds05_aliases, canonical, "DS05")
        _register_aliases(ds02_lookup, ds02_aliases, canonical, "DS02")

    return CanonicalIdentityMap(tuple(identities), ds05_lookup, ds02_lookup)


def _aliases(value: Any, index: int, field: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise CanonicalMappingError(f"第 {index} 筆 identity 的 {field} 必須是清單。")
    aliases = tuple(_clean(item) for item in value)
    if any(not alias for alias in aliases):
        raise CanonicalMappingError(f"第 {index} 筆 identity 的 {field} 不得包含空白值。")
    if len(set(aliases)) != len(aliases):
        raise CanonicalMappingError(f"第 {index} 筆 identity 的 {field} 不得重複。")
    return aliases


def _register_aliases(
    lookup: dict[str, str], aliases: tuple[str, ...], canonical: str, source_name: str
) -> None:
    for alias in aliases:
        previous = lookup.get(alias)
        if previous is not None and previous != canonical:
            raise CanonicalMappingError(
                f"{source_name} 原始身份值 {alias!r} 同時對應多個 canonical。"
            )
        lookup[alias] = canonical
