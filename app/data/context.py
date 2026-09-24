"""DataContext：Rule 唯一允許使用的資料入口。"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

import pandas as pd

from .loader import LoadedSource
from .validator import (
    SchemaValidationReport,
    format_data_quality_issue,
    validate_loaded_source,
)


class DataContextError(ValueError):
    """DataContext 無法建立。"""


@dataclass(frozen=True)
class DataContext:
    """將已驗證資料與來源資訊封裝在單一介面後提供給 Rule。"""

    _sources: Mapping[str, pd.DataFrame]
    _loaded_sources: Mapping[str, LoadedSource]

    @classmethod
    def from_loaded_sources(cls, loaded_sources: Mapping[str, LoadedSource]) -> "DataContext":
        reports: list[SchemaValidationReport] = [
            validate_loaded_source(source) for source in loaded_sources.values()
        ]
        invalid = [report for report in reports if not report.valid]
        if invalid:
            detail_parts: list[str] = []
            for report in invalid:
                quality_details = "、".join(
                    format_data_quality_issue(issue)
                    for issue in report.data_quality_errors
                )
                detail_parts.append(
                    f"{report.source_id}: missing={report.missing_fields}, "
                    f"duplicate={report.blocking_duplicate_fields}, "
                    f"invalid_identifier_rows={report.invalid_identifier_rows}, "
                    f"data_quality_errors={quality_details}"
                )
            details = "; ".join(detail_parts)
            raise DataContextError(f"資料未通過 Schema Validation：{details}")

        sources = {source_id: loaded.frame for source_id, loaded in loaded_sources.items()}
        return cls(
            _sources=MappingProxyType(sources),
            _loaded_sources=MappingProxyType(dict(loaded_sources)),
        )

    def get(self, source_id: str) -> pd.DataFrame:
        """取得一個已驗證的 DataFrame。"""

        try:
            return self._sources[source_id]
        except KeyError as exc:
            raise DataContextError(f"DataContext 不存在 {source_id}。") from exc

    def loaded(self, source_id: str) -> LoadedSource:
        """取得來源檔案與列號等追溯資訊。"""

        try:
            return self._loaded_sources[source_id]
        except KeyError as exc:
            raise DataContextError(f"DataContext 不存在 {source_id}。") from exc

    def with_source_frame(self, source_id: str, frame: pd.DataFrame) -> "DataContext":
        """以衍生資料取代單一 DataContext 來源，不修改原始 LoadedSource。"""

        if source_id not in self._sources:
            raise DataContextError(f"DataContext 不存在 {source_id}。")
        sources = dict(self._sources)
        sources[source_id] = frame
        return DataContext(
            _sources=MappingProxyType(sources),
            _loaded_sources=self._loaded_sources,
        )

    @property
    def source_ids(self) -> tuple[str, ...]:
        return tuple(self._sources.keys())
