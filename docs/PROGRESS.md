# Backtest_v4 專案進度

最後更新：2026-11-24

## 1. 文件狀態

本文件依既有本機開發紀錄、原始交接文件與近期對話紀錄整理。測試結果分為「本機已驗證」、「對話紀錄所述（本次未重跑）」及「待驗證」，避免把未重新執行的結果標記為本次測試通過。

## 2. 目前已實作功能

- `development.debug`：提供除錯標記與結構化結果輸出。
- `development.gui` / `dev_GUI.py`：DevTool 介面、執行歷史、複製功能、結果來源勾選、關鍵詞搜尋及結果關聯的 `def` 顯示。
- `development.management.dependency_manager`：掃描 Python 模組、函式、依賴與循環依賴，輸出 `dependencies.json`。
- `development.management.architecture_manager`：重新執行依賴分析後生成 `ARCHITECTURE.md`，支援不帶參數執行。
- `library.provider_registry`：自動探索並註冊供應商，避免重複初始化。
- `library.providers.yfinance_provider`：整合 Downloader、Adapter、Schema 與 Validator。
- `library.market_database`：批次獨立儲存、行情查詢、來源追溯及資料庫封裝。
- `library.batch_merger`：依 `latest` / `earliest` 等策略進行跨批次行情整合，不修改原始批次。
- `library.data_coverage`：時區轉換、日級涵蓋範圍、多段區間、重疊合併、內外部缺口及預期日期比較。
- `library.incremental_planner`：依涵蓋分析建立增量下載計畫，支援未確認缺口策略與區間切割。
- `library.incremental_executor`：依計畫執行任務，支援繼續執行及部分失敗結果回報。
- `library.market_manager`：協調供應商、資料庫、跨批次整合、涵蓋分析、增量規劃與增量執行；目前版本 1.3.0。

- Exchange Calendar Provider 已整合 `exchange_calendars`。既有紀錄涵蓋台灣、美國、日本與香港，以及特殊休市、提前收盤及盤中休息。
- External Dependency Scanner 目前版本為 1.0.1，提供 AST 靜態分析，記錄外部套件版本、imports、可辨識的 API 呼叫及動態載入語法。完整動態分析列為後續擴充。

## 3. 版本基線（依既有開發紀錄）

- Market Manager：1.3.0
- Provider Registry：1.0.0
- YFinance Provider：1.0.0
- Data Coverage：1.1.0
- Batch Merger：1.0.0
- Incremental Planner：1.0.0
- Incremental Executor：1.0.0
- Market Database：2.0.0
- Dependency Manager：1.3.1（此前基線 1.2.0）
- External Dependency Scanner：1.0.1
- Package Manager：1.1.0
- TA-Lib Adapter：1.0.0

## 4. 本機已驗證

以下為既有開發紀錄中已實際執行並保留的驗證，不代表本次重新執行全部測試：

- `library/market_manager.py` 語法編譯檢查通過。
- `library/data_coverage.py` 語法編譯檢查通過。
- `development/gui/app.py` 語法編譯及問題檢查通過。
- GUI 結果來源勾選、搜尋與 `def` 關聯邏輯曾完成隔離驗證。
- Provider Registry 的供應商探索及只初始化一次行為曾完成驗證。
- Architecture Manager 曾以不帶參數方式執行並生成架構文件；既有結果為 32 個模組、177 個函式、0 個掃描錯誤。

## 5. 對話紀錄所述（本次未重跑）

以下數字來自 ChatGPT 對話中提供的開發紀錄，本次未重新執行，因此僅作為交接資訊：

- 第一輪基本整合測試：7/7 OK，主要結果符合預期，但未逐一核對所有下載區間。
- 第二輪邊界條件測試：6/6 通過。
- 第三輪異常處理測試：6/6 通過，包含五項預期錯誤及一項正常結果。
- 第四輪不相容批次防護測試：7/7 通過。
- 對話紀錄宣稱已涵蓋：供應商探索與註冊、跨批次行情整合、多段不連續區間、重疊區間合併、空資料、增量下載規劃、下載區間切割、未確認缺漏下載阻擋、異常輸入防護及不相容批次防護。

- 第四階段歷史市場模擬環境：64/64 通過。
- External Dependency Scanner v1.0.0：22/22 通過。
- 正式專案掃描：PASS，掃描 43 檔、4 個外部套件、18 筆 imports、89 筆 API calls、6 筆 dynamic 載入紀錄、0 個錯誤。

### Phase 4.5 進行中

- External Dependency Scanner：已更新至 1.0.1。既有 22/22 紀錄屬於 1.0.0。
- Dependency Manager 1.3.0 整合測試：13/13 通過。
- Dependency Manager 1.3.1 掃描排除測試：8/9 通過，版本號檢查尚待確認。
- Package Manager 1.0.0、1.1.0：各 23/23 通過。套件安裝及還原採用模擬測試。
- DevTool 管理工具自動探索問題已修正，線上套件更新查詢通過。
- Phase 4.5 最終整合測試尚未收到結果。套件版本管理與更新影響分析仍待確認。

### Phase 5 進行中

- Factor Interface 已建立，功能待驗證。
- TA-Lib Adapter 1.0.0：27/27 項測試通過。
- SciPy Adapter 1.0.0 已提供完整程式碼，待確認檔案已建立，並驗證功能及數值正確性。
- Factor Registry、Factor Engine、Factor Cache 待開發。
- 自訂因子待整合驗證，整體效能測試待執行。

第三階段市場資料管理已完成。以下端到端與操作驗證沿用既有交接待辦，階段完成狀態依對話紀錄更新。

