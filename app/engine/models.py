"""Rule execution context and result records."""

from __future__ import annotations

from dataclasses import dataclass

from app.data.canonical_mapping import CanonicalIdentityMap
from app.data.context import DataContext
from app.data.normalizer import SystemErrorRecord


@dataclass(frozen=True)
class RuleContext:
    """Rule 唯一的執行入口，集中提供資料與外部設定。"""

    data: DataContext
    canonical_identity_map: CanonicalIdentityMap

    def __getitem__(self, source_id: str):
        return self.data.get(source_id)


@dataclass(frozen=True)
class FindingRecord:
    """單筆 Rule 內部異常結果，保留員工／眷屬粒度。"""

    rule_id: str
    employee_id: str
    employee_name: str
    dependent_id: str | None
    source_row_number: int | None


@dataclass(frozen=True)
class RuleRunResult:
    findings: tuple[FindingRecord, ...]
    system_errors: tuple[SystemErrorRecord, ...]
