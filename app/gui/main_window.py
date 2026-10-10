"""政大人事資料檢核工具的 PySide6 主視窗。"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Mapping

from PySide6.QtCore import QObject, QRect, QSize, Qt, QThread, Signal, Slot
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLayout,
    QLayoutItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.data.loader import SourceLoadError, load_source
from app.data.source_registry import SourceSpec, load_source_registry
from app.data.validator import format_data_quality_issue, validate_loaded_source

from .workflow import (
    ProgressUpdate,
    SOURCE_ORDER,
    WorkflowError,
    WorkflowResult,
    export_workflow_result,
    run_workflow,
)


STAGE_NAMES = {
    "IMPORT": "匯入",
    "VALIDATE": "驗證",
    "NORMALIZE": "正規化",
    "CONFIG": "設定檢查",
    "RULE": "規則檢核",
    "AGGREGATE": "結果彙整",
    "EXPORT": "匯出",
}


class FlowLayout(QLayout):
    """依可用寬度排列子元件，放不下時自動換到下一列。"""

    def __init__(self, parent: QWidget | None = None, spacing: int = 10) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self.setSpacing(spacing)

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int) -> QLayoutItem | None:
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self) -> Qt.Orientations:
        return Qt.Orientations()

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._do_layout(0, 0, width, 0, True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._do_layout(rect.x(), rect.y(), rect.width(), rect.height(), False)

    def sizeHint(self) -> QSize:
        return self.minimumSize()

    def minimumSize(self) -> QSize:
        size = QSize(0, 0)
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        left, top, right, bottom = self.getContentsMargins()
        size += QSize(left + right, top + bottom)
        return size

    def _do_layout(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        test_only: bool,
    ) -> int:
        del height
        left, top, right, bottom = self.getContentsMargins()
        effective_x = x + left
        effective_y = y + top
        effective_right = x + width - right
        current_x = effective_x
        current_y = effective_y
        line_height = 0
        spacing = self.spacing()

        for item in self._items:
            item_size = item.sizeHint()
            next_x = current_x + item_size.width()
            if (
                current_x > effective_x
                and next_x > effective_right
            ):
                current_x = effective_x
                current_y += line_height + spacing
                next_x = current_x + item_size.width()
                line_height = 0
            if not test_only:
                item.setGeometry(
                    QRect(current_x, current_y, item_size.width(), item_size.height())
                )
            current_x = next_x + spacing
            line_height = max(line_height, item_size.height())

        return current_y + line_height + bottom - y


class FileUploadCard(QFrame):
    """單一固定 Data Source 的檔案上傳卡片。"""

    CARD_WIDTH = 360
    CARD_HEIGHT = 160

    file_requested = Signal(str)

    def __init__(self, spec: SourceSpec, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.source_id = spec.source_id
        self.display_name = spec.display_name
        self.file_extensions = spec.file_extensions
        self.selected_path: Path | None = None
        self.is_valid = False

        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setObjectName("uploadCard")
        self.setFixedSize(self.CARD_WIDTH, self.CARD_HEIGHT)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        title_layout = QHBoxLayout()
        title = QLabel(f"{spec.source_id}｜{spec.display_name}")
        title.setWordWrap(False)
        title.setFixedHeight(24)
        title.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Preferred,
        )
        title.setStyleSheet("font-weight: 600;")
        self.status_label = QLabel("尚未選擇")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.status_label.setMinimumWidth(64)
        self.status_label.setFixedHeight(24)
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Minimum,
            QSizePolicy.Policy.Preferred,
        )
        title_layout.addWidget(title)
        title_layout.addWidget(self.status_label)
        layout.addLayout(title_layout)

        self.file_label = QLabel("尚未選擇檔案")
        self.file_label.setWordWrap(True)
        self.file_label.setFixedHeight(34)
        self.file_label.setStyleSheet("color: #666;")
        layout.addWidget(self.file_label)

        self.detail_label = QLabel(self._supported_format_text())
        self.detail_label.setWordWrap(True)
        self.detail_label.setFixedHeight(34)
        self.detail_label.setStyleSheet("color: #666; font-size: 11px;")
        layout.addWidget(self.detail_label)

        self.select_button = QPushButton("選擇檔案")
        self.select_button.setFixedHeight(28)
        self.select_button.clicked.connect(lambda: self.file_requested.emit(self.source_id))
        layout.addWidget(self.select_button)

    def clear(self) -> None:
        """清除卡片選取的檔案與驗證狀態。"""

        self.selected_path = None
        self.is_valid = False
        self.file_label.setText("尚未選擇檔案")
        self.detail_label.setText(self._supported_format_text())
        self.select_button.setText("選擇檔案")
        self.set_status("尚未選擇", "#666")

    def set_selected(self, path: Path) -> None:
        self.selected_path = path
        self.is_valid = False
        self.file_label.setText(path.name)
        self.set_status("驗證中", "#9a6700")
        self.detail_label.setText("正在檢查檔案格式與必要欄位…")

    def set_validation_result(self, valid: bool, message: str) -> None:
        self.is_valid = valid
        if valid:
            self.set_status("格式正確", "#137333")
            self.detail_label.setText(message)
            self.select_button.setText("重新選擇")
        else:
            self.set_status("格式錯誤", "#b42318")
            self.detail_label.setText(message)
            self.select_button.setText("重新選擇")

    def set_status(self, text: str, color: str) -> None:
        self.status_label.setText(text)
        self.status_label.setStyleSheet(f"color: {color}; font-weight: 600;")

    def _supported_format_text(self) -> str:
        extensions = "、".join(self.file_extensions)
        return f"支援格式：{extensions}"


class WorkflowWorker(QObject):
    progress = Signal(object)
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, uploaded_files: Mapping[str, Path], project_root: Path) -> None:
        super().__init__()
        self.uploaded_files = uploaded_files
        self.project_root = project_root

    @Slot()
    def run(self) -> None:
        try:
            result = run_workflow(
                self.uploaded_files,
                project_root=self.project_root,
                progress_listener=self.progress.emit,
            )
        except WorkflowError as exc:
            self.failed.emit(str(exc))
        except Exception:
            self.failed.emit("資料檢核無法完成，請確認輸入資料與設定檔。")
        else:
            self.completed.emit(result)


class MainWindow(QMainWindow):
    def __init__(self, project_root: str | Path | None = None) -> None:
        super().__init__()
        self.project_root = Path(project_root) if project_root else _default_project_root()
        self.registry = load_source_registry(self.project_root / "data" / "source_registry.yaml")
        self.cards: dict[str, FileUploadCard] = {}
        self.workflow_result: WorkflowResult | None = None
        self._thread: QThread | None = None
        self._worker: WorkflowWorker | None = None

        self.setWindowTitle("政大人事資料檢核工具")
        icon_path = self.project_root / "assets" / "nccu-hr-audit-icon.ico"
        if icon_path.is_file():
            application_icon = QIcon(str(icon_path))
            application = QApplication.instance()
            if application is not None:
                application.setWindowIcon(application_icon)
            self.setWindowIcon(application_icon)
        self.resize(1280, 960)
        self._build_ui()
        self._refresh_upload_summary()

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QVBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        self.scroll_area.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
        )
        scroll_content = QWidget()
        self.scroll_area.setWidget(scroll_content)
        root_layout.addWidget(self.scroll_area)

        layout = QVBoxLayout(scroll_content)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        heading = QHBoxLayout()
        title_block = QVBoxLayout()
        title = QLabel("政大人事資料檢核工具")
        title.setStyleSheet("font-size: 24px; font-weight: 700;")
        subtitle = QLabel("本地端執行｜資料不上雲")
        subtitle.setStyleSheet("color: #666;")
        title_block.addWidget(title)
        title_block.addWidget(subtitle)
        heading.addLayout(title_block)
        heading.addStretch()
        self.upload_summary = QLabel()
        self.upload_summary.setAlignment(Qt.AlignmentFlag.AlignRight)
        heading.addWidget(self.upload_summary)
        layout.addLayout(heading)

        upload_group = QGroupBox("資料匯入")
        upload_layout = FlowLayout(upload_group)
        upload_layout.setContentsMargins(12, 10, 12, 10)
        for source_id in SOURCE_ORDER:
            card = FileUploadCard(self.registry[source_id])
            card.file_requested.connect(self._choose_file)
            self.cards[source_id] = card
            upload_layout.addWidget(card)
        layout.addWidget(upload_group)

        self.inline_alert = QLabel()
        self.inline_alert.setWordWrap(True)
        self.inline_alert.setStyleSheet("color: #b42318;")
        layout.addWidget(self.inline_alert)

        action_layout = QHBoxLayout()
        self.start_button = QPushButton("開始資料檢核")
        self.start_button.setMinimumHeight(38)
        self.start_button.clicked.connect(self._start_workflow)
        action_layout.addWidget(self.start_button)
        self.export_button = QPushButton("匯出異常案件檢核結果.xlsx")
        self.export_button.setMinimumHeight(38)
        self.export_button.setEnabled(False)
        self.export_button.clicked.connect(self._export_result)
        action_layout.addWidget(self.export_button)
        self.clear_button = QPushButton("清除資料")
        self.clear_button.setMinimumHeight(38)
        self.clear_button.clicked.connect(self._clear_data)
        action_layout.addWidget(self.clear_button)
        action_layout.addStretch()
        layout.addLayout(action_layout)

        self.progress_label = QLabel("尚未開始檢核")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_label)
        layout.addWidget(self.progress_bar)

        result_group = QGroupBox("檢核結果")
        result_layout = QVBoxLayout(result_group)
        self.result_message = QLabel("完成檢核後，此處顯示業務異常摘要。")
        self.result_message.setWordWrap(True)
        result_layout.addWidget(self.result_message)
        self.system_error_label = QLabel("系統錯誤：尚未執行")
        result_layout.addWidget(self.system_error_label)
        self.result_table = QTableWidget(0, 2)
        self.result_table.setHorizontalHeaderLabels(["案例名稱", "問題員工姓名"])
        self.result_table.horizontalHeader().setStretchLastSection(True)
        self.result_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.result_table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        result_layout.addWidget(self.result_table)
        layout.addWidget(result_group, 1)

    @Slot(str)
    def _choose_file(self, source_id: str) -> None:
        spec = self.registry[source_id]
        patterns = " ".join(f"*{extension}" for extension in spec.file_extensions)
        file_filter = f"支援格式 ({patterns})"
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            f"選擇{spec.display_name}",
            "",
            file_filter,
        )
        if not file_path:
            return
        path = Path(file_path)
        card = self.cards[source_id]
        card.set_selected(path)
        self._validate_card(source_id, path)
        self._refresh_upload_summary()

    def _validate_card(self, source_id: str, path: Path) -> None:
        card = self.cards[source_id]
        spec = self.registry[source_id]
        try:
            loaded = load_source(source_id, path, spec)
            report = validate_loaded_source(loaded)
        except SourceLoadError as exc:
            card.set_validation_result(False, str(exc))
            return

        if not report.valid:
            details: list[str] = []
            if report.missing_fields:
                details.append("缺少欄位：" + "、".join(report.missing_fields))
            if report.blocking_duplicate_fields:
                details.append("欄位標題重複：" + "、".join(report.blocking_duplicate_fields))
            if report.invalid_identifier_rows:
                rows = "、".join(str(row[0]) for row in report.invalid_identifier_rows)
                details.append(f"身分證字號格式錯誤（來源列號：{rows}）")
            if report.data_quality_errors:
                details.append(
                    "資料品質錯誤："
                    + "；".join(
                        format_data_quality_issue(issue)
                        for issue in report.data_quality_errors
                    )
                )
            card.set_validation_result(False, "；".join(details) or "資料格式錯誤")
            return

        card.set_validation_result(True, f"已讀取 {len(loaded.frame)} 筆資料")

    def _refresh_upload_summary(self) -> None:
        uploaded = sum(card.selected_path is not None for card in self.cards.values())
        missing = len(self.cards) - uploaded
        self.upload_summary.setText(f"已上傳 {uploaded} / 7\n缺少資料 {missing} 份")
        invalid = [card.display_name for card in self.cards.values() if card.selected_path and not card.is_valid]
        missing_names = [card.display_name for card in self.cards.values() if card.selected_path is None]
        if missing_names:
            self.inline_alert.setText("請先完成所有必要資料上傳：" + "、".join(missing_names))
        elif invalid:
            self.inline_alert.setText("請修正格式錯誤的資料：" + "、".join(invalid))
        else:
            self.inline_alert.clear()
        self.start_button.setEnabled(uploaded == 7 and not invalid)

    def _start_workflow(self) -> None:
        self._refresh_upload_summary()
        if not self.start_button.isEnabled():
            QMessageBox.warning(self, "資料尚未完整", self.inline_alert.text())
            return

        uploaded_files = {
            source_id: card.selected_path
            for source_id, card in self.cards.items()
            if card.selected_path is not None
        }
        self.workflow_result = None
        self.export_button.setEnabled(False)
        self.start_button.setEnabled(False)
        self.clear_button.setEnabled(False)
        self.progress_bar.setValue(0)
        self.progress_label.setText("準備開始檢核…")

        self._thread = QThread(self)
        self._worker = WorkflowWorker(uploaded_files, self.project_root)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._handle_progress)
        self._worker.completed.connect(self._handle_completed)
        self._worker.failed.connect(self._handle_failed)
        self._worker.completed.connect(self._thread.quit)
        self._worker.failed.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_worker)
        self._thread.start()

    @Slot()
    def _clear_data(self) -> None:
        """清除本次上傳、檢核結果與畫面狀態。"""

        for card in self.cards.values():
            card.clear()
        self.workflow_result = None
        self.export_button.setEnabled(False)
        self.start_button.setEnabled(False)
        self.clear_button.setEnabled(True)
        self.progress_bar.setValue(0)
        self.progress_label.setText("尚未開始檢核")
        self.result_message.setText("完成檢核後，此處顯示業務異常摘要。")
        self.system_error_label.setText("系統錯誤：尚未執行")
        self.result_table.setRowCount(0)
        self._refresh_upload_summary()

    @Slot(object)
    def _handle_progress(self, update: ProgressUpdate) -> None:
        stage_name = STAGE_NAMES.get(update.stage, update.stage)
        detail = f"｜{update.detail}" if update.detail else ""
        self.progress_label.setText(
            f"{stage_name}：{update.current} / {update.total}（{update.percent}%）{detail}"
        )
        self.progress_bar.setValue(update.percent)

    @Slot(object)
    def _handle_completed(self, result: WorkflowResult) -> None:
        self.workflow_result = result
        self.export_button.setEnabled(True)
        self.start_button.setEnabled(True)
        self.clear_button.setEnabled(True)
        self.progress_bar.setValue(100)
        self.progress_label.setText("檢核完成：100%")
        aggregated = result.engine_result.aggregated
        self.result_table.setRowCount(0)
        for summary in aggregated.employee_summaries:
            row = self.result_table.rowCount()
            self.result_table.insertRow(row)
            self.result_table.setItem(row, 0, QTableWidgetItem("、".join(summary.case_names)))
            self.result_table.setItem(row, 1, QTableWidgetItem(summary.employee_name))
        if aggregated.employee_summaries:
            employee_count = len({summary.employee_id for summary in aggregated.employee_summaries})
            self.result_message.setText(
                f"檢核完成，共發現 {len(aggregated.employee_summaries)} 筆異常摘要，"
                f"涉及 {employee_count} 位問題員工。"
            )
        else:
            self.result_message.setText("檢核完成，未發現異常案件")
        error_count = len(aggregated.system_errors)
        self.system_error_label.setText(
            f"系統錯誤：{error_count} 筆；詳細內容請查看 Excel 的「系統錯誤」工作表。"
            if error_count
            else "系統錯誤：0 筆"
        )

    @Slot(str)
    def _handle_failed(self, message: str) -> None:
        self.start_button.setEnabled(True)
        self.clear_button.setEnabled(True)
        self.progress_label.setText("檢核失敗")
        QMessageBox.critical(self, "資料檢核失敗", message)

    @Slot()
    def _cleanup_worker(self) -> None:
        if self._worker is not None:
            self._worker.deleteLater()
        if self._thread is not None:
            self._thread.deleteLater()
        self._worker = None
        self._thread = None

    def _export_result(self) -> None:
        if self.workflow_result is None:
            return
        default_path = Path.cwd() / "異常案件檢核結果.xlsx"
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "匯出檢核結果",
            str(default_path),
            "Excel 檔案 (*.xlsx)",
        )
        if not file_path:
            return
        try:
            output = export_workflow_result(
                self.workflow_result,
                file_path,
                progress_listener=self._handle_progress,
            )
        except WorkflowError as exc:
            QMessageBox.critical(self, "匯出失敗", str(exc))
            return
        self.progress_label.setText(f"匯出完成：{output.name}")
        QMessageBox.information(self, "匯出完成", f"已輸出：{output}")


def _default_project_root() -> Path:
    if getattr(sys, "frozen", False):
        # PyInstaller onefile 會先將內嵌資源解壓至暫存目錄；設定檔必須
        # 從該目錄讀取，而不是從使用者啟動 .exe 的目前工作目錄讀取。
        extracted_root = getattr(sys, "_MEIPASS", None)
        if extracted_root:
            return Path(extracted_root)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]