## 6. 待驗證

Phase 4.5 與 Phase 5 的待驗證項目見第 5 節。其他交接待辦如下。

- Incremental Executor 的正式任務執行。
- 部分任務失敗時的完整處理與資料保留行為。
- 實際增量下載及完整市場資料更新流程。
- 重複下載防護。
- Market Manager 從供應商探索、規劃、執行到批次儲存的端到端流程。
- 實際 GUI 視覺操作與不同結果量下的版面行為。

## 7. 已知限制

- 增量更新目前僅支援日線資料。
- 歷史模擬已建立資訊隔離；PIT（point-in-time）仍缺少真實資訊發布時間的完整驗證，資訊可取得時間未知時須明確標示。
- 歷史交易日曆可能缺少臨時休市紀錄；Calendar Override 列為後續擴充。
- 已保留下載批次版本；供應商歷史修訂與資料版本追蹤尚未完整支援。
- 尚未整合商品上市及下市時間。
- 尚未建立歷史下載區間紀錄。
- 下載任務成功不代表市場資料完整。
- 尚未支援公司行為跨批次整合。
- 靜態掃描對間接呼叫及執行期依賴的辨識有限。
- 尚未進行正式硬體效能基準測試。
- 尚未支援平行下載及中斷後自動恢復。
- Yahoo Finance 的資料語意與未調整價格策略仍受既有供應商介面限制。
- 舊版資料庫的完整遷移與相容性仍需個別確認。

## 8. 近期架構決策

- `market_database.py` 暫不拆分。
- Provider 負責整合 Downloader 與 Adapter。
- Provider Registry 負責自動探索資料供應商。
- Data Coverage 僅負責涵蓋範圍分析。
- Batch Merger 僅負責跨批次資料整合。
- Incremental Planner 僅負責下載規劃。
- Incremental Executor 僅負責任務執行。
- Market Manager 負責協調上述模組。
- 下載規劃與執行必須分離。
- 允許市場資料具有多段不連續區間；正常休市不得直接認定為資料缺漏。
- 跨批次整合不得修改原始資料。
- 每個下載批次獨立儲存，單一任務失敗不應回滾其他成功批次。
- Architecture Manager 生成文件前必須重新執行 Dependency Manager，禁止使用舊的依賴分析結果。

- 分析擴充採用 Lazy Loading 與按需運算，分析與繪圖分離。使用者可透過擴充介面提供演算法、參數與輸出格式，新增方法原則上透過該介面整合。
- 圖形、幾何、型態及自訂分析皆為可選擴充，須遵守歷史資訊隔離。維持當前開發階段範圍，圖形分析待核心架構成熟後按需實作。

## 9. 文件生成狀態

既有開發紀錄曾執行 Architecture Manager 並生成 `ARCHITECTURE.md` 與 `development/management/metadata/dependencies.json`：掃描 32 個模組、177 個函式、0 個循環依賴、0 個掃描錯誤，命令結束碼為 0。本次僅更新交接 Markdown，未重跑 Architecture Manager、測試或正式專案掃描。

## 10. 後續方向

1. 目前開發檢查點為 Phase 5 的 SciPy Adapter 功能及數值正確性驗證。先確認 1.0.0 已建立，再執行驗證。
2. 追蹤 Phase 4.5 最終整合測試結果及 Dependency Manager 1.3.1 版本號檢查。
3. 依 Phase 5 原定範圍驗證 Factor Interface，推進因子元件開發、自訂因子整合及效能測試。
4. Phase 6 規劃自適應運算引擎，保留基本 CPU 路徑，逐步評估多核心、JIT、GPU 與混合運算。驗證後端數值一致性並以吞吐量基準衡量效益。

既有依賴包括 pandas、NumPy、yfinance 與 exchange_calendars，SQLite 由 Python 標準函式庫提供。VectorBT 限於研究與效能比較。Numba、CUDA、CuPy 按需引入，基本運算須支援舊式電腦。Phase 6 尚未實作，規劃支援 AUTO、COMPATIBILITY、PERFORMANCE、POWER_SAVING、CUSTOM，並在加速條件不足時回退至可用的 CPU 後端。

## 11. Development Roadmap

- [x] Phase 1：開發基礎設施
- [x] Phase 2：市場資料基礎建設
- [x] Phase 3：市場資料管理
- [x] Phase 4：歷史市場模擬環境
- [ ] Phase 4.5：外部函式庫管理
- [ ] Phase 5：分析因子與金融數學運算
- [ ] Phase 6：自適應高效能運算引擎
- [ ] Phase 7：交易策略引擎
- [ ] Phase 8：交易執行與資產管理
- [ ] Phase 9：回測引擎
- [ ] Phase 10：策略最佳化
- [ ] Phase 11：績效與風險分析
- [ ] Phase 12：GUI 與視覺化
- [ ] Phase 13：系統整合與發布


## 12. 開發備忘錄（2026-11-24）：資料來源架構重構暫緩

### 已建立及驗證

- 已建立 `library/data_sources/__init__.py`、`base.py`、`registry.py`，包含 BaseDataSource、DataSourceRequest、DataSourceResult 及 DataSourceRegistry。
- 使用者已執行 Registry 基本匯入與探索測試，輸出 `{'registered': [], 'errors': {}}`，且 `get_info()` 顯示版本 1.0.0、來源數量 0、無探索錯誤。此結果符合尚未建立來源適配器的狀態，不代表實際行情載入或來源註冊已驗證。
- 保留上述檔案，暫不接入正式回測流程。

### 延後實作事項

