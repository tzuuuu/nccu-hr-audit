"""Raw Data 正規化，包含 DS07 驅動的 DS05 身份推導。"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Mapping, Any

import pandas as pd

from .context import DataContext
from .identity import InvalidIdentityError, normalize_identity


STANDARDIZED_IDENTITY_COLUMN = "__standardized_health_insurance_identity"


class DS07ConfigurationError(ValueError):
    """DS07 有效查找設定衝突或無法建立。"""


@dataclass(frozen=True)
class DS07Identity:
    """DS07 的有效身份與補助設定。"""

    code: str
    name: str
    subsidy_ratio: Decimal | None
    subsidy_cap: Decimal | None

    @property
    def label(self) -> str:
        return f"{self.code}{self.name}" if self.code and self.name else ""


@dataclass(frozen=True)
class SystemErrorRecord:
    """可輸出至「系統錯誤」工作表的單筆資料品質錯誤。"""

    data_source: str
    source_row_number: int | None
    employee_name: str | None
    employee_id: str | None
    original_identity: str | None
    reason: str


@dataclass(frozen=True)
class NormalizationResult:
    context: DataContext
    system_errors: tuple[SystemErrorRecord, ...]


def _clean(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    return str(value).strip()


def _decimal(value: Any) -> Decimal | None:
    cleaned = _clean(value).replace(",", "")
    if not cleaned:
        return None
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _active_ds07_maps(ds07: pd.DataFrame) -> tuple[dict[str, DS07Identity], dict[str, DS07Identity]]:
    """建立有效原類別與直接身份代號查找表。"""

    active = ds07.loc[ds07["正常使用"].map(_clean) == "1"]
    category_counts: Counter[str] = Counter()
    code_counts: Counter[str] = Counter()
    by_category: dict[str, DS07Identity] = {}
    by_code: dict[str, DS07Identity] = {}

    for _, row in active.iterrows():
        code = _clean(row["代號"])
        name = _clean(row["名稱"])
        original_category = _clean(row["原類別"])
        value = DS07Identity(
            code=code,
            name=name,
            subsidy_ratio=_decimal(row["補助比率"]),
            subsidy_cap=_decimal(row["補助上限"]),
        )
        if original_category:
            category_counts[original_category] += 1
            by_category[original_category] = value
        if code:
            code_counts[code] += 1
            by_code[code] = value

    duplicate_categories = sorted(key for key, count in category_counts.items() if count > 1)
    duplicate_codes = sorted(key for key, count in code_counts.items() if count > 1)
    if duplicate_categories or duplicate_codes:
        raise DS07ConfigurationError(
            "DS07 有效查找設定重複："
            f"原類別={duplicate_categories}，直接身份代號={duplicate_codes}"
        )
    return by_category, by_code


def _error_for_row(
    row: pd.Series,
    reason: str,
    primary_source_row_number: int | None = None,
) -> SystemErrorRecord:
    source_row = row.get("__source_row_number")
    return SystemErrorRecord(
        data_source="DS05",
        source_row_number=(
            primary_source_row_number
            if primary_source_row_number is not None
            else int(source_row) if source_row is not None and not pd.isna(source_row) else None
        ),
        employee_name=_clean(row.get("員工姓名")) or None,
        employee_id=_linkable_identity(row.get("員工身分證號")),
        original_identity=_clean(row.get("健保計費身份")) or None,
        reason=reason,
    )


def derive_ds05_identities(
    context: DataContext,
    disability_identity_map: Mapping[str, str],
) -> NormalizationResult:
    """依 DS07 與 Registry 提供的障礙等級對照推導 DS05 身份。

    DS05 原始欄位不會被覆寫。推導結果只會放入新的標準化欄位，並以
    DataContext 的衍生 frame 提供給後續 Rule。
    """

    ds05 = context.get("DS05")
    ds07 = context.get("DS07")
    ds02 = context.get("DS02")
    ds06 = context.get("DS06")
    category_map, direct_map = _active_ds07_maps(ds07)

    primary_row_by_employee: dict[str, int] = {}
    for _, ds01_row in context.get("DS01").iterrows():
        employee_id = _linkable_identity(ds01_row.get("身分證號"))
        source_row = ds01_row.get("__source_row_number")
        if employee_id is not None and employee_id not in primary_row_by_employee and source_row is not None:
            primary_row_by_employee[employee_id] = int(source_row)

    ds02_by_employee: dict[str, list[pd.Series]] = {}
    for _, ds02_row in ds02.iterrows():
        employee_id = _linkable_identity(ds02_row["身分證號"])
        if employee_id is not None:
            ds02_by_employee.setdefault(employee_id, []).append(ds02_row)

    ds06_by_amount: dict[Decimal, list[pd.Series]] = {}
    for _, ds06_row in ds06.iterrows():
        amount = _decimal(ds06_row["保額"])
        if amount is not None:
            ds06_by_amount.setdefault(amount, []).append(ds06_row)

    normalized = ds05.copy()
    derived_values: list[str] = []
    system_errors: list[SystemErrorRecord] = []

    for _, row in ds05.iterrows():
        source = _clean(row["資料來源"])
        original_identity = _clean(row["健保計費身份"])
        raw_employee_id = _clean(row.get("員工身分證號"))
        raw_dependent_id = _clean(row.get("眷屬身分證號"))
        if raw_employee_id == "#N/A" or raw_dependent_id == "#N/A":
            derived_values.append(original_identity)
            continue
        employee_id = _linkable_identity(raw_employee_id)
        if source != "眷一" or original_identity != "無此欄位":
            derived_values.append(original_identity)
            continue

        territory = _clean(row["地區補助"])
        disability = _clean(row["障礙等級"])
        mapping: DS07Identity | None = None
        reason: str | None = None

        if territory and disability:
            mapping, reason = _select_double_subsidy_identity(
                row=row,
                disability=disability,
                territory=territory,
                disability_identity_map=disability_identity_map,
                category_map=category_map,
                direct_map=direct_map,
                ds02_by_employee=ds02_by_employee,
                ds06_by_amount=ds06_by_amount,
            )
        elif territory:
            category = territory[0]
            mapping = category_map.get(category)
            if mapping is None:
                reason = f"DS07 查無地區補助原類別：{category}"
        elif not disability:
            mapping = direct_map.get("001")
            if mapping is None:
                reason = "DS07 缺少有效直接身份代號：001"
        else:
            direct_code = disability_identity_map.get(disability)
            if direct_code is None:
                reason = f"查無障礙等級對照設定：{disability}"
            else:
                mapping = direct_map.get(_clean(direct_code))
                if mapping is None:
                    reason = f"DS07 缺少有效直接身份代號：{direct_code}"

        derived = mapping.label if mapping else ""
        if not derived:
            derived_values.append("")
            system_errors.append(
                _error_for_row(
                    row,
                    reason or "無法推導健保計費身份",
                    primary_row_by_employee.get(employee_id),
                )
            )
        else:
            derived_values.append(derived)

    normalized[STANDARDIZED_IDENTITY_COLUMN] = derived_values
    return NormalizationResult(
        context=context.with_source_frame("DS05", normalized),
        system_errors=tuple(system_errors),
    )


def _select_double_subsidy_identity(
    *,
    row: pd.Series,
    disability: str,
    territory: str,
    disability_identity_map: Mapping[str, str],
    category_map: Mapping[str, DS07Identity],
    direct_map: Mapping[str, DS07Identity],
    ds02_by_employee: Mapping[str, list[pd.Series]],
    ds06_by_amount: Mapping[Decimal, list[pd.Series]],
) -> tuple[DS07Identity | None, str | None]:
    """在同時存在地區與障礙條件時，選擇補助後自付額較低的身份。"""

    territory_mapping = category_map.get(territory[0])
    if territory_mapping is None:
        return None, f"DS07 查無地區補助原類別：{territory[0]}"

    direct_code = disability_identity_map.get(disability)
    if direct_code is None:
        return None, f"查無障礙等級對照設定：{disability}"
    disability_mapping = direct_map.get(_clean(direct_code))
    if disability_mapping is None:
        return None, f"DS07 缺少有效直接身份代號：{direct_code}"

    employee_id = _linkable_identity(row.get("員工身分證號"))
    if employee_id is None:
        return None, "員工身分證號不可關聯"
    employee_rows = ds02_by_employee.get(employee_id, [])
    if len(employee_rows) != 1:
        return None, f"DS02 以員工身分證號查得 {len(employee_rows)} 筆資料，無法取得唯一投保金額"

    baseline = _decimal(employee_rows[0].get("投保金額/平均保險費"))
    if baseline is None:
        return None, "DS02 投保金額/平均保險費不是有效數值"

    rate_rows = ds06_by_amount.get(baseline, [])
    if len(rate_rows) != 1:
        return None, f"DS06 以保額 {baseline} 查得 {len(rate_rows)} 筆資料，無法取得唯一健保自付"

    self_pay = _decimal(rate_rows[0].get("健保自付"))
    if self_pay is None:
        return None, "DS06 健保自付不是有效數值"

    candidates: list[tuple[Decimal, DS07Identity]] = []
    for candidate in (territory_mapping, disability_mapping):
        subsidy = _calculate_subsidy(self_pay, candidate)
        if subsidy is None:
            return None, f"DS07 身份 {candidate.label} 的補助比率/補助上限不是有效數值"
        candidates.append((self_pay - subsidy, candidate))

    candidates.sort(key=lambda item: item[0])
    if candidates[0][0] == candidates[1][0]:
        return None, (
            "地區補助與障礙等級的補助後健保自付額相同，"
            f"無法唯一選擇：{candidates[0][1].label}、{candidates[1][1].label}"
        )
    return candidates[0][1], None


def _calculate_subsidy(baseline: Decimal, identity: DS07Identity) -> Decimal | None:
    """依規格計算補助；補助比率大於 0 時優先使用比率，否則使用上限。"""

    if identity.subsidy_ratio is None or identity.subsidy_cap is None:
        return None
    if identity.subsidy_ratio > 0:
        return baseline * identity.subsidy_ratio
    return identity.subsidy_cap


def _linkable_identity(value: Any) -> str | None:
    try:
        return normalize_identity(value)
    except InvalidIdentityError:
        return None
