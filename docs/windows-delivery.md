# Windows 交付與驗收

## 1. 從 private GitHub Repository 取得專案

在 Windows 安裝 Git for Windows，使用有權限讀取 private Repository 的 GitHub 帳號：

```powershell
git clone https://github.com/tzuuuu/nccu-hr-audit.git
cd nccu-hr-audit
```

也可以將 remote 改用 SSH URL。不要把 GitHub Personal Access Token 寫入指令、文件或 Repository。

## 2. 建立 Windows 建置環境

使用 Python 3.12 64-bit：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

`requirements-build.txt` 會同時安裝執行依賴與固定版本的 PyInstaller。不要使用全域 Python 套件取代專案 `.venv`。

## 3. 建置

在 Repository 根目錄執行：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
```

建置腳本會先執行測試；測試失敗時不會產生新的交付版。若只需要重建、已經完成依賴安裝與測試，可使用：

```powershell
powershell -ExecutionPolicy Bypass -File .\build_windows.ps1 -SkipInstall -SkipTests
```

腳本會清除專案根目錄下的 `build/` 與 `dist/` 建置產物，再產生：

```text
dist/
└── 政大人事資料檢核工具/
    ├── 政大人事資料檢核工具.exe
    ├── data/
    │   ├── source_registry.yaml
    │   └── health_insurance_identity_map.yaml
    └── rules/
        └── registry.yaml
```

PyInstaller 會將 Python 程式與 R001～R003 模組打包到 onedir 內容中；三個 YAML 設定檔則刻意放在執行檔旁，符合外部設定可維護要求。

## 4. 乾淨 Windows 驗收

將整個 `dist/政大人事資料檢核工具/` 複製到未安裝 Python、PySide6、Pandas 或 openpyxl 的 Windows 10／11 64-bit 測試環境，確認：

- 可以啟動 GUI。
- 不會要求安裝 Python 或其他 Python 套件。
- 可以選取並讀取 7 份 `.xlsx` Raw Data。
- GUI 會顯示檢核進度，且最後進度為 100%。
- R001 預期為朱灣、日坡、丹坡、雲川、丹岩。
- R002 預期為 35 位員工。
- R003 預期為石曦、原森。
- 可以選擇輸出位置並產生 `異常案件檢核結果.xlsx`。
- Excel 包含「保費比對」與「系統錯誤」兩個工作表。
- 原始 Raw Data 未被覆寫。
- 正式執行不顯示 Python traceback、DataFrame exception 或開發者 terminal。
- 移除或改名任一外部 YAML 後，系統會顯示可理解的設定錯誤，而不是未處理的 traceback。

## 5. 交付內容

正式交付給使用者的是整個 `dist/政大人事資料檢核工具/` 資料夾，可再壓縮成 ZIP。`spec.md`、`CONTEXT.md`、`docs/`、`tests/` 與 Raw Data 不需要放入使用者執行版；它們保留在 private Repository 作為開發與維護文件。

交付前請確認：

```powershell
git status --short
```

沒有把 `Raw Data/`、`異常案件檢核結果.xlsx`、`.venv/` 或其他人事資料提交到 Repository。
