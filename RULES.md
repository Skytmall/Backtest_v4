# Backtest_v4 開發規則

版本：1.2.0

## 1. 專案目標

建立可擴充、可維護、可追溯且能重建歷史資訊的金融市場模擬環境，作為市場分析與策略回測的基礎。現階段優先完成市場環境與資料基礎建設，不急於實作交易策略。

## 2. 架構與模組邊界

- `development/` 僅放開發、管理及除錯工具；`backend/` 放正式功能模組，`frontend/` 放桌面介面；`data/` 放資料。
- 正式系統不得依賴開發工具；開發工具應保持通用，不得把特定供應商或商品寫死。
- 維持單向依賴，禁止循環依賴。上層管理模組可依賴下層功能模組，下層不得反向依賴管理模組。
- 模組應高內聚、低耦合；優先新增專責模組與公開介面，不重複實作既有功能。
- 供應商使用獨立 Provider／Adapter，透過自動探索與註冊機制整合；不得為新增普通供應商修改通用探索機制。
- `market_manager` 負責協調，不重複實作批次合併、涵蓋分析、增量規劃或增量執行邏輯。
- `batch_merger`、`data_coverage`、`incremental_planner`、`incremental_executor` 各自維持明確職責，透過既有公開介面串接。
- `Provider` 負責整合 Downloader 與 Adapter；`Provider Registry` 負責自動探索供應商。
- `Data Coverage` 僅負責涵蓋範圍分析；`Batch Merger` 僅負責跨批次資料整合；`Incremental Planner` 僅負責下載規劃；`Incremental Executor` 僅負責任務執行。
- `Market Manager` 負責協調上述模組；下載規劃與執行必須分離。
- `market_database.py` 暫不拆分，除非職責、維護成本與擴充需求證明拆分有實際效益。

### 分析功能擴充

- 圖形分析、幾何分析、型態分析及自訂分析均以可選擴充（Extension）提供。
- 採用延遲載入（Lazy Loading）與按需運算，未使用的分析功能不得增加額外運算負擔。
- 分析運算與圖表繪製分離。透過擴充介面讓使用者自訂分析演算法、輸入參數及輸出格式。
- 遵循高內聚、低耦合、開放封閉及最小依賴原則，新增分析方法原則上透過擴充介面完成，核心引擎應可維持原有實作。
- 所有分析方法均須遵守歷史資訊隔離規範。
- 優先完成當前階段的核心架構，新增需求依原定階段範圍排程。圖形分析暫緩實作，待核心架構成熟後按需擴充。

## 3. 資料與歷史模擬

- 保留供應商原始內容、資料版本、來源、商品、取得時間、資訊可取得時間、價格基準、成交量單位及品質結果。
- 不任意覆蓋歷史批次，不把自行計算值冒充原始市場事實；未知資訊必須明確標示。
- 嚴格區分模擬時間、資料取得時間與資訊可取得時間，避免未來資訊洩漏及倖存者偏差。
- 市場資料目前以日線增量規劃／更新為主。交易時段由 Exchange Calendar Provider 提供；對未知的臨時休市、資訊發布時間及資料版本須明確標示。公司行為完整處理與 PIT 資訊可取得時間仍須持續驗證。
- 市場資料允許存在多段不連續區間；正常休市不得直接認定為資料缺漏。
- 跨批次整合不得修改原始資料；每個下載批次獨立儲存，單一任務失敗不得回滾其他已成功批次。
- 資料庫須保留批次版本、具備交易回滾能力，結構變更須先評估相容性與遷移需求。

## 4. 介面、錯誤與測試

- 公開函式提供清楚的 Docstring、型別標註及 `@debug` 標記；公開介面盡量維持穩定。
- 修改前先確認既有函式的簽名、回傳型別與呼叫路徑；發現介面衝突時先回報，不自行擴大修正範圍。
- 不吞掉初始化、分析、下載或儲存錯誤；部分失敗必須透過明確狀態與錯誤資訊回報。
- 測試涵蓋正常、例外及邊界情況；未實際執行的測試不得標示為已驗證。
- 優先使用專案虛擬環境；未經同意不得自動安裝外部套件。
- 一次性測試不必建立額外測試檔案；可合併的測試應集中執行。
- 測試結果先確認執行狀態與關鍵數值，發現異常後再檢查完整結果。

