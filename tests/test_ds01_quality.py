from pathlib import Path
import unittest

import pandas as pd

from app.data.loader import LoadedSource
from app.data.source_registry import load_source_registry
from app.data.context import DataContext, DataContextError
from app.data.validator import validate_loaded_source


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data" / "source_registry.yaml"


def loaded_ds01(rows: list[dict[str, object]]) -> LoadedSource:
    spec = load_source_registry(REGISTRY)["DS01"]
    frame = pd.DataFrame(rows)
    return LoadedSource(
        spec=spec,
        path=Path("ds01.xlsx"),
        sheet_name="Sheet1",
        raw_headers=spec.required_fields,
        columns=tuple(frame.columns),
        frame=frame,
    )


class DS01QualityTests(unittest.TestCase):
    def test_valid_identity_requires_a_name(self) -> None:
        report = validate_loaded_source(
            loaded_ds01(
                [
                    {
                        "__source_row_number": 8,
                        "身分證號": "A123456789",
                        "姓名": "  ",
                    }
                ]
            )
        )

        self.assertFalse(report.valid)
        self.assertEqual(len(report.data_quality_errors), 1)
        issue = report.data_quality_errors[0]
        self.assertEqual(issue.source_rows, (8,))
        self.assertEqual(issue.identity, "A123456789")
        self.assertIn("姓名", issue.reason)

    def test_same_identity_with_same_cleaned_name_is_allowed(self) -> None:
        report = validate_loaded_source(
            loaded_ds01(
                [
                    {
                        "__source_row_number": 8,
                        "身分證號": "A123456789",
                        "姓名": " 王小明 ",
                    },
                    {
                        "__source_row_number": 28,
                        "身分證號": " A123456789 ",
                        "姓名": "王小明",
                    },
                ]
            )
        )

        self.assertTrue(report.valid)
        self.assertEqual(report.data_quality_errors, ())

    def test_same_identity_with_different_names_is_rejected(self) -> None:
        report = validate_loaded_source(
            loaded_ds01(
                [
                    {
                        "__source_row_number": 8,
                        "身分證號": "A123456789",
                        "姓名": "王小明",
                    },
                    {
                        "__source_row_number": 28,
                        "身分證號": "A123456789",
                        "姓名": "王大明",
                    },
                ]
            )
        )

        self.assertFalse(report.valid)
        self.assertEqual(len(report.data_quality_errors), 1)
        issue = report.data_quality_errors[0]
        self.assertEqual(issue.source_rows, (8, 28))
        self.assertEqual(issue.identity, "A123456789")
        self.assertIn("不同姓名", issue.reason)

    def test_destroyed_identity_is_exempt_from_name_quality_checks(self) -> None:
        report = validate_loaded_source(
            loaded_ds01(
                [
                    {
                        "__source_row_number": 8,
                        "身分證號": "#N/A",
                        "姓名": "",
                    }
                ]
            )
        )

        self.assertTrue(report.valid)
        self.assertEqual(report.invalid_identifier_rows, ())
        self.assertEqual(report.data_quality_errors, ())

    def test_data_context_rejects_ds01_quality_errors_with_traceability(self) -> None:
        with self.assertRaises(DataContextError) as raised:
            DataContext.from_loaded_sources(
                {"DS01": loaded_ds01(
                    [
                        {
                            "__source_row_number": 8,
                            "身分證號": "A123456789",
                            "姓名": "",
                        }
                    ]
                )}
            )

        message = str(raised.exception)
        self.assertIn("第 8 列", message)
        self.assertIn("A123456789", message)
        self.assertIn("姓名", message)


if __name__ == "__main__":
    unittest.main()
