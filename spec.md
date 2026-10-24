# 政大人事資料檢核工具 — 系統規格書

> 文件名稱：`spec.md`  
> 專案性質：政大人事室本地端資料檢核桌面應用  
> 文件狀態：需求整合版（R001～R003、DS07、員工識別與姓名來源已確認）  
> 本版範圍：本文件為本專案主要規格來源，包含已確認的需求、Rule、輸出格式、錯誤處理與 Windows 交接規範。`CONTEXT.md`、ADR 與驗收測試文件作為補充記錄，不得與本文件衝突。

---

## 1. 專案背景

政大人事室每月會取得多份人事保險相關 Raw Data，目前需由處室人員人工進行跨資料比對，以找出符合特定條件的異常案例。

本專案目標為開發一套 **本地端桌面應用程式**，由處室人員每月匯入固定類型的 Raw Data，系統依照預先定義的異常判斷規則，自動執行跨檔案、跨欄位比對，最後輸出異常案例結果。

系統主要使用情境為：

1. 使用者定期開啟應用程式。
2. 匯入當月份所需 Raw Data。
3. 系統確認檔案是否齊全。
4. 系統驗證資料格式與必要欄位。
5. 系統執行異常案例判斷規則。
6. 系統顯示與匯出比對結果。
7. 本次工作完成後關閉應用程式。

本系統不是長時間常駐服務，也不是 Client–Server 架構。

---

## 2. 核心設計原則

### 2.1 本地端執行

所有 Raw Data、資料處理、規則判斷與結果輸出皆於使用者本機完成。

正式版不得依賴：

- 雲端 API
- 外部伺服器
- Web Service
- 外部資料庫
- CDN
- 線上登入服務

### 2.2 資料不上雲

人事資料不得由應用程式主動傳送至任何外部服務。

系統正式版不得啟用：

- Telemetry
- Analytics
- 自動上傳 Crash Report
- 外部 AI API
- 雲端儲存

### 2.3 全 Python 技術架構

為降低部署與維護時因多程式語言或多 Runtime 所造成的環境問題，本專案採用全 Python 架構。

### 2.4 規則可擴充

異常案例數量預期會持續增加。

系統架構必須支援：

- 新增異常規則時，不需修改 Rule Engine 核心邏輯。
- 每一條規則可使用一個以上 Raw Data。
- 每一條規則可使用各 Raw Data 中的一個以上欄位。
- 規則間不得依賴英文業務名稱作為程式識別。
- 維護人員可透過規則對照表快速找到對應程式。

---

# 3. 技術架構

## 3.1 技術選型

| 項目 | 技術 |
|---|---|
| 程式語言 | Python |
| GUI | PySide6 |
| Raw Data Input | Pandas + openpyxl + xlrd；CSV 使用 Python `csv` 解析後建立 DataFrame |
| Data Processing | Pandas |
| Schema Validation | Python 自訂 Validator，必要時搭配 Pydantic |
| Rule Engine | 自訂 Python Rule Engine |
| 結果輸出 | openpyxl / XlsxWriter |
| 本地資料庫 | 第一版不使用 |
| 執行期間資料 | 記憶體內 DataFrame |
| 打包 | PyInstaller |
| 開發平台 | macOS |
| 正式發布平台 | Windows 10 / 11（第一版以 64-bit 為目標） |
| 網路需求 | 無 |
| Backend API | 無 |
| Server | 無 |

---

## 3.2 開發與發布平台

### 3.2.1 平台策略

本專案採以下平台策略：

```text
macOS：日常開發、Rule 測試、GUI 開發
Windows 10 / 11：正式打包、Windows GUI 驗收、正式交付
```

macOS 開發環境不得作為 Windows 正式執行環境的假設。原始碼、設定檔與資料處理邏輯必須保持平台無關；正式 Windows 執行檔必須在 Windows 環境建置與驗收。

PyInstaller 發布流程必須依目標作業系統分別建置。不得將 macOS 建置結果直接視為 Windows 版本，也不得把 macOS 絕對路徑、shell 指令或平台專用二進位檔寫入正式程式。

### 3.2.2 開發環境契約

專案必須提供可由接手者重建的環境資訊：

- 固定 Python major / minor 版本。
- 使用 `requirements.txt` 或等效依賴鎖定檔記錄套件版本。
- 開發與 Windows 打包使用相同的 Python 與套件版本組合。
- 不依賴開發者個人電腦的全域 Python 套件。
- 不依賴 macOS 專用路徑、命令或工具。

### 3.2.3 Windows 交接建置流程

Windows 接手者至少應能依下列流程完成建置：

1. 安裝專案指定的 Python 版本。
2. 建立專案專用 virtual environment。
3. 依依賴鎖定檔安裝套件。
4. 執行自動化測試與三個 Rule 驗收測試。
5. 以 Repository 根目錄 `mian.py` 為入口，在 Windows 執行 PyInstaller `onefile` 建置。
6. 在乾淨的 Windows 環境啟動打包結果，驗證 GUI、7 份 Raw Data 匯入、進度百分比、Rule 結果與 Excel 輸出。

### 3.2.4 內嵌設定檔

第一版正式 Windows 交付採用 PyInstaller `onefile`。下列設定檔會嵌入單一執行檔，執行時由 PyInstaller 解壓至暫存資源目錄後讀取：

```text
data/source_registry.yaml
data/health_insurance_identity_map.yaml
rules/registry.yaml
```

正式 Windows 版本必須從 PyInstaller onefile 的內嵌資源路徑讀取上述檔案，不得依賴使用者的目前工作目錄、開發者個人絕對路徑或執行檔旁的外部設定檔。設定檔內容若有變更，必須重新建置並重新驗收 Windows 執行檔；檔案不存在、格式錯誤或設定衝突時，依 system error 規則處理。

DS07 是使用者每次執行時上傳的 Raw Data，不放入應用程式內建資料夾，也不得在程式碼中另存一份固定副本。`health_insurance_identity_map.yaml` 僅負責 DS05 推導後身份與 DS02 原始計費註記之間的 canonical 標準化，不取代 DS07。

## 3.3 系統高階流程

```mermaid
flowchart TD
    A["啟動 PySide6 桌面應用"] --> B["匯入 7 份 Raw Data"]
    B --> C{"7 份資料是否齊全？"}

    C -->|否| D["顯示缺漏 Alert"]
    D --> B

    C -->|是| E["Schema / 必要欄位驗證"]
    E --> F{"資料格式是否有效？"}

    F -->|否| G["顯示錯誤檔案與缺少欄位"]
    G --> B

    F -->|是| H["載入 DataContext"]
    H --> I["載入並驗證 Rule Registry / DS07 / canonical 身份對照表"]
    I --> J{"規則設定是否有效？"}
    J -->|否| K["停止檢核並顯示設定錯誤"]
    J -->|是| L["Rule Engine"]
    L --> M["跨資料、跨欄位比對"]
    M --> N["Result Aggregator"]
    N --> O["結果預覽"]
    O --> P["匯出 Excel"]
```

---

# 4. Raw Data 定義

目前固定 Raw Data 共 7 項。

| Data Source ID | Raw Data 名稱 |
|---|---|
| `DS01` | 保費比對 |
| `DS02` | 健保帳單 |
| `DS03` | 勞保帳單 |
| `DS04` | 員工保險樣態 |
| `DS05` | 眷屬健保樣態 |
| `DS06` | 勞健保費率 |
| `DS07` | 健保計費身分對照表 |

系統內部以 `DS01` ～ `DS07` 作為穩定識別碼。

Raw Data 的中文名稱屬於業務顯示名稱，不作為程式模組名稱或檔案名稱依據。

---

## 4.1 Data Source Registry

必須以機器可讀格式集中管理 Raw Data。

範例：