## 5. 文件與自動生成檔案

- `RULES.md`：長期開發規則與協作規範，人工維護。
- `docs/PROGRESS.md`：開發進度、實作狀態、驗證證據、限制與後續工作，人工維護。
- `docs/Program.md`：專案階段、架構決策及交接方向，人工維護。
- `ARCHITECTURE.md`：由 Architecture Manager 生成，不直接手改。
- `development/management/metadata/dependencies.json`：由 Dependency Manager 生成，不直接手改。
- 每次生成 `ARCHITECTURE.md` 前，必須重新執行依賴分析並更新 `dependencies.json`。
- 文件更新須以實際程式碼、已執行命令及對話紀錄為依據，不得虛構測試結果或已完成操作。

## 6. AI 協作規則

- 人類決定專案方向、核心原則與重要架構；AI 負責在明確範圍內規劃、修改、整合與驗證。
- 開發前先確認模組介面、參數、資料型別與回傳格式。
- 大型新模組由 ChatGPT 生成完整程式碼；局部修改由 ChatGPT 提供具體程式碼與位置，Agent 負責執行。
- 交給 Agent 的修改指令應集中於同一個文字區塊，避免範圍歧義。
- 發現介面衝突時先回報，不擅自修改核心邏輯或擴大範圍。
- 僅修改使用者指定的檔案與範圍，不擅自修改其他模組、Markdown 或生成檔案。
- 執行前說明影響範圍；完成後回報實際修改、驗證結果及仍待驗證事項。
- 不確定的資訊要明確標示；發現架構缺陷時，提出問題、影響與方案，不自行改變核心設計。
- 使用繁體中文，優先提供直接、具體且可交接的說明。
- 暫不擴充 DevTool 的結果摘要功能，避免偏離目前開發目標。

## 7. 外部函式庫管理規範

- 優先採用成熟、穩定且具適當商業使用授權的套件；評估 EXE 打包相容性，避免引入重疊依賴。
- 外部函式庫透過統一介面或 Adapter 整合，由專案掌握核心架構。VectorBT 限於研究與效能比較。
- 記錄套件版本、用途與依賴關係；套件更新須經使用者確認。更新前分析影響範圍，更新後執行回歸測試。
- 外部 API 呼叫由 Dependency Manager 追蹤，優先採用靜態分析並保留動態分析擴充空間。Package Manager 與正式回測系統保持獨立。

## 8. 高效能運算設計規範

- 運算後端須可替換；GPU、CUDA、JIT、多核心與額外加速套件皆為可選項。Numba、CUDA、CuPy 按需引入。基本功能須支援舊式電腦，環境缺少加速條件時自動退回可用的 CPU 後端。
- 不同後端須通過數值一致性測試。資訊隔離及回測正確性是效能調整的前提。
- 優先採用快取、增量運算與向量化，減少重複計算、記憶體複製及資料傳輸。以基準測試的實際吞吐量衡量改善。


## 全域行情政策契約（MP）

- 正式行情使用入口必須從 AppSettings 取得有效設定，並明確傳遞 missing_data_policy；不得在 GUI/功能模組內寫死政策。既有底層 API 相容預設不代表正式功能可省略參數。
- 行情政策控制日期缺漏；任務錯誤政策控制是否隔離任務或停止。不得靜默降級、補造價格或跨缺漏日把多日報酬當成單日報酬。
- 休市空白占位與有價格的日曆衝突必須分開；任何資料來源特有的歷史占位約定必須有可追溯註記。
- 網路重試及逐一確認必須可驗證；無法確認日曆的來源標示未驗證。原始資料匯出不得改寫行情。
- 新功能須增補政策傳遞與缺漏情境測試，執行 tests.test_r8_yfinance 中的 MarketPolicyIntegrationTests，並更新正式交接與索引文件。

## MP-10: Unified row anomaly policy

