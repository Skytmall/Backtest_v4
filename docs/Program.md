# Backtest_v4 — Development Progress

最後更新：2026-11-19

## 1. 專案目標

建立可擴充、可追溯、可重建歷史資訊的金融市場模擬環境，作為未來市場分析及策略回測的基礎。

目前以台灣股票市場日線資料作為初期開發對象，但系統架構不限制金融商品、市場及資料供應商。

## 2. 目前開發進度

### 第一階段：開發基礎設施（已完成）

- [x] Python 虛擬環境
- [x] 開發環境外部套件管理
- [x] DevTool
- [x] 函式自動探索
- [x] JSON 批次執行
- [x] GUI 操作介面
- [x] Logger
- [x] Dependency Manager
- [x] Architecture Manager

### 第二階段：市場資料基礎建設（已完成）

- [x] Downloader
- [x] Schema
- [x] YFinance Adapter
- [x] Validator
- [x] Market Database（MDB）
- [x] 資料品質驗證
- [x] 資料來源追蹤
- [x] 歷史批次版本管理
- [x] 重複批次防護
- [x] 交易回滾測試
- [x] 舊版模組停用

### 第三階段：市場資料管理（已完成）

- [x] Market Manager
- [x] YFinance Provider
- [x] Provider Registry 與供應商自動註冊
- [x] 資料涵蓋範圍分析
- [x] 增量下載、缺漏規劃與跨批次行情合併
- [x] 階段整合測試（依既有紀錄）
- [ ] 完整實際更新流程、部分失敗與重複下載防護待進一步驗證

### 第四階段：歷史市場模擬環境（已完成）

- [x] Exchange Calendar Provider 與 `exchange_calendars` 整合
- [x] 歷史市場模擬及資訊隔離（PIT 限制見第 5 節）
- [x] 階段測試 64/64（依既有紀錄）

### 第四．五階段：外部函式庫管理（進行中）

- External Dependency Scanner：已更新至 1.0.1。既有 22/22 紀錄屬於 1.0.0。
- Dependency Manager 1.3.0 整合測試：13/13 通過。
- Dependency Manager 1.3.1 掃描排除測試：8/9 通過，版本號檢查尚待確認。
- Package Manager 1.0.0、1.1.0：各 23/23 通過。套件安裝及還原採用模擬測試。
- DevTool 管理工具自動探索問題已修正，線上套件更新查詢通過。
- Phase 4.5 最終整合測試尚未收到結果。套件版本管理與更新影響分析仍待確認。

### 第五階段：分析因子與金融數學運算（進行中）

- Factor Interface 已建立，功能待驗證。
- TA-Lib Adapter 1.0.0：27/27 項測試通過。
- SciPy Adapter 1.0.0 已提供完整程式碼，待確認檔案已建立，並驗證功能及數值正確性。
- Factor Registry、Factor Engine、Factor Cache 待開發。
- 自訂因子待整合驗證，整體效能測試待執行。
- 分析結果管理、分析方法擴充機制與歷史市場分析仍在 Phase 5 規劃內。

### 第六至第十三階段（規劃）

- [ ] Phase 6：自適應高效能運算引擎
- [ ] Phase 7：交易策略引擎
- [ ] Phase 8：交易執行與資產管理
- [ ] Phase 9：回測引擎
- [ ] Phase 10：策略最佳化
- [ ] Phase 11：績效與風險分析
- [ ] Phase 12：GUI 與視覺化
- [ ] Phase 13：系統整合與發布

Phase 6 規劃可替換的運算後端與自動降級。GPU、CUDA、JIT、多核心及相關套件皆為可選項。Numba、CUDA、CuPy 按需引入，保留支援舊式電腦的 CPU 路徑。VectorBT 限於研究及效能比較。

## 3. 已通過的主要測試

以下為既有驗證紀錄，本次文件更新未重跑測試或掃描。

- 第四階段歷史市場模擬環境：64/64 通過。
- External Dependency Scanner v1.0.0：22/22 通過。
- 正式專案掃描：PASS，掃描 43 檔、4 個外部套件、18 筆 imports、89 筆 API calls、6 筆 dynamic 載入紀錄、0 個錯誤。

- Yahoo Finance 歷史資料下載。
- 標準化市場資料轉換。
- 市場資料品質驗證。
- SQLite 資料包建立。
- 市場行情及公司行為儲存。
- 市場資料查詢。
- 相同批次重複儲存防護。
- 不同批次版本保留。
- 資料來源及驗證報告查詢。
- 資料庫交易回滾。
- 舊版模組停用後的新版資料庫回歸測試。

## 4. 目前架構決策

- 暫不拆分 market_database.py。
- 依照實際職責及維護需求決定是否重構。
- 不同資料供應商使用獨立 Provider 與 Adapter。
- 使用自動探索與註冊機制管理資料供應商。
- Architecture Manager 自動呼叫 Dependency Manager。
- 開發工具與正式系統保持獨立。

- 分析擴充採用 Lazy Loading 與按需運算，分析與繪圖分離。使用者可透過擴充介面提供演算法、參數與輸出格式，新增方法原則上透過該介面整合。
- 圖形、幾何、型態及自訂分析皆為可選擴充，須遵守歷史資訊隔離。維持當前開發階段範圍，圖形分析待核心架構成熟後按需實作。
- 維持高內聚、低耦合、開放封閉及最小依賴，優先完成核心架構。

## 5. 已知限制

- 歷史模擬已建立資訊隔離；PIT（point-in-time）仍缺少真實資訊發布時間的完整驗證，資訊可取得時間未知時須明確標示。
- 歷史交易日曆可能缺少臨時休市紀錄；Calendar Override 列為後續擴充。
- 已保留下載批次版本；供應商歷史修訂與資料版本追蹤尚未完整支援。
- 增量更新目前限日線；公司行為跨批次整合及商品上市／下市時間仍待補足。
- Yahoo Finance 提供的未還原價格不保證為歷史實際成交價格。
- 舊版資料庫尚未確認是否需要遷移，暫時保留。

## 6. 專案交接文件

- RULES.md
- PROGRESS.md
- Program.md
- ARCHITECTURE.md
- dependencies.json

## 7. 下一步

1. 目前開發檢查點為 Phase 5 的 SciPy Adapter 功能及數值正確性驗證。先確認 1.0.0 已建立，再執行驗證。
2. 追蹤 Phase 4.5 最終整合測試及 1.3.1 版本號檢查。
3. 按原定路線完成因子架構、擴充機制及整體效能驗證。
