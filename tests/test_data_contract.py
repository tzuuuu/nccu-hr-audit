import csv
from pathlib import Path
import json
from shutil import copy2
from tempfile import TemporaryDirectory
from types import MappingProxyType
import unittest

import pandas as pd
from openpyxl import load_workbook

from app.data.context import DataContext
from app.data.canonical_mapping import (
    CanonicalMappingError,
    CanonicalIdentityMap,
    load_canonical_identity_map,
)
from app.data.identity import InvalidIdentityError, normalize_identity
from app.data.loader import LoadedSource, SourceLoadError, load_source
from app.data.normalizer import (
    STANDARDIZED_IDENTITY_COLUMN,
    derive_ds05_identities,
)
from app.data.source_registry import load_source_registry
from app.data.validator import validate_loaded_source
from app.engine.dependency_checker import (
    RuleDependencyError,
    check_rule_dependency,
    ensure_rule_dependencies,
)
from app.engine.models import RuleContext
from app.engine.result_aggregator import AggregatedResult, EmployeeSummary
from app.engine.rule_engine import run_enabled_rules
from app.engine.rule_loader import RuleConfig, load_rule_callable, load_rule_registry
from app.export.excel_exporter import export_results
from app.gui.workflow import run_workflow
from rules.R001 import run as run_r001
from rules.R002 import run as run_r002
from rules.R003 import run as run_r003


ROOT = Path(__file__).resolve().parents[1]
RAW_DATA = ROOT / "Raw Data"
REGISTRY = ROOT / "data" / "source_registry.yaml"
CANONICAL_MAP = ROOT / "data" / "health_insurance_identity_map.yaml"
RULE_REGISTRY = ROOT / "rules" / "registry.yaml"


SOURCE_FILES = {
    "DS01": RAW_DATA / "11506_(專任)保費比對_測試資料.xlsx",
    "DS02": RAW_DATA / "11506_0_健保帳單測試資料.xlsx",
    "DS03": RAW_DATA / "04000043W-11506勞保名冊-1150722 測試資料.xlsx",
    "DS04": RAW_DATA / "11506_員工保險樣態_-_測試資料.xlsx",
    "DS05": RAW_DATA / "11506_眷屬健保樣態_-_測試資料.xlsx",
    "DS06": RAW_DATA / "勞健保費率維護_1150826.xlsx",
    "DS07": RAW_DATA / "眷一眷二健保減免身分對照.xlsx",
}

ALTERNATIVE_SOURCE_FILES = {
    **SOURCE_FILES,
    "DS02": RAW_DATA / "11506_0-健保帳單測試資料1151007.csv",
    "DS03": RAW_DATA / "04000043W-11506勞保名冊-1150722-測試資料1151007.xls",
}


class DataContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = load_source_registry(REGISTRY)

    def test_registry_contains_seven_sources(self) -> None:
        self.assertEqual(set(self.registry), set(SOURCE_FILES))
        self.assertEqual(self.registry["DS03"].header_rows, (4, 5))
        self.assertEqual(self.registry["DS03"].data_start_row, 6)
        self.assertEqual(self.registry["DS07"].header_rows, (2,))
        self.assertIn("健保自付", self.registry["DS06"].required_fields)
        self.assertIn("補助比率", self.registry["DS07"].required_fields)
        self.assertIn("補助上限", self.registry["DS07"].required_fields)
        self.assertEqual(self.registry["DS01"].identifier_fields, ("身分證號",))
        self.assertEqual(
            self.registry["DS05"].identifier_fields,
            ("員工身分證號", "眷屬身分證號"),
        )
        self.assertEqual(self.registry["DS02"].file_extensions, (".xlsx", ".csv"))
        self.assertEqual(self.registry["DS02"].csv_row_width_policy, "trailing_summary")
        self.assertEqual(self.registry["DS02"].csv_trailing_summary_rows, 2)
        self.assertEqual(self.registry["DS02"].csv_trailing_summary_extra_columns, 5)
        self.assertEqual(self.registry["DS03"].file_extensions, (".xlsx", ".xls"))

    def test_health_insurance_bill_csv_loads_with_cp950_encoding(self) -> None:
        loaded = load_source(
            "DS02",
            ALTERNATIVE_SOURCE_FILES["DS02"],
            self.registry["DS02"],
        )

        self.assertEqual(loaded.sheet_name, "(CSV)")
        self.assertEqual(len(loaded.frame), 1939)
        self.assertEqual(loaded.frame["__source_row_number"].iloc[0], 2)
        self.assertIn("計費註記", loaded.columns)
        self.assertTrue(validate_loaded_source(loaded).valid)

    def test_health_insurance_bill_csv_accepts_trailing_summary_rows_with_extra_columns(self) -> None:
        headers = [
            "計費年月",
            "單位代號",
            "序號",
            "投保金額/平均保險費",
            "身分證號",
            "出生日期",
            "身分別",
            "異動別",
            "計費註記",
            "本月保費(自付)",
            "本月保費(單位負擔)",
            "本月保費(合計)",
            "追溯異動",
            "起始年月",
            "計費年月",
            "追溯更調保費(自付)",
            "追溯更調保費(單位負擔)",
            "追溯更調保費(合計)",
            "自付保費合計",
            "被保險人長姓名註記",
            "被保險人姓名",
            "眷屬長姓名註記",
            "眷屬姓名",
        ]
        regular_row = ["11508", "00000000", "1", "45800", "A123456789", "70/01/01", "2", "", "", "1", "2", "3", "", "", "", "", "", "", "1", "", "測試員", "", ""]
        summary_rows = [
            ["", "", "", "", "", "", "統計", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "統計欄1", "統計欄2", "統計欄3", "統計欄4", "統計欄5"],
            ["", "", "", "", "", "", "2698070", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "", "統計欄1", "統計欄2", "統計欄3", "統計欄4", "統計欄5"],
        ]

        with TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "ds02-ragged.csv"
            with csv_path.open("w", encoding="cp950", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(headers)
                writer.writerow(regular_row)
                writer.writerows(summary_rows)

            loaded = load_source("DS02", csv_path, self.registry["DS02"])

        self.assertEqual(len(loaded.frame), 3)
        self.assertEqual(len(loaded.raw_headers), 23)
        self.assertEqual(tuple(loaded.frame["身分別"]), ("2", "統計", "2698070"))
        self.assertTrue(validate_loaded_source(loaded).valid)

    def test_health_insurance_bill_csv_rejects_extra_columns_before_trailing_summary_rows(self) -> None:
        headers = ["身分證號", "身分別", "計費註記"]
        regular_row = ["A123456789", "2", ""]
        invalid_row = ["B123456789", "2", "", "不應出現"]
        summary_rows = [
            ["", "統計", "", "", "", ""],
            ["", "統計", "", "", "", ""],
        ]

        with TemporaryDirectory() as temp_dir:
            csv_path = Path(temp_dir) / "ds02-invalid-width.csv"
            with csv_path.open("w", encoding="cp950", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(headers)
                writer.writerow(regular_row)
                writer.writerow(invalid_row)
                writer.writerows(summary_rows)

            with self.assertRaises(SourceLoadError):
                load_source("DS02", csv_path, self.registry["DS02"])

    def test_labor_insurance_bill_xls_loads_with_excel_97_2003_engine(self) -> None:
        loaded = load_source(
            "DS03",
            ALTERNATIVE_SOURCE_FILES["DS03"],
            self.registry["DS03"],
        )

        self.assertEqual(len(loaded.frame), 1428)
        self.assertEqual(loaded.frame["__source_row_number"].iloc[0], 6)
        self.assertIn("保費_個人負擔", loaded.columns)
        self.assertTrue(validate_loaded_source(loaded).valid)

    def test_identifier_fields_accept_lowercase_and_extended_alphanumeric_values(self) -> None:
        spec = self.registry["DS01"]
        frame = pd.DataFrame(
            [
                {
                    "__source_row_number": 8,
                    "身分證號": "ab12345678",
                    "姓名": "測試員工",
                    "健自比對結果": "",
                    "健雇比對結果": "",
                }
            ]
        )
        loaded = LoadedSource(
            spec=spec,
            path=Path("invalid.xlsx"),
            sheet_name="Sheet1",
            raw_headers=spec.required_fields,
            columns=tuple(frame.columns),
            frame=frame,
        )

        report = validate_loaded_source(loaded)

        self.assertTrue(report.valid)
        self.assertEqual(report.invalid_identifier_rows, ())

    def test_identifier_fields_reject_special_characters(self) -> None:
        spec = self.registry["DS01"]
        frame = pd.DataFrame(
            [
                {
                    "__source_row_number": 8,
                    "身分證號": "AB-1234567",
                    "姓名": "測試員工",
                    "健自比對結果": "",
                    "健雇比對結果": "",
                }
            ]
        )
        loaded = LoadedSource(
            spec=spec,
            path=Path("invalid.xlsx"),
            sheet_name="Sheet1",
            raw_headers=spec.required_fields,
            columns=tuple(frame.columns),
            frame=frame,
        )

        report = validate_loaded_source(loaded)

        self.assertFalse(report.valid)
        self.assertEqual(
            report.invalid_identifier_rows,
            ((8, "身分證號", "AB-1234567"),),
        )

    def test_valid_identifier_passes_schema_validation(self) -> None:
        spec = self.registry["DS01"]
        frame = pd.DataFrame(
            [
                {
                    "__source_row_number": 8,
                    "身分證號": "A123456789",
                    "姓名": "測試員工",
                    "健自比對結果": "",
                    "健雇比對結果": "",
                }
            ]
        )
        loaded = LoadedSource(
            spec=spec,
            path=Path("valid.xlsx"),
            sheet_name="Sheet1",
            raw_headers=spec.required_fields,
            columns=tuple(frame.columns),
            frame=frame,
        )

        report = validate_loaded_source(loaded)

        self.assertTrue(report.valid)
        self.assertEqual(report.invalid_identifier_rows, ())

    def test_rule_dependency_check_reports_missing_fields_before_rule_execution(self) -> None:
        context = DataContext(
            _sources=MappingProxyType(
                {"DS01": pd.DataFrame({"身分證號": ["A123456789"]})}
            ),
            _loaded_sources=MappingProxyType({}),
        )
        config = RuleConfig(
            rule_id="TEST",
            name="測試規則",
            module="rules.R001",
            function="run",
            required_fields={"DS01": ("身分證號", "姓名")},
            derivation={},
            enabled=True,
            version="1.0",
        )

        report = check_rule_dependency(context, config)

        self.assertFalse(report.valid)
        self.assertEqual(report.missing_sources, ())
        self.assertEqual(report.missing_fields, {"DS01": ("姓名",)})
        with self.assertRaises(RuleDependencyError):
            ensure_rule_dependencies(context, {"TEST": config})

    def test_rule_dependency_check_reports_missing_source(self) -> None:
        context = DataContext(
            _sources=MappingProxyType({}),
            _loaded_sources=MappingProxyType({}),
        )
        config = RuleConfig(
            rule_id="TEST",
            name="測試規則",
            module="rules.R001",
            function="run",
            required_fields={"DS99": ("欄位",)},
            derivation={},
            enabled=True,
            version="1.0",
        )

        report = check_rule_dependency(context, config)

        self.assertFalse(report.valid)
        self.assertEqual(report.missing_sources, ("DS99",))
        self.assertEqual(report.missing_fields, {})

    def test_rule_dependency_check_resolves_duplicate_field_instance(self) -> None:
        loaded = load_source("DS02", SOURCE_FILES["DS02"], self.registry["DS02"])
        context = DataContext.from_loaded_sources({"DS02": loaded})
        config = RuleConfig(
            rule_id="TEST",
            name="測試規則",
            module="rules.R001",
            function="run",
            required_fields={"DS02": ("計費年月-2",)},
            derivation={},
            enabled=True,
            version="1.0",
        )

        report = check_rule_dependency(context, config)

        self.assertTrue(report.valid)
        self.assertEqual(report.missing_fields, {})
        self.assertEqual(report.ambiguous_fields, {})
        self.assertEqual(loaded.resolve_field_reference("計費年月-2"), "計費年月__2")

    def test_rule_dependency_check_rejects_unqualified_duplicate_field(self) -> None:
        loaded = load_source("DS02", SOURCE_FILES["DS02"], self.registry["DS02"])
        context = DataContext.from_loaded_sources({"DS02": loaded})
        config = RuleConfig(
            rule_id="TEST",
            name="測試規則",
            module="rules.R001",
            function="run",
            required_fields={"DS02": ("計費年月",)},
            derivation={},
            enabled=True,
            version="1.0",
        )

        report = check_rule_dependency(context, config)

        self.assertFalse(report.valid)
        self.assertEqual(report.missing_fields, {})
        self.assertEqual(report.ambiguous_fields, {"DS02": ("計費年月",)})
        with self.assertRaises(RuleDependencyError) as raised:
            ensure_rule_dependencies(context, {"TEST": config})
        self.assertIn("ambiguous_fields={'DS02': ('計費年月',)}", str(raised.exception))

    def test_rule_dependency_check_reports_unknown_duplicate_instance(self) -> None:
        loaded = load_source("DS02", SOURCE_FILES["DS02"], self.registry["DS02"])
        context = DataContext.from_loaded_sources({"DS02": loaded})
        config = RuleConfig(
            rule_id="TEST",
            name="測試規則",
            module="rules.R001",
            function="run",
            required_fields={"DS02": ("計費年月-3",)},
            derivation={},
            enabled=True,
            version="1.0",
        )

        report = check_rule_dependency(context, config)

        self.assertFalse(report.valid)
        self.assertEqual(report.missing_fields, {"DS02": ("計費年月-3",)})
        self.assertEqual(report.ambiguous_fields, {})

    def test_rule_registry_loads_r001_dynamically(self) -> None:
        rule_registry = load_rule_registry(RULE_REGISTRY)
        config = rule_registry["R001"]
        self.assertTrue(config.enabled)
        self.assertEqual(config.required_fields["DS06"], ("保額", "健保自付"))
        self.assertEqual(config.derivation["disability_identity_map"]["1輕度"], "006")
        self.assertIs(load_rule_callable(config), run_r001)

    def test_all_current_raw_data_sources_load_and_validate(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }

        reports = {source_id: validate_loaded_source(source) for source_id, source in loaded.items()}
        self.assertTrue(all(report.valid for report in reports.values()), reports)
        self.assertEqual(loaded["DS01"].frame.shape[0], 1428)
        self.assertEqual(loaded["DS02"].frame.shape[0], 1939)
        self.assertEqual(loaded["DS03"].frame.shape[0], 1428)
        self.assertEqual(loaded["DS04"].frame.shape[0], 2292)
        self.assertEqual(loaded["DS05"].frame.shape[0], 1378)
        self.assertEqual(loaded["DS06"].frame.shape[0], 82)
        self.assertEqual(loaded["DS07"].frame.shape[0], 24)
        for field in (
            "勞自比對結果",
            "健自比對結果",
            "健雇比對結果",
            "退雇比對結果",
            "退自比對結果",
        ):
            self.assertIn(field, loaded["DS01"].columns)
        ds02_month_mappings = [
            mapping
            for mapping in loaded["DS02"].header_mappings
            if mapping.original_name == "計費年月"
        ]
        self.assertEqual(
            [
                (
                    mapping.source_column_number,
                    mapping.field_reference,
                    mapping.internal_name,
                )
                for mapping in ds02_month_mappings
            ],
            [
                (1, "計費年月-1", "計費年月"),
                (15, "計費年月-2", "計費年月__2"),
            ],
        )

    def test_workflow_accepts_csv_and_excel_97_2003_inputs(self) -> None:
        result = run_workflow(ALTERNATIVE_SOURCE_FILES, project_root=ROOT)

        rule_results = result.engine_result.rule_results
        self.assertEqual(
            {finding.employee_name for finding in rule_results["R001"].findings},
            {"朱灣", "日坡", "丹坡", "雲川", "丹岩"},
        )
        self.assertEqual(
            len({finding.employee_name for finding in rule_results["R002"].findings}),
            35,
        )
        self.assertEqual(
            {finding.employee_name for finding in rule_results["R003"].findings},
            {"石曦", "原森"},
        )

    def test_real_raw_data_accepts_extended_case_insensitive_identity_formats(self) -> None:
        baseline = run_workflow(
            {source_id: path for source_id, path in SOURCE_FILES.items()},
            project_root=ROOT,
        )
        baseline_aggregated = baseline.engine_result.aggregated
        self.assertTrue(baseline_aggregated.employee_summaries)
        selected_identity = baseline_aggregated.employee_summaries[0].employee_id

        for replacement in ("aB12345678", "pass9x"):
            with self.subTest(replacement=replacement), TemporaryDirectory() as directory:
                uploaded_files: dict[str, Path] = {}
                changed_sources = 0
                for source_id, source_path in SOURCE_FILES.items():
                    target_path = Path(directory) / source_path.name
                    copy2(source_path, target_path)
                    workbook = load_workbook(target_path)
                    changed = False
                    for worksheet in workbook.worksheets:
                        for row in worksheet.iter_rows():
                            for cell in row:
                                try:
                                    normalized = normalize_identity(cell.value)
                                except InvalidIdentityError:
                                    continue
                                if normalized == selected_identity:
                                    cell.value = replacement
                                    changed = True
                    workbook.save(target_path)
                    workbook.close()
                    uploaded_files[source_id] = target_path
                    changed_sources += int(changed)

                self.assertGreaterEqual(changed_sources, 2)
                result = run_workflow(uploaded_files, project_root=ROOT)
                aggregated = result.engine_result.aggregated
                expected_identity = normalize_identity(replacement)
                expected_summary = {
                    (
                        summary.rule_id,
                        expected_identity if summary.employee_id == selected_identity else summary.employee_id,
                        summary.employee_name,
                        summary.case_names,
                    )
                    for summary in baseline_aggregated.employee_summaries
                }
                actual_summary = {
                    (summary.rule_id, summary.employee_id, summary.employee_name, summary.case_names)
                    for summary in aggregated.employee_summaries
                }

                self.assertEqual(actual_summary, expected_summary)
                self.assertEqual(
                    len(aggregated.findings),
                    len(baseline_aggregated.findings),
                )
                self.assertEqual(
                    len(aggregated.system_errors),
                    len(baseline_aggregated.system_errors),
                )

    def test_ds03_flattens_two_level_headers(self) -> None:
        loaded = load_source("DS03", SOURCE_FILES["DS03"], self.registry["DS03"])
        self.assertIn("保費_個人負擔", loaded.columns)
        self.assertIn("保費_單位負擔", loaded.columns)
        self.assertEqual(loaded.frame["__source_row_number"].iloc[0], 6)

    def test_ds07_keeps_codes_as_text(self) -> None:
        loaded = load_source("DS07", SOURCE_FILES["DS07"], self.registry["DS07"])
        self.assertEqual(loaded.frame["代號"].iloc[0], "001")
        self.assertEqual(loaded.frame["__source_row_number"].iloc[0], 3)

    def test_loader_assigns_unique_internal_names_and_keeps_header_mapping(self) -> None:
        headers = [
            "身分證號",
            "姓名",
            "健自比對結果",
            "健雇比對結果",
            "退雇比對結果",
            "退雇比對結果",
            "退自比對結果",
            "勞自比對結果",
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "duplicate.xlsx"
            pd.DataFrame(
                [["A123456789", "測試員工", "", "", "OK", "OK", "OK", "OK"]],
                columns=headers,
            ).to_excel(path, index=False)

            loaded = load_source("DS01", path, self.registry["DS01"])

        self.assertEqual(loaded.raw_headers.count("退雇比對結果"), 2)
        self.assertEqual(loaded.columns.count("退雇比對結果"), 1)
        self.assertIn("退雇比對結果__2", loaded.columns)
        mappings = [
            mapping
            for mapping in loaded.header_mappings
            if mapping.original_name == "退雇比對結果"
        ]
        self.assertEqual(
            [(mapping.field_reference, mapping.internal_name) for mapping in mappings],
            [
                ("退雇比對結果-1", "退雇比對結果"),
                ("退雇比對結果-2", "退雇比對結果__2"),
            ],
        )
        report = validate_loaded_source(loaded)
        self.assertTrue(report.valid)
        self.assertEqual(report.blocking_duplicate_fields, ())
        self.assertEqual(
            report.warnings,
            (
                "欄位標題重複：退雇比對結果",
                "欄位名稱轉換：DS01 第 6 欄「退雇比對結果」→「退雇比對結果__2」",
            ),
        )

    def test_preloaded_unused_duplicate_headers_are_validation_warnings(self) -> None:
        spec = self.registry["DS06"]
        headers = ("下限", "上限", "保額", "健保自付", "備註", "備註")
        frame = pd.DataFrame(
            [[0, 100, 100, 10, "", ""]],
            columns=headers,
        )
        loaded = LoadedSource(
            spec=spec,
            path=Path("duplicate.xlsx"),
            sheet_name="Sheet1",
            raw_headers=headers,
            columns=headers,
            frame=frame,
        )

        report = validate_loaded_source(loaded)

        self.assertTrue(report.valid)
        self.assertEqual(report.duplicate_fields, ("備註",))
        self.assertEqual(report.blocking_duplicate_fields, ())
        self.assertEqual(report.warnings, ("欄位標題重複：備註",))

    def test_export_restores_duplicate_source_headers(self) -> None:
        headers = [
            "身分證號",
            "姓名",
            "健自比對結果",
            "健雇比對結果",
            "退雇比對結果",
            "退雇比對結果",
            "退自比對結果",
            "勞自比對結果",
        ]
        with TemporaryDirectory() as directory:
            source_path = Path(directory) / "duplicate.xlsx"
            output_path = Path(directory) / "result.xlsx"
            pd.DataFrame(
                [["A123456789", "測試員工", "", "", "OK", "OK", "OK", "OK"]],
                columns=headers,
            ).to_excel(source_path, index=False)
            loaded = load_source("DS01", source_path, self.registry["DS01"])
            context = DataContext.from_loaded_sources({"DS01": loaded})

            export_results(
                output_path,
                context,
                AggregatedResult((), (), ()),
            )

            workbook = load_workbook(output_path, read_only=True, data_only=False)
            worksheet = workbook["保費比對"]
            exported_headers = [
                cell.value
                for cell in next(worksheet.iter_rows(min_row=1, max_row=1))
            ]
            workbook.close()

        self.assertEqual(exported_headers, [*headers, "異常案例"])

    def test_export_matches_case_insensitive_identity_key(self) -> None:
        spec = self.registry["DS01"]
        with TemporaryDirectory() as directory:
            source_path = Path(directory) / "lowercase.xlsx"
            output_path = Path(directory) / "result.xlsx"
            pd.DataFrame(
                [["ab12345678", "測試員工", "", ""]],
                columns=spec.required_fields,
            ).to_excel(source_path, index=False)
            loaded = load_source("DS01", source_path, spec)
            context = DataContext.from_loaded_sources({"DS01": loaded})
            aggregated = AggregatedResult(
                (),
                (EmployeeSummary("R001", "AB12345678", "測試員工", ("測試案例",)),),
                (),
            )

            export_results(output_path, context, aggregated)

            premium = pd.read_excel(output_path, sheet_name="保費比對", engine="openpyxl")

        self.assertEqual(premium.loc[0, "異常案例"], "測試案例")

    def test_excel_temporary_file_is_rejected(self) -> None:
        temporary_path = RAW_DATA / "~$眷一眷二健保減免身分對照.xlsx"
        with self.assertRaises(SourceLoadError):
            load_source("DS07", temporary_path, self.registry["DS07"])

    def test_data_context_exposes_only_loaded_sources(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }
        context = DataContext.from_loaded_sources(loaded)
        self.assertEqual(set(context.source_ids), set(SOURCE_FILES))
        self.assertEqual(len(context.get("DS01")), 1428)
        self.assertEqual(context.loaded("DS03").frame["__source_row_number"].iloc[0], 6)

    def test_ds07_derives_ds05_identity_without_overwriting_raw_data(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }
        context = DataContext.from_loaded_sources(loaded)
        result = derive_ds05_identities(
            context,
            {
                "1輕度": "006",
                "2中度": "005",
                "3重度": "004",
                "4極重度": "004",
            },
        )

        normalized = result.context.get("DS05")
        raw = context.get("DS05")
        self.assertEqual(result.system_errors, ())
        self.assertIn(STANDARDIZED_IDENTITY_COLUMN, normalized.columns)
        self.assertNotIn(STANDARDIZED_IDENTITY_COLUMN, raw.columns)

        candidate_mask = raw["資料來源"].eq("眷一") & raw["健保計費身份"].eq("無此欄位")
        self.assertEqual(int(candidate_mask.sum()), 713)
        self.assertTrue(
            normalized.loc[candidate_mask, STANDARDIZED_IDENTITY_COLUMN]
            .map(bool)
            .all()
        )
        double_subsidy_employee = raw["員工身分證號"].map(str).str.strip().eq("D253195770")
        double_subsidy_rows = normalized.loc[
            double_subsidy_employee
            & raw["地區補助"].notna()
            & raw["障礙等級"].notna(),
            STANDARDIZED_IDENTITY_COLUMN,
        ]
        self.assertEqual(set(double_subsidy_rows), {"011北市６５歲"})

    def test_r001_matches_updated_acceptance_names(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }
        context = DataContext.from_loaded_sources(loaded)
        normalized = derive_ds05_identities(
            context,
            {
                "1輕度": "006",
                "2中度": "005",
                "3重度": "004",
                "4極重度": "004",
            },
        ).context
        canonical_map = load_canonical_identity_map(CANONICAL_MAP)

        result = run_r001(RuleContext(normalized, canonical_map))

        self.assertEqual(result.system_errors, ())
        self.assertIsNone(canonical_map.resolve_ds05("001一般"))
        self.assertIsNone(canonical_map.resolve_ds02("就保１"))
        self.assertEqual(
            {finding.employee_name for finding in result.findings},
            {"朱灣", "日坡", "丹坡", "雲川", "丹岩"},
        )
        self.assertEqual(len(result.findings), 5)

    def test_r001_unmapped_nonblank_identity_is_finding_not_system_error(self) -> None:
        employee_id = "A123456789"
        context = DataContext(
            _sources=MappingProxyType(
                {
                    "DS01": pd.DataFrame(
                        [
                            {
                                "__source_row_number": 2,
                                "身分證號": employee_id,
                                "姓名": "測試員工",
                                "健自比對結果": "5.金額錯誤",
                            }
                        ]
                    ),
                    "DS02": pd.DataFrame(
                        [
                            {"身分證號": "B123456789", "計費註記": "未對照帳單身份"},
                            {"身分證號": "C123456789", "計費註記": ""},
                        ]
                    ),
                    "DS05": pd.DataFrame(
                        [
                            {
                                "員工身分證號": employee_id,
                                "眷屬身分證號": "B123456789",
                                "健保": "1",
                                STANDARDIZED_IDENTITY_COLUMN: "未對照眷屬身份",
                                "健保計費身份": "",
                            },
                            {
                                "員工身分證號": employee_id,
                                "眷屬身分證號": "C123456789",
                                "健保": "1",
                                STANDARDIZED_IDENTITY_COLUMN: "001一般",
                                "健保計費身份": "",
                            },
                            {
                                "員工身分證號": employee_id,
                                "眷屬身分證號": "D123456789",
                                "健保": "1",
                                STANDARDIZED_IDENTITY_COLUMN: "未對照眷屬身份",
                                "健保計費身份": "",
                            },
                        ]
                    ),
                }
            ),
            _loaded_sources=MappingProxyType({}),
        )
        empty_map = CanonicalIdentityMap((), {}, {})

        result = run_r001(RuleContext(context, empty_map))

        self.assertEqual(result.system_errors, ())
        self.assertEqual(len(result.findings), 1)
        self.assertEqual(result.findings[0].dependent_id, "B123456789")

    def test_ds07_lookup_failure_remains_system_error_with_ds01_row(self) -> None:
        employee_id = "A123456789"
        context = DataContext(
            _sources=MappingProxyType(
                {
                    "DS01": pd.DataFrame(
                        [
                            {
                                "__source_row_number": 8,
                                "身分證號": employee_id,
                                "姓名": "測試員工",
                            }
                        ]
                    ),
                    "DS02": pd.DataFrame(
                        [{"身分證號": employee_id, "投保金額/平均保險費": 1000}]
                    ),
                    "DS05": pd.DataFrame(
                        [
                            {
                                "__source_row_number": 21,
                                "員工身分證號": employee_id,
                                "員工姓名": "測試員工",
                                "資料來源": "眷一",
                                "健保計費身份": "無此欄位",
                                "地區補助": "Z未知地區",
                                "障礙等級": "",
                            }
                        ]
                    ),
                    "DS06": pd.DataFrame(
                        [{"保額": 1000, "健保自付": 458}]
                    ),
                    "DS07": pd.DataFrame(
                        [
                            {
                                "代號": "001",
                                "名稱": "一般",
                                "補助比率": 0,
                                "補助上限": 0,
                                "原類別": "",
                                "正常使用": "1",
                            }
                        ]
                    ),
                }
            ),
            _loaded_sources=MappingProxyType({}),
        )

        result = derive_ds05_identities(context, {})

        self.assertEqual(len(result.system_errors), 1)
        self.assertEqual(result.system_errors[0].source_row_number, 8)
        self.assertIn("地區補助原類別", result.system_errors[0].reason)

    def test_r002_matches_updated_acceptance_names(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }
        context = DataContext.from_loaded_sources(loaded)
        rule_context = RuleContext(context, load_canonical_identity_map(CANONICAL_MAP))

        result = run_r002(rule_context)

        self.assertEqual(result.system_errors, ())
        self.assertEqual(len({finding.employee_name for finding in result.findings}), 35)
        self.assertNotIn("玄語", {finding.employee_name for finding in result.findings})
        self.assertNotIn("雪嶼", {finding.employee_name for finding in result.findings})

    def test_r003_matches_updated_acceptance_names(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }
        context = DataContext.from_loaded_sources(loaded)
        rule_context = RuleContext(context, load_canonical_identity_map(CANONICAL_MAP))

        result = run_r003(rule_context)

        self.assertEqual(result.system_errors, ())
        self.assertEqual(
            {finding.employee_name for finding in result.findings},
            {"石曦", "原森"},
        )

    def test_aggregate_and_export_keep_ds01_as_main_sheet(self) -> None:
        loaded = {
            source_id: load_source(source_id, path, self.registry[source_id])
            for source_id, path in SOURCE_FILES.items()
        }
        context = DataContext.from_loaded_sources(loaded)
        canonical_map = load_canonical_identity_map(CANONICAL_MAP)
        rule_registry = load_rule_registry(RULE_REGISTRY)
        engine_result = run_enabled_rules(context, rule_registry, canonical_map)
        aggregated = engine_result.aggregated

        with TemporaryDirectory() as directory:
            output = export_results(
                Path(directory) / "異常案件檢核結果.xlsx",
                engine_result.context,
                aggregated,
            )
            with pd.ExcelFile(output, engine="openpyxl") as workbook:
                self.assertEqual(workbook.sheet_names, ["保費比對", "系統錯誤"])
            premium = pd.read_excel(output, sheet_name="保費比對", engine="openpyxl")
            self.assertEqual(len(premium), 1428)
            for field in (
                "勞自比對結果",
                "健自比對結果",
                "健雇比對結果",
                "退雇比對結果",
                "退自比對結果",
            ):
                self.assertIn(field, premium.columns)
            self.assertFalse(any(str(column).endswith("__2") for column in premium.columns))
            zhu_wan = premium.loc[premium["姓名"].eq("朱灣"), "異常案例"].iloc[0]
            self.assertIn("眷屬減免身分異常", zhu_wan)
            yun_chuan = premium.loc[premium["姓名"].eq("雲川"), "異常案例"].iloc[0]
            self.assertIn("眷屬減免身分異常", yun_chuan)
            self.assertIn("被保險人投保級距異常", yun_chuan)

    def test_canonical_mapping_resolves_trimmed_aliases(self) -> None:
        config = {
            "identities": [
                {
                    "canonical": "身心輕度",
                    "ds05_aliases": ["006身心輕度"],
                    "ds02_aliases": ["身心輕度"],
                }
            ]
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "identity-map.yaml"
            path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            mapping = load_canonical_identity_map(path)

        self.assertEqual(mapping.resolve_ds05(" 006身心輕度 "), "身心輕度")
        self.assertEqual(mapping.resolve_ds02("身心輕度"), "身心輕度")
        self.assertIsNone(mapping.resolve_ds05("未定義身份"))

    def test_canonical_mapping_rejects_conflicting_aliases(self) -> None:
        config = {
            "identities": [
                {"canonical": "A", "ds05_aliases": ["同一值"], "ds02_aliases": []},
                {"canonical": "B", "ds05_aliases": ["同一值"], "ds02_aliases": []},
            ]
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "identity-map.yaml"
            path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(CanonicalMappingError):
                load_canonical_identity_map(path)


if __name__ == "__main__":
    unittest.main()