```yaml
DS01:
  name: "保費比對"

DS02:
  name: "健保帳單"
  file_extensions: [".xlsx", ".csv"]
  csv_row_width_policy: "trailing_summary"
  csv_trailing_summary_rows: 2
  csv_trailing_summary_extra_columns: 5

DS03:
  name: "勞保帳單"
  file_extensions: [".xlsx", ".xls"]

DS04:
  name: "員工保險樣態"

DS05:
  name: "眷屬健保樣態"

DS06:
  name: "勞健保費率"

DS07:
  name: "健保計費身分對照表"
```

建議檔案位置：

```text
data/source_registry.yaml
```

### 4.1.1 支援檔案格式

`file_extensions` 是每個資料來源允許上傳的副檔名；未設定時預設為 `.xlsx`。目前格式契約如下：

| Data Source ID | 支援格式 | 讀取方式 |
|---|---|---|
| `DS01`、`DS04`～`DS07` | `.xlsx` | Excel 工作簿；使用第一個工作表 |
| `DS02` | `.xlsx`、`.csv` | Excel 使用第一個工作表；CSV 支援 UTF-8、Big5／CP950 常見編碼，並接受一般資料列 23 欄、檔尾最後 2 列統計列 28 欄 |
| `DS03` | `.xlsx`、`.xls` | Excel 使用第一個工作表；`.xls` 為 Excel 97–2003 格式 |

CSV 載入時不將 `#N/A` 自動轉換為空值，並沿用與 Excel 相同的標題列、資料起始列及必要欄位驗證。DS02 健保局原始 CSV 的正式欄位為標題列中 23 個有名稱欄位；檔尾最後 2 列可各自多出 5 個統計欄位，載入器必須保留這兩列的來源列位置，但只將 23 個有名稱欄位提供給 DataContext 與 Rule。這兩列由既有 DS02 語意規則排除，不得當成員工資料，也不得因欄位數不同列為 system error。除檔尾指定的 2 列外，其他資料列必須符合 23 欄；若來源檔案整體已被試算表軟體補齊為 28 欄，也應視為相容格式。GUI 的檔案選擇器必須依 `file_extensions` 顯示各資料來源可用格式；其他來源不得因 DS02 或 DS03 的擴充格式而放寬副檔名限制。

### 4.1.2 欄位名稱、欄位實例與內部欄位名稱

Raw Data 的欄位必須同時保留三種資訊：

1. **原始欄位名稱**：從來源檔案標題列讀取的欄位名稱，供追溯與 Excel Output 還原使用。
2. **欄位實例識別**：以同一來源內相同欄位名稱由左至右出現的順序區分欄位。單一欄位可使用原始欄位名稱；重複欄位使用 `欄位名稱-1`、`欄位名稱-2`、`欄位名稱-3` 等 1-based 編號。
3. **內部唯一欄位名稱**：提供 DataContext、Rule 與 DataFrame 使用。第一次出現的欄位保留欄位名稱，後續重複欄位依序加上 `__2`、`__3` 等後綴。

例如同一份資料有兩個 `計費年月`：

| 欄位位置 | 原始欄位名稱 | 欄位實例識別 | 內部唯一欄位名稱 |
|---:|---|---|---|
| 1 | `計費年月` | `計費年月-1` | `計費年月` |
| 15 | `計費年月` | `計費年月-2` | `計費年月__2` |

欄位轉換必須以來源、欄位位置與出現順序保存，不能只建立「原始欄位名稱 → 內部欄位名稱」的單一字典，避免重複欄位互相覆蓋。Loader 必須保留每一欄的對照資訊，至少包含來源 ID、欄位位置、原始欄位名稱、欄位實例識別與內部唯一欄位名稱。

重複欄位不是檔案讀取錯誤，也不因此自動選擇其中一欄。系統應記錄欄位轉換 warning，例如：

```text
欄位名稱轉換：DS02 第 15 欄「計費年月」→「計費年月__2」
```

Rule Registry 的欄位參照必須指向唯一欄位實例。欄位只出現一次時可使用 `計費註記`；欄位重複時必須使用 `計費年月-2`，不得只寫 `計費年月`。若 Rule 參照未指定的重複欄位無法唯一解析，Rule Dependency Check 必須在執行前回報設定錯誤，不得自行選擇第一欄或最後一欄。

目前 R001～R003 使用的必要欄位在現行 Raw Data 中可唯一解析，因此不因 DS02 `計費年月` 重複而改變既有 Rule 判斷。

## 4.2 第一版實際使用欄位與關聯

第一版三條 Rule 使用的實際欄位如下。欄位參照以 Raw Data 的標題列與欄位實例為準，不以檔名或中文業務名稱推測。Rule 執行時使用 Loader 建立的內部唯一欄位名稱；姓名欄位即使存在於其他 Raw Data，也不作為第一版 Rule 的關聯、判斷或去重依據。

| Data Source | 判斷欄位 | 顯示／追溯欄位 |
|---|---|---|
| DS01 保費比對 | `身分證號`、`健自比對結果`、`健雇比對結果` | `姓名`（員工姓名唯一來源） |
| DS02 健保帳單 | `身分證號`、`投保金額/平均保險費`、`計費註記`、`身分別` | 無 |
| DS03 勞保帳單 | 第一版三條 Rule 暫未使用，仍須完成上傳與基本 Schema 驗證 | 無 |
| DS04 員工保險樣態 | `身分證號`、`月支薪` | 無；`姓名`不參與第一版 Rule |
| DS05 眷屬健保樣態 | `員工身分證號`、`眷屬身分證號`、`健保`、`資料來源`、`地區補助`、`障礙等級`、`健保計費身份` | 無；`員工姓名`與眷屬姓名不參與第一版 Rule |
| DS06 勞健保費率 | `下限`、`上限`、`保額`、`健保自付` | 無 |
| DS07 健保計費身分對照表 | `代號`、`名稱`、`補助比率`、`補助上限`、`原類別`、`正常使用` | 無 |

### 4.2.1 判斷欄位與顯示欄位

Rule 使用欄位分為兩類：

1. **判斷欄位**：用於資料關聯、條件判斷、數值比較與異常判定。
2. **顯示欄位**：不參與 Rule 判斷，只用於 GUI、Excel 或 system error 顯示。

本專案的核心原則是：

> `身分證號` 決定這筆資料屬於哪位員工；`姓名` 只負責結果顯示，不參與任何 Rule 判斷、關聯或去重。

三條 Rule 的欄位角色如下：

| Rule | 判斷欄位 | 顯示欄位 |
|---|---|---|
| R001 | DS01 `身分證號`、`健自比對結果`，以及 Registry `required_fields` 所列其他欄位 | DS01 `姓名` |
| R002 | DS01 `身分證號`、`健雇比對結果`，以及 Registry `required_fields` 所列其他欄位 | DS01 `姓名` |
| R003 | DS01 `身分證號`、`健自比對結果`，以及 Registry `required_fields` 所列其他欄位 | DS01 `姓名` |

DS01 `姓名` 是整份資料的必要顯示欄位，但不屬於上述三條 Rule 的業務判斷條件。員工姓名的唯一來源為產生該筆結果之 DS01 資料列；不得以 DS02、DS04 或 DS05 的姓名取代、補入或覆寫 DS01 姓名。

### 4.2.2 全域身分值規則：`#N/A` 已銷毀、不可關聯

所有身分證字號欄位中的 `#N/A`，代表該筆人員已銷毀。`#N/A` 是全域保留標記，不是一般文字身分證字號。

除 `#N/A` 外，合法身分值為一個以上的英文字母與數字組合，不限制長度與排列順序，不允許連字號、斜線或其他特殊字元。英文字母不分大小寫；`normalize_identity` 清除首尾空白後，統一轉為大寫，作為所有關聯、索引與結果唯一鍵使用的內部值。因此可同時支援既有的 `1 個英文字母 + 9 個數字`、外國人舊式 `2 個英文字母 + 8 個數字`，以及其他英數字護照號碼。

