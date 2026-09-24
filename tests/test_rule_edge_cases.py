from types import MappingProxyType
import unittest

import pandas as pd

from app.data.canonical_mapping import CanonicalIdentityMap
from app.data.context import DataContext
from app.data.normalizer import STANDARDIZED_IDENTITY_COLUMN
from app.engine.models import RuleContext
from rules.R001 import run as run_r001
from rules.R002 import run as run_r002


def r002_context(
    *,
    salary: object,
    actual_amount: object,
    rate_rows: list[dict[str, object]],
) -> RuleContext:
    return RuleContext(
        DataContext(
            _sources=MappingProxyType(
                {
                    "DS01": pd.DataFrame(
                        [{
                            "__source_row_number": 8,
                            "身分證號": "A123456789",
                            "姓名": "測試員工",
                            "健雇比對結果": "5.金額錯誤",
                        }]
                    ),
                    "DS02": pd.DataFrame(
                        [{
                            "身分證號": "A123456789",
                            "投保金額/平均保險費": actual_amount,
                        }]
                    ),
                    "DS04": pd.DataFrame(
                        [{"身分證號": "A123456789", "月支薪": salary}]
                    ),
                    "DS06": pd.DataFrame(rate_rows),
                }
            ),
            _loaded_sources=MappingProxyType({}),
        ),
        CanonicalIdentityMap((), {}, {}),
    )


class R002EdgeCaseTests(unittest.TestCase):
    def test_salary_at_both_range_boundaries_is_inclusive(self) -> None:
        for salary in (30000, 50000):
            with self.subTest(salary=salary):
                result = run_r002(
                    r002_context(
                        salary=salary,
                        actual_amount=2000,
                        rate_rows=[{"下限": 30000, "上限": 50000, "保額": 2000}],
                    )
                )
                self.assertEqual(result.findings, ())
                self.assertEqual(result.system_errors, ())

    def test_salary_with_no_matching_range_is_system_error(self) -> None:
        result = run_r002(
            r002_context(
                salary=60000,
                actual_amount=2000,
                rate_rows=[{"下限": 30000, "上限": 50000, "保額": 2000}],
            )
        )

        self.assertEqual(result.findings, ())
        self.assertEqual(len(result.system_errors), 1)
        self.assertIn("找不到對應", result.system_errors[0].reason)

    def test_salary_matching_multiple_ranges_is_system_error(self) -> None:
        result = run_r002(
            r002_context(
                salary=40000,
                actual_amount=2000,
                rate_rows=[
                    {"下限": 30000, "上限": 50000, "保額": 2000},
                    {"下限": 35000, "上限": 45000, "保額": 2500},
                ],
            )
        )

        self.assertEqual(result.findings, ())
        self.assertEqual(len(result.system_errors), 1)
        self.assertIn("同一月支薪同時命中多個投保級距", result.system_errors[0].reason)

    def test_non_numeric_salary_or_amount_is_system_error(self) -> None:
        cases = (
            ("不是數字", 2000, "月支薪"),
            (40000, "不是數字", "投保金額"),
            (40000, 2000, "保額"),
        )
        for salary, actual_amount, expected_text in cases:
            with self.subTest(expected_text=expected_text):
                rate_rows = [{"下限": 30000, "上限": 50000, "保額": 2000}]
                if expected_text == "保額":
                    rate_rows[0]["保額"] = "不是數字"
                result = run_r002(
                    r002_context(
                        salary=salary,
                        actual_amount=actual_amount,
                        rate_rows=rate_rows,
                    )
                )
                self.assertEqual(result.findings, ())
                self.assertEqual(len(result.system_errors), 1)
                self.assertIn(expected_text, result.system_errors[0].reason)


def r001_context(
    *,
    ds02_rows: list[dict[str, object]],
    ds05_identity: object,
) -> RuleContext:
    return RuleContext(
        DataContext(
            _sources=MappingProxyType(
                {
                    "DS01": pd.DataFrame(
                        [{
                            "__source_row_number": 8,
                            "身分證號": "A123456789",
                            "姓名": "測試員工",
                            "健自比對結果": "5.金額錯誤",
                        }]
                    ),
                    "DS02": pd.DataFrame(ds02_rows),
                    "DS05": pd.DataFrame(
                        [{
                            "員工身分證號": "A123456789",
                            "眷屬身分證號": "B123456789",
                            "健保": "1",
                            STANDARDIZED_IDENTITY_COLUMN: ds05_identity,
                        }]
                    ),
                }
            ),
            _loaded_sources=MappingProxyType({}),
        ),
        CanonicalIdentityMap(
            (),
            {"已確認身份": "同一身份"},
            {"帳單身份": "同一身份"},
        ),
    )


class R001EdgeCaseTests(unittest.TestCase):
    def test_matching_canonical_identities_are_not_findings(self) -> None:
        result = run_r001(
            r001_context(
                ds02_rows=[{"身分證號": "B123456789", "計費註記": "帳單身份"}],
                ds05_identity="已確認身份",
            )
        )

        self.assertEqual(result.findings, ())
        self.assertEqual(result.system_errors, ())

    def test_missing_billing_row_or_blank_identity_is_not_error(self) -> None:
        cases = (
            ([], "已確認身份"),
            ([{"身分證號": "B123456789", "計費註記": ""}], "已確認身份"),
            ([{"身分證號": "B123456789", "計費註記": "帳單身份"}], ""),
        )
        for ds02_rows, ds05_identity in cases:
            with self.subTest(ds02_rows=ds02_rows, ds05_identity=ds05_identity):
                result = run_r001(
                    r001_context(
                        ds02_rows=ds02_rows,
                        ds05_identity=ds05_identity,
                    )
                )
                self.assertEqual(result.findings, ())
                self.assertEqual(result.system_errors, ())


class R003EdgeCaseTests(unittest.TestCase):
    def test_non_person_identity_types_do_not_stop_blank_dependent_counting(self) -> None:
        from app.data.context import DataContext
        from app.engine.models import RuleContext
        from rules.R003 import run as run_r003

        context = RuleContext(
            DataContext(
                _sources=MappingProxyType(
                    {
                        "DS01": pd.DataFrame(
                            [{
                                "身分證號": "A123456789",
                                "姓名": "測試員工",
                                "健自比對結果": "5.金額錯誤",
                            }]
                        ),
                        "DS02": pd.DataFrame(
                            [
                                {"身分證號": "A123456789", "身分別": "2"},
                                {"身分證號": "B123456789", "身分別": "6"},
                                {"身分證號": "C123456789", "身分別": ""},
                            ]
                        ),
                        "DS05": pd.DataFrame(
                            [{
                                "員工身分證號": "A123456789",
                                "眷屬身分證號": "C123456789",
                            }]
                        ),
                    }
                ),
                _loaded_sources=MappingProxyType({}),
            ),
            CanonicalIdentityMap((), {}, {}),
        )

        result = run_r003(context)

        self.assertEqual(result.findings, ())
        self.assertEqual(result.system_errors, ())


if __name__ == "__main__":
    unittest.main()