- 建立 `yfinance_source.py`、`sqlite_source.py`、`csv_source.py`，沿用既有下載、資料庫查詢、交易日曆及公布時間規則。
- 建立 `backtest_data_loader.py`，統一行情載入、股票識別碼、日期篩選及驗證，保留資料品質與缺漏紀錄。
- 主程式與獨立效能測試工具共同接入 Library 層，移除重複邏輯及效能測試工具對 GUI 的反向依賴。
- GUI 與環境檔驗證改為動態來源支援；新增普通資料來源原則上不修改 Registry、共用行情適配器或回測引擎。
- DataSourceRegistry 管理回測行情來源，與既有管理下載供應商的 Provider Registry 職責不同；不得重複實作供應商功能。
- 完成三種來源的載入、異常處理、資訊隔離及回測結果一致性測試。以上皆待實作或驗證，不標示為完成。

### 當前優先工作

1. 修正獨立效能測試工具的 yfinance 識別碼差異：下載使用 `2330.TW`，回測及行情驗證使用 `TWSE:2330`；沿用主程式轉換規則，不修改原始行情或環境檔。修正是否已套用仍待確認。
2. 完成固定行情、不同 Worker 數量及重複測試的效能基準，驗證交易結果一致性。
3. 依序評估 Copy-on-Write、行情預先驗證、共用事件時間序列、技術指標重複運算、跨進程共用記憶體、多執行緒及 Free-threaded Python、CPU／GPU 加速後端。Copy-on-Write 尚未套用。
4. 待回測效能最佳化階段告一段落，再恢復 DataSourceRegistry 完整重構。

本節為最新工作優先順序，既有 Phase Roadmap 與歷史紀錄保留；不代表其他階段已完成。本次僅更新備忘錄，未重新執行專案測試。


## 2026-11-29 全域行情政策整合（MP-01 至 MP-08）

- 共用 Yahoo 行情下載器排除純空白休市占位；有效休市行情衝突保留證據並拒絕受影響任務，不硬編碼日期。
- AppSettings 統一政策驗證及來源追蹤；保留 defaults / global / application ENV / backtest ENV 的原有優先權。
- 指標研究、股票研究及回測 GUI 傳遞有效政策；股票研究改用單次已驗證 Adj Close，不跨缺漏交易日計算日波動率/ER，缺漏股票隔離。
- SQLite 與有明確 TWSE/1d 資訊的 CSV 檢查交易日；SQLite 原有零量平價占位辨識保留並紀錄；CSV 不具明確市場/頻率時標記未驗證；不改原始行情或 CSV 時點語意。
- 網路下載重試一次，固定本機資料版本不重下載；逐一確認由 GUI 主執行緒處理，未同意時不執行該缺漏行情任務。
- 回測依既有 task_queue.error_policy 隔離可辨識的 ValueError 並保留成功結果；系統性錯誤停止。
- 原始 XLSX 匯出明確註記不重新驗證或套用缺漏政策，以保持原始行情。
- 已通過指令執行的 yfinance/跨政策、股票研究、Excel 匯出單元測試及 GUI 模組匯入；已更新架構及依賴索引。
- 尚待人工驗證 GUI 確認、真實 Yahoo 回傳、實際 SQLite/CSV 回測及多股票批次端到端；未重跑大型 Benchmark。
- 備份：archive/market_policy_integration_20261129-180522-877622。


## MP-10: Unified row anomaly policy

- 日期：2026-11-29。取代 MP-01 至 MP-08 中所有休市有價列必須拒絕任務的過度限制。
- 共用分類器統一處理 Yahoo、SQLite 與已確認 TWSE/1d 的 CSV。休市有價列依政策隔離並保存原始證據；不將休市計為缺漏交易日；無效交易日行情排除後計為缺漏。
- 重試政策亦涵蓋日曆衝突及無效列；逐一確認視窗顯示日曆衝突及無效行情。指標研究摘要顯示排除及缺漏數，metadata.json 保留完整證據。
- 股票分類仍不得跨缺漏日計算日波動率/ER；若必要資料不足，依任務錯誤政策隔離該股票。CSV 日曆未驗證及原始 Excel 匯出規則保持不變。未修改回測引擎及運算後端。
- 本次腳本已通過 yfinance/MP-10、股票研究及原始 Excel 匯出相關單元測試與 GUI 模組匯入。測試包含四種政策、2016 三筆異常的模擬重現、調整價研究路徑與 SQLite/CSV 排除行為。尚待真實 Yahoo、GUI 逐一確認及實際批次/佇列驗收，未重跑大型 Benchmark。
- 備份：archive/market_policy_mp10_20261129-182344-839280。


## EX-01..05: Formula research XLSX v1

- 日期：2026-11-29。指標研究頁改成通用 Excel 公式研究，匯入／匯出研究環境 XLSX，可編輯公式、股票、期間、價格基礎；原本 RSV 與遠期報酬全域預設用作初始模板，不新增設定檔或改寫原有設定值。
- 輸出 research_data.xlsx，每檔股票一張工作表，含原始行情、Observed、公式及 CommonValid。保留 metadata.json 的完整行情政策及異常證據。公式環境不覆蓋全域行情與任務政策。
- 舊數值研究 API 保留，表格改輸出 XLSX。獨立成交、資產曲線、股票分類匯出改 XLSX；批次結果及研究報告原有封裝 CSV 暫不遷移，以維持讀取相容性。舊 CSV 不刪除。
- 公式模板限制為同股票工作表 C:G 原始行情的相對列參照與許可函數；缺漏日保留空白列，跨缺漏或越界公式無有效結果。Excel 開啟時重算，Python 不提供未經運算的公式數值；不接入交易決策。
- 本次腳本通過 yfinance/公式研究、股票研究、原始行情 Excel 匯出單元測試與 GUI 匯入檢查；尚待 Windows GUI 操作、Excel 實際重算及批次結果／研究報告格式遷移，未重跑大型 Benchmark。
- 備份：archive/formula_research_20261129-190313-462713。