`#N/A` 必須遵守以下規則：

1. 不參與任何資料關聯或查找。
2. 不作為任何索引、Dictionary Key、Join Key 或結果唯一鍵。
3. 不參與 R001、R002、R003 的異常判斷。
4. 不參與 R003 的眷屬人數計算，也不影響本人列與眷屬區段的有效計數。
5. 不列為身分證字號格式錯誤。
6. 不列為 system error。
7. 原始 Excel 內容仍須保留，不得直接修改任何 Raw Data。
8. 輸出時該筆資料仍保留，但不得因 `#N/A` 產生異常案例。

系統內部必須建立唯一的共用身分處理入口，所有 Rule、Join、Index、Dictionary 建立與 R003 人數計算都必須先經過同一個標準化函式。規格介面如下，實際函式位置由程式架構決定：

```ini
DESTROYED_ID_MARKER = "#N/A"
```

```python
def normalize_identity(value):
    value = clean(value)

    if value == "" or value == DESTROYED_ID_MARKER:
        return None

    if not ID_PATTERN.fullmatch(value):
        raise InvalidIdentityError(...)

    return value.upper()
```

其中：

- `None` 代表不可關聯，不得進入任何索引、Join 或結果唯一鍵。
- 符合英數字格式的身分值才可回傳並參與關聯；回傳值統一為大寫。
- `#N/A` 與一般空白值都不可關聯，但只有 `#N/A` 明確代表已銷毀；其他空白欄位仍依各 Rule 的必要資料缺漏政策處理。
- Raw Data 的原始 `#N/A` 必須保留；標準化結果只存在於 DataContext 或 Rule 執行期間，不得回寫原始欄位。

各 Rule 的明確排除範圍如下：

- **R001**：`DS01.身分證號`、`DS02.身分證號`、`DS05.員工身分證號`、`DS05.眷屬身分證號` 任一為 `#N/A` 時，不得建立或命中關聯，也不得產生 R001 結果。
- **R002**：`DS01.身分證號`、`DS02.身分證號`、`DS04.身分證號` 任一為 `#N/A` 時，不得互相匹配，也不得產生 R002 結果。即使三個來源都為 `#N/A`，也不得視為同一位員工。
- **R003**：DS01、DS02、DS05 的身分證字號關聯都必須排除 `#N/A`。DS02 中身分證號為 `#N/A` 的資料列，不得視為本人列，也不得因其位於本人列後而計入空白 `身分別` 的眷屬數量。

第一版 Rule 關聯鍵：

- R001：`DS01.身分證號 = DS05.員工身分證號`；`DS05.眷屬身分證號 = DS02.身分證號`。
- R002：`DS01.身分證號 = DS04.身分證號 = DS02.身分證號`。
- R003：`DS01.身分證號 = DS05.員工身分證號`；DS02 依資料列順序與 `身分別` 進行本人／眷屬計數。

資料月份只保留為來源資訊。第一版不驗證 DS01～DS05 是否屬於同一月份，也不以月份一致性作為 Rule Engine 的執行前置條件。DS07 為對照設定資料，不參與月份一致性驗證。`~$` 開頭的 Excel 暫存檔不得視為正式 Raw Data。

## 4.3 DS07 健保計費身分對照表

DS07 是第七個必須上傳的 Raw Data，第一版對應檔案為：

```text
Raw Data/眷一眷二健保減免身分對照.xlsx
```

系統不依賴檔名辨識來源，使用者必須在「健保計費身分對照表」Upload Slot 選取檔案。該檔案目前第 1 列為分類標題，第 2 列為欄位標題；第一版 Schema 必須以第 2 列讀取，至少需要：

- `代號`
- `名稱`
- `補助比率`
- `補助上限`
- `原類別`
- `正常使用`

`代號` 必須以文字保留，避免 `001` 被轉成數字 `1`。其他未列入第一版 Schema 的欄位不參與目前三條 Rule。

本規格所稱 `代表&名稱`，實際定義為 DS07 的 `代號` 與 `名稱` 去除首尾空白後直接串接。例如：`011` + `北市６５歲` = `011北市６５歲`。

### 4.3.1 DS07 參與查找的資料列

地區補助查找只使用 `原類別` 非空白且 `正常使用 == "1"` 的資料列。`原類別` 為空白的資料列不參與地區補助查找；`正常使用 == "0"` 的資料列視為停用，不得命中。另一方面，`001`、`004`、`005`、`006` 是障礙等級與預設分支的直接身份代號，即使其 `原類別` 為空白，只要 `正常使用 == "1"` 仍可作為直接身份查找資料。`補助比率` 與 `補助上限` 是計算候選身份補助效益的設定欄位，必須以數值讀取。

同一個有效 `原類別` 必須只對應一筆 DS07 資料；同一個直接身份代號也必須只對應一筆有效資料。若有多筆有效資料，視為 DS07 設定衝突，停止整次檢核。若查找不到有效資料，則依單筆資料錯誤政策輸出 system error，並繼續處理其他資料列。

### 4.3.2 DS05 身分推導

以下處理只適用於 `DS05.資料來源 == "眷一"` 且原始 `DS05.健保計費身份` 去除首尾空白後等於 `無此欄位` 的資料列：

1. `DS05.地區補助` 非空白時，取去除首尾空白後的第一碼，對照 DS07.`原類別`，將 DS07.`代號` + DS07.`名稱` 作為推導後的健保計費身份。
2. `DS05.地區補助` 為空白且 `DS05.障礙等級` 為空白時，使用 DS07 有效直接身份代號 `001` 的 `代號+名稱`，推導為 `001一般`。DS07 必須存在有效的 `001` 一般資料，否則列為 system error。
3. `DS05.地區補助` 為空白且 `DS05.障礙等級` 非空白時，依 R001 Registry 的 `disability_identity_map` 對照推導。第一版設定如下，對照內容不得寫死在 Python Rule 中：

   | 障礙等級 | 推導後健保計費身份 |
   |---|---|
   | `1輕度` | `006身心輕度` |
   | `2中度` | `005身心中度` |
   | `3重度` | `004身心極重或重` |
   | `4極重度` | `004身心極重或重` |

4. `地區補助` 與 `障礙等級` 同時非空白時，不固定採用任一分支，必須比較兩個候選身份的補助後健保自付金額：
   1. 先以該員工的 `DS01.身分證號 = DS02.身分證號` 找到健保帳單資料，再以 `DS02.投保金額/平均保險費 = DS06.保額` 對應 `DS06` 費率資料，取得該保額的 `DS06.健保自付` 作為原始健保自付金額。金額欄位先轉為數值後比較，不以格式化後的文字比較。此對應必須唯一；查無或多筆不唯一時，該資料列列為 system error。
   2. 地區補助候選身份依本節第 1 點取得；障礙等級候選身份依本節第 3 點取得。兩個候選身份各自使用其 DS07 的 `補助比率` 與 `補助上限` 計算補助金額：`補助比率 > 0` 時，以原始健保自付金額乘以補助比率；否則使用補助上限。第一版原始資料的兩類設定分別為「比率補助」或「固定上限補助」，不將兩者相加。
   3. 各候選身份的補助後健保自付金額為：`原始健保自付金額 - 補助金額`。不得將結果向下限縮為 0；例如原始健保自付 458、北市 65 歲補助上限 826 時，結果為 `458 - 826 = -368`。
   4. 選擇補助後健保自付金額較少的候選身份，作為 DS05 的推導後健保計費身份。若兩者金額相同，因無法依本規則唯一決定身份，列為該資料列的 system error。
5. 無法辨識的地區補助第一碼、未知障礙等級、缺少對應資料或無法取得唯一健保自付基準，列為該資料列的 system error，不將其視為 `001一般`。

DS05 原始欄位不得被覆寫。推導值只寫入 DataContext 的標準化欄位，供 R001 後續使用。`資料來源 != "眷一"` 或原始健保計費身份不是 `無此欄位` 的資料列，保留原始健保計費身份，不套用上述推導。

