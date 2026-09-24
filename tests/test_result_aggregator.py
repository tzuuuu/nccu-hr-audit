from types import MappingProxyType
import unittest

from app.engine.models import FindingRecord, RuleRunResult
from app.engine.result_aggregator import aggregate_results
from app.engine.rule_loader import RuleConfig


def rule_config(rule_id: str, name: str) -> RuleConfig:
    return RuleConfig(
        rule_id=rule_id,
        name=name,
        module=f"rules.{rule_id}",
        function="run",
        required_fields={},
        derivation={},
        enabled=True,
        version="1.0",
    )


class ResultAggregatorTests(unittest.TestCase):
    def test_gui_summary_separates_different_rules_for_same_employee(self) -> None:
        same_employee = "A123456789"
        rule_results = {
            "R001": RuleRunResult(
                findings=(
                    FindingRecord("R001", same_employee, "測試員工", "B123456789", 8),
                    FindingRecord("R001", same_employee, "測試員工", "C123456789", 8),
                ),
                system_errors=(),
            ),
            "R002": RuleRunResult(
                findings=(
                    FindingRecord("R002", same_employee, "測試員工", None, 8),
                ),
                system_errors=(),
            ),
        }

        aggregated = aggregate_results(
            rule_results,
            MappingProxyType(
                {
                    "R001": rule_config("R001", "眷屬減免身分異常"),
                    "R002": rule_config("R002", "被保險人投保級距異常"),
                }
            ),
        )

        self.assertEqual(len(aggregated.findings), 3)
        self.assertEqual(len(aggregated.employee_summaries), 2)
        self.assertEqual(
            [(summary.rule_id, summary.employee_id) for summary in aggregated.employee_summaries],
            [("R001", same_employee), ("R002", same_employee)],
        )
        self.assertEqual(aggregated.employee_summaries[0].case_names, ("眷屬減免身分異常",))
        self.assertEqual(aggregated.employee_summaries[1].case_names, ("被保險人投保級距異常",))


if __name__ == "__main__":
    unittest.main()
