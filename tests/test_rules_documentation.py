from pathlib import Path
import unittest

from app.data.source_registry import load_source_registry
from app.engine.rule_loader import load_rule_registry
from tools.generate_rules_md import render_rules_markdown


ROOT = Path(__file__).resolve().parents[1]
SOURCE_REGISTRY = ROOT / "data" / "source_registry.yaml"
RULE_REGISTRY = ROOT / "rules" / "registry.yaml"
GENERATED_RULES = ROOT / "docs" / "RULES.md"


class RulesDocumentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.sources = load_source_registry(SOURCE_REGISTRY)
        cls.rules = load_rule_registry(RULE_REGISTRY)

    def test_rendered_document_contains_registry_summary_and_details(self) -> None:
        document = render_rules_markdown(self.rules, self.sources)

        self.assertIn("| R001 | 眷屬減免身分異常 | DS01、DS02、DS05、DS06、DS07 | rules/R001.py | 啟用 | 1.0 |", document)
        self.assertIn("## R002 被保險人投保級距異常", document)
        self.assertIn("- DS06 勞健保費率", document)
        self.assertIn("  - 月支薪", document)
        self.assertIn("程式：\n`rules/R003.py`", document)

    def test_generated_document_matches_current_registries(self) -> None:
        expected = render_rules_markdown(self.rules, self.sources)
        self.assertEqual(GENERATED_RULES.read_text(encoding="utf-8"), expected)


if __name__ == "__main__":
    unittest.main()