## 4.4 健保計費身份標準化對照層

DS07 產生的 `代號+名稱` 不保證與 DS02.`計費註記` 的原始文字完全相同。例如 DS07 可產生 `011北市６５歲`，而 DS02 可能使用 `北市長者`。因此 R001 仍需透過可維護的標準化對照層，將 DS05 推導後身份與 DS02 原始計費註記轉為同一個 `canonical` 後再比較。

檔案位置：

```text
data/health_insurance_identity_map.yaml
```

第一版格式：

```yaml
identities:
  - canonical: "統一身份名稱"
    ds05_aliases:
      - "眷屬健保樣態原始或推導後的身份值"
    ds02_aliases:
      - "健保帳單中的原始值"
```

維護規則：

- 只收錄目前 Raw Data 已確認為相同身份的配對。
- 未確認的值、只出現在單一來源的值、空白與 `無此欄位` 不得先放入第一版對照表。
- 同一個原始值不得對應到兩個不同的 `canonical`；發生衝突時停止整次檢核。
- 對照表整體不存在、無法讀取或格式錯誤時停止整次檢核。
- 單筆 R001 資料中，DS05 與 DS02 身份值都非空白時，若其中任一身份未定義於 canonical 對照表，直接判定為 R001 異常案例；未對照值不得自動加入 canonical 對照表，也不得因此寫入 system error。

---

# 5. GUI 設計規格

## 5.1 GUI Framework

桌面介面使用：

> **PySide6**

---

## 5.2 主要視覺風格

目前已確認主要 UI 採：

> **現代卡片式行政工具介面**

主要視覺原則：

- Windows Desktop Application
- 淺灰背景
- 白色卡片
- 藍色作為 Primary Color
- 綠色表示成功／已上傳
- 紅色表示缺漏／錯誤
- 大間距
- 圓角元件
- 低資訊密度
- 主要功能清楚
- 避免工程工具感或密集企業系統感

---

## 5.3 左側導覽

第一版主要保留：

- 資料匯入
- 檢核結果

其他功能如：

- 歷史紀錄
- 系統設定

可於後續確認需求後再加入。

---

## 5.4 首頁標題

主標題：

> 政大人事資料檢核工具

副標題：

> 本地端執行｜資料不上雲

---

# 6. 資料匯入頁

## 6.1 固定 7 個上傳欄位

資料匯入頁應固定顯示 7 個獨立 Upload Slot。

排列建議為 3 × 3，最後一格保留給 DS07：

```text
保費比對        健保帳單        勞保帳單

員工保險樣態    眷屬健保樣態    勞健保費率

健保計費身分對照表
```

---

## 6.2 不依賴檔名辨識資料

使用者在哪一個 Upload Slot 選擇檔案，系統即直接知道該檔案所代表的 Data Source。

例如：

```python
uploaded_files = {
    "DS01": "...",
    "DS02": "...",
    "DS03": "...",
    "DS04": "...",
    "DS05": "...",
    "DS06": "...",
    "DS07": "...",
}
```

即使原始檔案名稱為：

```text
9月最終版.xlsx
123.xlsx
新版資料.xlsx
```

亦不得影響系統判斷資料來源。

---

## 6.3 Upload Card

每一個 Raw Data 使用相同的可重用 PySide6 元件。

概念：

```text
FileUploadCard
├── Data Source 名稱
├── 上傳狀態
├── 原始檔案名稱
├── 檔案資訊
├── 選擇檔案
├── 重新選擇
└── Schema 驗證狀態
```

---

## 6.4 Upload 狀態

至少需支援：

```text
尚未選擇
已選擇
驗證中
格式正確
格式錯誤
```

---

## 6.5 上傳進度摘要

畫面右上應顯示：

```text
已上傳 X / 7
缺少資料 X 份
```

例如：

```text
已上傳 5 / 7
缺少資料 2 份
```

---

# 7. 上傳完整性防呆

## 7.1 開始檢核前檢查

使用者點擊：

> 開始資料檢核

系統必須先確認七份必要資料皆已上傳。

若任一資料缺少：

1. 不得進入 Rule Engine。
2. 顯示 Alert。
3. Alert 必須列出所有缺少的資料名稱。

例如：

```text
資料尚未完整

請先匯入以下資料：

• 勞保帳單
• 勞健保費率
```

---

## 7.2 畫面即時提示

除了點擊執行時的 Alert，主畫面底部亦可顯示即時 Inline Alert。

例如：

```text
請先完成所有必要資料上傳：
勞保帳單、勞健保費率
```

---

# 8. Schema Validation

單純確認「有上傳檔案」不足以避免誤用，因此每份 Raw Data 皆需具備 Schema Validation。

使用者完成檔案選擇後，系統應立即檢查：

- 檔案是否可讀取
- 是否為支援格式
- Sheet 是否可讀取
- 必要欄位是否存在
- 欄位是否重複
- 欄位名稱是否符合預期

第一版至少必須完成必要欄位存在性、欄位實例解析與欄位名稱轉換對照驗證。欄位標題重複時不得阻止載入，但必須建立欄位實例與內部唯一欄位名稱，並記錄轉換 warning。

---

## 8.1 Schema 錯誤處理

若檔案缺少必要欄位：

```text
員工保險樣態.xlsx

資料格式錯誤

缺少欄位：
• 月支薪
```

該 Upload Slot 不得視為「有效上傳」。

Rule Engine 亦不得直接執行而產生 Python `KeyError`。

若同一份 Raw Data 的標題列出現兩個以上相同欄位名稱，Loader 必須依欄位位置與出現順序建立唯一的內部欄位名稱，例如 `計費年月`、`計費年月__2`。這只是 DataContext 與 Rule 使用的內部名稱，不得覆寫原始欄位名稱。系統必須記錄每一欄的原始名稱與內部名稱對照，並將欄位轉換記錄為 Schema Validation warning；重複欄位本身不阻止資料繼續處理。

---

## 8.2 DS01 員工識別與姓名資料品質驗證

DS01 是員工主表，也是員工姓名的唯一來源。Schema Validation 通過欄位存在性檢查後，Rule Engine 執行前仍必須完成以下 DS01 資料品質驗證：

1. 以去除首尾空白後的 `DS01.身分證號` 作為員工識別鍵；姓名不參與識別鍵。
2. 身分證號為有效、非空白值時，`DS01.姓名` 不得為空白。身分證號有效但姓名空白，視為 DS01 資料品質錯誤。
3. 同一身分證號出現多筆資料時：
   - 所有資料列的姓名去除首尾空白後完全相同：視為同一員工的重複來源列，允許繼續處理。
   - 同一身分證號對應到不同姓名：視為 DS01 資料品質錯誤。
4. 不得採用第一筆、最後一筆或任意一筆姓名解決同一身分證號的姓名衝突。
5. DS01 姓名空白或姓名衝突時，該 DS01 檔案拒絕進入 Rule Engine；不得由 DS02、DS04 或 DS05 補入姓名。
6. 驗證錯誤至少記錄 DS01 原始來源列號、身分證號與錯誤原因，並以 GUI 可理解的中文訊息提示使用者修正原始資料。

DS01 身分證號經 `normalize_identity` 標準化為 `None` 的 `#N/A` 資料列，不適用有效員工的姓名必填、重複身分證號衝突或身分證字號格式錯誤驗證；該列仍保留於 DataContext／輸出資料，但不得產生 Rule 結果，也不得列為 system error。

上述 DS01 身分證號／姓名一致性錯誤屬於檔案級資料品質錯誤，優先於第 10.5 節的單筆資料錯誤繼續處理政策；只要發生即阻止整份 DS01 進入 Rule Engine。

錯誤訊息範例：

