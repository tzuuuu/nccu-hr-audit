"""PySide6 應用程式進入點。"""

from __future__ import annotations

import sys

from PySide6.QtWidgets import QApplication, QMessageBox

from .gui.main_window import MainWindow


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("政大人事資料檢核工具")
    try:
        window = MainWindow()
    except Exception:
        QMessageBox.critical(
            None,
            "啟動失敗",
            "無法載入系統設定，請確認應用程式資料夾中的設定檔是否完整。",
        )
        return 1
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
