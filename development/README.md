# Backtest_v4 DevTool

開發工具集中在 `development/`，桌面程式由 `launchers/start_gui.py` 啟動。

## 啟動方式

```powershell
# 終端調試介面（既有模式）
& .\.venv\Scripts\python.exe -m launchers.dev

# Tkinter GUI
& .\.venv\Scripts\python.exe -m launchers.dev --gui

# GUI 的獨立模組啟動方式
& .\.venv\Scripts\python.exe -m development.gui
```

GUI 會從現有函式探索器列出所有含有 `@debug` 標記的函式，依照函式簽名動態建立參數欄位。空白值使用預設值；輸入 `$last` 會傳入上一個成功執行結果。

## JSON 批次指令

檔案可以是命令陣列，也可以包在 `commands` 欄位中：

## Current Development Progress

The current implementation has progressed across the core execution and development tooling layers:

- Computing profiles now use explicit NumPy and sequential defaults; automatic backend and fallback settings have been removed.
- Adaptive scheduling now selects and validates the requested backend directly.
- Parallel execution supports sequential, multithreading, multiprocessing, reusable executors, and context-manager lifecycle control.
- Timeframe compatibility checks and vectorized K-line period alignment and aggregation are available.
- Factor Engine 1.1.0 includes optional result caching, cache statistics, and cache invalidation.
- Hardware detection reports the Python implementation and GIL availability when supported by the runtime.
- The self-checker GUI can run unittest discovery or a specified unittest target.
- Factor and backend declaration JSON files have been added under `library/factors/` and `library/backends/`.

Integration tests and full project validation remain to be run.

```json
{
  "commands": [
    {
      "function": "library.database.create_package",
      "arguments": {"filename": "Demo.db"}
    },
    {
      "function": "library.database.set_property",
      "arguments": {"filename": "$last", "key": "source", "value": "DevTool"}
    }
  ]
}
```

批次命令會依序執行，單次結果、耗時、例外 traceback 與歷史紀錄都會顯示在 GUI 中。耗時函式在背景執行緒執行，Tkinter 主執行緒只負責更新畫面。