```text
資料驗證失敗，無法執行檢核。

DS01 第 15、28 列：
身分證號 A123456789 對應到不同姓名。
請修正原始資料後重新上傳。
```

---

# 9. DataContext

所有 Raw Data 於通過 Validation 後載入記憶體。

概念：

```python
context = {
    "DS01": df_保費比對,
    "DS02": df_健保帳單,
    "DS03": df_勞保帳單,
    "DS04": df_員工保險樣態,
    "DS05": df_眷屬健保樣態,
    "DS06": df_勞健保費率,
    "DS07": df_健保計費身分對照表,
}
```

DataContext 在執行 R001 前，必須依第 4.3 節建立 DS05 的標準化健保計費身份欄位；不得修改 DS05 原始欄位內容。

Rule 不得自行：

```python
pd.read_excel(...)
```

Rule 只允許從 DataContext 取得資料。

---

# 10. Rule Engine

## 10.1 核心原則

異常案例不進行業務分類。

原因：

- 一條異常可能同時使用健保、勞保、員工、眷屬、費率等多份資料。
- 人為分類容易產生模糊邊界。
- 分類本身沒有必要成為程式 dependency。

因此所有異常案例使用統一 Rule ID。

---

## 10.2 Rule ID

規則使用：

```text
R001
R002
R003
...
R999
```

Rule ID 必須：

- 唯一
- 穩定
- 不因異常名稱修改而改變
- 不以英文業務名稱命名

---

## 10.3 Rule Python 檔

原則：

> 一個異常案例對應一個 Rule Python 檔。

例如：

```text
rules/
├── R001.py
├── R002.py
├── R003.py
├── R004.py
└── ...
```

異常中文名稱不得直接作為 Python 檔名。

英文翻譯亦不得作為主要識別依據。

---

## 10.4 第一版已確認 Rule

### R001 — 眷屬減免身分異常

使用資料：DS01、DS02、DS05、DS07。

執行 R001 前，先依第 4.3.2 節將符合條件的 DS05 `眷一` 資料列建立標準化健保計費身份。R001 比較的是標準化後的身份值；DS05 原始欄位仍須保留。

判斷條件必須全部成立：

1. `DS01.健自比對結果 == "5.金額錯誤"`。
2. 以 `normalize_identity` 處理 `DS01.身分證號`、`DS02.身分證號`、`DS05.員工身分證號` 與 `DS05.眷屬身分證號`；任一值為 `#N/A` 時，不建立或命中任何 R001 關聯，也不產生 R001 結果。
3. 以 `DS01.身分證號 = DS05.員工身分證號` 找到眷屬資料。
4. `DS05.健保 == "1"`。
5. `DS05.眷屬身分證號` 可在 `DS02.身分證號` 找到對應資料。
6. `DS02.計費註記` 與 DS05 標準化後的 `健保計費身份` 都是非空白值。
7. `DS02.計費註記` 與 DS05 標準化後的 `健保計費身份` 都是非空白值；兩邊身份值分別嘗試透過 `data/health_insurance_identity_map.yaml` 轉換為統一身份。
8. 若兩邊都成功轉換且 canonical 不相等，判定為 R001；若其中任一身份未定義於 canonical 對照表，也直接判定為 R001。未對照值不得自動加入 canonical 對照表。

查無 DS02 資料、`DS02.計費註記` 為空白或 DS05 標準化後的 `健保計費身份` 為空白時，不屬於 R001，也不列為 system error。非空白身份值未定義於對照表時，依上述第 7 點列入 R001，不列為 system error。

R001 的驗收結果：朱灣、日坡、丹坡、雲川、丹岩。

### R002 — 被保險人投保級距異常

使用資料：DS01、DS02、DS04、DS06。

判斷條件：

1. `DS01.健雇比對結果 == "5.金額錯誤"`。
2. 以 `normalize_identity` 處理 `DS01.身分證號`、`DS02.身分證號` 與 `DS04.身分證號`；任一值為 `#N/A` 時，不建立或命中 R002 關聯，也不產生 R002 結果。即使三個來源都是 `#N/A`，也不得視為同一位員工。
3. 以 `DS01.身分證號 = DS04.身分證號 = DS02.身分證號` 關聯資料。
4. 將 `DS04.月支薪` 轉為數值。
5. 以 `DS06.下限 ≤ DS04.月支薪 ≤ DS06.上限` 找到唯一投保級距，上下限皆包含。
6. 取得該級距的 `DS06.保額`，與 `DS02.投保金額/平均保險費` 比較。
7. 兩個數值不相等時，判定為 R002。

月支薪找不到級距或同時符合多個級距時，列為 system error。月支薪、保額或投保金額出現非數字格式時，列為 system error，不轉為 0。

R002 的驗收結果為 35 位員工：山月、山梅、山野、山嵐、丹葉、石沙、光心、光峰、朱坡、朱影、谷霏、谷霖、岩暉、松荷、松曦、林嵐、林曦、金葉、金澄、星澄、春羽、春暉、風潮、原汐、原星、夏禾、海梅、晨嵐、梅心、梅森、雪峰、晴羽、森歌、雲川、雲楓。

### R003 — 健保眷屬人數不一致

使用資料：DS01、DS02、DS05。

判斷條件：$$  $$

1. `DS01.健自比對結果 == "5.金額錯誤"`。
2. 以 `normalize_identity` 處理 `DS01.身分證號`、`DS02.身分證號`、`DS05.員工身分證號` 與 `DS05.眷屬身分證號`；任一關聯值為 `#N/A` 時，不建立或命中 R003 關聯，也不產生 R003 結果。
3. 以 `DS01.身分證號 = DS05.員工身分證號` 關聯眷屬資料。
4. DS05 眷屬人數為同一員工之有效、不重複 `眷屬身分證號` 數量；空白與 `#N/A` 不計入。
5. 以該員工身分證號在 DS02 找到身分證號非 `#N/A` 且 `身分別 == 2` 的本人資料列；DS02 身分證號為 `#N/A` 的資料列不得視為本人列。
6. 從本人資料列之後開始，計算直到下一個有效本人資料列前的空白 `身分別` 列數；DS02 身分證號為 `#N/A` 的資料列即使身分別空白，也不得計入眷屬人數。
7. DS05 眷屬人數與 DS02 眷屬人數不相等時，判定為 R003。

`身分別 == 6`、檔尾統計列或其他非空白值與 R003 無關，排除且不列為 system error。R003 的驗收結果：石曦、原森。

### 10.5 Rule 共通錯誤處理

- 必要資料查無或欄位空白：該 Rule 條件不成立，不列為業務異常。
- DS07 查找失敗或數值格式錯誤：繼續處理其他有效資料，並輸出 system error。
- DS07 或 canonical 對照表整體不存在、格式錯誤、無法讀取或設定衝突：停止整次檢核。
- `非空白` 指值不是 null、NaN、空字串或只包含空白的字串；比對前可移除首尾空白，但不得把無法解析的值默認轉成 0。
- 身分證字號欄位必須先依第 4.2.2 節執行 `normalize_identity`；`#N/A` 即使在原始資料中是非空白文字，也必須視為不可關聯的 `None`，不得當作有效身分證字號。
- R001 雙重補助計算所需的 `DS02.投保金額/平均保險費`、`DS06.保額`、`DS06.健保自付`、`DS07.補助比率` 與 `DS07.補助上限` 若無法解析為數值，列為 system error，不轉成 0。
- DS01 身分證號有效但姓名空白，或同一身分證號對應到不同姓名時，屬於第 8.2 節的檔案級資料品質錯誤，阻止 DS01 進入 Rule Engine，不適用於單筆錯誤繼續處理政策。

Rule 執行階段不得提前去重。每一筆符合條件的來源資料都要先保留，直到 Result Aggregator 輸出前才判斷重複；結果唯一鍵為：

```text
Rule ID + 員工身分證號 + 眷屬身分證號
```

