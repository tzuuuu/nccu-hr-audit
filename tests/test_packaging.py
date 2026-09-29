from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class PackagingContractTests(unittest.TestCase):
    def test_windows_build_script_uses_onefile_and_embeds_runtime_settings(self) -> None:
        script = (ROOT / "build_windows.ps1").read_text(encoding="utf-8")

        self.assertIn('"--onefile"', script)
        self.assertNotIn('"--onedir"', script)
        self.assertIn('"--add-data", "data;data"', script)
        self.assertIn('"--add-data", "rules\\registry.yaml;rules"', script)
        self.assertIn('"--icon", "assets\\nccu-hr-audit-icon.ico"', script)
        self.assertIn('"--add-data", "assets\\nccu-hr-audit-icon.ico;assets"', script)
        self.assertIn('"mian.py"', script)

        self.assertTrue((ROOT / "assets" / "nccu-hr-audit-icon.ico").is_file())

    def test_root_windows_entrypoint_delegates_to_application_entrypoint(self) -> None:
        entrypoint = (ROOT / "mian.py").read_text(encoding="utf-8")

        self.assertIn("from app.main import main", entrypoint)
        self.assertIn("raise SystemExit(main())", entrypoint)

    def test_delivery_documents_describe_single_executable(self) -> None:
        documents = (
            ROOT / "spec.md",
            ROOT / "CONTEXT.md",
            ROOT / "README.md",
            ROOT / "docs" / "windows-delivery.md",
        )
        for document in documents:
            text = document.read_text(encoding="utf-8")
            self.assertIn("onefile", text, document.name)
            self.assertNotIn("onedir", text, document.name)


if __name__ == "__main__":
    unittest.main()