## GIT-06–08: Git update and source tools

- Installed: 2026-11-29T19:55:40+08:00
- Git baseline and clean work tree required; never stash or overwrite pending user changes.
- `development/management/git_tools/update_manager.py check <manifest.json>` checks base commit, patch SHA-256 and applicability.
- `apply` runs trusted Python tests, updates progress/handoff and architecture indexes, then commits; failure restores tracked files and index to baseline when HEAD is unchanged. No git clean. Ignored runtime files and new untracked diagnostics are not covered by Git rollback.
- `development/management/git_tools/source_reader.py` exports tracked working-tree or historical source, exact Python symbols, grep, diff or file list to TXT. User reviews and uploads output; no remote access.
- Isolated integration tests: 8 passed during installation; real Windows GUI and Excel acceptance not implied.
- Do not rerun completed large benchmarks without a specific need. Use the project venv and global settings.

## Git update: EX-08: Chinese Excel headers and blank formula defaults

- Date: 2026-11-29T20:10:37+08:00
- Base: `75a3fa3d127d026cd1b1ea0685b80a577b1ada78`
- Patch SHA-256: `dae81e21720a6e0b62e5a5c25880838f0a4be1b0fe96d0de53e01afe82b257db`
- Changed paths: backend/research/indicator_research.py, backend/storage/market_excel_export.py, frontend/pages/indicator_research_page.py, tests/test_excel_header_localization.py
- Passed tests: ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_excel_header_localization.py', '-v']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-09: Research Excel language and display precision

- Date: 2026-11-29T20:23:25+08:00
- Base: `46c2fe131d9fb058977d4c94f623630dd7feb91d`
- Patch SHA-256: `2f1e878bdfa759cda53dae6209dccb5cd31be00d90557b54efd1fda8544515c2`
- Changed paths: backend/research/indicator_research.py, backend/settings/app_settings.py, frontend/pages/indicator_research_page.py, frontend/pages/settings_editor.py, tests/test_excel_header_localization.py
- Passed tests: ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_excel_header_localization.py', '-v']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-10 safe XLSX selected worksheet updates

- Date: 2026-11-30T15:43:48+08:00
- Base: `d816ffcf69c362fe53ef10274f198d85c3ef8a35`
- Patch SHA-256: `2e1ec267600a8f615f711d23754a20ae3bf77e3faaf1e778db238965068623c4`
- Changed paths: backend/research/indicator_research.py, backend/research/xlsx_safe_update.py, frontend/pages/indicator_research_page.py, tests/test_xlsx_safe_update.py
- Passed tests: ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_xlsx_safe_update.py', '-v']; ['{python}', '-m', 'py_compile', 'backend/research/indicator_research.py', 'backend/research/xlsx_safe_update.py', 'frontend/pages/indicator_research_page.py']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-11 Excel COM value-only export and conversion

- Date: 2026-11-30T21:38:18+08:00
- Base: `17f107688d5db3d93b6241cc895f60b34216f1c1`
- Patch SHA-256: `bccd550cc34ee09d930d7d2ebd803885e5eb4487e7bd7d378b55c3f02b4f8d33`
- Changed paths: backend/research/indicator_research.py, backend/research/xlsx_values.py, frontend/pages/indicator_research_page.py
- Passed tests: ['{python}', '-m', 'py_compile', 'backend/research/indicator_research.py', 'frontend/pages/indicator_research_page.py', 'backend/research/xlsx_values.py']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-12 direct numerical XLSX export, fast workbook conversion and formula environment v2

- Date: 2026-11-30T22:27:33+08:00
- Base: `602d3e448bb3e0418e8f28f2cddd4d95511c3208`
- Patch SHA-256: `b82238b3d6ad8f94de9723008d4c53ce9f13e0e18a7c2ac4be6f3cb895fc5ac7`
- Changed paths: backend/research/formula_values.py, backend/research/indicator_research.py, backend/research/xlsx_values.py, frontend/pages/indicator_research_page.py, tests/test_ex12_fast_values.py
- Passed tests: ['{python}', '-m', 'py_compile', 'backend/research/formula_values.py', 'backend/research/indicator_research.py', 'backend/research/xlsx_values.py', 'frontend/pages/indicator_research_page.py']; ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_ex12_fast_values.py', '-v']; ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_xlsx_safe_update.py', '-v']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-13 force Excel full rebuild and freeze cached values via XML