姓名只作為正式輸出的顯示欄位，不參與去重。若 Rule 沒有眷屬身分證號，該欄位使用空值納入內部結果唯一鍵。

GUI 摘要另使用以下唯一鍵：

```text
Rule ID + 員工身分證號
```

同一 Rule、同一員工即使有多筆眷屬或來源命中，GUI 只顯示一次；同一員工命中不同 Rule 時，各 Rule 分別顯示一筆。GUI 的員工姓名一律取自 DS01，不能以姓名作為去重依據。

## 10.6 FindingRecord 的員工識別與姓名來源

每筆內部 FindingRecord 至少應保留：

- `rule_id`
- `employee_id`：取自 DS01 `身分證號`
- `employee_name`：取自產生該筆結果之 DS01 資料列 `姓名`
- `dependent_id`：有眷屬關聯的 Rule 填入 DS05／DS02 對應的眷屬身分證號，沒有則為空值
- 來源列號與必要的 Rule 追溯資訊

Rule 不得以 DS02、DS04 或 DS05 的姓名建立、覆寫或補入 `employee_name`。Result Aggregator 可依內部三欄唯一鍵保留逐筆證據，再依 GUI 摘要唯一鍵產生使用者畫面。

---

# 11. Rule Registry

## 11.1 Single Source of Truth

規則總表應使用機器可讀格式，例如：

```text
rules/registry.yaml
```

此檔案為 Rule 定義之 Single Source of Truth。

---

## 11.2 Registry 基本內容

每條 Rule 至少包含：

- Rule ID
- 中文異常名稱
- Python Module
- 執行函式
- 使用 Data Source
- 必要欄位
- 顯示欄位
- Rule 說明
- 是否啟用
- Rule Version

例如：

```yaml
R001:
  name: "眷屬減免身分異常"

  module: "rules.R001"
  function: "run"

  description: >
    保費比對為金額錯誤，且眷屬健保計費身份與健保帳單計費註記
    經身份對照後不一致。

  required_fields:
    DS01:
      - 身分證號
      - 健自比對結果
    DS02:
      - 身分證號
      - 投保金額/平均保險費
      - 計費註記
    DS05:
      - 員工身分證號
      - 眷屬身分證號
      - 健保
      - 資料來源
      - 地區補助
      - 障礙等級
      - 健保計費身份
    DS06:
      - 保額
      - 健保自付
    DS07:
      - 代號
      - 名稱
      - 補助比率
      - 補助上限
      - 原類別
      - 正常使用

  display_fields:
    DS01:
      - 姓名

  derivation:
    direct_identity_codes: ["001", "004", "005", "006"]
    disability_identity_map:
      "1輕度": "006"
      "2中度": "005"
      "3重度": "004"
      "4極重度": "004"

  enabled: true
  version: "1.0"
```

R002、R003 的 Registry `required_fields` 必須分別依第 10.4 節的實際欄位登錄：

```yaml
R002:
  name: "被保險人投保級距異常"
  module: "rules.R002"
  function: "run"
  required_fields:
    DS01: [身分證號, 健雇比對結果]
    DS02: [身分證號, "投保金額/平均保險費"]
    DS04: [身分證號, 月支薪]
    DS06: [下限, 上限, 保額]
  display_fields:
    DS01: [姓名]
  enabled: true
  version: "1.0"

R003:
  name: "健保眷屬人數不一致"
  module: "rules.R003"
  function: "run"
  required_fields:
    DS01: [身分證號, 健自比對結果]
    DS02: [身分證號, 身分別]
    DS05: [員工身分證號, 眷屬身分證號]
  display_fields:
    DS01: [姓名]
  enabled: true
  version: "1.0"
```

不得使用不存在的別名欄位或以中文案例名稱代替 Rule ID。

---

# 12. Rule 實作介面

Rule 本身採 Function-based Interface。

例如：

```python
RULE_ID = "R001"


def run(ctx):
    premium = ctx["DS01"]
    dependent = ctx["DS05"]

    # 異常判斷邏輯

    return result
```

不要求每一條 Rule 建立 Class。

---

# 13. Rule Loader

Rule Engine 不應手動：

```python
from rules.R001 import run
from rules.R002 import run
from rules.R003 import run
```

應由 Registry 動態載入。

概念：

```python
module = importlib.import_module(rule_config["module"])
rule_func = getattr(module, rule_config["function"])

result = rule_func(context)
```

因此新增 Rule 時：

```text
新增 rules/R078.py
新增 registry.yaml 的 R078
```

Rule Engine 核心程式不需修改。

---

# 14. Rule Dependency Check

每一條 Rule 在執行之前，Rule Engine 應先依 `required_fields` 與 `display_fields` 確認：

1. 所需 Data Source 是否存在。
2. 所需欄位參照是否存在，且能唯一解析到一個欄位實例；重複欄位不得以未編號的原始名稱直接參照。
3. `display_fields` 所列欄位是否可供結果輸出；顯示欄位不參與 Rule 條件判斷，但缺少時不得產生缺少員工姓名的正式結果。

整份 Raw Data 缺少必要欄位時，應在 Schema Validation 階段拒絕該檔案，禁止進入 Rule Engine。Rule Dependency Check 仍需在執行前再次確認 Registry 與 DataContext 一致，避免設定與程式不同步。

若全域來源或欄位缺少：

```text
R001 眷屬減免身分異常

無法執行

原因：
DS05 眷屬健保樣態缺少：
• 健保計費身份
```

不得讓 Rule 執行到一半後才產生 Python `KeyError` 或其他未轉譯的 Exception。單一資料列的查無資料或欄位空白則依第 10.5 節處理：視為該筆 Rule 條件不成立，不列為業務異常。R001 若 DS05 與 DS02 身份值皆非空白但其中任一身份未對照 canonical，依第 10.4 節列為 R001 業務異常，不列為 system error；其他會影響 Rule 正確執行的數值格式錯誤等資料品質問題，才寫入 system error。

---

# 15. Rule 對照文件

## 15.1 維護人員文件

應提供：

```text
docs/RULES.md
```

用途：

> 讓維護人員可以使用中文快速查詢異常名稱與對應程式。

---

## 15.2 RULES.md 建議格式

```markdown
| ID | 異常名稱 | 使用資料 | 程式檔 | 狀態 | 版本 |
|---|---|---|---|---|---|
| R001 | 眷屬減免身分異常 | DS01、DS02、DS05、DS07 | R001.py | 啟用 | 1.0 |
| R002 | 被保險人投保級距異常 | DS01、DS02、DS04、DS06 | R002.py | 啟用 | 1.0 |
| R003 | 健保眷屬人數不一致 | DS01、DS02、DS05 | R003.py | 啟用 | 1.0 |
```

並可進一步產生：

```markdown
## R001 眷屬減免身分異常

使用資料：

- DS01 保費比對
  - 身分證號
  - 健自比對結果

- DS02 健保帳單
  - 身分證號
  - 投保金額/平均保險費
  - 計費註記

- DS05 眷屬健保樣態
  - 員工身分證號
  - 眷屬身分證號
  - 健保
  - 資料來源
  - 地區補助
  - 障礙等級
  - 健保計費身份

- DS06 勞健保費率
  - 保額
  - 健保自付

- DS07 健保計費身分對照表
  - 代號
  - 名稱
  - 補助比率
  - 補助上限
  - 原類別
  - 正常使用

程式：
rules/R001.py

版本：
1.0
```

---

## 15.3 文件產生方式

`RULES.md` 必須由：

```text
registry.yaml
```

自動產生。

避免：

```text
registry.yaml
```

與：

```text
RULES.md
```

內容長期不同步。

---

# 16. Rule 之間的呼叫原則

原則上不建議：

```python
from rules.R003 import run
```

直接形成 Rule → Rule 的強耦合。

若多條 Rule 共用：

- Join
- Mapping
- 比較函式
- 資料清理
- 員工／眷屬關聯邏輯

