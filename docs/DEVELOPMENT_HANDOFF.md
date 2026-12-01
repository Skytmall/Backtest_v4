# Backtest_v4 專案交接

更新日期：2026-11-29

本文件供能讀取專案的工作階段與 Agent 首先查閱，也可提供給無法直接讀取專案的對話。涉及具體實作時，請再核對本機最新原始碼和設定。

## 專案入口

- 專案根目錄：C:\Users\Skytmall\Desktop\Backtest_v4
- GUI 啟動：.\.venv\Scripts\python.exe -m launchers.start_gui
- 正式功能：backend/；GUI：frontend/；設定：config/；測試：tests/
- 架構索引：本資料夾 ARCHITECTURE.md
- 靜態依賴：本資料夾 dependencies.json
- 以上索引為快照，須核對生成時間；動態匯入及執行時關係可能未完全呈現。

## 開發方向與限制

- 使用者希望建構通用金融研究平台，優先重用行情、因子快取、運算排程、回測及輸出。
- 研究變數包含歷史指標及遠期報酬。遠期變數僅供事後研究，不能進入交易決策可見資料。
- 全域設定由統一設定管理；不靜默回退運算後端；可隔離錯誤保留成功結果並記錄失敗。
- 保護既有回測正確性、Zero-copy、因子快取及 NumericalFullResult；不無故重跑大型 Benchmark。
- 修改前備份，修改後執行相關測試。D3 通用 AST／IR 策略轉譯目前保留。
- 需求或結果應在此記錄日期、檔案範圍、備份、實際測試與未驗證事項，不推測測試通過。

## 已確認的現況

- library/stock_research.py 中，行情缺漏政策與 Numba 後端有寫死設定，仍需整合。
- library/indicator_research.py 已存在並由 GUI 載入，目前包含 RSV、遠期報酬及 CSV 匯出。
- 2026-11-29 生成架構索引：209 模組、2346 函式、1 個靜態循環依賴；這是掃描結果而非功能驗收。
- 過往 R7/R8 詳細交接保留於archive/historical_20261129/index_old_backups/ 的 DEVELOPMENT_HANDOFF.md 備份，歷史狀態須重新確認。
- 根目錄含測試、Benchmark、紀錄與輸出；搬移前須確認執行入口及路徑依賴，保留使用者資料。

## 目前工作

- 本階段目標為整理專案檔案、研究功能與自動索引，並加入可供 Excel 分析的回測資料匯出。
- Excel 工作簿應明確呈現資料來源、股票、策略、參數、時間與資料品質；逐日行情、資產曲線及成交明細須保持原始時間和數值意義。批次摘要與 FULL／SUMMARY 的明細差異須清楚呈現。
- 專案虛擬環境 Python 3.13 目前未安裝 openpyxl 或 xlsxwriter；系統 Python 3.15 有套件，不能直接視為專案環境已具備依賴。
- 完整重構、Excel 匯出、檔案搬遷與自動同步工具尚待完成。

## 2026-11-29 測試檔案整理

- 根目錄 13 個 test_*.py 與 _temp_computing_test.py 移至 tests/，7 個 benchmark_*.py 移至 benchmarks/。
- 移動前備份於 archive/historical_20261129/workspace_backups/test_reorganization_20261129-165155/；GUI 的 benchmark_page.py 也有備份。
- 匯入路徑改為 tests.* 與 benchmarks.*，其中三個測試的專案根目錄依新位置調整。命令列請在專案根目錄使用 python -m tests.模組名稱 或 python -m benchmarks.模組名稱。
- 57 個 B5-3 根目錄紀錄、結果及空白輸出歸檔至 archive/historical_20261129/B5-3_logs/；舊索引備份歸檔至 archive/historical_20261129/workspace_backups/document_indexes_20261129/。
- 執行 .venv Python 的 unittest discover -s tests，110 項通過。GUI benchmark、測試和 benchmark 模組匯入通過；兩個命令列入口的 --help 通過。大型 Benchmark 未重新執行。
- inspection-0bf74c 與歷史結果已移入 archive/historical_20261129/，Python 快取未清除。

## 工作區與倉庫

- workspace/ 為應用程式工作區，設定指定的輸入、輸出、環境檔及 JIT 快取保留原位置。
- archive/historical_20261129/ 收納歷史 B5-3 紀錄、Benchmark 輸出、原 workspace 備份與本次整理前的索引工具。檔案未刪除。
- benchmark_results/ 保留為未來 Benchmark 的預設輸出位置，既有結果已歸檔。
- 更新索引使用 powershell -File docs/update_project_index.ps1，索引備份放入 archive/；依賴掃描排除 archive、backups 與 patch_backups。

## 2026-11-29 啟動入口整理

- 原根目錄的 main.py、start_gui.py、start_benchmark.py、dev.py、dev_GUI.py 移至 launchers/，原檔備份於 archive/launcher_migration_20261129/。
- 在專案根目錄以 .venv Python 執行：-m launchers.start_gui、-m launchers.start_benchmark、-m launchers.dev 或 -m launchers.dev_GUI。
- Program.md、PROGRESS.md 移至 docs/；RULES.md 留在根目錄。
- 已執行 unittest discover -s tests，110 項通過。正式 GUI 與 benchmark 在離屏環境可啟動；尚未驗證完整 GUI 操作與子進程回測。
- 後端 registry、factor registry、provider discovery、Windows spawn 與 numerical JIT 依賴既有路徑與類別身分；正式模組的功能分區尚未完成。

## 正式模組分區首批

- GUI 移至 frontend/，依 pages、charts、components 分區。研究執行、股票特徵、分類與結果輸出移至 backend/research/。原檔與受影響的匯入備份於 archive/frontend_research_migration_20261129/。
- 110 項 unittest 通過，GUI 與 Benchmark 入口匯入、研究任務 pickle 往返通過。

## 正式後端分區

- 正式模組移至 backend/ 下的 market、storage、settings、computing、factors、strategies、backtest、research。數值引擎集中在 backtest/numerical/。
- 遷移備份在 archive/backend_partition_20261129/。開發除錯探索排除倉庫與應用工作區。

## 2026-11-29 原始行情 Excel 匯出

- 市場資料頁面新增本機行情資料庫及資料批次選擇。
- 支援行情頻率、日期範圍及 XLSX 匯出。
- 原始行情與資料來源資訊分別寫入兩張工作表。
- 保留 OHLCV 數值、UTC 時間、商品當地日期及價格調整基準。
- 不重新計算行情，不執行交易策略，不合併不同批次。
- 匯出目的地預設沿用 AppSettings 的 exports 設定。
- 新增 backend/storage/market_excel_export.py。
- 新增 frontend/pages/market_data_page.py。
- market_database.py 新增 query_instrument。
- frontend/app.py 接入正式市場資料頁面。
- 專案虛擬環境新增 openpyxl。
- 依賴記錄：docs/requirements-market-excel.txt。
- 備份位置：archive\market_excel_export_20261129-173811。
- 已通過專用單元測試、語法編譯及 GUI 匯入測試。
- 尚未驗證實際市場資料庫匯出及 GUI 人工操作。
- 尚未支援下載新行情、多股票合併匯出及 Excel 策略匯入。
- 大型 Benchmark 未重新執行。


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