- Date: 2026-11-30T22:50:13+08:00
- Base: `ad30916299fef8bcad121f045c9e94bcc9a1f77b`
- Patch SHA-256: `9fee17045f2562e3afed1496f096d79d81ca88f8d28a53bce6cf4fb3f26844df`
- Changed paths: backend/research/indicator_research.py, backend/research/xlsx_values.py, frontend/pages/indicator_research_page.py, tests/test_ex12_fast_values.py, tests/test_ex13_excel_values.py
- Passed tests: ['{python}', '-m', 'py_compile', 'backend/research/indicator_research.py', 'backend/research/xlsx_values.py', 'frontend/pages/indicator_research_page.py']; ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_ex13_excel_values.py', '-v']; ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_ex12_fast_values.py', '-v']; ['{python}', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_xlsx_safe_update.py', '-v']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-14 Excel Value2 conversion and execution timing

- Date: 2026-12-01T04:14:09+08:00
- Base: `a2fc4cce5905c2fe5c88de9b06c8c97c442ed536`
- Patch SHA-256: `d222b2e4497142ac6068dcfa59cdb6e3e2ced5361470281d1a2672e4d4f172bb`
- Changed paths: backend/research/formula_values.py, backend/research/indicator_research.py, backend/research/xlsx_values.py, frontend/pages/indicator_research_page.py, tests/test_ex12_fast_values.py, tests/test_ex13_excel_values.py, tests/test_ex14_value2.py
- Passed tests: ['{python}', '-m', 'py_compile', 'backend/research/xlsx_values.py', 'backend/research/indicator_research.py', 'frontend/pages/indicator_research_page.py']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-14.1 Delegate formula functions to Excel and support local bindings

- Date: 2026-12-01T04:23:50+08:00
- Base: `ad0b1f00ca6456288a8cd2ae8e575107a763d362`
- Patch SHA-256: `f2f209717428b0f31ccd4be3062e056abb6182034e364496c6117d2012cef24d`
- Changed paths: backend/research/indicator_research.py
- Passed tests: ['{python}', '-B', '-c', 'import ast; from pathlib import Path; from backend.research.indicator_research import validate_formula_specs as v, default_formula_specs; ast.parse(Path(\'backend/research/indicator_research.py\').read_text(encoding=\'utf-8\')); assert v([(\'RSV_5\',\'=LET(lo,MIN(F9997:F10001),hi,MAX(E9997:E10001),100*(C10001-lo)/(hi-lo))\')])[0][2:]==(-4,0); assert v([(\'L\',\'=LAMBDA(x,x+C10001)(2)\')])[0][2:]==(0,0); assert v([(\'N\',\'=LET(x,2,LET(y,3,x+y)+x)\')]); assert v([(\'F\',\'=UNKNOWN_FUNCTION(C10001)\')]); default_formula_specs([5],[1]); bad=[\'=C$10001\',\'=H10001\',\'=Other!C10001\', \'=[book.xlsx]Sheet!C10001\',\'=outside\',\'=LET(x,1,x)+x\',\'=WEBSERVICE("https://example.com")\',\'=INDIRECT("Other!C10001")\',\'=OFFSET(C10001,1,0)\'];\nfor f in bad:\n try: v([(\'bad\',f)])\n except ValueError: pass\n else: raise AssertionError(f)\nprint(\'PASS: syntax, LET, LAMBDA, nested scope, Excel function delegation, existing formulas, reference restrictions\')']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-14.1 Align localized formula limits with Excel validation

- Date: 2026-12-01T04:24:47+08:00
- Base: `38f05741ec8b5b289cbfa397b1aad6f9fce550ec`
- Patch SHA-256: `2c097b0522a7f66cfe8b14f195c965be85462e3320837ab7b11f6f0966c360fe`
- Changed paths: backend/research/indicator_research.py
- Passed tests: ['{python}', '-B', '-c', 'import ast; from pathlib import Path; from backend.research.indicator_research import validate_formula_specs as v, default_formula_specs; ast.parse(Path(\'backend/research/indicator_research.py\').read_text(encoding=\'utf-8\')); assert v([(\'RSV_5\',\'=LET(lo,MIN(F9997:F10001),hi,MAX(E9997:E10001),100*(C10001-lo)/(hi-lo))\')])[0][2:]==(-4,0); assert v([(\'L\',\'=LAMBDA(x,x+C10001)(2)\')])[0][2:]==(0,0); assert v([(\'N\',\'=LET(x,2,LET(y,3,x+y)+x)\')]); assert v([(\'F\',\'=UNKNOWN_FUNCTION(C10001)\')]); default_formula_specs([5],[1]); bad=[\'=C$10001\',\'=H10001\',\'=Other!C10001\', \'=[book.xlsx]Sheet!C10001\',\'=outside\',\'=LET(x,1,x)+x\',\'=WEBSERVICE("https://example.com")\',\'=INDIRECT("Other!C10001")\',\'=OFFSET(C10001,1,0)\'];\nfor f in bad:\n try: v([(\'bad\',f)])\n except ValueError: pass\n else: raise AssertionError(f)\nprint(\'PASS: syntax, LET, LAMBDA, nested scope, Excel function delegation, existing formulas, reference restrictions\')']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: EX-14.2 Support native local Excel reference modes

- Date: 2026-12-01T04:31:57+08:00
- Base: `ee8c1da70b6df5f32835a759baaecfc39d63c05f`
- Patch SHA-256: `95c82ff151ec61c1cc82064348457c1babc70196c9afa7c730f32b07cd90d48f`
- Changed paths: backend/research/indicator_research.py
- Passed tests: ['{python}', '-m', 'py_compile', 'backend/research/indicator_research.py']; ['{python}', '-c', "from backend.research.indicator_research import validate_formula_specs as v, _formula_windows as w; assert w('=MAX($E$2:E10001)')==(0,0,2,2,False); assert v([('RSV_5','=LET(lo,MIN($E$2:E10001),lo)')]); assert v([('x','=SUM(E:E)')]); print('EX14.2 PASS')"]
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P01 partial annual trade metrics and untracked data preservation

- Date: 2026-12-01T10:42:52+08:00
- Base: `3bc66b31ce62505d0c478a926fc317221a713005`
- Patch SHA-256: `93cda7230734b15f27b3cba1d46f35aba9844973ae2f1cf2a381f71b6748c26c`
- Changed paths: backend/backtest/numerical/numerical_backtest.py, backend/backtest/performance_analysis.py, development/management/git_tools/update_manager.py, tests/test_update17_metrics.py
- Passed tests: ['{python}', '-B', '-c', 'import ast; from pathlib import Path; [ast.parse(Path(p).read_text(encoding="utf-8-sig")) for p in [\'backend/backtest/numerical/numerical_backtest.py\', \'backend/backtest/performance_analysis.py\', \'development/management/git_tools/update_manager.py\', \'tests/test_update17_metrics.py\']]; print("Syntax PASS")']; ['{python}', '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_update17_metrics.py', '-v']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P02 partial per-run DuckDB persistence and restore

- Date: 2026-12-01T10:43:01+08:00
- Base: `61ff23717e11c23dfb34c0c2ba0938303f676744`
- Patch SHA-256: `b45c23757153265d671cc953acad3affb73f83acda57880a876b5a9f72b71fd0`
- Changed paths: backend/research/batch_duckdb.py, backend/research/batch_research_result.py, requirements.txt
- Passed tests: ['{python}', '-B', '-c', 'import ast; from pathlib import Path; [ast.parse(Path(p).read_text(encoding="utf-8-sig")) for p in [\'backend/research/batch_duckdb.py\', \'backend/research/batch_research_result.py\']]; print("Syntax PASS")']; ['{python}', '-B', '-c', 'import duckdb; import backend.research.batch_duckdb; c=duckdb.connect(":memory:"); assert c.execute("SELECT 1").fetchone()==(1,); c.close()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P03 partial result metrics comparison and equity chart

- Date: 2026-12-01T10:43:07+08:00
- Base: `d8be3808a7e27603d1bc644f2088f53db088aad3`
- Patch SHA-256: `6becf3dd0ddf6b8bbbbef9a3c15998cb067bc06bf71c2e331ea2280e6a5df348`
- Changed paths: frontend/charts/equity_chart.py, frontend/components/research_views.py, frontend/pages/backtest_page.py
- Passed tests: ['{python}', '-B', '-c', 'import ast; from pathlib import Path; [ast.parse(Path(p).read_text(encoding="utf-8-sig")) for p in [\'frontend/pages/backtest_page.py\', \'frontend/components/research_views.py\', \'frontend/charts/equity_chart.py\']]; print("Syntax PASS")']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P04 remaining strategy queue benchmark comparison and updater

- Date: 2026-12-01T11:03:06+08:00
- Base: `2e79a348254ccf94342395ff48e405f4eea65169`
- Patch SHA-256: `04e82cc8a2877b4ac5ed9d647a9193f161e16b8033b3291f5638ec086f9c2fd4`
- Changed paths: backend/backtest/backtest_environment.py, backend/backtest/backtest_runner.py, backend/backtest/backtest_task.py, backend/backtest/backtest_task_plan.py, backend/backtest/benchmark_analysis.py, backend/backtest/numerical/numerical_backtest.py, backend/backtest/numerical/numerical_strategy.py, backend/backtest/position_management.py, backend/research/batch_duckdb.py, backend/research/batch_research_result.py, backend/settings/app_settings.py, backend/strategies/strategy_registry.py, development/management/git_tools/update_manager.py, frontend/app.py, frontend/charts/equity_chart.py, frontend/charts/performance_charts.py, frontend/components/research_views.py, frontend/pages/backtest_page.py, frontend/pages/settings_editor.py, frontend/pages/task_queue_page.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/backtest/backtest_environment.py\', \'backend/backtest/backtest_runner.py\', \'backend/backtest/backtest_task.py\', \'backend/backtest/backtest_task_plan.py\', \'backend/backtest/benchmark_analysis.py\', \'backend/backtest/numerical/numerical_backtest.py\', \'backend/backtest/numerical/numerical_strategy.py\', \'backend/backtest/position_management.py\', \'backend/research/batch_duckdb.py\', \'backend/research/batch_research_result.py\', \'backend/settings/app_settings.py\', \'backend/strategies/strategy_registry.py\', \'development/management/git_tools/update_manager.py\', \'frontend/app.py\', \'frontend/charts/equity_chart.py\', \'frontend/charts/performance_charts.py\', \'frontend/components/research_views.py\', \'frontend/pages/backtest_page.py\', \'frontend/pages/settings_editor.py\', \'frontend/pages/task_queue_page.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'from types import SimpleNamespace as S; from backend.backtest.position_management import effective_ratios; d=S(position_override_sides=None,parameters=[S(key="quantity")]); assert effective_ratios(d,None)==(0,0); assert effective_ratios(d,{"enabled":True,"buy_pct":25,"sell_pct":50})==(.25,.5); d.position_override_sides=(); assert effective_ratios(d,{"enabled":True})==(0,0); print("Position policy PASS")']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P05 preserve and restore computed indicator series

- Date: 2026-12-01T11:56:32+08:00
- Base: `3d46937cc0a65e2af9bbc1fc91d78806b4f29311`
- Patch SHA-256: `b5acbc1b3a13a7dbe0504b05dd447e52bb1bf8471fa11fffd0f16593a3fc24f2`
- Changed paths: backend/backtest/backtest_runner.py, backend/backtest/indicator_snapshot.py, backend/backtest/numerical/numerical_backtest.py, backend/backtest/numerical/numerical_full_result.py, backend/backtest/numerical/numerical_result_adapter.py, backend/backtest/numerical/numerical_strategy.py, backend/backtest/numerical/numerical_strategy_adapter.py, backend/research/batch_duckdb.py, backend/research/batch_research_result.py, backend/strategies/indicator_strategy.py, frontend/charts/indicator_chart.py, frontend/pages/backtest_page.py, tests/test_bv17_indicator_roundtrip.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/backtest/backtest_runner.py\', \'backend/backtest/indicator_snapshot.py\', \'backend/backtest/numerical/numerical_backtest.py\', \'backend/backtest/numerical/numerical_full_result.py\', \'backend/backtest/numerical/numerical_result_adapter.py\', \'backend/backtest/numerical/numerical_strategy.py\', \'backend/backtest/numerical/numerical_strategy_adapter.py\', \'backend/research/batch_duckdb.py\', \'backend/research/batch_research_result.py\', \'backend/strategies/indicator_strategy.py\', \'frontend/charts/indicator_chart.py\', \'frontend/pages/backtest_page.py\', \'tests/test_bv17_indicator_roundtrip.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files if f.endswith(".py")]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'import runpy; ns=runpy.run_path("tests/test_bv17_indicator_roundtrip.py"); ns["test_snapshot"](); ns["test_duckdb"]()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P06 per-stock holding benchmark position modes interactive charts and roundtrip

- Date: 2026-12-01T11:57:08+08:00
- Base: `8bfb64bd377fc9e80de2d3da4688323474eab6e2`
- Patch SHA-256: `e0721cefbf2d3ee47149643e6b37dac703089db997174b6e3b51456c389d727a`
- Changed paths: backend/backtest/backtest_runner.py, backend/backtest/backtest_task.py, backend/backtest/benchmark_analysis.py, backend/backtest/numerical/numerical_backtest.py, backend/backtest/numerical/numerical_strategy.py, backend/backtest/position_management.py, backend/research/batch_duckdb.py, backend/research/batch_research_result.py, backend/settings/app_settings.py, frontend/charts/equity_chart.py, frontend/charts/indicator_chart.py, frontend/charts/interactive_canvas.py, frontend/charts/performance_charts.py, frontend/components/research_views.py, frontend/components/result_format.py, frontend/pages/advanced_analysis_page.py, frontend/pages/backtest_page.py, frontend/pages/settings_editor.py, tests/test_bv17_p06.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/backtest/backtest_runner.py\', \'backend/backtest/backtest_task.py\', \'backend/backtest/benchmark_analysis.py\', \'backend/backtest/numerical/numerical_backtest.py\', \'backend/backtest/numerical/numerical_strategy.py\', \'backend/backtest/position_management.py\', \'backend/research/batch_duckdb.py\', \'backend/research/batch_research_result.py\', \'backend/settings/app_settings.py\', \'frontend/charts/equity_chart.py\', \'frontend/charts/indicator_chart.py\', \'frontend/charts/interactive_canvas.py\', \'frontend/charts/performance_charts.py\', \'frontend/components/research_views.py\', \'frontend/components/result_format.py\', \'frontend/pages/advanced_analysis_page.py\', \'frontend/pages/backtest_page.py\', \'frontend/pages/settings_editor.py\', \'tests/test_bv17_p06.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files if f.endswith(".py")]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'import runpy; ns=runpy.run_path("tests/test_bv17_p06.py"); ns["test_basic"](); ns["test_database"]()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P07 remove wrapping label resize feedback

- Date: 2026-12-01T12:23:38+08:00
- Base: `3e53be887f527403527116491f064b944f150012`
- Patch SHA-256: `5d998ff93cc59f915fb3803b504f8bd7ed7e6d94cbb2c551feaea02d15ded9bf`
- Changed paths: frontend/components/result_format.py, frontend/pages/backtest_page.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; [ast.parse(pathlib.Path(f).read_bytes(),filename=f) for f in [\'frontend/components/result_format.py\', \'frontend/pages/backtest_page.py\']]; print("Syntax PASS 2")']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P08 advanced grouped correlation and chronological studies

- Date: 2026-12-01T13:53:40+08:00
- Base: `37c05e781c119dabeb97443d4b9717bf54014327`
- Patch SHA-256: `53bb96969b35ab721b29c9f8c742c829732c9b7bf7fbed328a41f937a2c88ae9`
- Changed paths: backend/research/advanced_statistics.py, backend/research/batch_duckdb.py, frontend/components/research_views.py, frontend/pages/advanced_analysis_page.py, frontend/pages/backtest_page.py, frontend/pages/task_queue_page.py, tests/test_bv17_p08.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/research/advanced_statistics.py\', \'backend/research/batch_duckdb.py\', \'frontend/components/research_views.py\', \'frontend/pages/advanced_analysis_page.py\', \'frontend/pages/backtest_page.py\', \'frontend/pages/task_queue_page.py\', \'tests/test_bv17_p08.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'import runpy; ns=runpy.run_path("tests/test_bv17_p08.py"); ns["test_stats"](); ns["test_periods_selection"](); ns["test_segments"](); ns["test_database"]()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P09 unified result selection chart data and XLSX export

- Date: 2026-12-01T15:40:17+08:00
- Base: `77af60566661ab05d8961f35e819f53695130d21`
- Patch SHA-256: `a91920a1220f848a4f8794473d5b4a99716b23769507a1c7322cd56f07e53770`
- Changed paths: backend/research/batch_duckdb.py, backend/research/result_series.py, backend/research/result_xlsx.py, frontend/app.py, frontend/charts/equity_chart.py, frontend/charts/indicator_chart.py, frontend/charts/interactive_canvas.py, frontend/charts/performance_charts.py, frontend/charts/result_lightweight.py, frontend/components/research_views.py, frontend/components/result_export_dialog.py, frontend/components/result_format.py, frontend/pages/advanced_analysis_page.py, frontend/pages/backtest_page.py, frontend/pages/task_queue_page.py, tests/test_bv17_p09.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/research/batch_duckdb.py\', \'backend/research/result_series.py\', \'backend/research/result_xlsx.py\', \'frontend/app.py\', \'frontend/charts/equity_chart.py\', \'frontend/charts/indicator_chart.py\', \'frontend/charts/interactive_canvas.py\', \'frontend/charts/performance_charts.py\', \'frontend/charts/result_lightweight.py\', \'frontend/components/research_views.py\', \'frontend/components/result_export_dialog.py\', \'frontend/components/result_format.py\', \'frontend/pages/advanced_analysis_page.py\', \'frontend/pages/backtest_page.py\', \'frontend/pages/task_queue_page.py\', \'tests/test_bv17_p09.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'import runpy; n=runpy.run_path("tests/test_bv17_p09.py"); n["test_series"](); n["test_xlsx"](); n["test_database_metadata"]()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P09 repair chart lifecycle parameter filtering labels and ENV workflow

- Date: 2026-12-01T17:06:47+08:00
- Base: `a7f5e2abd795d4277befde6ddb7c0f12284af150`
- Patch SHA-256: `8eb9db648791ca663891b63a52b7d9f0c572adfe164c986999feb4438e412aea`
- Changed paths: backend/backtest/environment_operations.py, backend/research/result_filter.py, backend/research/result_labels.py, backend/research/result_xlsx.py, frontend/app.py, frontend/charts/equity_chart.py, frontend/charts/indicator_chart.py, frontend/charts/interactive_canvas.py, frontend/charts/performance_charts.py, frontend/charts/result_lightweight.py, frontend/components/environment_manager.py, frontend/components/research_views.py, frontend/components/result_format.py, frontend/pages/advanced_analysis_page.py, frontend/pages/backtest_page.py, frontend/pages/task_queue_page.py, tests/test_bv17_p09_repair.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/backtest/environment_operations.py\', \'backend/research/result_filter.py\', \'backend/research/result_labels.py\', \'backend/research/result_xlsx.py\', \'frontend/app.py\', \'frontend/charts/equity_chart.py\', \'frontend/charts/indicator_chart.py\', \'frontend/charts/interactive_canvas.py\', \'frontend/charts/performance_charts.py\', \'frontend/charts/result_lightweight.py\', \'frontend/components/environment_manager.py\', \'frontend/components/research_views.py\', \'frontend/components/result_format.py\', \'frontend/pages/advanced_analysis_page.py\', \'frontend/pages/backtest_page.py\', \'frontend/pages/task_queue_page.py\', \'tests/test_bv17_p09_repair.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'import runpy; n=runpy.run_path("tests/test_bv17_p09_repair.py"); n["test_parameters"](); n["test_environment"](); n["test_labels"](); n=runpy.run_path("tests/test_bv17_p09.py"); n["test_series"](); n["test_xlsx"]()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: BV17 P09 raw market XLSX export without Excel recalculation

- Date: 2026-12-01T19:28:25+08:00
- Base: `000b38541409ac9d133ea7cda1898e50528b79a4`
- Patch SHA-256: `027ef9b0ed5151a2e3af3e6ae561526a1869057c695c88163fbc1fcfe89a6bcd`
- Changed paths: backend/research/market_data_export.py, frontend/app.py, frontend/pages/indicator_research_page.py, frontend/pages/settings_editor.py, tests/test_market_data_export.py
- Passed tests: ['{python}', '-B', '-c', 'import ast,pathlib; files=[\'backend/research/market_data_export.py\', \'frontend/app.py\', \'frontend/pages/indicator_research_page.py\', \'frontend/pages/settings_editor.py\', \'tests/test_market_data_export.py\']; [ast.parse(pathlib.Path(f).read_text(encoding="utf-8-sig"),filename=f) for f in files]; print("Syntax PASS",len(files))']; ['{python}', '-B', '-c', 'import runpy; runpy.run_path("tests/test_market_data_export.py")["test_export"]()']
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: KD weekly strategy and Python indicator snapshot name collision fix

- Date: 2026-12-02T06:22:01+08:00
- Base: `d1f4fa6748f51a19c658848df5e7f8d27bddf759`
- Patch SHA-256: `30f36432fe41aeeccb1fbab8f970320cec07047a137063e2ec8b00144aa6d519`
- Changed paths: backend/backtest/backtest_runner.py, backend/backtest/numerical/numerical_strategy_adapter.py, backend/strategies/kd_weekly_strategy.py, backend/strategies/strategy_registry.py, tests/test_kd_weekly.py
- Passed tests: ['{python}', '-B', '-c', "import runpy; runpy.run_path('tests/test_kd_weekly.py', run_name='__main__')"]
- Manual GUI and external-service acceptance: not implied by these tests.

## Git update: KD weekly snapshot factor cache and zero-copy adapter

- Date: 2026-12-02T06:29:29+08:00
- Base: `4b97423bc029bd66acc6e510507903257d8b138b`
- Patch SHA-256: `3d7e038360251b791924616da8440bf8f47fca77d92276197fa60fc8a4222b6c`
- Changed paths: backend/backtest/numerical/numerical_strategy_adapter.py, backend/factors/registered/weekly_kd.factor.json, backend/factors/registered/weekly_kd.py, backend/strategies/kd_weekly_strategy.py, tests/test_kd_weekly.py
- Passed tests: ['{python}', '-B', '-c', "import runpy; runpy.run_path('tests/test_kd_weekly.py', run_name='__main__')"]
- Manual GUI and external-service acceptance: not implied by these tests.