應抽離至共用模組。

例如：

```text
app/shared/
├── joins.py
├── compare.py
└── helpers.py
```

Rule 使用：

```python
from app.shared.joins import join_employee_dependents
```

避免：

```text
R018 → R003 → R027 → R006
```

的隱性 dependency。

---

# 17. 建議專案目錄

```text
政大人事室/
├── mian.py
├── assets/
│   └── nccu-hr-audit-icon.ico
├── app/
│   ├── main.py
│   ├── ui/
│   │   ├── main_window.py
│   │   ├── upload_page.py
│   │   ├── result_page.py
│   │   └── widgets/
│   │       └── file_upload_card.py
│   ├── data/
│   │   ├── loader.py
│   │   ├── validator.py
│   │   └── context.py
│   ├── engine/
│   │   ├── rule_loader.py
│   │   ├── dependency_checker.py
│   │   ├── rule_engine.py
│   │   └── result_aggregator.py
│   ├── shared/
│   │   ├── joins.py
│   │   ├── compare.py
│   │   └── helpers.py
│   └── export/
│       └── excel_exporter.py
│
├── data/
│   ├── source_registry.yaml
│   └── health_insurance_identity_map.yaml
│
├── rules/
│   ├── registry.yaml
│   ├── R001.py
│   ├── R002.py
│   ├── R003.py
│   └── ...
│
├── tests/
│   ├── test_rules.py
│   └── fixtures/
│
├── docs/
│   ├── RULES.md
│   └── acceptance-tests.md
│
├── requirements.txt
├── build_windows.ps1
└── README.md
```

`mian.py` 是 Windows PyInstaller 的專案根目錄入口，負責呼叫 `app.main.main()`；`app/main.py` 保留應用程式建立與啟動邏輯，不直接作為 Windows 打包 script。

`data/` 與 `rules/registry.yaml` 是 Repository 內的單一設定來源，建置時嵌入 onefile 執行檔；`assets/nccu-hr-audit-icon.ico` 是正式圖示資源，建置時同樣嵌入並套用於 `.exe`、視窗左上角與 Windows 工具列。`app/` 內的 Python 模組不得將這些內容複製成另一份硬編碼設定。`rules/R001.py` 等檔案是規則實作，`rules/registry.yaml` 是規則註冊設定。

---

# 18. 資料處理流程

```mermaid
flowchart LR
    U["7 個固定 Upload Slot"] --> V["File Validation"]

    V --> N["Normalize"]
    D7["DS07 健保計費身分對照表"] --> N
    N --> C["DataContext"]

    R["Rule Registry"] --> E["Rule Engine"]
    M["canonical 身份對照表"] --> E

    C --> E

    E --> R1["R001.py"]
    E --> R2["R002.py"]
    E --> R3["R003.py"]
    E --> RN["Rxxx.py"]

    S["app/shared 共用邏輯"] --> R1
    S --> R2
    S --> R3
    S --> RN

    R1 --> A["Result Aggregator"]
    R2 --> A
    R3 --> A
    RN --> A

    A --> P["GUI 結果預覽"]
    A --> X["Excel Export"]

    R --> D["自動產生 RULES.md"]
```

---

# 19. 執行流程

系統操作流程目前確定為：

```text
Import
↓
Validate
↓
Normalize
↓
建立 DataContext
↓
Dependency Check
↓
Rule Engine
↓
Result Aggregate
↓
Preview
↓
Export
```

開發者 terminal 需同步顯示每個階段的目前進度，至少包含：

- `IMPORT`：七份檔案載入進度。
- `VALIDATE`：Schema 與必要欄位驗證進度。
- `NORMALIZE`：資料正規化進度。
- `CONFIG`：source registry、Rule Registry、DS07 與 canonical 身份對照表載入／驗證結果。
- `RULE`：目前 Rule ID、已處理筆數與該 Rule 百分比。
- `AGGREGATE`：結果彙整與正式去重進度。
- `EXPORT`：Excel 寫出進度。

terminal 與 GUI 的進度值皆為 0～100 的百分比；終點必須為 100%。terminal 僅供開發模式使用，禁止輸出姓名、身分證號、原始身份值或其他可識別個資。正式打包版不開啟 terminal，改由 GUI 顯示友善錯誤。

---

# 20. 結果頁

結果頁只顯示業務使用者需要的摘要：

1. 案例名稱。
2. 抓出來有問題的員工姓名。

眷屬姓名不顯示。GUI 摘要以 `Rule ID + 員工身分證號` 為唯一鍵；同一 Rule、同一員工即使有多筆眷屬或來源命中，GUI 只顯示一次。同一員工命中不同 Rule 時，各 Rule 分別顯示一筆。姓名不是去重依據，且一律取自 DS01 `姓名`。GUI 不顯示 Raw Data 原始身份值、身分證號或技術例外內容。

正常完成檢核時，GUI 顯示格式至少包含：

| 案例名稱 | 問題員工姓名 |
|---|---|
| 眷屬減免身分異常 | 朱灣 |

若有 system error，業務異常清單不混入 system error；GUI 另顯示錯誤筆數與下列提示：

```text
檢核完成，但有 3 筆系統錯誤。
詳細內容請查看輸出 Excel 的「系統錯誤」工作表。
```

若 DS01 資料品質驗證失敗，GUI 不顯示業務異常結果，直接顯示資料驗證錯誤，例如：

```text
資料驗證失敗，無法執行檢核。

DS01 第 15、28 列：
身分證號 A123456789 對應到不同姓名。
請修正原始資料後重新上傳。
```

結果頁另須提供：

- 檢核進度百分比。
- 以「案例名稱」與「問題員工姓名」呈現業務異常摘要。
- system error 筆數；詳細內容提示使用者至 Excel 的「系統錯誤」工作表查看。
- 沒有業務異常時顯示：`檢核完成，未發現異常案件`。
- 匯出 `異常案件檢核結果.xlsx` 的操作。

system error 不得混入業務異常清單。若同時沒有業務異常但有 system error，仍顯示無異常案件訊息，並另外顯示 system error 筆數與 Excel 查看提示。

---

# 21. Excel Output

系統需將結果另存為新檔案：

```text
異常案件檢核結果.xlsx
```

不得覆寫任何 Raw Data 原始檔案。第一版固定輸出且只輸出兩個工作表：

### 21.1 `保費比對`

- 以 DS01「保費比對」為主表。
- 保留 DS01 全部原始資料列與全部原始欄位。
- DataContext 內部使用的唯一欄位名稱不得直接寫入輸出；輸出前必須依欄位位置使用欄位對照資訊還原 DS01 原始欄位名稱。
- 若 DS01 原始資料有重複欄位，輸出仍保留相同的原始欄位名稱與原始順序，不得輸出 `__2`、`__3` 等內部後綴。
- 在原始欄位後新增 `異常案例` 欄位。
- 依員工身分證號將命中的案例名稱寫回對應 DS01 資料列；未命中的資料列留白。
- 同一員工命中多個案例時，以 `、` 串接案例名稱。
- 只在正式輸出階段套用 Result Aggregator 的去重結果；不得因去重而刪除 DS01 原始資料列。
- DS01 原始 `姓名` 欄位保持原樣；不得使用 DS02、DS04 或 DS05 的姓名覆寫或補入。
- Excel 的案例對應鍵只使用 DS01 `身分證號`，不使用姓名。

### 21.2 `系統錯誤`

至少包含下列欄位：

| 欄位 | 說明 |
|---|---|
| `資料來源` | DS ID 或來源名稱 |
| `來源列號` | 原始檔案資料列位置 |
| `員工姓名` | 僅可取自 DS01 `姓名`；若為 DS01 姓名空白錯誤，保留空白，不得由其他來源補入 |
| `員工身分證號` | 取自 DS01 `身分證號`；DS01 資料品質錯誤時仍記錄可取得的原始值 |
| `原始身份值` | 發生身份對照錯誤時記錄原值 |
| `錯誤原因` | 可供維護人員處理的中文說明 |