本節更新前述 MP 行情異常契約：可定位並依已確認日曆安全隔離的休市有價列、部分缺漏及無效數值，不得在政策決策前直接拒絕整個任務。
- 共用 `classify_daily_rows` 先辨識列異常；`attach_daily_issues` 保留日期、分類、欄位、原始證據及排除紀錄；`apply_daily_missing_policy` 以缺漏交易日及需政策處理的異常共同決策。
- 嚴格模式拒絕需政策處理的異常；跳過模式排除並註記；遠端重試模式重試一次後選擇缺漏較少的整份快照（同等缺漏時比較異常數），不拼接不同下載；確認模式須對異常取得明確同意。
- 確認為休市的純空白占位可在所有政策排除；SQLite 原有零量且 OHLC 等於前收的歷史占位約定保留並獨立註記。Yahoo 休市有價資料不直接認定為占位，而保留日曆衝突證據。排除不代表證實供應商錯誤。
- 休市排除不列入缺漏交易日；交易日異常排除須列入缺漏交易日。不得補造價格或壓縮研究指標的交易日窗口。
- 重複/不明日期、缺少必要欄位、無法確認日曆或時點安全、無有效行情等不可安全做列隔離的情況，拒絕受影響任務，依既有 task_queue.error_policy 決定是否繼續其他任務；真正系統錯誤不得被靜默吞掉。
- 原始資料匯出不重新清理行情。CSV 未提供明確市場與日線頻率時仍須標明日曆未驗證。
- 新增列級驗證時必須先分類，再交由共用政策處理；測試須實際注入異常並覆蓋四種政策、證據保存及保留的行情，不能只測設定傳遞。

## EX-01..05: Formula research XLSX v1

- 新的獨立行情、指標研究、股票分類、成交紀錄及資產曲線表格以 XLSX 輸出；既有 CSV 輸入、批次結果與研究報告內部格式暫保留，待所有讀取端遷移後再變更封裝格式。
- 公式研究 ENV 為 XLSX（Settings / Formulas / Instructions），不覆寫全域設定或行情政策；公式模板以第 10001 列為當日、C:G 為 OHLCV 固定欄位。僅允許已列出的 Excel 函數、原始行情同工作表的相對列參照；不允許跨表、外部工作簿、動態地址、絕對列或衍生欄位互相參照。
- 每檔股票一張獨立工作表；缺漏交易日保留空白行情列並記 Observed=0。所有公式參照窗口由 Observed 守衛；不跨缺漏日或股票、不補造行情。保留 MP-10 原始證據於 metadata.json。
- Excel 公式僅寫入、不由 openpyxl 計算；CommonValid 及公式值在 Excel 重算前不得宣稱有效。遠期報酬僅供研究，嚴禁交易時點使用。
- 匯出非公式資料時，文字不作為公式執行；時間含時區及 Decimal 精確值保存為文字；不可靜默截斷資料。數值研究 API 保留既有參數與計算，輸出改為 XLSX。
- 公式研究依原有 AppSettings、行情及任務政策運作。測試必須涵蓋公式環境往返、禁止外部參照、股票邊界及缺漏窗口、XLSX 公式保存及舊數值研究輸出。

## GIT-06–08: Git update and source tools

- Installed: 2026-11-29T19:55:40+08:00
- Git baseline and clean work tree required; never stash or overwrite pending user changes.
- `development/management/git_tools/update_manager.py check <manifest.json>` checks base commit, patch SHA-256 and applicability.
- `apply` runs trusted Python tests, updates progress/handoff and architecture indexes, then commits; failure restores tracked files and index to baseline when HEAD is unchanged. No git clean. Ignored runtime files and new untracked diagnostics are not covered by Git rollback.
- `development/management/git_tools/source_reader.py` exports tracked working-tree or historical source, exact Python symbols, grep, diff or file list to TXT. User reviews and uploads output; no remote access.
- Isolated integration tests: 8 passed during installation; real Windows GUI and Excel acceptance not implied.
- Do not rerun completed large benchmarks without a specific need. Use the project venv and global settings.
