# 政大人事資料檢核工具

本專案是政大人事資料檢核工具，使用 PySide6 建立桌面 GUI，於本機讀取 7 份 `.xlsx` Raw Data，執行 R001～R003 檢核並輸出 Excel 結果。

## 版本與執行環境

- 正式交付平台：Windows 10／11 64-bit
- 建議 Python：3.12 64-bit
- 開發平台：macOS 可執行原始碼與測試，但不可直接產生 Windows 執行檔
- 正式交付格式：PyInstaller `onefile` 單一 `.exe`

Windows PyInstaller 的專案根目錄入口是 `mian.py`；`app/main.py` 保留為應用程式模組入口，供原始碼執行與被根目錄入口呼叫。
應用程式圖示來源為 `assets/nccu-hr-audit-icon.ico`，會同時設定 `.exe`、視窗左上角與 Windows 工具列圖示。

## 開發環境測試

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
```

## Windows 建置

在 Windows 專案根目錄執行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

腳本會：

1. 建立或使用專案 `.venv`。
2. 安裝 `requirements-build.txt` 的固定版本依賴。
3. 執行完整自動化測試。
4. 建立 PyInstaller `onefile`、`windowed` 版本。
5. 收集動態載入的 `rules` 模組。
6. 將 YAML 設定檔嵌入單一執行檔。
7. 將 `assets/nccu-hr-audit-icon.ico` 設定為 `.exe` 與 GUI 圖示。

建置結果位於：

```text
dist/政大人事資料檢核工具.exe
```

正式交付時只需複製這個 `.exe`。

完整 Windows 交付與驗收流程請參閱 [docs/windows-delivery.md](docs/windows-delivery.md)。

## 內嵌設定檔

以下設定檔會在建置時嵌入執行檔：

```text
data/source_registry.yaml
data/health_insurance_identity_map.yaml
rules/registry.yaml
```

這些檔案仍以 Repository 內的檔案作為單一設定來源；內容變更後必須重新建置 `.exe`。`spec.md`、`CONTEXT.md`、測試程式與原始 Raw Data 不會被放入正式執行檔。

## Raw Data 與敏感資料

`Raw Data/` 已列入 `.gitignore`，不得將實際人事資料提交到 GitHub。執行結果 `異常案件檢核結果.xlsx` 也不應提交到 Repository。即使 Repository 設為 private，仍應在 push 前執行 `git status` 確認沒有敏感資料。