系統錯誤不得被寫入 `保費比對#異常案例`，但必須在 `系統錯誤` 工作表保留追溯資訊。

---

# 22. 本地資料保存策略

第一版不使用資料庫。

Raw Data：

- 由使用者自行管理原始檔案。
- 應用程式不主動建立 Raw Data 歷史資料庫。
- DataFrame 僅於本次執行期間存在記憶體。

第一版不保留歷次執行紀錄；是否納入後續版本，列為未來需求另行定義。

---

# 23. Packaging

正式交付版本應使使用者不需要自行安裝：

- Python
- pip
- PySide6
- Pandas
- openpyxl

使用 PyInstaller 封裝。

## 23.1 建置平台

- macOS 僅作為開發平台。
- Windows 10 / 11 為第一版正式發布平台。
- Windows 版本必須在 Windows 環境建置，不以 macOS 直接產生 Windows 執行檔。
- 若日後需要支援 macOS 正式交付，必須另行建立 macOS 建置與驗收流程，不視為本版 Windows 交付的一部分。

第一版固定使用：

```text
onefile
```

## 23.2 打包模式與資源

第一版正式交付使用 PyInstaller `onefile`，正式交付物為單一 `.exe`。PyInstaller 會將 Python 執行環境、Qt plugin、第三方套件、Rule Python 模組與三個 YAML 設定檔嵌入執行檔；啟動時由 PyInstaller 解壓至暫存資源目錄供程式讀取。

打包結果必須：

- 不要求使用者安裝 Python、pip、PySide6、Pandas 或 openpyxl。
- 只需交付單一 `.exe`，不要求使用者另外攜帶 `data/` 或 `rules/` 設定檔。
- 能從 PyInstaller onefile 的內嵌資源路徑載入 YAML 設定檔。
- 使用 `assets/nccu-hr-audit-icon.ico` 作為 `.exe`、視窗左上角與 Windows 工具列圖示。
- 不依賴 macOS 絕對路徑、shell 指令或 macOS 專用檔案。
- 正式 GUI 執行時不開啟開發者 terminal；開發模式才輸出詳細進度訊息。

## 23.3 Windows 交付驗收

Windows 打包結果至少必須驗證：

1. 在未安裝 Python 的乾淨 Windows 環境啟動成功。
2. 可選取並讀取 7 份支援的 Raw Data。
3. GUI 顯示檢核百分比。
4. R001、R002、R003 驗收結果符合 `docs/acceptance-tests.md`。
5. 可產生 `異常案件檢核結果.xlsx`。
6. Excel 包含「保費比對」與「系統錯誤」兩個工作表。
7. 原始 Raw Data 不被覆寫。
8. 正式執行不顯示 Python traceback、DataFrame exception 或開發者 terminal。
9. 將單一 `.exe` 複製到不同工作目錄後仍可啟動，且不需要另外放置 `data/` 或 `rules/` 設定檔。
10. `.exe`、視窗左上角與 Windows 工具列均顯示 `nccu-hr-audit-icon`。

---

# 24. 非功能需求

## NFR-001 — Offline

系統必須可於完全無網路環境執行主要功能。

## NFR-002 — Local Processing

所有人事資料運算必須於使用者本機完成。

## NFR-003 — No Cloud Upload

系統不得主動將 Raw Data 或檢核結果傳送至外部網路。

## NFR-004 — Maintainability

新增異常 Rule 不得要求修改 Rule Engine 核心程式。

## NFR-005 — Traceability

每一條異常案例必須可由 Rule ID 快速對應至：

- 中文異常名稱
- Python Rule 檔案
- 所需 Data Source
- 所需欄位

## NFR-006 — Defensive Validation

Raw Data 缺漏、必要欄位缺失時，系統不得直接執行可能失敗的 Rule。

## NFR-007 — UI Clarity

UI 應優先考量非技術背景之行政使用者，不應向使用者暴露：

- Python traceback
- Internal Module Name
- DataFrame Exception
- Raw Exception Stack

技術錯誤應轉換為可理解的中文錯誤訊息。

開發模式 terminal 進度訊息僅可包含目前階段、Rule ID、處理筆數與百分比，不得輸出人員姓名、身分證號或 Raw Data 原始身份值。

---

# 25. 第一版功能邊界

目前第一版明確包含：

- PySide6 Desktop GUI
- 7 個固定 Raw Data Upload Slot
- 檔案完整性檢查
- Schema Validation
- DataContext
- Rule Registry
- Rule Loader
- Rule Dependency Check
- R001、R002、R003 三條已確認 Rule
- DS07 健保計費身分對照表上傳與 DS05 身分推導前處理
- 外部 canonical 健保計費身份標準化對照表
- Result Aggregator 延後去重
- GUI 案例名稱／員工姓名摘要與百分比進度
- system error 收集與 Excel 輸出
- 以 DS01 為主表的 Excel Output
- R001～R003 自動化驗收測試
- 本地端執行
- macOS 開發與 Windows 10 / 11 64-bit 正式打包交接
- PyInstaller `onefile` 單一 `.exe` 打包

以下屬於未納入本版或尚待後續定義的範圍：

- 使用者登入
- 帳號權限
- 多人協作
- 雲端同步
- Server
- Web API
- 資料庫
- 自動更新
- 歷史執行紀錄
- Rule UI 編輯器
- Raw Data 自動下載
- AI 功能

---

# 26. 後續待定義項目

下列項目仍需在實作或後續需求中補充，但不得推翻本文件已確認的 R001～R003、DS07 與輸出規格：

1. 七份 Raw Data 各自完整 Schema、Sheet 選擇規則與標題列位置。
2. 尚未由三個案例涵蓋的欄位型別、格式清理與身分證號正規化規則。
3. `data/health_insurance_identity_map.yaml` 第一版實際配對內容的最終審核與持續擴充流程。
4. 除第 10.6 節已確認的 FindingRecord 最低欄位外，其餘非必要的結果欄位與來源列追溯欄位。
5. 大型資料的效能門檻與可接受執行時間。
6. 乾淨環境測試腳本、安裝程式與程式簽章流程。
7. 輸出檔案已存在、無寫入權限或暫存檔清理時的使用者提示。
8. 是否保留歷次執行紀錄；第一版目前不保存。

---

# 27. 目前已確認之核心架構

最終可簡化為：

```text
PySide6
    ↓
7 個固定 Raw Data Upload Slot
    ↓
Schema Validation
    ↓
Pandas DataContext
    ↓
載入外部 source registry／DS07／canonical 身份對照表
    ↓
Rule Registry
    ↓
Rule Dependency Check
    ↓
R001 / R002 / R003 / ... / Rxxx
    ↓
Result Aggregator
    ↓
PySide6 Result View
    ↓
Excel Output
```

Result Aggregator 只在輸出前使用 `Rule ID + 員工身分證號 + 眷屬身分證號` 合併內部重複結果；GUI 再使用 `Rule ID + 員工身分證號` 顯示員工摘要，員工姓名唯一取自 DS01。Excel 則保留 DS01 全部原始資料列並新增 `異常案例`，只以 DS01 `身分證號` 對應案例。身份對照表、DS01 姓名資料品質驗證、system error 與進度百分比均屬第一版正式流程的一部分。

規則管理核心原則：

> **Rule 不分類。**

> **異常案例使用穩定 Rule ID。**

> **registry.yaml 管理 Rule ID、中文名稱、資料來源、必要欄位與程式位置。**

> **RULES.md 提供給維護人員查閱，並必須由 registry.yaml 自動產生。**

> **每條 Rule 僅處理判斷邏輯，不自行讀取 Excel。**

> **共同 Join / Compare 邏輯抽至 app/shared 模組，不讓 Rules 形成複雜互相依賴。**
