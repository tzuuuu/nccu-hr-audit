from pathlib import Path
import os
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from app.gui.main_window import FileUploadCard, MainWindow, _default_project_root
from app.gui.workflow import (
    SOURCE_ORDER,
    ProgressUpdate,
    WorkflowError,
    export_workflow_result,
    run_workflow,
)


ROOT = Path(__file__).resolve().parents[1]
RAW_DATA = ROOT / "Raw Data"

SOURCE_FILES = {
    "DS01": RAW_DATA / "11506_(專任)保費比對_測試資料.xlsx",
    "DS02": RAW_DATA / "11506_0_健保帳單測試資料.xlsx",
    "DS03": RAW_DATA / "04000043W-11506勞保名冊-1150722 測試資料.xlsx",
    "DS04": RAW_DATA / "11506_員工保險樣態_-_測試資料.xlsx",
    "DS05": RAW_DATA / "11506_眷屬健保樣態_-_測試資料.xlsx",
    "DS06": RAW_DATA / "勞健保費率維護_1150826.xlsx",
    "DS07": RAW_DATA / "眷一眷二健保減免身分對照.xlsx",
}


class GuiWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        cls.application = QApplication.instance() or QApplication([])

    def test_main_window_has_seven_slots_and_blocks_incomplete_run(self) -> None:
        window = MainWindow(ROOT)
        self.addCleanup(window.close)

        self.assertEqual(tuple(window.cards), SOURCE_ORDER)
        self.assertGreaterEqual(window.width(), 1200)
        self.assertTrue(
            all(
                (card.width(), card.height())
                == (FileUploadCard.CARD_WIDTH, FileUploadCard.CARD_HEIGHT)
                for card in window.cards.values()
            )
        )
        self.assertTrue(window.scroll_area.widgetResizable())
        self.assertEqual(
            window.scroll_area.horizontalScrollBarPolicy(),
            Qt.ScrollBarPolicy.ScrollBarAsNeeded,
        )
        self.assertEqual(
            window.scroll_area.verticalScrollBarPolicy(),
            Qt.ScrollBarPolicy.ScrollBarAsNeeded,
        )
        self.assertTrue(window.clear_button.isEnabled())
        self.assertFalse(window.start_button.isEnabled())
        self.assertFalse(window.windowIcon().isNull())
        self.assertIn("已上傳 0 / 7", window.upload_summary.text())
        self.assertIn("缺少資料 7 份", window.upload_summary.text())
        self.assertIn(".csv", window.cards["DS02"].detail_label.text())
        self.assertIn(".xls", window.cards["DS03"].detail_label.text())

    def test_frozen_application_uses_pyinstaller_extracted_resource_root(self) -> None:
        with TemporaryDirectory() as directory:
            with patch.object(sys, "frozen", True, create=True):
                with patch.object(sys, "_MEIPASS", directory, create=True):
                    self.assertEqual(_default_project_root(), Path(directory))

    def test_file_dialog_filters_follow_source_supported_extensions(self) -> None:
        window = MainWindow(ROOT)
        self.addCleanup(window.close)

        with patch(
            "app.gui.main_window.QFileDialog.getOpenFileName",
            return_value=("", ""),
        ) as chooser:
            window._choose_file("DS02")
            self.assertEqual(chooser.call_args.args[3], "支援格式 (*.xlsx *.csv)")

            window._choose_file("DS03")
            self.assertEqual(chooser.call_args.args[3], "支援格式 (*.xlsx *.xls)")

    def test_upload_cards_reflow_by_window_width(self) -> None:
        window = MainWindow(ROOT)
        self.addCleanup(window.close)
        window.show()

        def card_rows() -> list[list[str]]:
            self.application.processEvents()
            rows: dict[int, list[tuple[int, str]]] = {}
            for source_id, card in window.cards.items():
                rows.setdefault(card.y(), []).append((card.x(), source_id))
            return [
                [source_id for _, source_id in sorted(items)]
                for _, items in sorted(rows.items())
            ]

        window.resize(900, 960)
        narrow_rows = card_rows()
        window.resize(1280, 960)
        default_rows = card_rows()
        window.resize(1800, 960)
        wide_rows = card_rows()

        self.assertGreater(len(narrow_rows), len(default_rows))
        self.assertGreater(len(default_rows), len(wide_rows))
        self.assertEqual(
            [source_id for row in narrow_rows for source_id in row],
            list(SOURCE_ORDER),
        )
        self.assertEqual(
            [source_id for row in default_rows for source_id in row],
            list(SOURCE_ORDER),
        )
        self.assertEqual(
            [source_id for row in wide_rows for source_id in row],
            list(SOURCE_ORDER),
        )

    def test_clear_data_button_resets_uploads_results_and_progress(self) -> None:
        window = MainWindow(ROOT)
        self.addCleanup(window.close)

        for card in window.cards.values():
            card.set_selected(Path("/tmp/test.xlsx"))
            card.set_validation_result(True, "已讀取 1 筆資料")
        window._refresh_upload_summary()
        window.progress_bar.setValue(75)
        window.progress_label.setText("規則檢核：75%")
        window.result_message.setText("已有異常")
        window.system_error_label.setText("系統錯誤：2 筆")
        window.result_table.insertRow(0)
        window.export_button.setEnabled(True)

        window.clear_button.click()

        self.assertTrue(all(card.selected_path is None for card in window.cards.values()))
        self.assertTrue(all(not card.is_valid for card in window.cards.values()))
        self.assertFalse(window.start_button.isEnabled())
        self.assertFalse(window.export_button.isEnabled())
        self.assertEqual(window.progress_bar.value(), 0)
        self.assertEqual(window.progress_label.text(), "尚未開始檢核")
        self.assertEqual(window.result_message.text(), "完成檢核後，此處顯示業務異常摘要。")
        self.assertEqual(window.system_error_label.text(), "系統錯誤：尚未執行")
        self.assertEqual(window.result_table.rowCount(), 0)
        self.assertIn("已上傳 0 / 7", window.upload_summary.text())

    def test_workflow_requires_all_fixed_sources(self) -> None:
        with self.assertRaisesRegex(WorkflowError, "健保計費身分對照表"):
            run_workflow(
                {source_id: SOURCE_FILES[source_id] for source_id in SOURCE_ORDER[:-1]},
                project_root=ROOT,
            )

    def test_workflow_runs_current_acceptance_data_and_reports_stages(self) -> None:
        updates: list[ProgressUpdate] = []

        result = run_workflow(
            SOURCE_FILES,
            project_root=ROOT,
            progress_listener=updates.append,
        )

        employee_names = {
            summary.employee_name
            for summary in result.engine_result.aggregated.employee_summaries
        }
        self.assertTrue(
            {"朱灣", "日坡", "丹坡", "雲川", "丹岩", "石曦", "原森"}
            <= employee_names
        )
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
        self.assertEqual(updates[-1].stage, "AGGREGATE")
        self.assertEqual(updates[-1].percent, 100)
        self.assertEqual(
            {update.stage for update in updates},
            {"IMPORT", "VALIDATE", "CONFIG", "NORMALIZE", "RULE", "AGGREGATE"},
        )
        self.assertTrue(all(0 <= update.percent <= 100 for update in updates))
        expected_totals = {
            "IMPORT": 8571,
            "VALIDATE": 8571,
            "NORMALIZE": 1378,
            "RULE": 4284,
            "AGGREGATE": 42,
        }
        for stage, total in expected_totals.items():
            stage_updates = [update for update in updates if update.stage == stage]
            self.assertTrue(stage_updates)
            self.assertEqual(stage_updates[-1].current, total)
            self.assertEqual(stage_updates[-1].total, total)

    def test_export_progress_uses_ds01_row_count(self) -> None:
        result = run_workflow(SOURCE_FILES, project_root=ROOT)
        updates: list[ProgressUpdate] = []

        with TemporaryDirectory() as directory:
            export_workflow_result(
                result,
                Path(directory) / "異常案件檢核結果.xlsx",
                progress_listener=updates.append,
            )

        self.assertEqual(updates[-1].stage, "EXPORT")
        self.assertEqual(updates[-1].current, 1428)
        self.assertEqual(updates[-1].total, 1428)
        self.assertEqual(updates[-1].percent, 100)


if __name__ == "__main__":
    unittest.main()
