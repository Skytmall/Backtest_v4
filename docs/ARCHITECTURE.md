# System Architecture

> 本文件由 Architecture Manager 自動生成。
> 請勿直接修改本文件。

## 1. 系統概況

- 架構管理器版本：1.0.0
- 依賴分析版本：1.3.1
- 掃描時間：2026-12-01T22:29:32.444035+00:00
- 模組數量：224
- 函式數量：1987

## 2. 專案結構

```text
|-- backend
|   |-- __init__.py
|   |-- backtest
|   |   |-- __init__.py
|   |   |-- backtest_batch_executor.py
|   |   |-- backtest_environment.py
|   |   |-- backtest_environment_v2.py
|   |   |-- backtest_market_adapter.py
|   |   |-- backtest_profiler.py
|   |   |-- backtest_runner.py
|   |   |-- backtest_task.py
|   |   |-- backtest_task_plan.py
|   |   |-- benchmark_analysis.py
|   |   |-- environment_operations.py
|   |   |-- execution_portfolio.py
|   |   |-- indicator_snapshot.py
|   |   |-- numerical
|   |   |   |-- __init__.py
|   |   |   |-- numerical_backtest.py
|   |   |   |-- numerical_field_view.py
|   |   |   |-- numerical_full_result.py
|   |   |   |-- numerical_jit.py
|   |   |   |-- numerical_market_data.py
|   |   |   |-- numerical_performance.py
|   |   |   |-- numerical_portfolio.py
|   |   |   |-- numerical_precision.py
|   |   |   |-- numerical_result_adapter.py
|   |   |   |-- numerical_strategy.py
|   |   |   `-- numerical_strategy_adapter.py
|   |   |-- performance_analysis.py
|   |   |-- position_management.py
|   |   `-- worker_market_manager.py
|   |-- computing
|   |   |-- __init__.py
|   |   |-- adaptive_scheduler.py
|   |   |-- backend_interface.py
|   |   |-- backend_registry.py
|   |   |-- backends
|   |   |   |-- numba_backend.py
|   |   |   |-- numpy_backend.py
|   |   |   `-- python_backend.py
|   |   |-- computing_engine.py
|   |   |-- computing_profile.py
|   |   |-- hardware_detector.py
|   |   |-- parallel_executor.py
|   |   `-- resource_manager.py
|   |-- factors
|   |   |-- __init__.py
|   |   |-- factor_cache.py
|   |   |-- factor_engine.py
|   |   |-- factor_interface.py
|   |   |-- factor_registry.py
|   |   |-- registered
|   |   |   |-- ema.py
|   |   |   |-- regression_slope.py
|   |   |   |-- sma.py
|   |   |   |-- snapshot_factors.py
|   |   |   `-- weekly_kd.py
|   |   |-- snapshot_factor_engine.py
|   |   `-- technical_indicators.py
|   |-- market
|   |   |-- __init__.py
|   |   |-- adapters
|   |   |   |-- __init__.py
|   |   |   |-- scipy_adapter.py
|   |   |   |-- talib_adapter.py
|   |   |   `-- yfinance_adapter.py
|   |   |-- availability_model.py
|   |   |-- batch_merger.py
|   |   |-- calendar_index.py
|   |   |-- calendar_providers
|   |   |   |-- __init__.py
|   |   |   |-- exchange_provider.py
|   |   |   `-- json_provider.py
|   |   |-- data_coverage.py
|   |   |-- data_sources
|   |   |   |-- __init__.py
|   |   |   |-- base.py
|   |   |   `-- registry.py
|   |   |-- date_range_rules.py
|   |   |-- downloader.py
|   |   |-- historical_window.py
|   |   |-- incremental_executor.py
|   |   |-- incremental_planner.py
|   |   |-- information_guard.py
|   |   |-- kline_aggregator.py
|   |   |-- kline_completeness_manager.py
|   |   |-- market_calendar.py
|   |   |-- market_environment.py
|   |   |-- market_manager.py
|   |   |-- market_state.py
|   |   |-- provider_registry.py
|   |   |-- providers
|   |   |   |-- __init__.py
|   |   |   `-- yfinance_provider.py
|   |   |-- schema.py
|   |   |-- session_alignment.py
|   |   |-- time_engine.py
|   |   |-- timeframe_cache.py
|   |   |-- timeframe_data_store.py
|   |   |-- timeframe_interface.py
|   |   |-- timeframe_synchronizer.py
|   |   |-- validator.py
|   |   `-- yfinance_backtest.py
|   |-- research
|   |   |-- __init__.py
|   |   |-- advanced_statistics.py
|   |   |-- batch_duckdb.py
|   |   |-- batch_research_result.py
|   |   |-- indicator_research.py
|   |   |-- market_data_export.py
|   |   |-- result_filter.py
|   |   |-- result_labels.py
|   |   |-- result_series.py
|   |   |-- result_xlsx.py
|   |   |-- stock_classification.py
|   |   |-- stock_features.py
|   |   |-- stock_research.py
|   |   |-- xlsx_safe_update.py
|   |   `-- xlsx_values.py
|   |-- settings
|   |   |-- __init__.py
|   |   `-- app_settings.py
|   |-- storage
|   |   |-- __init__.py
|   |   |-- market_database.py
|   |   `-- market_excel_export.py
|   `-- strategies
|       |-- __init__.py
|       |-- basic_strategies.py
|       |-- buy_and_hold.py
|       |-- indicator_strategy.py
|       |-- indicator_strategy_contract.py
|       |-- kd_strategy.py
|       |-- kd_weekly_strategy.py
|       |-- ma_strategy.py
|       |-- macd_strategy.py
|       |-- rsi_strategy.py
|       |-- strategy_contract.py
|       `-- strategy_registry.py
|-- benchmarks
|   |-- __init__.py
|   |-- benchmark_batching.py
|   |-- benchmark_multi_market.py
|   |-- benchmark_multithreading.py
|   |-- benchmark_numerical_full_result.py
|   |-- benchmark_persistent.py
|   |-- benchmark_workers.py
|   `-- benchmark_zero_copy.py
|-- development
|   |-- __init__.py
|   |-- debug
|   |   |-- __init__.py
|   |   |-- console.py
|   |   |-- discovery.py
|   |   `-- executor.py
|   |-- gui
|   |   |-- __init__.py
|   |   |-- __main__.py
|   |   `-- app.py
|   |-- interfaces
|   |   |-- __init__.py
|   |   `-- gui.py
|   `-- management
|       |-- architecture_manager.py
|       |-- dependency_manager.py
|       |-- environment.py
|       |-- external_dependency_scanner.py
|       |-- git_tools
|       |   |-- source_reader.py
|       |   `-- update_manager.py
|       |-- logger.py
|       |-- package_manager.py
|       |-- self_checker.py
|       |-- self_checker_gui.py
|       `-- test_manager.py
|-- frontend
|   |-- __init__.py
|   |-- app.py
|   |-- charts
|   |   |-- __init__.py
|   |   |-- equity_chart.py
|   |   |-- indicator_chart.py
|   |   |-- interactive_canvas.py
|   |   |-- lightweight_chart.py
|   |   |-- performance_charts.py
|   |   `-- result_lightweight.py
|   |-- components
|   |   |-- __init__.py
|   |   |-- environment_manager.py
|   |   |-- research_views.py
|   |   |-- result_export_dialog.py
|   |   |-- result_format.py
|   |   `-- ui_common.py
|   `-- pages
|       |-- __init__.py
|       |-- advanced_analysis_page.py
|       |-- backtest_page.py
|       |-- benchmark_page.py
|       |-- indicator_research_page.py
|       |-- market_data_page.py
|       |-- settings_editor.py
|       |-- stock_research_page.py
|       `-- task_queue_page.py
|-- launchers
|   |-- __init__.py
|   |-- dev.py
|   |-- dev_GUI.py
|   |-- main.py
|   |-- start_benchmark.py
|   `-- start_gui.py
|-- tests
|   |-- __init__.py
|   |-- _temp_computing_test.py
|   |-- test_R01_cache_warmup.py
|   |-- test_R01_local_performance.py
|   |-- test_backends.py
|   |-- test_backtest_task_plan.py
|   |-- test_builtin_factors.py
|   |-- test_bv17_indicator_roundtrip.py
|   |-- test_bv17_p06.py
|   |-- test_bv17_p08.py
|   |-- test_bv17_p09.py
|   |-- test_bv17_p09_repair.py
|   |-- test_ex12_fast_values.py
|   |-- test_ex14_value2.py
|   |-- test_excel_header_localization.py
|   |-- test_factor_cache.py
|   |-- test_factor_engine_cache.py
|   |-- test_git_tools.py
|   |-- test_kd_weekly.py
|   |-- test_market_data_export.py
|   |-- test_market_excel_export.py
|   |-- test_multi_market.py
|   |-- test_multithreading.py
|   |-- test_normal_market_regression.py
|   |-- test_numerical_full_result.py
|   |-- test_numerical_jit.py
|   |-- test_numerical_precision.py
|   |-- test_prepared_market.py
|   |-- test_r7_performance.py
|   |-- test_r7_runner_regression.py
|   |-- test_r8_yfinance.py
|   |-- test_strategy_parameters.py
|   |-- test_strategy_registry.py
|   |-- test_task_batching.py
|   |-- test_technical_indicators.py
|   |-- test_update17_metrics.py
|   |-- test_xlsx_safe_update.py
|   `-- test_zero_copy.py
|-- workspace
|   |-- d0_tests
|   |   `-- test_d0_gui.py
|   `-- f_tests
|       `-- test_stock_research.py
`-- 最小GUI
    `-- parameter_composition_demo.py
```

## 3. 模組說明

### backend

尚未提供模組說明

- 路徑：`backend/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.backtest

尚未提供模組說明

- 路徑：`backend/backtest/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.backtest.backtest_batch_executor

Execute identified backtest plans through ComputingEngine.

- 路徑：`backend/backtest/backtest_batch_executor.py`
- 公開函式：`execute_identified_worker_task`、`execute_identified_independent_task`、`collect_task_results`、`get_backtest_batch_executor_info`
- 類別：`BacktestBatchExecutor`
- 依賴模組：`backend.backtest.backtest_task`、`backend.backtest.backtest_task_plan`、`backend.backtest.worker_market_manager`、`backend.computing.computing_engine`、`backend.computing.computing_profile`
- 被依賴模組：`frontend.pages.backtest_page`、`tests.test_backtest_task_plan`、`tests.test_multithreading`、`tests.test_zero_copy`
- 外部套件：無

#### `execute_identified_worker_task`

尚未提供函式說明

#### `execute_identified_independent_task`

尚未提供函式說明

#### `collect_task_results`

尚未提供函式說明

#### `start`

尚未提供函式說明

#### `close`

尚未提供函式說明

#### `get_shared_market_info`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `get_backtest_batch_executor_info`

Describe identified batch execution.

### backend.backtest.backtest_environment

Backtest environment file management.

Version: 1.0.0

- 路徑：`backend/backtest/backtest_environment.py`
- 公開函式：`validate_environment`、`create_environment`、`load_environment`、`save_environment`
- 類別：無
- 依賴模組：`backend.backtest.benchmark_analysis`、`backend.backtest.position_management`
- 被依賴模組：`backend.backtest.backtest_environment_v2`、`backend.backtest.environment_operations`、`benchmarks.benchmark_batching`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_numerical_full_result`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`benchmarks.benchmark_zero_copy`、`frontend.components.environment_manager`、`frontend.pages.advanced_analysis_page`、`frontend.pages.backtest_page`、`frontend.pages.benchmark_page`、`frontend.pages.task_queue_page`、`tests.test_bv17_p09_repair`、`tests.test_multi_market`、`tests.test_numerical_jit`、`tests.test_prepared_market`
- 外部套件：無

#### `validate_environment`

尚未提供函式說明

#### `create_environment`

Create a versioned environment document.

#### `load_environment`

Load and validate an environment file.

#### `save_environment`

Save an environment file atomically.

### backend.backtest.backtest_environment_v2

Versioned multi-instrument backtest environments.

- 路徑：`backend/backtest/backtest_environment_v2.py`
- 公開函式：`resolve_market_instrument`、`validate_market_source`、`create_batch_environment`、`convert_legacy_environment`、`parse_batch_environment`、`load_batch_environment`、`get_backtest_environment_v2_info`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_task_plan`
- 被依賴模組：`tests.test_backtest_task_plan`
- 外部套件：無

#### `resolve_market_instrument`

尚未提供函式說明

#### `validate_market_source`

尚未提供函式說明

#### `create_batch_environment`

Construct an Environment V2 document.

#### `convert_legacy_environment`

Convert a V1 document without re-expanding parameters.

#### `parse_batch_environment`

尚未提供函式說明

#### `load_batch_environment`

尚未提供函式說明

#### `get_backtest_environment_v2_info`

Describe batch environment capabilities.

### backend.backtest.backtest_market_adapter

Backtest Market Adapter
Version: 1.1.0

Convert daily market date labels into calendar-grounded
execution and information-availability timestamps.

Strict and estimated modes share the same original OHLCV.
No source database records are modified.

- 路徑：`backend/backtest/backtest_market_adapter.py`
- 公開函式：`expected_daily_sessions`、`daily_coverage_audit`、`classify_daily_rows`、`attach_daily_issues`、`needs_daily_policy`、`apply_daily_missing_policy`、`prepare_daily_backtest_bars`、`load_daily_backtest_bars`
- 類別：無
- 依賴模組：`backend.market.market_calendar`、`backend.settings.app_settings`、`backend.storage.market_database`
- 被依賴模組：`backend.backtest.benchmark_analysis`、`backend.market.yfinance_backtest`、`frontend.pages.backtest_page`、`tests.test_r8_yfinance`
- 外部套件：`pandas`

#### `expected_daily_sessions`

尚未提供函式說明

#### `daily_coverage_audit`

Measure coverage AFTER classify_daily_rows has isolated bad rows.

Unexpected dates here are an invariant violation, not a second policy.

#### `classify_daily_rows`

Classify rows without mutating input or interpreting a policy.

Known closed dates with prices are conflicts, not proven placeholders.
Dates must already be mapped into a verified calendar/range. Structural
ambiguity (duplicate dates, unknown calendar, missing schema) is not
repairable by dropping individual rows.

#### `attach_daily_issues`

Attach structured evidence and keep non-trading exclusions distinct.

#### `needs_daily_policy`

尚未提供函式說明

#### `apply_daily_missing_policy`

Apply the selected policy after classification, never invent prices.

#### `prepare_daily_backtest_bars`

Prepare daily bars with explicit information-time semantics.

#### `load_daily_backtest_bars`

Load one explicit database batch and prepare daily bars.

### backend.backtest.backtest_profiler

Optional backtest stage profiling for Backtest_v4.

- 路徑：`backend/backtest/backtest_profiler.py`
- 公開函式：`activate_profiler`、`get_active_profiler`、`profiling_enabled`、`profile_stage`、`profile_count`、`aggregate_profiles`、`get_backtest_profiler_info`
- 類別：`StageStatistics`、`BacktestProfiler`
- 依賴模組：無
- 被依賴模組：`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_result_adapter`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.backtest.worker_market_manager`、`backend.computing.backends.numpy_backend`、`backend.factors.snapshot_factor_engine`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`tests.test_factor_cache`、`tests.test_kd_weekly`、`tests.test_multithreading`、`tests.test_zero_copy`
- 外部套件：無

#### `update`

尚未提供函式說明

#### `to_dict`

尚未提供函式說明

#### `record`

尚未提供函式說明

#### `count`

尚未提供函式說明

#### `report`

尚未提供函式說明

#### `activate_profiler`

尚未提供函式說明

#### `get_active_profiler`

尚未提供函式說明

#### `profiling_enabled`

尚未提供函式說明

#### `profile_stage`

尚未提供函式說明

#### `profile_count`

尚未提供函式說明

#### `aggregate_profiles`

尚未提供函式說明

#### `get_backtest_profiler_info`

Describe profiler capabilities.

### backend.backtest.backtest_runner

Backtest_v4 - Event-driven single-instrument runner.

Version: 1.0.0

IOC scope:
- One instrument, daily OHLCV bars
- Explicit session opening, bar closing, publication timestamps
- Signals based only on visible bars
- Market orders filled at a later session opening
- Long-only portfolio accounting
- Configurable proportional commission and sell tax

- 路徑：`backend/backtest/backtest_runner.py`
- 公開函式：無
- 類別：`RejectedOrder`、`BacktestResult`、`BacktestSummary`、`BacktestRunner`
- 依賴模組：`backend.backtest.execution_portfolio`、`backend.backtest.indicator_snapshot`、`backend.backtest.performance_analysis`、`backend.strategies.strategy_contract`
- 被依賴模組：`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_result_adapter`、`backend.computing.backends.numpy_backend`、`backend.research.batch_duckdb`、`backend.research.batch_research_result`、`benchmarks.benchmark_numerical_full_result`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_bv17_indicator_roundtrip`、`tests.test_bv17_p06`、`tests.test_normal_market_regression`、`tests.test_numerical_full_result`、`tests.test_r7_runner_regression`
- 外部套件：`pandas`

#### `run`

尚未提供函式說明

### backend.backtest.backtest_task

Importable, GUI-independent task for one complete backtest.

- 路徑：`backend/backtest/backtest_task.py`
- 公開函式：`run_backtest_task`、`initialize_backtest_worker`、`initialize_shared_backtest_worker`、`run_initialized_backtest_task`、`run_profiled_backtest_task`、`run_profiled_initialized_backtest_task`、`initialize_persistent_backtest_worker`、`warmup_backtest_worker`、`get_initialized_worker_market_info`
- 類別：`_WorkerState`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_runner`、`backend.backtest.position_management`、`backend.backtest.worker_market_manager`、`backend.computing.backend_registry`、`backend.strategies.strategy_registry`
- 被依賴模組：`backend.backtest.backtest_batch_executor`、`benchmarks.benchmark_batching`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_backends`、`tests.test_backtest_task_plan`、`tests.test_factor_cache`、`tests.test_kd_weekly`、`tests.test_multi_market`、`tests.test_multithreading`、`tests.test_numerical_full_result`、`tests.test_zero_copy`
- 外部套件：無

#### `run_backtest_task`

Return original parameters, result and task error.

#### `initialize_backtest_worker`

Initialize market data once per worker process.

Supports a single DataFrame or an
instrument-to-DataFrame mapping.

#### `initialize_shared_backtest_worker`

Initialize thread-local state with session-owned market data.

#### `run_initialized_backtest_task`

Execute a backtest using worker-local market data.

#### `run_profiled_backtest_task`

尚未提供函式說明

#### `run_profiled_initialized_backtest_task`

尚未提供函式說明

#### `initialize_persistent_backtest_worker`

Initialize a persistent backtest worker.

#### `warmup_backtest_worker`

Warm up one worker and synchronize the pool.

#### `get_initialized_worker_market_info`

Return current worker-local market information.

### backend.backtest.backtest_task_plan

GUI-independent backtest task planning.

- 路徑：`backend/backtest/backtest_task_plan.py`
- 公開函式：`normalize_settings`、`expand_parameter_values`、`parameter_candidates`、`get_backtest_task_plan_info`
- 類別：`BacktestTaskSpec`、`RejectedCombination`、`BacktestTaskPlan`、`BacktestTaskResult`、`BacktestTaskGenerator`
- 依賴模組：`backend.backtest.position_management`、`backend.strategies.strategy_registry`
- 被依賴模組：`backend.backtest.backtest_batch_executor`、`backend.backtest.backtest_environment_v2`、`frontend.pages.backtest_page`、`tests.test_backtest_task_plan`、`tests.test_numerical_full_result`、`tests.test_r8_yfinance`
- 外部套件：無

#### `normalize_settings`

尚未提供函式說明

#### `expand_parameter_values`

尚未提供函式說明

#### `parameter_candidates`

尚未提供函式說明

#### `parameters`

尚未提供函式說明

#### `settings`

尚未提供函式說明

#### `worker_arguments`

尚未提供函式說明

#### `parameters`

尚未提供函式說明

#### `task_count`

尚未提供函式說明

#### `settings`

尚未提供函式說明

#### `strategy_keys`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

#### `task_id`

尚未提供函式說明

#### `success`

尚未提供函式說明

#### `instrument`

尚未提供函式說明

#### `strategy_key`

尚未提供函式說明

#### `parameters`

尚未提供函式說明

#### `legacy_row`

尚未提供函式說明

#### `generate`

尚未提供函式說明

#### `get_backtest_task_plan_info`

Describe task planning capabilities.

### backend.backtest.benchmark_analysis

Buy-and-hold benchmark per instrument; historical index API retained for old callers.

- 路徑：`backend/backtest/benchmark_analysis.py`
- 公開函式：`normalize_benchmark`、`download_benchmark`、`daily_equity`、`daily_benchmark`、`benchmark_metrics`、`relative_metrics`、`hold_key`、`buy_and_hold`
- 類別：無
- 依賴模組：`backend.backtest.backtest_market_adapter`、`backend.market.calendar_providers.exchange_provider`
- 被依賴模組：`backend.backtest.backtest_environment`、`backend.research.result_series`、`backend.research.result_xlsx`、`backend.settings.app_settings`、`frontend.charts.equity_chart`、`frontend.charts.performance_charts`、`frontend.components.result_export_dialog`、`frontend.pages.backtest_page`、`tests.test_bv17_p06`
- 外部套件：`numpy`、`pandas`、`yfinance`

#### `normalize_benchmark`

尚未提供函式說明

#### `download_benchmark`

尚未提供函式說明

#### `daily_equity`

尚未提供函式說明

#### `daily_benchmark`

尚未提供函式說明

#### `benchmark_metrics`

尚未提供函式說明

#### `relative_metrics`

尚未提供函式說明

#### `hold_key`

尚未提供函式說明

#### `buy_and_hold`

Buy maximum whole shares at first valid open, retain cash, mark at close.

No final liquidation: this is a holding benchmark, not a closed trade.
Uses the exact price basis of the strategy's prepared market frame.

### backend.backtest.environment_operations

Selective ENV edits; existing validation remains the single source of truth.

- 路徑：`backend/backtest/environment_operations.py`
- 公開函式：`merge_environment`、`difference_rows`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`
- 被依賴模組：`frontend.components.environment_manager`、`tests.test_bv17_p09_repair`
- 外部套件：無

#### `merge_environment`

尚未提供函式說明

#### `difference_rows`

Only differing top-level fields, with all names retained.

### backend.backtest.execution_portfolio

Execution and portfolio accounting contracts.

Backtest_v4
Version: 1.0.0

Scope:
- Market orders
- Full fills
- Cash and long-only position accounting
- Immutable snapshots

Price discovery, order scheduling, exchange rules, and strategy
execution are responsibilities of other modules.

- 路徑：`backend/backtest/execution_portfolio.py`
- 公開函式：無
- 類別：`MarketOrder`、`TradeFill`、`PortfolioSnapshot`、`Portfolio`
- 依賴模組：`backend.backtest.numerical.numerical_precision`、`backend.strategies.strategy_contract`
- 被依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_result_adapter`、`backend.research.batch_duckdb`
- 外部套件：無

#### `initial_cash`

尚未提供函式說明

#### `cash`

尚未提供函式說明

#### `position`

尚未提供函式說明

#### `snapshot`

尚未提供函式說明

#### `fills`

尚未提供函式說明

#### `apply_fill`

Apply one complete fill after all checks succeed.

#### `equity`

Mark positions using explicitly supplied visible prices.

### backend.backtest.indicator_snapshot

Capture actual calculated indicator values, not reconstructed signals.

- 路徑：`backend/backtest/indicator_snapshot.py`
- 公開函式：`timestamp_ns`、`calculated_columns`、`snapshot`、`freeze_snapshot`、`indicator_frame`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.research.batch_duckdb`、`backend.research.result_xlsx`、`frontend.charts.indicator_chart`、`tests.test_bv17_indicator_roundtrip`、`tests.test_bv17_p06`
- 外部套件：`numpy`、`pandas`

#### `timestamp_ns`

尚未提供函式說明

#### `calculated_columns`

Exclude input history columns; include numeric calculated columns only.

#### `snapshot`

尚未提供函式說明

#### `freeze_snapshot`

Independent immutable arrays; do not retain worker factor cache objects.

#### `indicator_frame`

尚未提供函式說明

### backend.backtest.numerical

尚未提供模組說明

- 路徑：`backend/backtest/numerical/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.backtest.numerical.numerical_backtest

Numerical event-driven backtest core for Backtest_v4.

- 路徑：`backend/backtest/numerical/numerical_backtest.py`
- 公開函式：`execute_order`、`numerical_backtest_kernel`、`run_numerical_backtest`、`get_numerical_backtest_info`
- 類別：`NumericalBacktestResult`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.indicator_snapshot`、`backend.backtest.numerical.numerical_jit`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_performance`、`backend.backtest.numerical.numerical_portfolio`、`backend.backtest.numerical.numerical_strategy`
- 被依賴模組：`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_jit`、`backend.backtest.numerical.numerical_result_adapter`、`backend.computing.backends.numpy_backend`、`tests.test_numerical_full_result`、`tests.test_numerical_jit`
- 外部套件：`numpy`

#### `execute_order`

Execute one order and update accepted-fill statistics.

#### `numerical_backtest_kernel`

Execute numerical events in chronological order.

The kernel receives numerical arrays and scalar values.

No DataFrame, Decimal, strategy objects, datetime
objects or dictionaries are required.

#### `has_details`

尚未提供函式說明

#### `run_numerical_backtest`

Prepare numerical state and execute the event kernel.

#### `get_numerical_backtest_info`

Describe numerical backtest capabilities.

### backend.backtest.numerical.numerical_field_view

Immutable numerical field access for Backtest_v4.

- 路徑：`backend/backtest/numerical/numerical_field_view.py`
- 公開函式：`immutable_array`、`get_numerical_field_view_info`
- 類別：`NumericalFieldView`
- 依賴模組：無
- 被依賴模組：`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_strategy_adapter`、`tests.test_zero_copy`
- 外部套件：`numpy`

#### `immutable_array`

尚未提供函式說明

#### `bar_count`

尚未提供函式說明

#### `columns`

尚未提供函式說明

#### `field_count`

尚未提供函式說明

#### `keys`

尚未提供函式說明

#### `get`

尚未提供函式說明

#### `to_numpy`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

#### `get_numerical_field_view_info`

Describe numerical field access capabilities.

### backend.backtest.numerical.numerical_full_result

Self-contained numerical FULL result container for Backtest_v4.

Version: 1.0.0

Scope:
- Performance summary and account statistics
- Immutable numerical detail storage
- Independent timestamp representation
- Basic structural validation
- Numerical memory usage inspection

Legacy object conversion and lazy materialization are implemented
in subsequent development stages.

- 路徑：`backend/backtest/numerical/numerical_full_result.py`
- 公開函式：`get_numerical_full_result_info`
- 類別：`_ImmutableArray`、`NumericalFullResult`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_runner`、`backend.backtest.execution_portfolio`、`backend.backtest.indicator_snapshot`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_portfolio`、`backend.strategies.strategy_contract`
- 被依賴模組：`backend.backtest.numerical.numerical_result_adapter`、`backend.research.batch_duckdb`、`backend.research.batch_research_result`、`benchmarks.benchmark_numerical_full_result`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_bv17_indicator_roundtrip`、`tests.test_bv17_p06`、`tests.test_numerical_full_result`
- 外部套件：`numpy`、`pandas`

#### `from_array`

尚未提供函式說明

#### `view`

尚未提供函式說明

#### `nbytes`

尚未提供函式說明

#### `result_mode`

尚未提供函式說明

#### `has_details`

尚未提供函式說明

#### `performance`

尚未提供函式說明

#### `final_positions`

尚未提供函式說明

#### `summary`

尚未提供函式說明

#### `to_summary`

尚未提供函式說明

#### `get_detail`

尚未提供函式說明

#### `details`

尚未提供函式說明

#### `order_meta`

尚未提供函式說明

#### `order_quantities`

尚未提供函式說明

#### `fill_meta`

尚未提供函式說明

#### `fill_values`

尚未提供函式說明

#### `rejection_meta`

尚未提供函式說明

#### `pending_order_ids`

尚未提供函式說明

#### `equity_times`

尚未提供函式說明

#### `equity_values`

尚未提供函式說明

#### `orders`

尚未提供函式說明

#### `fills`

尚未提供函式說明

#### `rejections`

尚未提供函式說明

#### `pending_orders`

尚未提供函式說明

#### `equity_curve`

尚未提供函式說明

#### `to_backtest_result`

Materialize a legacy FULL backtest result.

This operation explicitly materializes
all transaction details and the equity
curve without recalculating performance.

#### `get_materialized_details`

尚未提供函式說明

#### `clear_detail_cache`

尚未提供函式說明

#### `detail_memory_bytes`

尚未提供函式說明

#### `get_detail_memory_info`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

#### `get_numerical_full_result_info`

Describe numerical FULL result capabilities.

### backend.backtest.numerical.numerical_jit

Optional Numba acceleration for Backtest_v4.

- 路徑：`backend/backtest/numerical/numerical_jit.py`
- 公開函式：`is_numba_available`、`get_jit_cache_configuration`、`configure_jit_disk_cache`、`get_numba_backtest_kernel`、`jit_initialization_guard`、`get_jit_cache_counters`、`get_numerical_jit_info`
- 類別：無
- 依賴模組：`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_performance`、`backend.backtest.numerical.numerical_portfolio`、`backend.backtest.numerical.numerical_strategy`
- 被依賴模組：`backend.backtest.numerical.numerical_backtest`、`backend.computing.backends.numba_backend`、`tests.test_multithreading`、`tests.test_numerical_jit`、`tests.test_numerical_precision`
- 外部套件：`llvmlite`、`numba`、`numpy`

#### `is_numba_available`

尚未提供函式說明

#### `get_jit_cache_configuration`

尚未提供函式說明

#### `configure_jit_disk_cache`

尚未提供函式說明

#### `get_numba_backtest_kernel`

Return the shared process-local JIT dispatcher.

#### `jit_initialization_guard`

Synchronize the initial JIT execution only.

#### `get_jit_cache_counters`

尚未提供函式說明

#### `get_numerical_jit_info`

Describe the optional numerical JIT compiler.

### backend.backtest.numerical.numerical_market_data

Shared numerical market data for Backtest_v4.

- 路徑：`backend/backtest/numerical/numerical_market_data.py`
- 公開函式：`prepare_numerical_market_data`、`get_numerical_market_data_info`
- 類別：`NumericalMarketData`、`PreparedMarketContext`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_field_view`、`backend.factors.snapshot_factor_engine`
- 被依賴模組：`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_result_adapter`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.backtest.worker_market_manager`、`backend.computing.backends.numpy_backend`、`tests.test_factor_cache`、`tests.test_kd_weekly`、`tests.test_multithreading`、`tests.test_zero_copy`
- 外部套件：`numpy`、`pandas`

#### `bar_count`

尚未提供函式說明

#### `event_count`

尚未提供函式說明

#### `memory_bytes`

尚未提供函式說明

#### `prepare_numerical_market_data`

Encode previously validated bars into numerical arrays.

The input must already satisfy the BacktestRunner
market-data validation contract.

This function does not modify the input DataFrame.

#### `instrument_id`

尚未提供函式說明

#### `market_data`

尚未提供函式說明

#### `bar_count`

尚未提供函式說明

#### `memory_bytes`

尚未提供函式說明

#### `get_numerical_fields`

尚未提供函式說明

#### `get_factor_fields`

尚未提供函式說明

#### `get_factor_engine`

尚未提供函式說明

#### `get_factor_cache_statistics`

尚未提供函式說明

#### `copy_history`

尚未提供函式說明

#### `get_numerical_market_data_info`

Describe the numerical market-data interface.

### backend.backtest.numerical.numerical_performance

Numerical performance statistics for Backtest_v4.

Single-pass statistics and numerical FIFO accounting.
Designed for future JIT compilation.

- 路徑：`backend/backtest/numerical/numerical_performance.py`
- 公開函式：`initialize_performance`、`commit_daily_equity`、`update_equity`、`update_closed_trade`、`update_fill`、`finalize_performance`、`build_performance_summary`、`get_numerical_performance_info`
- 類別：無
- 依賴模組：`backend.backtest.numerical.numerical_portfolio`、`backend.backtest.numerical.numerical_precision`
- 被依賴模組：`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_jit`、`tests.test_numerical_full_result`、`tests.test_numerical_precision`
- 外部套件：`numpy`

#### `initialize_performance`

Allocate fixed-size statistics and FIFO arrays.

#### `commit_daily_equity`

Update statistics using the last equity of one day.

#### `update_equity`

Update one numerical valuation event.

#### `update_closed_trade`

Accumulate statistics for one completed sell.

#### `update_fill`

Update statistics for an accepted fill.

FIFO state represents one instrument.

Call only after successful portfolio execution.
FIFO capacity must cover maximum simultaneous
open buy lots.

#### `finalize_performance`

Calculate final metrics.

Undefined metrics are represented by NaN.

#### `build_performance_summary`

Convert numerical results into public metrics.

This function belongs outside the JIT kernel.

#### `get_numerical_performance_info`

Describe numerical performance capabilities.

### backend.backtest.numerical.numerical_portfolio

Numerical portfolio accounting for Backtest_v4.

Pure numerical functions designed for future JIT compilation.

- 路徑：`backend/backtest/numerical/numerical_portfolio.py`
- 公開函式：`initialize_portfolio`、`calculate_transaction_costs`、`apply_position_fill`、`apply_portfolio_fill`、`calculate_position_equity`、`calculate_portfolio_equity`、`get_execution_status_message`、`get_numerical_portfolio_info`
- 類別：無
- 依賴模組：`backend.backtest.numerical.numerical_precision`
- 被依賴模組：`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_jit`、`backend.backtest.numerical.numerical_performance`、`backend.backtest.numerical.numerical_result_adapter`、`backend.backtest.numerical.numerical_strategy`、`tests.test_bv17_p06`、`tests.test_numerical_full_result`、`tests.test_numerical_precision`
- 外部套件：`numpy`

#### `initialize_portfolio`

Initialize numerical portfolio state.

#### `calculate_transaction_costs`

Calculate gross transaction value and costs.

#### `apply_position_fill`

Apply one complete fill to cash and position.

Return:
    status, next_cash, next_position

Rejected transactions leave state unchanged.

#### `apply_portfolio_fill`

Apply a fill to one instrument.

Position array is modified only on success.

#### `calculate_position_equity`

Single-instrument mark-to-market valuation.

#### `calculate_portfolio_equity`

Multi-instrument mark-to-market valuation.

Prices must be validated before entering this kernel.

#### `get_execution_status_message`

尚未提供函式說明

#### `get_numerical_portfolio_info`

Describe numerical portfolio capabilities.

### backend.backtest.numerical.numerical_precision

Provisional accounting precision for Backtest_v4.

Stage: B5-3.4 R01

- 路徑：`backend/backtest/numerical/numerical_precision.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.backtest.execution_portfolio`、`backend.backtest.numerical.numerical_performance`、`backend.backtest.numerical.numerical_portfolio`、`backend.backtest.performance_analysis`
- 外部套件：無

### backend.backtest.numerical.numerical_result_adapter

Convert numerical results into existing backtest contracts.

- 路徑：`backend/backtest/numerical/numerical_result_adapter.py`
- 公開函式：`convert_performance_summary`、`convert_to_backtest_summary`、`convert_to_backtest_result`、`convert_to_numerical_full_result`、`adapt_numerical_result`、`get_numerical_result_adapter_info`
- 類別：無
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_runner`、`backend.backtest.execution_portfolio`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_portfolio`、`backend.strategies.strategy_contract`
- 被依賴模組：`backend.computing.backends.numpy_backend`、`tests.test_normal_market_regression`、`tests.test_numerical_full_result`
- 外部套件：`numpy`、`pandas`

#### `convert_performance_summary`

Normalize numerical performance result types.

#### `convert_to_backtest_summary`

尚未提供函式說明

#### `convert_to_backtest_result`

尚未提供函式說明

#### `convert_to_numerical_full_result`

Build a self-contained numerical FULL result.

Preserve performance statistics and numerical
details without rebuilding legacy transaction
objects or DataFrames.

#### `adapt_numerical_result`

Convert to the existing public result contract.

#### `get_numerical_result_adapter_info`

Describe numerical result adapter capabilities.

### backend.backtest.numerical.numerical_strategy

Numerical strategy signal interface for Backtest_v4.

Separates strategy conditions from portfolio-dependent
order decisions and execution.

- 路徑：`backend/backtest/numerical/numerical_strategy.py`
- 公開函式：`create_numerical_signals`、`crossover_above`、`crossover_below`、`crossover_above_level`、`crossover_below_level`、`resolve_indicator_signal`、`supports_numerical_signals`、`prepare_strategy_signals`、`get_numerical_strategy_info`
- 類別：`NumericalStrategySignals`
- 依賴模組：`backend.backtest.numerical.numerical_portfolio`
- 被依賴模組：`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_jit`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.computing.backends.numpy_backend`、`tests.test_prepared_market`
- 外部套件：`numpy`

#### `bar_count`

尚未提供函式說明

#### `memory_bytes`

尚未提供函式說明

#### `create_numerical_signals`

Create validated numerical strategy signals.

Signals must align with the sorted market bar rows.

Conditions represent hypothetical entry or exit
decisions, not actual executed trades.

#### `crossover_above`

Detect crossing from <= to >.

#### `crossover_below`

Detect crossing from >= to <.

#### `crossover_above_level`

Detect upward crossing of a constant level.

#### `crossover_below_level`

Detect downward crossing of a constant level.

#### `resolve_indicator_signal`

Resolve one strategy decision.

Matches the current IndicatorStrategy convention:

- Flat position: evaluate entry condition.
- Long position: evaluate exit condition.
- Exit closes the entire current position.

Does not execute orders or reserve cash.

#### `supports_numerical_signals`

Check explicit numerical interface support.

Numerical compatibility must be explicitly
implemented by the strategy.

#### `prepare_strategy_signals`

Prepare signals through an explicit strategy hook.

Strategies without a compatible numerical hook
must continue using the Python backtest backend.

#### `get_numerical_strategy_info`

Describe numerical strategy capabilities.

### backend.backtest.numerical.numerical_strategy_adapter

Numerical strategy adapter for Backtest_v4.

Convert existing indicator strategies into numerical signals
without modifying their original implementations.

- 路徑：`backend/backtest/numerical/numerical_strategy_adapter.py`
- 公開函式：`generate_ma_signals`、`generate_kd_signals`、`generate_macd_signals`、`generate_rsi_signals`、`register_strategy_adapter`、`supports_indicator_adapter`、`supports_zero_copy_indicator_adapter`、`generate_reference_signals`、`generate_fast_signals`、`compare_signal_arrays`、`adapt_indicator_strategy`、`get_numerical_strategy_adapter_info`
- 類別：`UnsupportedNumericalStrategy`、`StrategyAdapterSpec`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.indicator_snapshot`、`backend.backtest.numerical.numerical_field_view`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_strategy`、`backend.strategies.indicator_strategy`、`backend.strategies.indicator_strategy_contract`、`backend.strategies.kd_strategy`、`backend.strategies.kd_weekly_strategy`、`backend.strategies.ma_strategy`、`backend.strategies.macd_strategy`、`backend.strategies.rsi_strategy`
- 被依賴模組：`backend.computing.backends.numpy_backend`、`tests.test_factor_cache`、`tests.test_kd_weekly`、`tests.test_zero_copy`
- 外部套件：`numpy`、`pandas`

#### `generate_ma_signals`

尚未提供函式說明

#### `generate_kd_signals`

尚未提供函式說明

#### `generate_macd_signals`

尚未提供函式說明

#### `generate_rsi_signals`

尚未提供函式說明

#### `register_strategy_adapter`

Register an external numerical adapter.

#### `supports_indicator_adapter`

Check indicator numerical compatibility.

#### `supports_zero_copy_indicator_adapter`

尚未提供函式說明

#### `generate_reference_signals`

Generate signals through original methods.

The original entry and exit methods must
represent position-independent conditions.

#### `generate_fast_signals`

尚未提供函式說明

#### `compare_signal_arrays`

尚未提供函式說明

#### `adapt_indicator_strategy`

Convert an existing strategy to numerical signals.

Modes:
    fast:
        Native signal arrays or external fast adapter.

    reference:
        Original entry and exit methods.

Verification compares both signal-generation paths.

#### `get_numerical_strategy_adapter_info`

Describe strategy adapter capabilities.

### backend.backtest.performance_analysis

Performance summary for Backtest_v4 research results.

- 路徑：`backend/backtest/performance_analysis.py`
- 公開函式：`analyze_equity`、`analyze_advanced`、`annual_trade_metrics`
- 類別：`StreamingPerformance`
- 依賴模組：`backend.backtest.numerical.numerical_precision`
- 被依賴模組：`backend.backtest.backtest_runner`、`backend.research.batch_research_result`、`backend.research.result_xlsx`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_normal_market_regression`、`tests.test_numerical_full_result`、`tests.test_r7_performance`、`tests.test_update17_metrics`
- 外部套件：`pandas`

#### `analyze_equity`

Calculate point-in-time equity performance metrics.

Does not infer daily frequency or annualize event-level returns.
Includes initial cash in the starting high-water mark.

#### `analyze_advanced`

Analyze FIFO closed sells and observed daily last valuations.

Each sell fill is one completed trade, even when it consumes multiple
FIFO lots. Buy fees and sell fees/taxes are apportioned by quantity;
remaining buy lots stay open. Daily Sharpe uses the last valuation per
Asia/Taipei date, sample standard deviation, and an annual effective
risk-free rate converted to a per-observation rate.

#### `annual_trade_metrics`

Completed sell fills by Taipei calendar year; zero-trade observed years included.

#### `update_equity`

尚未提供函式說明

#### `update_fill`

尚未提供函式說明

#### `finalize`

尚未提供函式說明

### backend.backtest.position_management

Global position controls; only declared or conventional quantity strategies participate.

- 路徑：`backend/backtest/position_management.py`
- 公開函式：`normalize_position_management`、`override_sides`、`effective_controls`、`effective_ratios`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_task`、`backend.backtest.backtest_task_plan`、`backend.research.batch_research_result`、`backend.settings.app_settings`、`frontend.pages.backtest_page`、`tests.test_bv17_p06`
- 外部套件：無

#### `normalize_position_management`

尚未提供函式說明

#### `override_sides`

尚未提供函式說明

#### `effective_controls`

尚未提供函式說明

#### `effective_ratios`

尚未提供函式說明

### backend.backtest.worker_market_manager

Worker-local multi-instrument market management.

- 路徑：`backend/backtest/worker_market_manager.py`
- 公開函式：`get_worker_market_manager_info`
- 類別：`MarketSnapshot`、`WorkerMarketManager`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.numerical.numerical_market_data`
- 被依賴模組：`backend.backtest.backtest_batch_executor`、`backend.backtest.backtest_task`、`benchmarks.benchmark_multithreading`、`tests.test_multi_market`、`tests.test_multithreading`、`tests.test_zero_copy`
- 外部套件：`pandas`

#### `register`

尚未提供函式說明

#### `get_snapshot`

尚未提供函式說明

#### `get_frame`

尚未提供函式說明

#### `copy_frame`

尚未提供函式說明

#### `get_snapshot_id`

尚未提供函式說明

#### `prepare`

尚未提供函式說明

#### `invalidate`

尚未提供函式說明

#### `clear_prepared`

尚未提供函式說明

#### `instruments`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

#### `get_worker_market_manager_info`

Describe worker market management.

### backend.computing

尚未提供模組說明

- 路徑：`backend/computing/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.computing.adaptive_scheduler

Adaptive Scheduler

負責運算後端選擇、運算調度及後端降級。

不負責具體數學運算、硬體偵測、
平行運算及硬體資源分配。

- 路徑：`backend/computing/adaptive_scheduler.py`
- 公開函式：`execute_operation`、`get_adaptive_scheduler_info`
- 類別：`AdaptiveScheduler`
- 依賴模組：`backend.computing.backend_interface`、`backend.computing.backend_registry`、`backend.computing.computing_profile`
- 被依賴模組：`backend.computing.computing_engine`、`tests.test_backends`
- 外部套件：無

#### `set_profile`

尚未提供函式說明

#### `get_profile`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `execute_operation`

執行指定運算。

#### `get_adaptive_scheduler_info`

取得自適應運算排程器資訊。

### backend.computing.backend_interface

Backend Interface

定義統一運算後端介面。

- 路徑：`backend/computing/backend_interface.py`
- 公開函式：`get_backend_interface_info`
- 類別：`Backend`
- 依賴模組：無
- 被依賴模組：`backend.computing.adaptive_scheduler`、`backend.computing.backend_registry`、`backend.computing.backends.numpy_backend`、`backend.computing.backends.python_backend`、`tests.test_backends`
- 外部套件：無

#### `is_available`

尚未提供函式說明

#### `get_capabilities`

尚未提供函式說明

#### `supports`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

#### `get_backend_interface_info`

取得 Backend Interface 資訊。

### backend.computing.backend_registry

Backend Registry

負責運算後端的註冊、自動探索及延遲載入。

不負責硬體偵測、運算排程、資源配置及效能評估。

- 路徑：`backend/computing/backend_registry.py`
- 公開函式：`discover_backends`
- 類別：`BackendSpec`、`BackendRegistry`
- 依賴模組：`backend.computing.backend_interface`
- 被依賴模組：`backend.backtest.backtest_task`、`backend.computing.adaptive_scheduler`、`backend.computing.computing_engine`、`backend.research.indicator_research`、`backend.research.stock_research`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_backends`、`tests.test_multi_market`、`tests.test_numerical_full_result`、`tests.test_numerical_jit`、`tests.test_prepared_market`
- 外部套件：無

#### `register`

尚未提供函式說明

#### `discover`

尚未提供函式說明

#### `load_backend`

尚未提供函式說明

#### `create_backend`

尚未提供函式說明

#### `check_availability`

尚未提供函式說明

#### `is_registered`

尚未提供函式說明

#### `get_backend_info`

尚未提供函式說明

#### `list_backends`

尚未提供函式說明

#### `get_statistics`

尚未提供函式說明

#### `discover_backends`

探索目前已宣告的運算後端。

### backend.computing.backends.numba_backend

Optional Numba computing backend for Backtest_v4.

- 路徑：`backend/computing/backends/numba_backend.py`
- 公開函式：無
- 類別：`NumbaBackend`
- 依賴模組：`backend.backtest.numerical.numerical_jit`、`backend.computing.backends.numpy_backend`
- 被依賴模組：`tests.test_backends`
- 外部套件：無

#### `is_available`

尚未提供函式說明

#### `get_capabilities`

尚未提供函式說明

#### `execute`

尚未提供函式說明

### backend.computing.backends.numpy_backend

NumPy Backend

使用 NumPy 執行向量化數值運算。

- 路徑：`backend/computing/backends/numpy_backend.py`
- 公開函式：無
- 類別：`NumPyBackend`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_result_adapter`、`backend.backtest.numerical.numerical_strategy`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.computing.backend_interface`
- 被依賴模組：`backend.computing.backends.numba_backend`、`tests.test_backends`、`tests.test_multithreading`
- 外部套件：`numpy`

#### `is_available`

尚未提供函式說明

#### `get_capabilities`

尚未提供函式說明

#### `supports`

尚未提供函式說明

#### `prepare_backtest_data`

尚未提供函式說明

#### `prepare_backtest_context`

尚未提供函式說明

#### `supports_strategy`

尚未提供函式說明

#### `prepare_strategy_signals`

尚未提供函式說明

#### `run_backtest`

尚未提供函式說明

#### `execute`

尚未提供函式說明

### backend.computing.backends.python_backend

Python Backend

使用 Python 原生功能執行基礎數值運算。

- 路徑：`backend/computing/backends/python_backend.py`
- 公開函式：無
- 類別：`PythonBackend`
- 依賴模組：`backend.computing.backend_interface`
- 被依賴模組：`tests.test_backends`
- 外部套件：無

#### `is_available`

尚未提供函式說明

#### `get_capabilities`

尚未提供函式說明

#### `supports`

尚未提供函式說明

#### `execute`

尚未提供函式說明

### backend.computing.computing_engine

Computing Engine

統一運算入口，整合運算後端、資源驗證及平行執行。

不自動選擇後端，不自動調整資源，不自動降級。

- 路徑：`backend/computing/computing_engine.py`
- 公開函式：`get_computing_engine_info`、`execute_computing_operation`、`execute_computing_batch`
- 類別：`ComputingEngine`
- 依賴模組：`backend.computing.adaptive_scheduler`、`backend.computing.backend_registry`、`backend.computing.computing_profile`、`backend.computing.parallel_executor`、`backend.computing.resource_manager`
- 被依賴模組：`backend.backtest.backtest_batch_executor`、`backend.research.indicator_research`、`backend.research.stock_research`、`benchmarks.benchmark_batching`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests._temp_computing_test`、`tests.test_backends`、`tests.test_multi_market`、`tests.test_multithreading`、`tests.test_task_batching`
- 外部套件：無

#### `validate`

尚未提供函式說明

#### `start`

尚未提供函式說明

#### `close`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `execute_batch`

尚未提供函式說明

#### `execute_tasks`

尚未提供函式說明

#### `get_profile`

尚未提供函式說明

#### `get_computing_engine_info`

取得 Computing Engine 資訊。

#### `execute_computing_operation`

執行單一數學運算。

#### `execute_computing_batch`

執行批次數學運算。

### backend.computing.computing_profile

Computing Profile

定義運算後端、執行方式及資源配置。

不負責硬體偵測、後端載入、運算排程及資源分配。

- 路徑：`backend/computing/computing_profile.py`
- 公開函式：`create_computing_profile`、`describe_computing_profile`、`get_computing_profile_info`
- 類別：`ComputingBackend`、`ExecutionMode`、`ComputingProfile`
- 依賴模組：無
- 被依賴模組：`backend.backtest.backtest_batch_executor`、`backend.computing.adaptive_scheduler`、`backend.computing.computing_engine`、`backend.computing.parallel_executor`、`backend.computing.resource_manager`、`backend.research.indicator_research`、`backend.research.stock_research`、`benchmarks.benchmark_batching`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests._temp_computing_test`、`tests.test_backends`、`tests.test_backtest_task_plan`、`tests.test_multi_market`、`tests.test_multithreading`、`tests.test_task_batching`、`tests.test_zero_copy`
- 外部套件：無

#### `to_dict`

尚未提供函式說明

#### `create_computing_profile`

尚未提供函式說明

#### `describe_computing_profile`

建立並顯示運算配置。

#### `get_computing_profile_info`

取得運算配置模組資訊。

### backend.computing.hardware_detector

Hardware Detector

偵測系統硬體及運算環境。

不負責資源分配、運算排程、硬體加速及套件安裝。

- 路徑：`backend/computing/hardware_detector.py`
- 公開函式：`detect_hardware`、`get_hardware_detector_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.computing.resource_manager`
- 外部套件：無

#### `detect_hardware`

偵測硬體及運算環境。

#### `get_hardware_detector_info`

取得硬體偵測模組資訊。

### backend.computing.parallel_executor

Parallel Executor

負責獨立任務的循序、多執行緒及多程序執行。

負責獨立任務切割、批次派送及平行執行。
不負責後端選擇、數學運算及記憶體分配。

- 路徑：`backend/computing/parallel_executor.py`
- 公開函式：`get_parallel_executor_info`
- 類別：`ParallelExecutor`
- 依賴模組：`backend.computing.computing_profile`
- 被依賴模組：`backend.computing.computing_engine`
- 外部套件：無

#### `start`

尚未提供函式說明

#### `close`

尚未提供函式說明

#### `is_active`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `get_parallel_executor_info`

取得平行運算執行器資訊。

### backend.computing.resource_manager

Resource Manager

負責運算資源配置及有效性驗證。

不負責：
    1. 自動選擇運算後端。
    2. 自動調整使用者設定。
    3. 執行平行運算。
    4. 實際分配及限制記憶體。

- 路徑：`backend/computing/resource_manager.py`
- 公開函式：`validate_resource_profile`、`get_resource_manager_info`
- 類別：`ResourceManager`
- 依賴模組：`backend.computing.computing_profile`、`backend.computing.hardware_detector`
- 被依賴模組：`backend.computing.computing_engine`
- 外部套件：無

#### `refresh`

尚未提供函式說明

#### `get_hardware`

尚未提供函式說明

#### `validate`

尚未提供函式說明

#### `validate_resource_profile`

驗證使用者指定的運算資源配置。

#### `get_resource_manager_info`

取得 Resource Manager 資訊。

### backend.factors

尚未提供模組說明

- 路徑：`backend/factors/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.factors.factor_cache

Factor Cache

提供有容量限制的 LRU 因子運算結果快取。

不負責因子運算、快取鍵生成、歷史資訊隔離、
資料庫存取及硬體加速。

- 路徑：`backend/factors/factor_cache.py`
- 公開函式：`get_factor_cache_info`
- 類別：`_ArrayEntry`、`FactorCache`
- 依賴模組：無
- 被依賴模組：`backend.factors.factor_engine`、`backend.factors.snapshot_factor_engine`、`tests.test_builtin_factors`、`tests.test_factor_cache`、`tests.test_factor_engine_cache`、`tests.test_multithreading`
- 外部套件：`numpy`、`pandas`

#### `restore`

尚未提供函式說明

#### `get`

尚未提供函式說明

#### `put`

尚未提供函式說明

#### `contains`

尚未提供函式說明

#### `remove`

尚未提供函式說明

#### `clear`

尚未提供函式說明

#### `reset_statistics`

尚未提供函式說明

#### `get_statistics`

尚未提供函式說明

#### `get_factor_cache_info`

取得 Factor Cache 模組資訊。

### backend.factors.factor_engine

Factor Engine

負責：
    1. 統一因子運算入口。
    2. 因子按需載入。
    3. 因子參數管理。
    4. 歷史資料需求管理。
    5. 可見歷史資料取得。
    6. 因子運算結果整合。

不負責：
    1. 具體數學演算法。
    2. 市場資料下載。
    3. 資料庫管理。
    4. 運算結果快取。
    5. 硬體加速。
    6. 策略與交易決策。

- 路徑：`backend/factors/factor_engine.py`
- 公開函式：`get_factor_engine_info`
- 類別：`FactorEngine`
- 依賴模組：`backend.factors.factor_cache`、`backend.factors.factor_registry`
- 被依賴模組：`tests.test_builtin_factors`、`tests.test_factor_engine_cache`
- 外部套件：`pandas`

#### `clear_cache`

尚未提供函式說明

#### `get_cache_statistics`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `list_factors`

尚未提供函式說明

#### `get_factor_info`

尚未提供函式說明

#### `get_factor_engine_info`

取得 Factor Engine 模組資訊。

### backend.factors.factor_interface

Factor Interface

定義分析因子的統一介面。

負責：
    1. 因子基本資訊。
    2. 參數處理規範。
    3. 歷史資料需求規範。
    4. 輸入資料驗證。
    5. 輸出結果驗證。

不負責：
    1. 市場資料取得。
    2. 歷史資訊隔離。
    3. 因子註冊及探索。
    4. 運算排程及快取。
    5. 硬體加速。
    6. 策略及圖表繪製。

- 路徑：`backend/factors/factor_interface.py`
- 公開函式：`get_factor_interface_info`
- 類別：`Factor`
- 依賴模組：無
- 被依賴模組：`backend.factors.factor_registry`、`backend.factors.registered.ema`、`backend.factors.registered.regression_slope`、`backend.factors.registered.sma`、`backend.factors.registered.snapshot_factors`、`backend.factors.registered.weekly_kd`、`tests.test_factor_engine_cache`
- 外部套件：`pandas`

#### `normalize_parameters`

驗證參數並補充預設值。

#### `required_history`

回傳產生有效結果所需的最低歷史資料筆數。

int:
    最低歷史資料筆數。

None:
    需要完整的可見歷史資料。

最低筆數不代表所有因子都可以截斷歷史
資料後得到完全相同的運算結果。

#### `calculate`

執行因子運算。

不得修改輸入資料。
不得使用未來資訊。
輸出索引必須與輸入索引一致。

#### `validate_input`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

#### `get_factor_interface_info`

取得 Factor Interface 模組資訊。

### backend.factors.factor_registry

Factor Registry

負責分析因子的註冊、自動探索及延遲載入。

不負責：
    1. 因子數學運算。
    2. 市場資料管理。
    3. 歷史資訊隔離。
    4. 運算結果快取。
    5. 硬體加速。
    6. 策略管理。

- 路徑：`backend/factors/factor_registry.py`
- 公開函式：`get_factor_registry_info`
- 類別：`FactorSpec`、`FactorRegistry`
- 依賴模組：`backend.factors.factor_interface`
- 被依賴模組：`backend.factors.factor_engine`、`backend.factors.registered.snapshot_factors`、`backend.factors.snapshot_factor_engine`、`tests.test_builtin_factors`、`tests.test_factor_engine_cache`
- 外部套件：無

#### `register`

尚未提供函式說明

#### `discover`

尚未提供函式說明

#### `load_factor`

尚未提供函式說明

#### `create_factor`

尚未提供函式說明

#### `get_factor_info`

尚未提供函式說明

#### `list_factors`

尚未提供函式說明

#### `is_registered`

尚未提供函式說明

#### `get_statistics`

尚未提供函式說明

#### `get_factor_registry_info`

取得 Factor Registry 模組資訊。

### backend.factors.registered.ema

尚未提供模組說明

- 路徑：`backend/factors/registered/ema.py`
- 公開函式：無
- 類別：`EMAFactor`
- 依賴模組：`backend.factors.factor_interface`、`backend.market.adapters.talib_adapter`
- 被依賴模組：無
- 外部套件：無

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

### backend.factors.registered.regression_slope

尚未提供模組說明

- 路徑：`backend/factors/registered/regression_slope.py`
- 公開函式：無
- 類別：`RegressionSlopeFactor`
- 依賴模組：`backend.factors.factor_interface`、`backend.market.adapters.scipy_adapter`
- 被依賴模組：無
- 外部套件：`numpy`

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

### backend.factors.registered.sma

尚未提供模組說明

- 路徑：`backend/factors/registered/sma.py`
- 公開函式：無
- 類別：`SMAFactor`
- 依賴模組：`backend.factors.factor_interface`、`backend.market.adapters.talib_adapter`
- 被依賴模組：無
- 外部套件：無

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

### backend.factors.registered.snapshot_factors

Prefix-safe factors preserving existing backtest formulas.

- 路徑：`backend/factors/registered/snapshot_factors.py`
- 公開函式：`register_snapshot_factors`
- 類別：`UnaryWindowFactor`、`PandasSMAFactor`、`PandasEMAFactor`、`RollingMaxFactor`、`RollingMinFactor`、`RSVFactor`、`SubtractFactor`、`WilderRSIFactor`
- 依賴模組：`backend.factors.factor_interface`、`backend.factors.factor_registry`
- 被依賴模組：`backend.factors.snapshot_factor_engine`
- 外部套件：`pandas`

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `register_snapshot_factors`

Register built-ins through the existing FactorRegistry.

### backend.factors.registered.weekly_kd

Completed-week KD factors. Outputs aligned to daily snapshots.

- 路徑：`backend/factors/registered/weekly_kd.py`
- 公開函式：無
- 類別：`WeeklyKDFactor`
- 依賴模組：`backend.factors.factor_interface`、`backend.strategies.kd_weekly_strategy`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

### backend.factors.snapshot_factor_engine

Snapshot-scoped factor evaluation and dependency reuse.

- 路徑：`backend/factors/snapshot_factor_engine.py`
- 公開函式：`get_snapshot_factor_engine_info`
- 類別：`FieldReference`、`FactorRequest`、`SnapshotFactorEngine`
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.factors.factor_cache`、`backend.factors.factor_registry`、`backend.factors.registered.snapshot_factors`
- 被依賴模組：`backend.backtest.numerical.numerical_market_data`
- 外部套件：`numpy`、`pandas`

#### `identity`

尚未提供函式說明

#### `snapshot_id`

尚未提供函式說明

#### `field`

Declare a numerical input column.

#### `factor`

Build a reusable factor expression.

Inputs may be original history fields or the
outputs of previously declared factor expressions.

#### `evaluate`

Evaluate a factor with synchronized reuse.

#### `calculate`

Declare and immediately evaluate a factor.

#### `clear_cache`

尚未提供函式說明

#### `get_cache_statistics`

尚未提供函式說明

#### `get_snapshot_factor_engine_info`

Describe snapshot factor capabilities.

### backend.factors.technical_indicators

Reusable technical indicators without trading decisions.

- 路徑：`backend/factors/technical_indicators.py`
- 公開函式：`ma`、`kd`、`macd`、`rsi`
- 類別：無
- 依賴模組：無
- 被依賴模組：`tests.test_technical_indicators`
- 外部套件：`numpy`、`pandas`

#### `ma`

Simple or exponential moving average of closing prices.

#### `kd`

KD stochastic oscillator with smoothed K and D.

#### `macd`

MACD difference, signal line and histogram.

#### `rsi`

Wilder RSI, initially seeded with average gains/losses.

### backend.market

尚未提供模組說明

- 路徑：`backend/market/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.market.adapters

尚未提供模組說明

- 路徑：`backend/market/adapters/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.market.adapters.scipy_adapter

SciPy Adapter

提供統計分析與金融數學運算介面。

不負責：
    1. 市場資料取得。
    2. 模擬時間管理。
    3. 策略判斷。
    4. 結果快取。
    5. 圖表繪製。

- 路徑：`backend/market/adapters/scipy_adapter.py`
- 公開函式：`linear_regression`、`pearson_correlation`、`spearman_correlation`、`z_score`、`percentile_rank`、`get_adapter_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.factors.registered.regression_slope`
- 外部套件：`numpy`、`scipy`

#### `linear_regression`

計算線性迴歸。

#### `pearson_correlation`

計算 Pearson 線性相關係數。

#### `spearman_correlation`

計算 Spearman 排名相關係數。

#### `z_score`

計算指定資料區間的 Z-Score。

不得直接以包含未來資料的完整時間序列，
作為歷史時點的標準化依據。

#### `percentile_rank`

計算指定數值在樣本中的百分位排名。

#### `get_adapter_info`

取得 SciPy Adapter 資訊。

### backend.market.adapters.talib_adapter

TA-Lib Adapter

提供統一的 TA-Lib 技術指標查詢及運算介面。

不負責：
    1. 市場資料取得。
    2. 模擬時間管理。
    3. 因子快取。
    4. 交易策略判斷。
    5. 硬體加速管理。

- 路徑：`backend/market/adapters/talib_adapter.py`
- 公開函式：`list_indicators`、`list_indicator_groups`、`get_indicator_info`、`calculate_indicator`、`get_adapter_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.factors.registered.ema`、`backend.factors.registered.sma`
- 外部套件：`numpy`、`pandas`、`talib`

#### `list_indicators`

列出 TA-Lib 支援的技術指標。

#### `list_indicator_groups`

列出技術指標分類。

#### `get_indicator_info`

查詢指定技術指標的資訊。

#### `calculate_indicator`

使用 TA-Lib 計算指定技術指標。

支援單輸出及多輸出指標。
保留原始資料索引。
初始資料不足時回傳 NaN。

#### `get_adapter_info`

取得 TA-Lib Adapter 資訊。

### backend.market.adapters.yfinance_adapter

Yahoo Finance 市場資料適配器。

負責將 yfinance 回傳的原始資料轉換為統一市場資料規格。

不負責資料下載、品質驗證、永久儲存及價格調整。

- 路徑：`backend/market/adapters/yfinance_adapter.py`
- 公開函式：`adapt_instrument`、`adapt_market_data`、`adapt_corporate_actions`、`create_provenance`、`adapt_yfinance_data`、`get_adapter_info`
- 類別：無
- 依賴模組：`backend.market.schema`
- 被依賴模組：`backend.market.providers.yfinance_provider`
- 外部套件：`pandas`

#### `adapt_instrument`

建立標準化商品識別資訊。

Args:
    source_symbol: Yahoo Finance 商品代號，例如 2330.TW。
    symbol: 市場交易代號，例如 2330。
    market: 市場識別名稱，例如 TWSE。
    currency: 交易幣別，例如 TWD。
    market_timezone: IANA 時區，例如 Asia/Taipei。
    asset_type: 商品類型，預設為 stock。
    name: 商品名稱。

Returns:
    dict: 商品識別資訊。

#### `adapt_market_data`

將 yfinance 行情轉換為統一市場行情格式。

Args:
    data: yfinance Ticker.history() 回傳的 DataFrame。
    instrument: 標準化商品識別資訊。
    interval: 行情頻率，例如 1d、1h、5m。

Returns:
    pd.DataFrame: 標準化市場行情。

#### `adapt_corporate_actions`

將 yfinance 股利及股票分割資料轉換為公司行為紀錄。

Args:
    data: 包含 Dividends 與 Stock Splits 的 DataFrame。
    instrument: 標準化商品識別資訊。

Returns:
    pd.DataFrame: 標準化公司行為事件。

#### `create_provenance`

建立 Yahoo Finance 資料來源資訊。

Args:
    source_symbol: 供應商商品代號，例如 2330.TW。
    retrieved_at: 實際下載時間，須包含時區。
    price_basis: 資料價格調整基準。
    volume_unit: 成交量單位。

Returns:
    dict: 資料來源資訊。

#### `adapt_yfinance_data`

將 yfinance 原始資料轉換為標準化市場資料集合。

Args:
    data: yfinance 原始 DataFrame。
    source_symbol: Yahoo Finance 商品代號。
    symbol: 市場交易代號。
    market: 市場所屬交易市場。
    currency: 交易幣別。
    market_timezone: 市場時區。
    retrieved_at: 實際下載時間，須包含時區。
    asset_type: 商品類型。
    interval: 行情頻率。
    price_basis: 價格調整基準。
    volume_unit: 成交量單位。
    name: 商品名稱。

Returns:
    dict:
        instrument: 商品識別資訊。
        market_data: 標準化市場行情。
        corporate_actions: 標準化公司行為。
        provenance: 資料來源資訊。

#### `get_adapter_info`

取得 Yahoo Finance 適配器資訊。

Returns:
    dict: 適配器版本、支援能力及限制。

### backend.market.availability_model

Availability Model

建立市場資訊的可取得時間模型。

不負責：
    1. 市場資料下載。
    2. 資訊隔離。
    3. 歷史資料版本選擇。
    4. 模擬時間推進。

- 路徑：`backend/market/availability_model.py`
- 公開函式：`assign_daily_availability`、`get_availability_info`
- 類別：無
- 依賴模組：`backend.market.market_calendar`
- 被依賴模組：`backend.market.market_environment`
- 外部套件：`pandas`

#### `assign_daily_availability`

根據市場收盤時間建立日線資訊可取得時間。

delay_seconds:
    收盤後的額外資訊發布延遲。

保留既有 available_at，
僅對未知時間建立模型推估值。

#### `get_availability_info`

取得資訊可取得時間模型資訊。

### backend.market.batch_merger

Batch Merger

整合不同下載批次的市場行情。

負責：
    1. 跨批次資料整合。
    2. 重疊資料處理。
    3. 資料版本選擇。
    4. 批次來源保留。

不負責：
    1. 資料下載。
    2. 資料庫操作。
    3. 缺漏資料補值。
    4. 歷史資訊可取得時間判定。

- 路徑：`backend/market/batch_merger.py`
- 公開函式：`merge_batches`、`get_merger_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.market.market_manager`
- 外部套件：`pandas`

#### `merge_batches`

整合多個市場行情批次。

Args:
    batches:
        每個批次必須包含：
            batch_id
            market_data
            provenance

    policy:
        latest 或 earliest。

Returns:
    dict:
        整合後行情、資料識別及統計資訊。

#### `get_merger_info`

取得批次整合器資訊。

### backend.market.calendar_index

Calendar Index

負責交易日曆前處理及時間索引。

不負責：
    1. 建立或下載交易日曆。
    2. K 線聚合。
    3. 資料完整性判斷。
    4. 回測時間推進。

- 路徑：`backend/market/calendar_index.py`
- 公開函式：`get_calendar_index_info`
- 類別：`CalendarIndex`
- 依賴模組：無
- 被依賴模組：`backend.market.kline_aggregator`、`backend.market.kline_completeness_manager`、`backend.market.session_alignment`、`backend.market.timeframe_data_store`
- 外部套件：`numpy`、`pandas`

#### `market`

尚未提供函式說明

#### `timezone`

尚未提供函式說明

#### `calendar_version`

尚未提供函式說明

#### `fingerprint`

尚未提供函式說明

#### `first_date`

尚未提供函式說明

#### `last_date`

尚未提供函式說明

#### `dates`

尚未提供函式說明

#### `trading_dates`

尚未提供函式說明

#### `closed_dates`

尚未提供函式說明

#### `to_utc`

尚未提供函式說明

#### `timestamp_index`

尚未提供函式說明

#### `get_day_status`

尚未提供函式說明

#### `get_sessions`

Unknown: None; closed: empty tuple.

#### `get_last_close`

尚未提供函式說明

#### `query_dates`

尚未提供函式說明

#### `get_session_arrays`

尚未提供函式說明

#### `get_session_frame`

尚未提供函式說明

#### `find_session`

尚未提供函式說明

#### `find_window_session`

尚未提供函式說明

#### `resolve_trading_dates`

批次解析日 K 時間標籤。

優先使用實際交易時段。
其次使用無歧義的當地交易日標籤。

#### `resolve_trading_date`

尚未提供函式說明

#### `get_statistics`

尚未提供函式說明

#### `get_calendar_index_info`

取得交易日曆索引模組資訊。

### backend.market.calendar_providers

尚未提供模組說明

- 路徑：`backend/market/calendar_providers/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.market.calendar_providers.exchange_provider

Exchange Calendar Provider

使用 exchange_calendars 提供市場交易日曆，
並轉換為系統統一的 Market Calendar 格式。

- 路徑：`backend/market/calendar_providers/exchange_provider.py`
- 公開函式：`list_exchange_calendars`、`fetch_market_calendar`、`get_provider_info`
- 類別：無
- 依賴模組：`backend.market.market_calendar`
- 被依賴模組：`backend.backtest.benchmark_analysis`、`backend.market.yfinance_backtest`、`backend.strategies.kd_weekly_strategy`、`frontend.pages.backtest_page`
- 外部套件：`exchange_calendars`、`pandas`

#### `list_exchange_calendars`

列出外部函式庫支援的市場日曆。

#### `fetch_market_calendar`

取得指定期間的市場交易日曆。

start：包含起始日期。
end：不包含結束日期。

#### `get_provider_info`

取得交易日曆供應者資訊。

### backend.market.calendar_providers.json_provider

JSON Calendar Provider

從本機 JSON 檔案取得市場交易日曆。

不推定未知交易日期，
不直接修改或儲存市場行情。

- 路徑：`backend/market/calendar_providers/json_provider.py`
- 公開函式：`fetch_market_calendar`、`get_provider_info`
- 類別：無
- 依賴模組：`backend.market.market_calendar`
- 被依賴模組：無
- 外部套件：無

#### `fetch_market_calendar`

讀取本機交易日曆資料，
並轉換為標準化市場交易日曆。

#### `get_provider_info`

取得交易日曆供應商資訊。

### backend.market.data_coverage

Data Coverage Analyzer

分析市場資料的時間涵蓋範圍及待補充區間。

不負責資料下載、資料庫操作及市場交易日判定。

- 路徑：`backend/market/data_coverage.py`
- 公開函式：`analyze_intervals`、`analyze_coverage`、`get_coverage_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.market.market_manager`
- 外部套件：`pandas`

#### `analyze_intervals`

分析任意數量的時間涵蓋區間。

所有區間採用左閉右開 [start, end)。

#### `analyze_coverage`

分析指定期間內的市場資料涵蓋範圍。

start 包含當日，end 不包含當日。
data 應為單一商品及單一行情頻率的資料。

#### `get_coverage_info`

取得資料涵蓋範圍分析器資訊。

### backend.market.data_sources

Backtest_v4 - Market Data Sources

- 路徑：`backend/market/data_sources/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：`backend.market.data_sources.base`、`backend.market.data_sources.registry`
- 被依賴模組：無
- 外部套件：無

### backend.market.data_sources.base

Backtest_v4 - Data Source Contract

定義行情資料來源的統一介面。
不依賴 GUI、回測引擎或特定資料供應商。

- 路徑：`backend/market/data_sources/base.py`
- 公開函式：無
- 類別：`DataSourceRequest`、`DataSourceResult`、`BaseDataSource`
- 依賴模組：無
- 被依賴模組：`backend.market.data_sources`、`backend.market.data_sources.registry`
- 外部套件：`pandas`

#### `resolve_instrument_id`

將來源股票代碼轉換為內部識別碼。

#### `load`

載入並適配行情資料。

#### `validate_request`

驗證資料來源特有的請求參數。

#### `is_available`

檢查資料來源是否可使用。

#### `get_info`

提供資料來源描述資訊。

### backend.market.data_sources.registry

Backtest_v4 - Data Source Registry

負責資料來源的註冊、自動探索與建立。
不包含特定資料來源的處理邏輯。

- 路徑：`backend/market/data_sources/registry.py`
- 公開函式：無
- 類別：`DataSourceRegistry`
- 依賴模組：`backend.market.data_sources.base`
- 被依賴模組：`backend.market.data_sources`
- 外部套件：無

#### `register`

尚未提供函式說明

#### `discover`

尚未提供函式說明

#### `contains`

尚未提供函式說明

#### `keys`

尚未提供函式說明

#### `get_class`

尚未提供函式說明

#### `create`

尚未提供函式說明

#### `list_sources`

尚未提供函式說明

#### `discovery_errors`

尚未提供函式說明

#### `get_info`

尚未提供函式說明

### backend.market.date_range_rules

Calendar-aware history date rules for Backtest_v4.

Version: 1.0.0

- 路徑：`backend/market/date_range_rules.py`
- 公開函式：`resolve_start_date`
- 類別：無
- 依賴模組：無
- 被依賴模組：`frontend.pages.indicator_research_page`
- 外部套件：無

#### `resolve_start_date`

Resolve a historical start date using calendar years.

anniversary:
    Same month and day N calendar years earlier.
    February 29 maps to February 28 in a non-leap year.

year_start:
    January 1 of the year N years earlier.

The end date must be supplied explicitly by the caller.

### backend.market.downloader

尚未提供模組說明

- 路徑：`backend/market/downloader.py`
- 公開函式：`download_stock`、`download_multiple`、`get_source_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.market.providers.yfinance_provider`
- 外部套件：`pandas`、`yfinance`

#### `download_stock`

下載單一股票的歷史行情及除權息資訊。

#### `download_multiple`

下載多檔股票，分別回傳成功資料及失敗紀錄。

#### `get_source_info`

取得資料來源及版本資訊。

### backend.market.historical_window

Historical Data Window

提供指定模擬時間下的歷史行情查詢。

不負責：
    1. 市場資料下載。
    2. 資料庫操作。
    3. 分析因子計算。
    4. 交易策略判斷。

- 路徑：`backend/market/historical_window.py`
- 公開函式：`get_window_info`
- 類別：`HistoricalWindow`
- 依賴模組：無
- 被依賴模組：`backend.market.market_environment`
- 外部套件：`pandas`

#### `get_history`

取得目前模擬時間最近 N 筆可見行情。

若資料不足，回傳實際可取得的筆數。

#### `get_window_info`

取得歷史行情視窗資訊。

### backend.market.incremental_executor

Incremental Executor

負責執行增量下載計畫及管理任務執行結果。

不直接依賴資料供應商、下載器及資料庫。

- 路徑：`backend/market/incremental_executor.py`
- 公開函式：`execute_download_plan`、`get_executor_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.market.market_manager`
- 外部套件：無

#### `execute_download_plan`

執行增量下載計畫。

handler:
    外部傳入的任務執行函式。

    接收 start、end 兩個參數，
    並回傳包含 status 的字典。

continue_on_error:
    單一任務失敗後是否繼續執行。

Returns:
    完整執行結果及任務統計。

#### `get_executor_info`

取得增量下載執行器資訊。

### backend.market.incremental_planner

Incremental Planner

根據資料涵蓋範圍分析結果建立增量下載計畫。

不負責資料下載、儲存及交易日判定。

- 路徑：`backend/market/incremental_planner.py`
- 公開函式：`create_download_plan`、`get_planner_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.market.market_manager`
- 外部套件：無

#### `create_download_plan`

根據 Coverage 結果建立下載計畫。

include_unverified:
    是否允許下載尚未確認為實際缺漏的區間。

max_days:
    單次下載最大日曆天數。
    None 表示不限制。

#### `get_planner_info`

取得增量下載規劃器資訊。

### backend.market.information_guard

Information Guard

負責歷史市場資訊隔離，避免未來資訊洩漏。

不負責：
    1. 市場資料下載。
    2. 模擬時間推進。
    3. 推定未知資訊的可取得時間。
    4. 分析因子及交易策略計算。

- 路徑：`backend/market/information_guard.py`
- 公開函式：`filter_available_data`、`get_guard_info`
- 類別：`InformationGuard`
- 依賴模組：無
- 被依賴模組：`backend.market.market_environment`、`backend.market.market_state`
- 外部套件：`pandas`

#### `get_visible_data`

取得目前模擬時間已可見的資訊。

#### `get_newly_visible_data`

取得兩個模擬時間之間新增的可見資訊。

#### `get_statistics`

取得資訊隔離統計結果。

#### `filter_available_data`

篩選指定時間已可取得的市場資訊。

適用於單次資料分析及功能測試。
重複查詢應直接使用 InformationGuard 類別。

#### `get_guard_info`

取得資訊隔離器資訊。

### backend.market.kline_aggregator

K-Line Aggregator

將來源 K 線聚合為較大時間尺度的 OHLCV 資料。

不負責交易日完整性、資訊可見性及快取管理。

- 路徑：`backend/market/kline_aggregator.py`
- 公開函式：`get_kline_aggregator_info`
- 類別：`KLineAggregator`
- 依賴模組：`backend.market.calendar_index`、`backend.market.session_alignment`、`backend.market.timeframe_interface`
- 被依賴模組：`backend.market.kline_completeness_manager`、`backend.market.market_environment`、`backend.market.timeframe_data_store`
- 外部套件：`numpy`、`pandas`

#### `aggregate`

尚未提供函式說明

#### `get_kline_aggregator_info`

取得 K 線聚合引擎資訊。

### backend.market.kline_completeness_manager

Point-in-time K-line completeness and missing-window diagnostics.

- 路徑：`backend/market/kline_completeness_manager.py`
- 公開函式：`get_kline_completeness_manager_info`
- 類別：`KLineStatus`、`KLineCompletenessManager`
- 依賴模組：`backend.market.calendar_index`、`backend.market.kline_aggregator`、`backend.market.timeframe_interface`
- 被依賴模組：`backend.market.timeframe_data_store`、`backend.market.timeframe_synchronizer`
- 外部套件：`pandas`

#### `prepare`

Validate and filter one source once for reuse across target queries.

#### `diagnose_period`

Return None for a fully known, closed-only calendar period.

#### `diagnose`

尚未提供函式說明

#### `get_bars`

尚未提供函式說明

#### `get_kline_completeness_manager_info`

取得完整性管理器的版本與支援功能。

### backend.market.market_calendar

Market Calendar

管理市場交易日期、交易時段及休市資訊。

不負責：
    1. 下載交易日曆。
    2. 推進模擬時間。
    3. 判定金融商品是否可交易。
    4. 市場行情下載及儲存。

- 路徑：`backend/market/market_calendar.py`
- 公開函式：`create_market_calendar`、`get_day_status`、`get_trading_sessions`、`query_calendar`、`get_expected_dates`、`get_calendar_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.backtest.backtest_market_adapter`、`backend.market.availability_model`、`backend.market.calendar_providers.exchange_provider`、`backend.market.calendar_providers.json_provider`、`backend.market.time_engine`
- 外部套件：`pandas`

#### `create_market_calendar`

建立標準化市場交易日曆。

trading_days:
    每筆包含 date 及 sessions。

closed_days:
    已確認的休市日期。

未提供的日期視為未知。

#### `get_day_status`

取得指定日期的市場狀態。

trading：交易日
closed：休市日
unknown：未知日期

#### `get_trading_sessions`

取得指定交易日期的交易時段。

未知日期不得直接視為休市。

#### `query_calendar`

查詢指定期間的交易日及休市日。

start 包含當日。
end 不包含當日。

#### `get_expected_dates`

取得完整且已知的預期市場交易日期。

若存在未知日期，拒絕回傳不完整結果。

#### `get_calendar_info`

取得市場交易日曆模組資訊。

### backend.market.market_environment

Market Environment

整合歷史市場模擬所需的時間、資訊及市場狀態。

不負責：
    1. 資料下載及資料庫操作。
    2. 分析因子計算。
    3. 交易策略判斷。
    4. 持倉及資金管理。
    5. 交易執行。

- 路徑：`backend/market/market_environment.py`
- 公開函式：`get_environment_info`
- 類別：`MarketEnvironment`
- 依賴模組：`backend.market.availability_model`、`backend.market.historical_window`、`backend.market.information_guard`、`backend.market.kline_aggregator`、`backend.market.market_state`、`backend.market.session_alignment`、`backend.market.time_engine`、`backend.market.timeframe_cache`、`backend.market.timeframe_interface`、`backend.market.timeframe_synchronizer`
- 被依賴模組：無
- 外部套件：`pandas`

#### `current_time`

取得目前模擬時間。

#### `finished`

判定模擬時間是否已到達終點。

#### `remaining`

取得剩餘模擬步數。

#### `step`

推進一個時間點並更新市場狀態。

#### `reset`

重置模擬環境。

#### `get_instrument_state`

取得指定商品目前已知的市場行情。

#### `list_instruments`

列出目前具有可見行情的商品。

#### `get_history`

取得目前模擬時間的歷史行情。

#### `get_multi_timeframe_history`

查詢目前模擬時間下的多時間尺度行情。

#### `get_market_snapshot`

取得目前市場快照。

#### `get_environment_state`

取得模擬環境狀態。

#### `get_environment_info`

取得歷史市場模擬環境資訊。

### backend.market.market_manager

市場資料管理模組（Market Data Manager）。

負責協調市場資料取得、格式轉換、驗證及儲存。

不依賴特定資料供應商，
不直接實作資料下載及資料庫操作。

- 路徑：`backend/market/market_manager.py`
- 公開函式：`register_provider`、`list_providers`、`acquire_market_data`、`collect_market_data`、`get_market_data`、`get_merged_market_data`、`plan_market_update`、`update_market_data`、`get_manager_info`
- 類別：無
- 依賴模組：`backend.market.batch_merger`、`backend.market.data_coverage`、`backend.market.incremental_executor`、`backend.market.incremental_planner`、`backend.market.provider_registry`、`backend.storage.market_database`
- 被依賴模組：無
- 外部套件：`pandas`

#### `register_provider`

註冊市場資料供應商。

Args:
    name: 資料供應商名稱。
    provider: 負責取得標準化市場資料集合的函式。

Raises:
    ValueError: 名稱無效或已經註冊。
    TypeError: 供應商不可呼叫。

#### `list_providers`

列出目前已註冊的資料供應商。

Returns:
    list[str]: 資料供應商名稱。

#### `acquire_market_data`

從指定供應商取得標準化市場資料集合。

Args:
    source: 已註冊的資料供應商名稱。
    arguments: 傳入供應商函式的參數字典。

Returns:
    dict: 標準化市場資料集合。

#### `collect_market_data`

執行完整市場資料取得與儲存流程。

Args:
    source: 資料供應商名稱。
    arguments: 資料供應商所需要的參數。
    filename: 目標資料庫名稱。
    allow_warnings: 是否接受具有警告的資料。

Returns:
    dict: 資料取得及儲存結果。

#### `get_market_data`

查詢已儲存的市場行情。

Args:
    instrument_id: 商品識別碼，例如 TWSE:2330。
    source: 資料供應商名稱。
    filename: 資料庫名稱。
    batch_id: 指定資料版本，省略則使用最新批次。

Returns:
    pd.DataFrame: 標準化市場行情。

#### `get_merged_market_data`

查詢並整合指定商品的歷史行情批次。

#### `plan_market_update`

分析現有市場資料並建立增量下載計畫。

#### `update_market_data`

執行市場資料增量更新。

#### `get_manager_info`

取得市場資料管理器資訊。

Returns:
    dict: 模組版本、功能及限制。

### backend.market.market_state

Market State

管理歷史模擬環境中的個別商品市場狀態。

不負責：
    1. 市場資料下載。
    2. 資料庫操作。
    3. 持倉及資金管理。
    4. 分析因子計算。
    5. 交易策略判斷。

- 路徑：`backend/market/market_state.py`
- 公開函式：`get_market_state_info`
- 類別：`MarketState`
- 依賴模組：`backend.market.information_guard`
- 被依賴模組：`backend.market.market_environment`
- 外部套件：`pandas`

#### `current_time`

取得目前市場狀態的模擬時間。

#### `advance_to`

更新至指定模擬時間。

#### `get_instrument_state`

取得指定商品最近一筆可見行情。

#### `list_instruments`

列出目前具有可見行情的商品。

#### `get_snapshot`

取得目前市場狀態快照。

#### `reset`

重置市場狀態。

#### `get_market_state_info`

取得市場狀態管理器資訊。

### backend.market.provider_registry

資料供應商探索模組（Provider Registry）。

自動探索及識別符合介面規格的資料供應商。
不負責資料下載、儲存或執行流程。

- 路徑：`backend/market/provider_registry.py`
- 公開函式：`discover_providers`、`get_discovered_providers`、`get_registry_info`
- 類別：無
- 依賴模組：`backend.market.providers`
- 被依賴模組：`backend.market.market_manager`
- 外部套件：無

#### `discover_providers`

自動探索 providers 套件內的資料供應商。

供應商必須具備：
    PROVIDER_NAME
    fetch_market_bundle()

#### `get_discovered_providers`

列出目前可探索的資料供應商。

#### `get_registry_info`

取得供應商探索模組資訊。

### backend.market.providers

尚未提供模組說明

- 路徑：`backend/market/providers/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.market.provider_registry`
- 外部套件：無

### backend.market.providers.yfinance_provider

Yahoo Finance 資料供應商模組。

整合 Downloader 與 Adapter，提供標準化市場資料集合。
不負責資料儲存及資料品質驗證。

- 路徑：`backend/market/providers/yfinance_provider.py`
- 公開函式：`fetch_market_bundle`、`get_provider_info`
- 類別：無
- 依賴模組：`backend.market.adapters.yfinance_adapter`、`backend.market.downloader`
- 被依賴模組：無
- 外部套件：無

#### `fetch_market_bundle`

從 Yahoo Finance 取得標準化市場資料集合。

Args:
    source_symbol: 供應商商品代號，例如 2330.TW。
    symbol: 市場交易代號，例如 2330。
    market: 交易市場，例如 TWSE。
    currency: 交易幣別，例如 TWD。
    market_timezone: 市場時區，例如 Asia/Taipei。
    start: 起始日期，YYYY-MM-DD。
    end: 結束日期，不含當日。
    asset_type: 金融商品類型。
    interval: 行情頻率。
    retries: 最大下載嘗試次數。
    timeout: 請求逾時秒數。
    volume_unit: 成交量單位，未確認時使用 unknown。
    name: 商品名稱。

Returns:
    dict: 標準化市場資料集合。

#### `get_provider_info`

取得資料供應商資訊。

Returns:
    dict: 供應商版本、功能及限制。

### backend.market.schema

統一市場資料規格（Market Data Schema）。

定義市場資料的欄位、資料型態、識別方式及基本規範。

本模組不依賴任何資料供應商，
不負責下載、轉換、驗證及儲存資料。

- 路徑：`backend/market/schema.py`
- 公開函式：`list_schemas`、`get_schema`、`get_required_fields`、`get_optional_fields`、`get_allowed_values`、`get_schema_info`
- 類別：`AssetType`、`Interval`、`PriceBasis`、`VolumeUnit`、`EventType`、`ValidationStatus`
- 依賴模組：無
- 被依賴模組：`backend.market.adapters.yfinance_adapter`、`backend.market.validator`、`backend.storage.market_database`
- 外部套件：無

#### `list_schemas`

列出目前支援的市場資料規格。

Returns:
    list[str]: 資料規格名稱。

#### `get_schema`

取得指定的市場資料規格。

Args:
    name (str):
        資料規格名稱。
        可選值：
        instrument、market_data、
        corporate_action、provenance、quality。

Returns:
    dict: 指定資料規格的欄位定義。

Raises:
    ValueError: 規格不存在。

#### `get_required_fields`

取得指定資料規格的必要欄位。

Args:
    name (str): 資料規格名稱。

Returns:
    list[str]: 必要欄位名稱。

#### `get_optional_fields`

取得指定資料規格的選填欄位。

Args:
    name (str): 資料規格名稱。

Returns:
    list[str]: 選填欄位名稱。

#### `get_allowed_values`

取得指定欄位允許使用的值。

Args:
    name (str): 資料規格名稱。
    field (str): 欄位名稱。

Returns:
    list | None:
        允許的值，None 代表未定義列舉限制。

Raises:
    ValueError: 欄位不存在。

#### `get_schema_info`

取得市場資料規格模組資訊。

Returns:
    dict: 規格版本及支援資訊。

### backend.market.session_alignment

Trading Session Alignment

負責交易時段辨識、盤中時間窗口生成及來源 K 線對齊。

- 路徑：`backend/market/session_alignment.py`
- 公開函式：`get_session_alignment_info`
- 類別：`SessionAlignment`
- 依賴模組：`backend.market.calendar_index`、`backend.market.timeframe_interface`
- 被依賴模組：`backend.market.kline_aggregator`、`backend.market.market_environment`
- 外部套件：`numpy`、`pandas`

#### `get_sessions`

尚未提供函式說明

#### `align`

尚未提供函式說明

#### `get_session_alignment_info`

取得交易時段對齊模組資訊。

### backend.market.time_engine

Time Engine

負責歷史模擬時間序列及時間狀態管理。

不負責：
    1. 市場資料查詢。
    2. 分析因子計算。
    3. 策略判斷。
    4. 交易執行。

- 路徑：`backend/market/time_engine.py`
- 公開函式：`build_timeline`、`get_time_engine_info`
- 類別：`TimeEngine`
- 依賴模組：`backend.market.market_calendar`
- 被依賴模組：`backend.market.market_environment`
- 外部套件：無

#### `build_timeline`

根據一個或多個市場日曆建立模擬時間序列。

daily_close:
    每個市場每日最後一個交易時段的收盤時間。

session_boundary:
    每個交易時段的開始及結束時間。

#### `timeline`

取得唯讀時間序列。

#### `current_time`

取得目前模擬時間。

#### `index`

取得目前時間索引。

#### `size`

取得時間序列長度。

#### `finished`

判定是否已到達時間序列終點。

#### `remaining`

取得剩餘時間步數。

#### `peek`

取得下一個時間點，但不推進時間。

#### `advance`

推進至下一個時間點。

#### `reset`

重置模擬時間狀態。

#### `get_state`

取得目前時間引擎狀態。

#### `get_time_engine_info`

取得時間引擎資訊。

### backend.market.timeframe_cache

In-memory LRU cache for timeframe DataFrames.

Keys are supplied by the caller and must identify all inputs that affect a
result, including the source data version and point-in-time query parameters.
Only cache trusted, pickle-serializable DataFrames.

- 路徑：`backend/market/timeframe_cache.py`
- 公開函式：`get_timeframe_cache_info`
- 類別：`MultiTimeframeCache`、`TimeframeCache`
- 依賴模組：無
- 被依賴模組：`backend.market.market_environment`
- 外部套件：`pandas`

#### `get`

Return an independent snapshot, or None on a cache miss.

#### `put`

Cache a snapshot; return False if it exceeds the byte limit.

Serialization errors propagate and leave the existing entry unchanged.
Oversized replacements likewise leave the existing entry unchanged.

#### `contains`

Check membership without changing recency or hit statistics.

#### `remove`

尚未提供函式說明

#### `clear`

Remove entries while retaining statistics.

#### `reset_statistics`

尚未提供函式說明

#### `get_statistics`

尚未提供函式說明

#### `get_timeframe_cache_info`

Describe the in-memory timeframe cache.

### backend.market.timeframe_data_store

Multi-Timeframe Data Store

管理單一股票、單一來源時間尺度的固定資料快照，
並在不同資訊時間下進行增量 OHLCV 聚合。

不負責：
    1. 交易日曆生成。
    2. K 線完整性診斷。
    3. 策略及交易執行。
    4. 回測時間推進。
    5. 查詢結果的 LRU 快取。

注意：
    本模組只返回已可見來源資料構成的聚合結果。
    聚合結果不代表目標 K 線已完成。
    completed / partial / incomplete / unknown
    仍由 KLineCompletenessManager 判定。

- 路徑：`backend/market/timeframe_data_store.py`
- 公開函式：`get_timeframe_data_store_info`
- 類別：`_TargetState`、`MultiTimeframeDataStore`
- 依賴模組：`backend.market.calendar_index`、`backend.market.kline_aggregator`、`backend.market.kline_completeness_manager`、`backend.market.timeframe_interface`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `source_interval`

尚未提供函式說明

#### `instrument_id`

尚未提供函式說明

#### `get_visible_source`

取得目前時間已可見的來源行情副本。

#### `get_aggregated`

返回已可見來源資料的增量聚合結果。

不執行目標 K 線完整性判斷。
不得將此結果直接視為 completed。

#### `reset`

重置所有動態時間狀態。

#### `get_statistics`

尚未提供函式說明

#### `get_timeframe_data_store_info`

取得 Data Store 模組資訊。

### backend.market.timeframe_interface

Timeframe Interface

統一時間尺度定義、解析及驗證。

- 路徑：`backend/market/timeframe_interface.py`
- 公開函式：`parse_timeframe`、`can_aggregate`、`describe_timeframe`、`get_timeframe_interface_info`
- 類別：`TimeframeUnit`、`Timeframe`
- 依賴模組：無
- 被依賴模組：`backend.market.kline_aggregator`、`backend.market.kline_completeness_manager`、`backend.market.market_environment`、`backend.market.session_alignment`、`backend.market.timeframe_data_store`、`backend.market.timeframe_synchronizer`
- 外部套件：無

#### `code`

尚未提供函式說明

#### `is_intraday`

尚未提供函式說明

#### `is_calendar_based`

尚未提供函式說明

#### `to_dict`

尚未提供函式說明

#### `parse_timeframe`

尚未提供函式說明

#### `can_aggregate`

判斷來源時間尺度是否具有聚合至目標時間尺度的可能性。

此函式僅驗證時間尺度相容性，
不代表實際 K 線的時間邊界及資料完整性已通過驗證。

#### `describe_timeframe`

解析時間尺度定義。

#### `get_timeframe_interface_info`

取得時間尺度介面資訊。

### backend.market.timeframe_synchronizer

Synchronize independently diagnosed timeframes at one information time.

- 路徑：`backend/market/timeframe_synchronizer.py`
- 公開函式：`get_timeframe_synchronizer_info`
- 類別：`MultiTimeframeSynchronizer`
- 依賴模組：`backend.market.kline_completeness_manager`、`backend.market.timeframe_interface`
- 被依賴模組：`backend.market.market_environment`
- 外部套件：`pandas`

#### `get_history`

尚未提供函式說明

#### `synchronize`

尚未提供函式說明

#### `get_timeframe_synchronizer_info`

取得時間尺度同步器的版本與支援功能。

### backend.market.validator

市場資料品質驗證模組（Market Data Validator）。

依據統一市場資料規格進行資料驗證。

本模組與資料供應商無關，不負責資料下載、
格式轉換、資料修正及永久儲存。

- 路徑：`backend/market/validator.py`
- 公開函式：`validate_instrument`、`validate_market_data`、`validate_corporate_actions`、`validate_provenance`、`validate_market_bundle`、`get_validator_info`
- 類別：無
- 依賴模組：`backend.market.schema`
- 被依賴模組：`backend.storage.market_database`
- 外部套件：`numpy`、`pandas`

#### `validate_instrument`

驗證標準化商品識別資訊。

Args:
    instrument: 符合 instrument Schema 的字典。

Returns:
    dict: 商品資訊驗證報告。

#### `validate_market_data`

驗證符合 market_data Schema 的市場行情。

Args:
    data: 標準化行情 DataFrame。

Returns:
    dict: 市場行情驗證報告。

#### `validate_corporate_actions`

驗證符合 corporate_action Schema 的公司行為。

Args:
    data: 標準化公司行為 DataFrame。

Returns:
    dict: 公司行為驗證報告。

#### `validate_provenance`

驗證資料來源及歷史資訊可取得性。

Args:
    provenance: 符合 provenance Schema 的字典。

Returns:
    dict: 資料來源驗證報告。

#### `validate_market_bundle`

驗證完整的標準化市場資料集合。

Args:
    bundle: 包含以下資料的字典：
        instrument
        market_data
        corporate_actions
        provenance

        DevTool 可透過 $last 傳入適配器回傳結果。

Returns:
    dict: 完整資料集合驗證報告。

#### `get_validator_info`

取得市場資料驗證模組資訊。

Returns:
    dict: 模組版本、功能及限制。

### backend.market.yfinance_backtest

Download a validated, calendar-adapted TWSE daily snapshot in memory.

- 路徑：`backend/market/yfinance_backtest.py`
- 公開函式：`download_twse_snapshot`
- 類別：`YFinanceDataError`、`_RetryableDownloadError`
- 依賴模組：`backend.backtest.backtest_market_adapter`、`backend.market.calendar_providers.exchange_provider`、`backend.settings.app_settings`
- 被依賴模組：`backend.research.indicator_research`、`backend.research.market_data_export`、`backend.research.stock_research`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_r8_yfinance`
- 外部套件：`pandas`、`yfinance`

#### `download_twse_snapshot`

Download validated data with explicit policy handling.

### backend.research

尚未提供模組說明

- 路徑：`backend/research/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.research.advanced_statistics

Exploratory group statistics, matched correlations, and chronological study plans.
No strategy execution or GUI dependencies. Missing values are never filled with zero.

- 路徑：`backend/research/advanced_statistics.py`
- 公開函式：`canonical`、`numeric`、`common_runs`、`aggregate`、`group_matrix`、`paired_variables`、`group_series`、`correlation`、`correlation_matrix`、`periods`、`environment_for_period`、`select_parameters`、`filter_entries`、`daily_nav`、`daily_returns`、`segment_metrics`、`matched_daily_returns`、`study_summary`、`matched_study`
- 類別：無
- 依賴模組：無
- 被依賴模組：`frontend.pages.advanced_analysis_page`、`frontend.pages.task_queue_page`、`tests.test_bv17_p08`
- 外部套件：`numpy`、`pandas`、`scipy`

#### `canonical`

尚未提供函式說明

#### `numeric`

尚未提供函式說明

#### `common_runs`

Intersection of successful complete task identities, across selected runs.

#### `aggregate`

尚未提供函式說明

#### `group_matrix`

尚未提供函式說明

#### `paired_variables`

尚未提供函式說明

#### `group_series`

One value per explicit sample identity and group. No positional pairing.

#### `correlation`

尚未提供函式說明

#### `correlation_matrix`

尚未提供函式說明

#### `periods`

Inclusive calendar dates; adjacent periods never overlap within a fold.

#### `environment_for_period`

尚未提供函式說明

#### `select_parameters`

IS only: rank complete parameter sets per strategy on all requested stocks.
By default compare parameter sets on the common valid IS stocks, not later OOS data.

#### `filter_entries`

尚未提供函式說明

#### `daily_nav`

尚未提供函式說明

#### `daily_returns`

尚未提供函式說明

#### `segment_metrics`

Mark-to-market segment: retain actual previous closing NAV/positions.
No trades, missing prices, or returns fabricated; no independent rerun implied.

#### `matched_daily_returns`

Only pair returns with both the same start and end observed valuation dates.

#### `study_summary`

尚未提供函式說明

#### `matched_study`

Only compare selected OOS observations with their exact IS task identity.
The rank correlation is conditional on selection, not all original candidates.

### backend.research.batch_duckdb

Portable per-run DuckDB storage. No pickle and no rerun on read.

- 路徑：`backend/research/batch_duckdb.py`
- 公開函式：`write_database`、`read_metadata`、`read_database`、`read_indicators`、`restore_result`、`read_holding_returns`、`read_equity`、`read_market`
- 類別：無
- 依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.execution_portfolio`、`backend.backtest.indicator_snapshot`、`backend.backtest.numerical.numerical_full_result`、`backend.strategies.strategy_contract`
- 被依賴模組：`backend.research.batch_research_result`、`frontend.components.research_views`、`frontend.components.result_export_dialog`、`frontend.pages.advanced_analysis_page`、`frontend.pages.backtest_page`、`tests.test_bv17_indicator_roundtrip`、`tests.test_bv17_p06`、`tests.test_bv17_p08`、`tests.test_bv17_p09`
- 外部套件：`duckdb`、`numpy`、`pandas`

#### `write_database`

Write within the caller's staging directory, one database per run.

Native arrays are inserted in vectorized chunks, not materialized into orders/fills.

#### `read_metadata`

Read only metadata, without materializing the result table.

#### `read_database`

尚未提供函式說明

#### `read_indicators`

Load only the requested task, without market downloads or signal recalculation.

#### `restore_result`

Restore a single result lazily; missing/failed tasks are not fabricated.

#### `read_holding_returns`

Use stored individual holding NAV only; no downloads or benchmark rerun.

#### `read_equity`

Read one stored NAV series for exploratory analysis, no full result restoration.

#### `read_market`

Read the shared saved market frame for a selected task only.

### backend.research.batch_research_result

Persistent batch performance data for research.

- 路徑：`backend/research/batch_research_result.py`
- 公開函式：`result_row`、`save_batch_result`
- 類別：無
- 依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.performance_analysis`、`backend.backtest.position_management`、`backend.research.batch_duckdb`、`backend.strategies.strategy_registry`
- 被依賴模組：`frontend.components.research_views`、`frontend.components.result_export_dialog`、`frontend.pages.advanced_analysis_page`、`frontend.pages.backtest_page`
- 外部套件：無

#### `result_row`

尚未提供函式說明

#### `save_batch_result`

尚未提供函式說明

### backend.research.indicator_research

Daily indicator observations for offline research, not trading signals.

- 路徑：`backend/research/indicator_research.py`
- 公開函式：`parse_periods`、`parse_symbols`、`build_observations`、`research_task`、`run_indicator_research`、`save_export`、`validate_formula_specs`、`default_formula_specs`、`write_table_xlsx`、`save_formula_environment`、`load_formula_environment`、`save_formula_export`
- 類別：無
- 依賴模組：`backend.computing.backend_registry`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`backend.market.yfinance_backtest`、`backend.research.xlsx_safe_update`、`backend.research.xlsx_values`、`backend.settings.app_settings`
- 被依賴模組：`backend.research.xlsx_safe_update`、`frontend.pages.backtest_page`、`frontend.pages.indicator_research_page`、`frontend.pages.stock_research_page`、`tests.test_ex12_fast_values`、`tests.test_ex14_value2`、`tests.test_excel_header_localization`、`tests.test_r8_yfinance`、`tests.test_xlsx_safe_update`
- 外部套件：`numba`、`numpy`、`openpyxl`、`pandas`

#### `parse_periods`

Positive integers, or inclusive start:end[:step] ranges.

#### `parse_symbols`

尚未提供函式說明

#### `build_observations`

Keep observed dates; use missing expected sessions as NaN barriers.

#### `research_task`

尚未提供函式說明

#### `run_indicator_research`

尚未提供函式說明

#### `save_export`

尚未提供函式說明

#### `validate_formula_specs`

Enforce local data boundaries; Excel validates functions and calculation.

#### `default_formula_specs`

尚未提供函式說明

#### `write_table_xlsx`

Export values only; split rows by worksheet and keep literal text safe.

#### `save_formula_environment`

尚未提供函式說明

#### `load_formula_environment`

尚未提供函式說明

#### `save_formula_export`

尚未提供函式說明

### backend.research.market_data_export

Export provider-reported daily market data, without formulas or Excel automation.

- 路徑：`backend/research/market_data_export.py`
- 公開函式：`header`、`selected_fields`、`market_rows`、`run_market_data_export`
- 類別：無
- 依賴模組：`backend.market.yfinance_backtest`、`backend.settings.app_settings`
- 被依賴模組：`frontend.pages.indicator_research_page`、`tests.test_market_data_export`
- 外部套件：`openpyxl`、`pandas`

#### `header`

尚未提供函式說明

#### `selected_fields`

尚未提供函式說明

#### `market_rows`

Return dated source rows plus explicitly annotated missing sessions.

#### `run_market_data_export`

Download through the existing audited provider and write values directly.

### backend.research.result_filter

Independent parameter predicates for live and restored result rows.

- 路徑：`backend/research/result_filter.py`
- 公開函式：`parameter_dict`、`matches_parameters`、`parameter_sort`
- 類別：無
- 依賴模組：無
- 被依賴模組：`frontend.pages.backtest_page`、`tests.test_bv17_p09_repair`
- 外部套件：無

#### `parameter_dict`

尚未提供函式說明

#### `matches_parameters`

尚未提供函式說明

#### `parameter_sort`

尚未提供函式說明

### backend.research.result_labels

Presentation labels; no mutation of stored column keys.

- 路徑：`backend/research/result_labels.py`
- 公開函式：`unit_for`、`display_name`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.research.result_xlsx`、`frontend.components.environment_manager`、`frontend.components.research_views`、`frontend.components.result_format`、`tests.test_bv17_p09_repair`
- 外部套件：無

#### `unit_for`

尚未提供函式說明

#### `display_name`

尚未提供函式說明

### backend.research.result_series

Shared numeric series for charts and exports. Percent columns use percentage points.

- 路徑：`backend/research/result_series.py`
- 公開函式：`period_returns`、`histogram`、`series_frame`、`result_series`
- 類別：無
- 依賴模組：`backend.backtest.benchmark_analysis`
- 被依賴模組：`backend.research.result_xlsx`、`frontend.charts.equity_chart`、`frontend.charts.performance_charts`、`tests.test_bv17_p09`
- 外部套件：`numpy`、`pandas`

#### `period_returns`

尚未提供函式說明

#### `histogram`

尚未提供函式說明

#### `series_frame`

尚未提供函式說明

#### `result_series`

尚未提供函式說明

### backend.research.result_xlsx

Streaming values-only result export. No GUI, formulas, COM or downloads.

- 路徑：`backend/research/result_xlsx.py`
- 公開函式：`is_percentage_point`、`is_percent`、`identity_frame`、`detail_tables`
- 類別：`WorkbookStream`
- 依賴模組：`backend.backtest.benchmark_analysis`、`backend.backtest.indicator_snapshot`、`backend.backtest.performance_analysis`、`backend.research.result_labels`、`backend.research.result_series`
- 被依賴模組：`frontend.components.result_export_dialog`、`tests.test_bv17_p09`、`tests.test_bv17_p09_repair`
- 外部套件：`numpy`、`openpyxl`、`pandas`

#### `is_percentage_point`

尚未提供函式說明

#### `is_percent`

尚未提供函式說明

#### `append`

尚未提供函式說明

#### `save`

尚未提供函式說明

#### `identity_frame`

尚未提供函式說明

#### `detail_tables`

尚未提供函式說明

### backend.research.stock_classification

尚未提供模組說明

- 路徑：`backend/research/stock_classification.py`
- 公開函式：`classify_stocks`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.research.stock_research`、`workspace.f_tests.test_stock_research`
- 外部套件：`numpy`

#### `classify_stocks`

尚未提供函式說明

### backend.research.stock_features

尚未提供模組說明

- 路徑：`backend/research/stock_features.py`
- 公開函式：`calculate_features`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.research.stock_research`、`workspace.f_tests.test_stock_research`
- 外部套件：`numba`、`numpy`

#### `calculate_features`

尚未提供函式說明

### backend.research.stock_research

尚未提供模組說明

- 路徑：`backend/research/stock_research.py`
- 公開函式：`normalize_symbols`、`feature_task`、`load_research_prices`、`run_stock_research`
- 類別：無
- 依賴模組：`backend.computing.backend_registry`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`backend.market.yfinance_backtest`、`backend.research.stock_classification`、`backend.research.stock_features`、`backend.settings.app_settings`
- 被依賴模組：`frontend.pages.stock_research_page`、`tests.test_r8_yfinance`、`workspace.f_tests.test_stock_research`
- 外部套件：`numpy`、`pandas`

#### `normalize_symbols`

尚未提供函式說明

#### `feature_task`

尚未提供函式說明

#### `load_research_prices`

尚未提供函式說明

#### `run_stock_research`

尚未提供函式說明

### backend.research.xlsx_safe_update

Fail-closed update of existing research worksheet cells, without workbook resave.

- 路徑：`backend/research/xlsx_safe_update.py`
- 公開函式：`inspect_sheets`、`update_existing`
- 類別：無
- 依賴模組：`backend.research.indicator_research`
- 被依賴模組：`backend.research.indicator_research`、`tests.test_xlsx_safe_update`
- 外部套件：`openpyxl`

#### `inspect_sheets`

尚未提供函式說明

#### `update_existing`

尚未提供函式說明

### backend.research.xlsx_values

Excel full recalculation and VBA-equivalent bulk Value2 conversion.

- 路徑：`backend/research/xlsx_values.py`
- 公開函式：`convert_xlsx_values`
- 類別：無
- 依賴模組：無
- 被依賴模組：`backend.research.indicator_research`、`tests.test_ex14_value2`
- 外部套件：無

#### `convert_xlsx_values`

Recalculate and convert a private copy, publishing only on success.

### backend.settings

尚未提供模組說明

- 路徑：`backend/settings/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.settings.app_settings

Backtest_v4 application settings and local workspace.

Version: 1.0.0

Configuration precedence:
    defaults < global settings < environment overrides

Environment files never overwrite global settings automatically.
All relative paths are resolved against the project root.

- 路徑：`backend/settings/app_settings.py`
- 公開函式：`validate_market_data_policy`、`validate_research_excel_options`
- 類別：`AppSettings`
- 依賴模組：`backend.backtest.benchmark_analysis`、`backend.backtest.position_management`
- 被依賴模組：`backend.backtest.backtest_market_adapter`、`backend.market.yfinance_backtest`、`backend.research.indicator_research`、`backend.research.market_data_export`、`backend.research.stock_research`、`frontend.app`、`frontend.pages.backtest_page`、`frontend.pages.settings_editor`、`tests.test_excel_header_localization`、`tests.test_market_data_export`、`tests.test_r8_yfinance`
- 外部套件：無

#### `validate_market_data_policy`

Validate a market data handling policy.

#### `validate_research_excel_options`

Presentation settings only; never alter stored numerical values.

#### `resolve_path`

尚未提供函式說明

#### `load_global`

尚未提供函式說明

#### `save_global`

尚未提供函式說明

#### `effective`

Load effective settings with optional environment overrides.

#### `market_policy_context`

Resolve and identify the policy without altering saved settings.

#### `select_environment`

Persist the selected environment file in global settings.

#### `workspace`

尚未提供函式說明

#### `output_directory`

Create a named subdirectory under the selected workspace.

#### `prepare_workspace`

尚未提供函式說明

#### `replace_global`

Replace global settings while retaining built-in defaults.

Unlike save_global(), this does not preserve custom keys
omitted from the replacement document.

#### `load_environment`

Return raw environment overrides without inherited values.

#### `save_environment`

Replace environment overrides without changing global settings.

### backend.storage

尚未提供模組說明

- 路徑：`backend/storage/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.storage.market_database

統一市場資料庫（Market Database）。

負責標準化市場資料的永久儲存、版本保存及查詢。

不依賴特定資料供應商，不修改原始市場行情。

- 路徑：`backend/storage/market_database.py`
- 公開函式：`create_package`、`get_properties`、`save_market_bundle`、`list_batches`、`query_market_data`、`query_corporate_actions`、`query_provenance`、`query_validation`、`get_database_statistics`、`get_database_info`、`query_instrument`
- 類別：無
- 依賴模組：`backend.market.schema`、`backend.market.validator`
- 被依賴模組：`backend.backtest.backtest_market_adapter`、`backend.market.market_manager`、`backend.storage.market_excel_export`、`frontend.pages.backtest_page`、`frontend.pages.market_data_page`
- 外部套件：`numpy`、`pandas`

#### `create_package`

建立新版市場資料包。

Args:
    filename: 資料庫名稱，例如 Market_v2.db。

Returns:
    str: 資料庫完整路徑。

#### `get_properties`

取得資料包屬性。

Args:
    filename: 資料庫名稱。

Returns:
    dict: 資料包屬性資訊。

#### `save_market_bundle`

驗證並保存完整市場資料集合。

相同內容及來源資訊的批次不重複儲存。
不同下載時間的資料將保存為獨立版本。

Args:
    bundle: Adapter 回傳的標準化市場資料集合。
    filename: 資料庫名稱。
    allow_warnings: 是否允許儲存含警告的資料。

Returns:
    dict: 批次識別碼、儲存筆數及驗證狀態。

Raises:
    ValueError: 資料未通過驗證。

#### `list_batches`

列出已保存的市場資料批次。

Args:
    filename: 資料庫名稱。
    instrument_id: 商品識別碼，例如 TWSE:2330。
    source: 資料來源，例如 yfinance。

Returns:
    pd.DataFrame: 資料批次列表。

#### `query_market_data`

查詢指定批次的市場行情。

未指定批次時，讀取最近取得的資料批次。
此查詢不具備歷史時點資訊限制。

Args:
    instrument_id: 商品識別碼。
    source: 資料供應商。
    filename: 資料庫名稱。
    batch_id: 指定歷史資料版本。

Returns:
    pd.DataFrame: 標準化市場行情。

#### `query_corporate_actions`

查詢指定批次的公司行為。

Args:
    instrument_id: 商品識別碼。
    source: 資料供應商。
    filename: 資料庫名稱。
    batch_id: 指定資料版本。

Returns:
    pd.DataFrame: 公司行為資料。

#### `query_provenance`

查詢指定批次的資料來源資訊。

Args:
    batch_id: 資料批次識別碼。
    filename: 資料庫名稱。

Returns:
    dict: 資料來源資訊。

#### `query_validation`

取得指定資料批次的驗證報告。

Args:
    batch_id: 資料批次識別碼。
    filename: 資料庫名稱。

Returns:
    dict: 原始資料品質驗證報告。

#### `get_database_statistics`

取得資料庫各資料表的紀錄數量。

Args:
    filename: 資料庫名稱。

Returns:
    dict: 資料庫統計資訊。

#### `get_database_info`

取得市場資料庫模組資訊。

Returns:
    dict: 資料庫功能、版本及限制。

#### `query_instrument`

Return instrument metadata for an explicit market batch.

### backend.storage.market_excel_export

Export stored market observations to Excel without recalculation.

- 路徑：`backend/storage/market_excel_export.py`
- 公開函式：`export_market_excel`
- 類別：無
- 依賴模組：`backend.storage.market_database`
- 被依賴模組：`frontend.pages.market_data_page`、`tests.test_excel_header_localization`、`tests.test_market_excel_export`
- 外部套件：`openpyxl`

#### `export_market_excel`

Export an explicit batch and its provenance to XLSX.

### backend.strategies

尚未提供模組說明

- 路徑：`backend/strategies/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### backend.strategies.basic_strategies

Built-in simple strategies using the shared strategy contract.

- 路徑：`backend/strategies/basic_strategies.py`
- 公開函式：無
- 類別：`BasicStrategy`
- 依賴模組：`backend.strategies.strategy_contract`
- 被依賴模組：`backend.strategies.strategy_registry`、`tests.test_strategy_parameters`、`tests.test_strategy_registry`
- 外部套件：無

#### `on_bar`

尚未提供函式說明

### backend.strategies.buy_and_hold

Built-in Buy and Hold benchmark strategy for Backtest_v4.

- 路徑：`backend/strategies/buy_and_hold.py`
- 公開函式：無
- 類別：`BuyAndHold`
- 依賴模組：`backend.strategies.strategy_contract`
- 被依賴模組：`backend.strategies.strategy_registry`、`tests.test_r7_runner_regression`、`tests.test_strategy_parameters`、`tests.test_strategy_registry`
- 外部套件：無

#### `on_bar`

尚未提供函式說明

### backend.strategies.indicator_strategy

Adapt indicator strategies to the event-driven backtest contract.

- 路徑：`backend/strategies/indicator_strategy.py`
- 公開函式：無
- 類別：`IndicatorStrategy`
- 依賴模組：`backend.strategies.strategy_contract`
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`、`backend.strategies.strategy_registry`
- 外部套件：`pandas`

#### `prepare_backtest_history`

Prepare the complete indicator series once.

#### `get_prepared_indicators`

Expose the actual precomputed series without rerunning the strategy.

#### `on_bar`

尚未提供函式說明

### backend.strategies.indicator_strategy_contract

Shared contract for indicator-based trading strategies.

- 路徑：`backend/strategies/indicator_strategy_contract.py`
- 公開函式：`parameter`、`validated_signal_arrays`、`crossover_conditions`、`get_indicator_strategy_contract_info`
- 類別：`StrategyParameter`、`IndicatorStrategyContract`
- 依賴模組：無
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`
- 外部套件：`numpy`、`pandas`

#### `parameter`

尚未提供函式說明

#### `generate_indicators`

尚未提供函式說明

#### `generate_signal_arrays`

尚未提供函式說明

#### `check_entry_signal`

尚未提供函式說明

#### `check_exit_signal`

尚未提供函式說明

#### `validated_signal_arrays`

尚未提供函式說明

#### `crossover_conditions`

Return upward and downward crossing arrays.

#### `get_indicator_strategy_contract_info`

Describe the indicator strategy contract.

### backend.strategies.kd_strategy

Stochastic KD crossover strategy with SMA-smoothed K/D.

- 路徑：`backend/strategies/kd_strategy.py`
- 公開函式：無
- 類別：`KDStrategy`
- 依賴模組：無
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`、`backend.strategies.kd_weekly_strategy`、`backend.strategies.strategy_registry`、`tests.test_bv17_indicator_roundtrip`、`tests.test_kd_weekly`
- 外部套件：`pandas`

#### `generate_indicators`

尚未提供函式說明

#### `generate_factor_requests`

尚未提供函式說明

#### `generate_cached_indicators`

尚未提供函式說明

#### `check_entry_signal`

尚未提供函式說明

#### `check_exit_signal`

尚未提供函式說明

### backend.strategies.kd_weekly_strategy

KD using completed TWSE weekly OHLC bars, aligned to daily decisions.

The original daily KD uses SMA smoothing. Reuse it without changing its
formulas or crossover rules. A week is available only on its final scheduled
session, and only when every scheduled daily bar is present. Daily execution
and valuation are untouched.

- 路徑：`backend/strategies/kd_weekly_strategy.py`
- 公開函式：無
- 類別：`WeeklyKDStrategy`
- 依賴模組：`backend.market.calendar_providers.exchange_provider`、`backend.strategies.kd_strategy`
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`、`backend.factors.registered.weekly_kd`、`backend.strategies.strategy_registry`、`tests.test_kd_weekly`
- 外部套件：`pandas`

#### `generate_factor_requests`

尚未提供函式說明

#### `generate_cached_indicators`

尚未提供函式說明

#### `generate_indicators`

尚未提供函式說明

### backend.strategies.ma_strategy

Moving-average crossover strategy for BacktestEngine.

- 路徑：`backend/strategies/ma_strategy.py`
- 公開函式：無
- 類別：`MAStrategy`
- 依賴模組：無
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`、`backend.strategies.strategy_registry`、`tests.test_bv17_indicator_roundtrip`
- 外部套件：`pandas`

#### `generate_indicators`

尚未提供函式說明

#### `generate_factor_requests`

尚未提供函式說明

#### `generate_cached_indicators`

尚未提供函式說明

#### `check_entry_signal`

尚未提供函式說明

#### `check_exit_signal`

尚未提供函式說明

### backend.strategies.macd_strategy

MACD DIF/signal crossover strategy.

- 路徑：`backend/strategies/macd_strategy.py`
- 公開函式：無
- 類別：`MACDStrategy`
- 依賴模組：無
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`、`backend.strategies.strategy_registry`、`tests.test_bv17_indicator_roundtrip`
- 外部套件：`pandas`

#### `generate_indicators`

尚未提供函式說明

#### `generate_factor_requests`

尚未提供函式說明

#### `generate_cached_indicators`

尚未提供函式說明

#### `check_entry_signal`

尚未提供函式說明

#### `check_exit_signal`

尚未提供函式說明

### backend.strategies.rsi_strategy

Wilder RSI threshold re-entry / exit strategy.

- 路徑：`backend/strategies/rsi_strategy.py`
- 公開函式：無
- 類別：`RSIStrategy`
- 依賴模組：無
- 被依賴模組：`backend.backtest.numerical.numerical_strategy_adapter`、`backend.strategies.strategy_registry`、`tests.test_bv17_indicator_roundtrip`
- 外部套件：`pandas`

#### `generate_indicators`

尚未提供函式說明

#### `generate_factor_requests`

尚未提供函式說明

#### `generate_cached_indicators`

尚未提供函式說明

#### `check_entry_signal`

尚未提供函式說明

#### `check_exit_signal`

尚未提供函式說明

### backend.strategies.strategy_contract

Strategy contracts for Backtest_v4.

Version: 1.0.0

Responsibilities:
- Define the strategy's point-in-time input.
- Define standardized trading intentions.
- Keep strategy logic independent of order execution and accounting.

- 路徑：`backend/strategies/strategy_contract.py`
- 公開函式：`validate_strategy_signal`
- 類別：`SignalAction`、`StrategyContext`、`StrategySignal`、`Strategy`
- 依賴模組：無
- 被依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.execution_portfolio`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_result_adapter`、`backend.research.batch_duckdb`、`backend.strategies.basic_strategies`、`backend.strategies.buy_and_hold`、`backend.strategies.indicator_strategy`、`backend.strategies.strategy_registry`、`tests.test_r7_performance`、`tests.test_r7_runner_regression`、`tests.test_strategy_registry`
- 外部套件：`pandas`

#### `on_bar`

Return a trading intention or None for no action.

#### `validate_strategy_signal`

Validate a signal against the current decision context.

### backend.strategies.strategy_registry

Explicit registry and parameter contracts for backtest strategies.

- 路徑：`backend/strategies/strategy_registry.py`
- 公開函式：`list_strategies`、`get_strategy_definition`、`validate_parameter`、`validate_strategy_parameters`、`create_strategy_with_parameters`、`create_strategy`、`allows_annotated_gaps`
- 類別：`StrategyParameter`、`StrategyDefinition`
- 依賴模組：`backend.strategies.basic_strategies`、`backend.strategies.buy_and_hold`、`backend.strategies.indicator_strategy`、`backend.strategies.kd_strategy`、`backend.strategies.kd_weekly_strategy`、`backend.strategies.ma_strategy`、`backend.strategies.macd_strategy`、`backend.strategies.rsi_strategy`、`backend.strategies.strategy_contract`
- 被依賴模組：`backend.backtest.backtest_task`、`backend.backtest.backtest_task_plan`、`backend.research.batch_research_result`、`benchmarks.benchmark_workers`、`frontend.pages.backtest_page`、`tests.test_factor_cache`、`tests.test_kd_weekly`、`tests.test_numerical_full_result`、`tests.test_numerical_jit`、`tests.test_prepared_market`、`tests.test_strategy_parameters`、`tests.test_strategy_registry`、`tests.test_zero_copy`、`workspace.d0_tests.test_d0_gui`
- 外部套件：無

#### `list_strategies`

Return built-in strategies in display order.

#### `get_strategy_definition`

Reject unknown strategy identifiers.

#### `validate_parameter`

Validate one typed strategy parameter.

#### `validate_strategy_parameters`

Validate supplied parameters against the selected strategy.

#### `create_strategy_with_parameters`

Create one fresh strategy from validated parameters.

#### `create_strategy`

Backward-compatible factory for existing callers.

#### `allows_annotated_gaps`

Check eligibility, not full execution safety.

### benchmarks

Performance benchmark tools.

- 路徑：`benchmarks/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### benchmarks.benchmark_batching

Persistent generic task batching benchmark.

- 路徑：`benchmarks/benchmark_batching.py`
- 公開函式：`summarize`、`run_batching_benchmark`、`export_report`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_task`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`
- 被依賴模組：`benchmarks.benchmark_multi_market`
- 外部套件：`pandas`

#### `summarize`

尚未提供函式說明

#### `run_batching_benchmark`

尚未提供函式說明

#### `export_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### benchmarks.benchmark_multi_market

Persistent multi-instrument benchmark.

- 路徑：`benchmarks/benchmark_multi_market.py`
- 公開函式：`prepare_workload`、`warmup_all_markets`、`run_benchmark`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`benchmarks.benchmark_batching`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`tests.test_multi_market`
- 被依賴模組：無
- 外部套件：無

#### `prepare_workload`

尚未提供函式說明

#### `warmup_all_markets`

尚未提供函式說明

#### `run_benchmark`

尚未提供函式說明

#### `main`

尚未提供函式說明

### benchmarks.benchmark_multithreading

Compare persistent multiprocessing and multithreading.

- 路徑：`benchmarks/benchmark_multithreading.py`
- 公開函式：`create_reference`、`worker_identity`、`create_engine`、`warmup`、`run_round`、`run_session`、`optional_mean`、`optional_max`、`summarize`、`compare_execution_modes`、`run_benchmark`、`export_report`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.backtest.worker_market_manager`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`
- 被依賴模組：`benchmarks.benchmark_numerical_full_result`、`benchmarks.benchmark_zero_copy`
- 外部套件：`pandas`

#### `create_reference`

尚未提供函式說明

#### `worker_identity`

尚未提供函式說明

#### `create_engine`

尚未提供函式說明

#### `warmup`

尚未提供函式說明

#### `run_round`

尚未提供函式說明

#### `run_session`

尚未提供函式說明

#### `optional_mean`

尚未提供函式說明

#### `optional_max`

尚未提供函式說明

#### `summarize`

尚未提供函式說明

#### `compare_execution_modes`

尚未提供函式說明

#### `run_benchmark`

尚未提供函式說明

#### `export_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### benchmarks.benchmark_numerical_full_result

B5-2 Numerical FULL performance benchmark.

- 路徑：`benchmarks/benchmark_numerical_full_result.py`
- 公開函式：`build_tasks`、`get_variant`、`verify_types`、`verify_summary_exact`、`create_verifier`、`verify_worker_profiles`、`warmup`、`run_round`、`summarize_sessions`、`reduction_percent`、`compare_variants`、`measure_pickle`、`measure_detail_access`、`benchmark_details`、`summarize_details`、`validate_benchmark`、`run_benchmark`、`get_output_paths`、`verify_output_paths`、`export_report`、`print_report`、`main`
- 類別：`ExtendedResourceMonitor`
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_full_result`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`、`benchmarks.benchmark_zero_copy`
- 被依賴模組：`tests.test_R01_cache_warmup`、`tests.test_R01_local_performance`
- 外部套件：`pandas`

#### `build_tasks`

尚未提供函式說明

#### `get_variant`

尚未提供函式說明

#### `report`

尚未提供函式說明

#### `verify_types`

尚未提供函式說明

#### `verify_summary_exact`

尚未提供函式說明

#### `create_verifier`

尚未提供函式說明

#### `verify_worker_profiles`

尚未提供函式說明

#### `warmup`

尚未提供函式說明

#### `run_round`

尚未提供函式說明

#### `summarize_sessions`

尚未提供函式說明

#### `reduction_percent`

尚未提供函式說明

#### `compare_variants`

尚未提供函式說明

#### `measure_pickle`

尚未提供函式說明

#### `measure_detail_access`

尚未提供函式說明

#### `benchmark_details`

尚未提供函式說明

#### `summarize_details`

尚未提供函式說明

#### `validate_benchmark`

尚未提供函式說明

#### `run_benchmark`

尚未提供函式說明

#### `get_output_paths`

尚未提供函式說明

#### `verify_output_paths`

尚未提供函式說明

#### `export_report`

尚未提供函式說明

#### `print_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### benchmarks.benchmark_persistent

Persistent worker benchmark for Backtest_v4.

- 路徑：`benchmarks/benchmark_persistent.py`
- 公開函式：`create_settings`、`create_tasks`、`validate_task_results`、`warmup_workers`、`run_warm_round`、`run_persistent_benchmark`、`export_persistent_report`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`benchmarks.benchmark_workers`
- 被依賴模組：`benchmarks.benchmark_batching`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_numerical_full_result`、`tests.test_multi_market`
- 外部套件：`pandas`

#### `create_settings`

尚未提供函式說明

#### `create_tasks`

尚未提供函式說明

#### `validate_task_results`

尚未提供函式說明

#### `warmup_workers`

尚未提供函式說明

#### `run_warm_round`

尚未提供函式說明

#### `run_persistent_benchmark`

尚未提供函式說明

#### `export_persistent_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### benchmarks.benchmark_workers

Backtest_v4 independent benchmark engine.

- 路徑：`benchmarks/benchmark_workers.py`
- 公開函式：`resolve_instrument_id`、`load_market_data`、`compare_results`、`compare_backend_results`、`compare_output_modes`、`run_single_benchmark`、`run_benchmark_suite`、`summarize_records`、`export_report`、`main`
- 類別：`ResourceMonitor`
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_profiler`、`backend.backtest.backtest_runner`、`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.performance_analysis`、`backend.computing.backend_registry`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`backend.market.yfinance_backtest`、`backend.strategies.strategy_registry`、`frontend.pages.backtest_page`
- 被依賴模組：`benchmarks.benchmark_batching`、`benchmarks.benchmark_multi_market`、`benchmarks.benchmark_multithreading`、`benchmarks.benchmark_numerical_full_result`、`benchmarks.benchmark_persistent`、`frontend.pages.benchmark_page`、`tests.test_backtest_task_plan`、`tests.test_factor_cache`、`tests.test_multi_market`、`tests.test_multithreading`、`tests.test_numerical_full_result`、`tests.test_numerical_jit`、`tests.test_prepared_market`、`tests.test_zero_copy`
- 外部套件：`pandas`、`psutil`

#### `resolve_instrument_id`

尚未提供函式說明

#### `load_market_data`

尚未提供函式說明

#### `start`

尚未提供函式說明

#### `stop`

尚未提供函式說明

#### `report`

尚未提供函式說明

#### `compare_results`

尚未提供函式說明

#### `compare_backend_results`

尚未提供函式說明

#### `compare_output_modes`

尚未提供函式說明

#### `run_single_benchmark`

尚未提供函式說明

#### `run_benchmark_suite`

尚未提供函式說明

#### `summarize_records`

尚未提供函式說明

#### `export_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### benchmarks.benchmark_zero_copy

Zero-copy performance benchmark for Backtest_v4.

- 路徑：`benchmarks/benchmark_zero_copy.py`
- 公開函式：`validate_zero_copy`、`warmup`、`run_round`、`extend_summary`、`validate_benchmark`、`run_benchmark`、`export_report`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`benchmarks.benchmark_multithreading`
- 被依賴模組：`benchmarks.benchmark_numerical_full_result`
- 外部套件：`pandas`

#### `validate_zero_copy`

尚未提供函式說明

#### `warmup`

尚未提供函式說明

#### `run_round`

尚未提供函式說明

#### `extend_summary`

尚未提供函式說明

#### `validate_benchmark`

尚未提供函式說明

#### `run_benchmark`

尚未提供函式說明

#### `export_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### development

Development-only tooling for Backtest_v4.

- 路徑：`development/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### development.debug

尚未提供模組說明

- 路徑：`development/debug/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### development.debug.console

尚未提供模組說明

- 路徑：`development/debug/console.py`
- 公開函式：`run`
- 類別：無
- 依賴模組：`development.debug.discovery`、`development.debug.executor`
- 被依賴模組：`launchers.dev`
- 外部套件：無

#### `run`

尚未提供函式說明

### development.debug.discovery

尚未提供模組說明

- 路徑：`development/debug/discovery.py`
- 公開函式：`discover_functions`
- 類別：無
- 依賴模組：無
- 被依賴模組：`development.debug.console`、`development.gui.app`
- 外部套件：無

#### `discover_functions`

尚未提供函式說明

### development.debug.executor

Shared execution services for the terminal and Tkinter DevTool UIs.

- 路徑：`development/debug/executor.py`
- 公開函式：`convert_value`、`build_arguments`、`execute_with_arguments`、`load_commands`、`parse_commands`、`execute_commands`、`execute`
- 類別：`ExecutionResult`
- 依賴模組：無
- 被依賴模組：`development.debug.console`、`development.gui.app`
- 外部套件：無

#### `convert_value`

Convert a UI/JSON value using a function parameter annotation.

#### `build_arguments`

Validate and convert dynamically supplied function arguments.

#### `execute_with_arguments`

Execute one function without interacting with a UI.

#### `load_commands`

Load a JSON command list.

#### `parse_commands`

Validate and normalize a JSON command payload.

#### `execute_commands`

Execute JSON commands sequentially, preserving ``$last`` semantics.

#### `execute`

Preserve the original interactive terminal execution interface.

### development.gui

Tkinter user interface for the Backtest_v4 development tools.

- 路徑：`development/gui/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：`development.gui.app`
- 被依賴模組：`launchers.dev`
- 外部套件：無

### development.gui.__main__

Standalone launcher for ``python -m development.gui``.

- 路徑：`development/gui/__main__.py`
- 公開函式：無
- 類別：無
- 依賴模組：`development.gui.app`
- 被依賴模組：無
- 外部套件：無

### development.gui.app

Lightweight Tkinter front end for the existing DevTool services.

- 路徑：`development/gui/app.py`
- 公開函式：`launch`
- 類別：`DevToolApp`
- 依賴模組：`development.debug.discovery`、`development.debug.executor`
- 被依賴模組：`development.gui`、`development.gui.__main__`
- 外部套件：無

#### `execute_selected`

尚未提供函式說明

#### `import_json`

尚未提供函式說明

#### `execute_json_input`

Parse and execute commands entered in the JSON editor.

#### `search_results`

尚未提供函式說明

#### `clear_result`

尚未提供函式說明

#### `copy_result`

Copy the current result or error text to the system clipboard.

#### `copy_history`

Copy the complete execution history to the system clipboard.

#### `close`

尚未提供函式說明

#### `launch`

Create and run the GUI event loop.

### development.interfaces

尚未提供模組說明

- 路徑：`development/interfaces/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### development.interfaces.gui

尚未提供模組說明

- 路徑：`development/interfaces/gui.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### development.management.architecture_manager

Architecture Manager

根據 dependencies.json 自動生成 ARCHITECTURE.md。

本模組僅負責架構文件生成，
不負責依賴掃描，也不修改正式功能模組。

- 路徑：`development/management/architecture_manager.py`
- 公開函式：`load_dependencies`、`generate_architecture`、`main`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `load_dependencies`

讀取依賴分析結果。

#### `generate_architecture`

生成系統架構文件。

#### `main`

Architecture Manager 命令列入口。

### development.management.dependency_manager

尚未提供模組說明

- 路徑：`development/management/dependency_manager.py`
- 公開函式：`scan_files`、`module_name`、`expression`、`analyze_parameters`、`analyze_calls`、`analyze_function`、`analyze_imports`、`analyze_file`、`resolve_import`、`analyze_dependencies`、`analyze_function_dependencies`、`detect_cycles`、`export_report`、`export_external_report`、`main`
- 類別：`CallVisitor`
- 依賴模組：`development.management.external_dependency_scanner`
- 被依賴模組：無
- 外部套件：無

#### `scan_files`

尚未提供函式說明

#### `module_name`

尚未提供函式說明

#### `expression`

尚未提供函式說明

#### `analyze_parameters`

尚未提供函式說明

#### `visit_Call`

尚未提供函式說明

#### `visit_FunctionDef`

尚未提供函式說明

#### `visit_AsyncFunctionDef`

尚未提供函式說明

#### `visit_ClassDef`

尚未提供函式說明

#### `visit_Lambda`

尚未提供函式說明

#### `analyze_calls`

尚未提供函式說明

#### `analyze_function`

尚未提供函式說明

#### `analyze_imports`

尚未提供函式說明

#### `analyze_file`

尚未提供函式說明

#### `resolve_import`

尚未提供函式說明

#### `analyze_dependencies`

尚未提供函式說明

#### `analyze_function_dependencies`

尚未提供函式說明

#### `detect_cycles`

尚未提供函式說明

#### `export_report`

尚未提供函式說明

#### `export_external_report`

尚未提供函式說明

#### `main`

尚未提供函式說明

### development.management.environment

Development-tool environment validation and dependency management.

- 路徑：`development/management/environment.py`
- 公開函式：`read_requirements`、`check_requirements`、`generate_requirements`、`check_environment`、`check_tkinter`、`ensure_environment`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `read_requirements`

Read distribution names and version specifiers from requirements.txt.

#### `check_requirements`

Check each declared distribution and its importable module.

#### `generate_requirements`

Explicitly regenerate a pinned requirements file from installed distributions.

#### `check_environment`

Return interpreter, dependency, and package validation details.

#### `check_tkinter`

Validate that Tkinter can create and destroy a GUI root window.

#### `ensure_environment`

Validate the environment, relaunch once when a project venv exists.

### development.management.external_dependency_scanner

External Dependency Scanner

利用 AST 掃描專案的外部函式庫依賴。

不執行被掃描的程式碼。
不安裝或更新外部函式庫。

- 路徑：`development/management/external_dependency_scanner.py`
- 公開函式：`scan_external_dependencies`、`get_scanner_info`
- 類別：`ExternalDependencyVisitor`
- 依賴模組：無
- 被依賴模組：`development.management.dependency_manager`
- 外部套件：無

#### `classify`

尚未提供函式說明

#### `record_import`

尚未提供函式說明

#### `visit_Import`

尚未提供函式說明

#### `visit_ImportFrom`

尚未提供函式說明

#### `resolve`

尚未提供函式說明

#### `bind_target`

尚未提供函式說明

#### `visit_Assign`

尚未提供函式說明

#### `visit_AnnAssign`

尚未提供函式說明

#### `visit_FunctionDef`

尚未提供函式說明

#### `visit_Call`

尚未提供函式說明

#### `scan_external_dependencies`

掃描專案外部函式庫依賴。

#### `get_scanner_info`

取得外部依賴掃描器資訊。

### development.management.git_tools.source_reader

Read tracked source files, exact symbols, literal matches and Git differences.

- 路徑：`development/management/git_tools/source_reader.py`
- 公開函式：`git`、`decode`、`revision`、`tracked`、`read_source`、`extract_symbol`、`bundle`、`main`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `git`

尚未提供函式說明

#### `decode`

尚未提供函式說明

#### `revision`

尚未提供函式說明

#### `tracked`

尚未提供函式說明

#### `read_source`

尚未提供函式說明

#### `extract_symbol`

尚未提供函式說明

#### `bundle`

尚未提供函式說明

#### `main`

尚未提供函式說明

### development.management.git_tools.update_manager

Local, fail-closed Git patch workflow for Backtest_v4. Run only trusted packages.

- 路徑：`development/management/git_tools/update_manager.py`
- 公開函式：`git`、`head`、`clean`、`paths`、`changed`、`untracked`、`read_package`、`apply_patch`、`run_tests`、`append_note`、`sync_index`、`patch_paths`、`check_conflicts`、`unrelated_state`、`rollback`、`execute`、`main`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `git`

尚未提供函式說明

#### `head`

尚未提供函式說明

#### `clean`

尚未提供函式說明

#### `paths`

尚未提供函式說明

#### `changed`

尚未提供函式說明

#### `untracked`

尚未提供函式說明

#### `read_package`

尚未提供函式說明

#### `apply_patch`

尚未提供函式說明

#### `run_tests`

尚未提供函式說明

#### `append_note`

尚未提供函式說明

#### `sync_index`

尚未提供函式說明

#### `patch_paths`

尚未提供函式說明

#### `check_conflicts`

尚未提供函式說明

#### `unrelated_state`

尚未提供函式說明

#### `rollback`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `main`

尚未提供函式說明

### development.management.logger

尚未提供模組說明

- 路徑：`development/management/logger.py`
- 公開函式：`initialize_logger`、`shutdown_logger`
- 類別：無
- 依賴模組：無
- 被依賴模組：`launchers.dev`
- 外部套件：無

#### `initialize_logger`

尚未提供函式說明

#### `shutdown_logger`

尚未提供函式說明

### development.management.package_manager

Package Manager

負責外部函式庫的版本、授權、依賴與環境管理。

不負責：
    1. 市場資料處理。
    2. 正式回測運算。
    3. 原始碼依賴掃描。
    4. 未經確認的套件更新。

- 路徑：`development/management/package_manager.py`
- 公開函式：`get_environment_info`、`list_packages`、`get_package_info`、`check_packages`、`check_conflicts`、`check_updates`、`analyze_update_impact`、`backup_requirements`、`create_test_environment`、`install_packages`、`check_environment`、`restore_environment`、`get_package_manager_info`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `get_environment_info`

取得目前 Python 執行環境。

#### `list_packages`

列出目前環境已安裝的外部套件。

#### `get_package_info`

取得指定套件的版本、授權及依賴資訊。

#### `check_packages`

檢查指定套件是否已安裝。

#### `check_conflicts`

使用 pip check 檢查套件依賴。

#### `check_updates`

查詢存在新版本的套件。

此功能需要網路連線，但不會安裝或更新套件。

#### `analyze_update_impact`

查詢更新指定套件可能直接影響的檔案及 API。

#### `backup_requirements`

備份目前套件版本及 Python 環境資訊。

不修改目前已安裝的套件。

#### `create_test_environment`

建立獨立套件測試環境。

#### `install_packages`

在指定測試環境安裝固定版本套件。

#### `check_environment`

檢查指定測試環境的套件依賴衝突。

#### `restore_environment`

依據版本備份建立新的獨立環境。

不覆蓋現有虛擬環境。

#### `get_package_manager_info`

取得 Package Manager 功能資訊。

### development.management.self_checker

Self Checker

負責專案基礎自檢，不執行正式運算模組。

- 路徑：`development/management/self_checker.py`
- 公開函式：`check_syntax`、`check_environment`、`check_package_conflicts`、`run_self_check`、`get_self_checker_info`、`main`
- 類別：無
- 依賴模組：無
- 被依賴模組：`development.management.self_checker_gui`
- 外部套件：無

#### `check_syntax`

檢查指定檔案、目錄或整個專案的 Python 語法。

#### `check_environment`

確認目前 Python 執行環境。

#### `check_package_conflicts`

檢查已安裝套件的相依性衝突。

#### `run_self_check`

執行基礎自檢。

#### `get_self_checker_info`

取得 Self Checker 資訊。

#### `main`

尚未提供函式說明

### development.management.self_checker_gui

Self Checker GUI

提供基礎自檢工具的圖形操作介面。

- 路徑：`development/management/self_checker_gui.py`
- 公開函式：`main`
- 類別：`SelfCheckerGUI`
- 依賴模組：`development.management.self_checker`
- 被依賴模組：無
- 外部套件：無

#### `main`

尚未提供函式說明

### development.management.test_manager

Test Manager

負責測試探索、執行、結果驗證及統計。
使用 Python 內建的 unittest。

- 路徑：`development/management/test_manager.py`
- 公開函式：`discover_tests`、`run_tests`、`get_test_manager_info`、`main`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `discover_tests`

自動探索測試項目。

#### `run_tests`

執行全部或指定測試。

#### `get_test_manager_info`

取得 Test Manager 資訊。

#### `main`

尚未提供函式說明

### frontend

尚未提供模組說明

- 路徑：`frontend/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### frontend.app

Backtest_v4 native desktop GUI.

Version: 1.2.0

PySide6 / Qt Widgets.
No browser, HTTP server, or web frontend.

Initial functional pages:
- Global and environment configuration
- Local workspace and file management

- 路徑：`frontend/app.py`
- 公開函式：`main`
- 類別：`DesktopWindow`
- 依賴模組：`backend.settings.app_settings`、`frontend.components.research_views`、`frontend.components.result_export_dialog`、`frontend.components.ui_common`、`frontend.pages.advanced_analysis_page`、`frontend.pages.backtest_page`、`frontend.pages.indicator_research_page`、`frontend.pages.market_data_page`、`frontend.pages.settings_editor`、`frontend.pages.stock_research_page`、`frontend.pages.task_queue_page`
- 被依賴模組：`launchers.start_gui`、`workspace.d0_tests.test_d0_gui`
- 外部套件：`PySide6`

#### `closeEvent`

尚未提供函式說明

#### `refresh`

尚未提供函式說明

#### `main`

尚未提供函式說明

### frontend.charts

尚未提供模組說明

- 路徑：`frontend/charts/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### frontend.charts.equity_chart

Lazy interactive strategy / holding equity and drawdown chart.

- 路徑：`frontend/charts/equity_chart.py`
- 公開函式：無
- 類別：`EquityChart`
- 依賴模組：`backend.backtest.benchmark_analysis`、`backend.research.result_series`、`frontend.charts.interactive_canvas`、`frontend.charts.result_lightweight`、`frontend.components.result_format`
- 被依賴模組：`frontend.pages.backtest_page`
- 外部套件：`PySide6`、`matplotlib`、`pandas`

#### `set_equity`

尚未提供函式說明

#### `clear_chart`

尚未提供函式說明

#### `invalidate`

尚未提供函式說明

#### `showEvent`

尚未提供函式說明

### frontend.charts.indicator_chart

Display saved indicator series lazily, with no signal recalculation.

- 路徑：`frontend/charts/indicator_chart.py`
- 公開函式：無
- 類別：`IndicatorChart`
- 依賴模組：`backend.backtest.indicator_snapshot`、`frontend.charts.interactive_canvas`、`frontend.charts.result_lightweight`、`frontend.components.result_format`
- 被依賴模組：`frontend.pages.backtest_page`
- 外部套件：`PySide6`、`matplotlib`、`pandas`

#### `set_data`

尚未提供函式說明

#### `showEvent`

尚未提供函式說明

### frontend.charts.interactive_canvas

Shared Matplotlib canvas with cursor zoom, drag pan, box zoom and blitted hover.

- 路徑：`frontend/charts/interactive_canvas.py`
- 公開函式：無
- 類別：`InteractiveCanvas`
- 依賴模組：無
- 被依賴模組：`frontend.charts.equity_chart`、`frontend.charts.indicator_chart`、`frontend.charts.performance_charts`、`frontend.components.research_views`、`frontend.pages.advanced_analysis_page`
- 外部套件：`matplotlib`、`numpy`

#### `reset_interaction`

尚未提供函式說明

### frontend.charts.lightweight_chart

Calendar-validated market chart for completed backtests.

- 路徑：`frontend/charts/lightweight_chart.py`
- 公開函式：無
- 類別：`MarketChart`
- 依賴模組：`frontend.components.ui_common`
- 被依賴模組：`frontend.pages.backtest_page`
- 外部套件：`PySide6`、`lightweight_charts`、`pandas`

#### `clear_chart`

Reset chart state without discarding its Qt widget.

#### `refresh_view`

Apply the selected view after the tab becomes visible.

#### `showEvent`

尚未提供函式說明

#### `set_market`

尚未提供函式說明

### frontend.charts.performance_charts

Lazy single-result performance charts; no calculation until shown.

- 路徑：`frontend/charts/performance_charts.py`
- 公開函式：無
- 類別：`PerformanceCharts`
- 依賴模組：`backend.backtest.benchmark_analysis`、`backend.research.result_series`、`frontend.charts.interactive_canvas`、`frontend.charts.result_lightweight`、`frontend.components.result_format`
- 被依賴模組：`frontend.pages.backtest_page`
- 外部套件：`PySide6`、`matplotlib`、`numpy`、`pandas`

#### `set_result`

尚未提供函式說明

#### `invalidate`

尚未提供函式說明

#### `showEvent`

尚未提供函式說明

#### `draw_if_visible`

尚未提供函式說明

### frontend.charts.result_lightweight

Lightweight result series owned by the JS chart, not stale wrapper objects.

- 路徑：`frontend/charts/result_lightweight.py`
- 公開函式：無
- 類別：`ResultLightweight`
- 依賴模組：`frontend.components.result_format`
- 被依賴模組：`frontend.charts.equity_chart`、`frontend.charts.indicator_chart`、`frontend.charts.performance_charts`
- 外部套件：`PySide6`、`lightweight_charts`、`numpy`、`pandas`

#### `fit`

尚未提供函式說明

#### `set_frames`

尚未提供函式說明

### frontend.components

尚未提供模組說明

- 路徑：`frontend/components/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### frontend.components.environment_manager

Manage saved ENV templates separately from immutable queued snapshots.

- 路徑：`frontend/components/environment_manager.py`
- 公開函式：無
- 類別：`EnvironmentManager`
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.environment_operations`、`backend.research.result_labels`
- 被依賴模組：`frontend.pages.backtest_page`
- 外部套件：`PySide6`

#### `run`

尚未提供函式說明

#### `refresh`

尚未提供函式說明

#### `filter`

尚未提供函式說明

#### `paths`

尚未提供函式說明

#### `protected`

尚未提供函式說明

#### `destination`

尚未提供函式說明

#### `confirm`

尚未提供函式說明

#### `save_current`

尚未提供函式說明

#### `load_current`

尚未提供函式說明

#### `enqueue`

尚未提供函式說明

#### `copy`

尚未提供函式說明

#### `rename`

尚未提供函式說明

#### `tag`

尚未提供函式說明

#### `remove`

尚未提供函式說明

#### `import_files`

尚未提供函式說明

#### `export_files`

尚未提供函式說明

#### `compare`

尚未提供函式說明

#### `batch_edit`

尚未提供函式說明

### frontend.components.research_views

Historical results and parameter composition views.

- 路徑：`frontend/components/research_views.py`
- 公開函式：`read_results`、`choose_files`、`choose_directory`、`parameter_columns`、`parameter_colors`、`choose_fixed_parameters`
- 類別：`FrameModel`、`HistoricalResultsPage`、`BatchComparisonDialog`、`CompositionView`、`LayerHeatmapView`
- 依賴模組：`backend.research.batch_duckdb`、`backend.research.batch_research_result`、`backend.research.result_labels`、`frontend.charts.interactive_canvas`、`frontend.components.result_format`
- 被依賴模組：`frontend.app`、`frontend.pages.advanced_analysis_page`、`frontend.pages.backtest_page`
- 外部套件：`PySide6`、`duckdb`、`matplotlib`、`numpy`、`pandas`

#### `read_results`

尚未提供函式說明

#### `choose_files`

尚未提供函式說明

#### `choose_directory`

尚未提供函式說明

#### `parameter_columns`

尚未提供函式說明

#### `parameter_colors`

尚未提供函式說明

#### `set_frame`

尚未提供函式說明

#### `rowCount`

尚未提供函式說明

#### `columnCount`

尚未提供函式說明

#### `data`

尚未提供函式說明

#### `headerData`

尚未提供函式說明

#### `load_files`

尚未提供函式說明

#### `load_folder`

尚未提供函式說明

#### `load_paths`

尚未提供函式說明

#### `set_data`

尚未提供函式說明

#### `refresh_filter`

尚未提供函式說明

#### `change_page`

尚未提供函式說明

#### `render_page`

尚未提供函式說明

#### `open_detail`

尚未提供函式說明

#### `compare_batches`

尚未提供函式說明

#### `clear`

尚未提供函式說明

#### `transfer`

尚未提供函式說明

#### `refresh`

尚未提供函式說明

#### `resize_view`

尚未提供函式說明

#### `render`

尚未提供函式說明

#### `click`

尚未提供函式說明

#### `hover`

尚未提供函式說明

#### `render`

尚未提供函式說明

#### `choose_fixed_parameters`

尚未提供函式說明

### frontend.components.result_export_dialog

Selective result export dialog, sharing result-series definitions with charts.

- 路徑：`frontend/components/result_export_dialog.py`
- 公開函式：無
- 類別：`ResultExportDialog`
- 依賴模組：`backend.backtest.benchmark_analysis`、`backend.research.batch_duckdb`、`backend.research.batch_research_result`、`backend.research.result_xlsx`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`、`pandas`

#### `export`

尚未提供函式說明

### frontend.components.result_format

Presentation only: preserve underlying sortable numeric values.

- 路徑：`frontend/components/result_format.py`
- 公開函式：`format_metric`
- 類別：`WrappingLabel`
- 依賴模組：`backend.research.result_labels`
- 被依賴模組：`frontend.charts.equity_chart`、`frontend.charts.indicator_chart`、`frontend.charts.performance_charts`、`frontend.charts.result_lightweight`、`frontend.components.research_views`、`frontend.pages.advanced_analysis_page`、`frontend.pages.backtest_page`
- 外部套件：`PySide6`

#### `format_metric`

尚未提供函式說明

### frontend.components.ui_common

Shared presentation-only helpers; no backtest or settings logic.

- 路徑：`frontend/components/ui_common.py`
- 公開函式：`compact`、`install_wheel_guard`、`sort_key`、`ordered_rows`、`make_item`、`signed_color`、`color_item`、`color_label`、`show_error`
- 類別：`WheelGuard`、`TriStateTable`
- 依賴模組：無
- 被依賴模組：`frontend.app`、`frontend.charts.lightweight_chart`、`frontend.pages.backtest_page`、`frontend.pages.benchmark_page`、`frontend.pages.indicator_research_page`、`frontend.pages.settings_editor`、`frontend.pages.stock_research_page`、`workspace.d0_tests.test_d0_gui`
- 外部套件：`PySide6`

#### `compact`

尚未提供函式說明

#### `eventFilter`

尚未提供函式說明

#### `install_wheel_guard`

尚未提供函式說明

#### `sort_key`

尚未提供函式說明

#### `ordered_rows`

Rows are (original index, sequence of sort keys). Stable ties/missing last.

#### `make_item`

尚未提供函式說明

#### `signed_color`

尚未提供函式說明

#### `color_item`

尚未提供函式說明

#### `color_label`

尚未提供函式說明

#### `capture_order`

尚未提供函式說明

#### `cycle_sort`

尚未提供函式說明

#### `show_error`

Keep diagnostic detail available without dumping traceback in main dialog.

### frontend.pages

尚未提供模組說明

- 路徑：`frontend/pages/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### frontend.pages.advanced_analysis_page

Unified exploratory analysis and chronological studies (P08).

- 路徑：`frontend/pages/advanced_analysis_page.py`
- 公開函式：`label`、`combo`、`reset_combo`、`spin`、`date_field`、`text_date`、`multiselect`
- 類別：`AnalysisModel`、`AdvancedAnalysisPage`
- 依賴模組：`backend.backtest.backtest_environment`、`backend.research.advanced_statistics`、`backend.research.batch_duckdb`、`backend.research.batch_research_result`、`frontend.charts.interactive_canvas`、`frontend.components.research_views`、`frontend.components.result_format`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`、`matplotlib`、`numpy`、`pandas`

#### `label`

尚未提供函式說明

#### `combo`

尚未提供函式說明

#### `reset_combo`

尚未提供函式說明

#### `spin`

尚未提供函式說明

#### `date_field`

尚未提供函式說明

#### `text_date`

尚未提供函式說明

#### `multiselect`

None means all; an empty checked selection means no matching data.

#### `data`

尚未提供函式說明

#### `load_results`

尚未提供函式說明

#### `load_folder`

尚未提供函式說明

#### `append_results`

尚未提供函式說明

#### `load_paths`

尚未提供函式說明

#### `clear_results`

尚未提供函式說明

#### `set_results`

尚未提供函式說明

#### `draw`

尚未提供函式說明

#### `refresh_study_results`

尚未提供函式說明

#### `save_table`

尚未提供函式說明

#### `save_figure`

尚未提供函式說明

### frontend.pages.backtest_page

Backtest_v4 desktop backtest page.

Version: 1.0.0
Uses the existing BacktestRunner and AppSettings.
No web services or market-data assumptions.

- 路徑：`frontend/pages/backtest_page.py`
- 公開函式：`parameter_combinations`、`load_ioc_sqlite_bars`、`audit_csv_daily_bars`
- 類別：`MarketMissingConfirmation`、`BacktestWorker`、`BacktestPage`
- 依賴模組：`backend.backtest.backtest_batch_executor`、`backend.backtest.backtest_environment`、`backend.backtest.backtest_market_adapter`、`backend.backtest.backtest_runner`、`backend.backtest.backtest_task`、`backend.backtest.backtest_task_plan`、`backend.backtest.benchmark_analysis`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.performance_analysis`、`backend.backtest.position_management`、`backend.computing.backend_registry`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`backend.market.calendar_providers.exchange_provider`、`backend.market.yfinance_backtest`、`backend.research.batch_duckdb`、`backend.research.batch_research_result`、`backend.research.indicator_research`、`backend.research.result_filter`、`backend.settings.app_settings`、`backend.storage.market_database`、`backend.strategies.strategy_registry`、`frontend.charts.equity_chart`、`frontend.charts.indicator_chart`、`frontend.charts.lightweight_chart`、`frontend.charts.performance_charts`、`frontend.components.environment_manager`、`frontend.components.research_views`、`frontend.components.result_format`、`frontend.components.ui_common`
- 被依賴模組：`benchmarks.benchmark_workers`、`frontend.app`、`frontend.pages.indicator_research_page`、`frontend.pages.stock_research_page`、`tests.test_r8_yfinance`
- 外部套件：`PySide6`、`pandas`

#### `parameter_combinations`

Expand and validate parameters with the existing task planner.

#### `confirm`

尚未提供函式說明

#### `load_ioc_sqlite_bars`

Load daily SQLite bars with calendar-validated availability.

#### `audit_csv_daily_bars`

尚未提供函式說明

#### `run`

尚未提供函式說明

#### `attach_task_queue`

尚未提供函式說明

#### `restore_result_environment`

尚未提供函式說明

#### `load_saved_rows`

尚未提供函式說明

#### `open_saved_result`

尚未提供函式說明

#### `closeEvent`

尚未提供函式說明

### frontend.pages.benchmark_page

Independent benchmark GUI.

- 路徑：`frontend/pages/benchmark_page.py`
- 公開函式：無
- 類別：`BenchmarkThread`、`BenchmarkWindow`
- 依賴模組：`backend.backtest.backtest_environment`、`benchmarks.benchmark_workers`、`frontend.components.ui_common`
- 被依賴模組：`launchers.start_benchmark`
- 外部套件：`PySide6`、`matplotlib`

#### `request_stop`

尚未提供函式說明

#### `run`

尚未提供函式說明

#### `closeEvent`

尚未提供函式說明

### frontend.pages.indicator_research_page

尚未提供模組說明

- 路徑：`frontend/pages/indicator_research_page.py`
- 公開函式：無
- 類別：`IndicatorResearchWorker`、`IndicatorResearchPage`
- 依賴模組：`backend.market.date_range_rules`、`backend.research.indicator_research`、`backend.research.market_data_export`、`frontend.components.ui_common`、`frontend.pages.backtest_page`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`

#### `run`

尚未提供函式說明

### frontend.pages.market_data_page

Stored market data export page.

- 路徑：`frontend/pages/market_data_page.py`
- 公開函式：無
- 類別：`MarketDataPage`
- 依賴模組：`backend.storage.market_database`、`backend.storage.market_excel_export`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`

#### `refresh_databases`

尚未提供函式說明

#### `refresh_batches`

尚未提供函式說明

#### `export`

尚未提供函式說明

### frontend.pages.settings_editor

Backtest_v4 graphical and JSON settings editor.

Version: 1.1.0
Desktop-only PySide6 widget.

Global mode edits the global configuration.
Environment mode edits only explicit overrides.

- 路徑：`frontend/pages/settings_editor.py`
- 公開函式：無
- 類別：`SettingsEditor`
- 依賴模組：`backend.settings.app_settings`、`frontend.components.ui_common`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`

#### `save`

尚未提供函式說明

#### `reload`

尚未提供函式說明

#### `select_environment`

尚未提供函式說明

#### `create_environment`

尚未提供函式說明

#### `clear_environment`

尚未提供函式說明

#### `import_json`

尚未提供函式說明

#### `export_json`

尚未提供函式說明

### frontend.pages.stock_research_page

尚未提供模組說明

- 路徑：`frontend/pages/stock_research_page.py`
- 公開函式：無
- 類別：`StockResearchWorker`、`StockResearchPage`
- 依賴模組：`backend.research.indicator_research`、`backend.research.stock_research`、`frontend.components.ui_common`、`frontend.pages.backtest_page`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`、`pandas`

#### `run`

尚未提供函式說明

### frontend.pages.task_queue_page

Sequential environment-file execution.

- 路徑：`frontend/pages/task_queue_page.py`
- 公開函式：無
- 類別：`TaskQueuePage`
- 依賴模組：`backend.backtest.backtest_environment`、`backend.research.advanced_statistics`
- 被依賴模組：`frontend.app`
- 外部套件：`PySide6`、`pandas`

#### `add_paths`

尚未提供函式說明

#### `add_current`

尚未提供函式說明

#### `add_study`

Append immutable snapshots; OOS is dependent on its IS result.

#### `study_entries`

尚未提供函式說明

#### `study_metadata`

尚未提供函式說明

#### `start`

尚未提供函式說明

#### `stop`

尚未提供函式說明

#### `on_progress`

尚未提供函式說明

#### `on_finished`

尚未提供函式說明

### launchers

Backtest_v4 application launchers.

- 路徑：`launchers/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### launchers.dev

Development-mode entry point for Backtest_v4.

- 路徑：`launchers/dev.py`
- 公開函式：`main`
- 類別：無
- 依賴模組：`development.debug.console`、`development.gui`、`development.management.logger`
- 被依賴模組：無
- 外部套件：無

#### `main`

Start the terminal console or Tkinter GUI with function tracing.

### launchers.dev_GUI

尚未提供模組說明

- 路徑：`launchers/dev_GUI.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### launchers.main

Backtest_v4 reserved application entry point.

- 路徑：`launchers/main.py`
- 公開函式：`main`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

#### `main`

Return successfully; launchers.start_gui starts the desktop GUI.

### launchers.start_benchmark

尚未提供模組說明

- 路徑：`launchers/start_benchmark.py`
- 公開函式：`main`
- 類別：無
- 依賴模組：`frontend.pages.benchmark_page`
- 被依賴模組：無
- 外部套件：`PySide6`

#### `main`

尚未提供函式說明

### launchers.start_gui

Backtest_v4 - Official GUI entry point.

Version: 1.0.0
    
Run this file directly from VS Code using Ctrl+F5 or F5.

- 路徑：`launchers/start_gui.py`
- 公開函式：無
- 類別：無
- 依賴模組：`frontend.app`
- 被依賴模組：無
- 外部套件：無

### tests

尚未提供模組說明

- 路徑：`tests/__init__.py`
- 公開函式：無
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：無

### tests._temp_computing_test

尚未提供模組說明

- 路徑：`tests/_temp_computing_test.py`
- 公開函式：`check`、`expect_error`、`create_engine`、`main`
- 類別：無
- 依賴模組：`backend.computing.computing_engine`、`backend.computing.computing_profile`
- 被依賴模組：無
- 外部套件：無

#### `check`

尚未提供函式說明

#### `expect_error`

尚未提供函式說明

#### `create_engine`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_R01_cache_warmup

R01-6.2 multiprocessing factor cache diagnostics.

- 路徑：`tests/test_R01_cache_warmup.py`
- 公開函式：`main`
- 類別：無
- 依賴模組：`benchmarks.benchmark_numerical_full_result`
- 被依賴模組：無
- 外部套件：無

#### `main`

尚未提供函式說明

### tests.test_R01_local_performance

B5-3.4 R01 local performance regression.

- 路徑：`tests/test_R01_local_performance.py`
- 公開函式：`validate`、`main`
- 類別：無
- 依賴模組：`benchmarks.benchmark_numerical_full_result`
- 被依賴模組：無
- 外部套件：`pandas`

#### `validate`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_backends

Backend contracts and dispatch regression tests.

- 路徑：`tests/test_backends.py`
- 公開函式：`make_registry`、`python_spec`
- 類別：`TestBackendInterface`、`TestBackendRegistry`、`TestBackendOperations`、`TestBackendCapabilities`、`TestBackendScheduling`、`TestBacktestBackendDispatch`
- 依賴模組：`backend.backtest.backtest_task`、`backend.computing.adaptive_scheduler`、`backend.computing.backend_interface`、`backend.computing.backend_registry`、`backend.computing.backends.numba_backend`、`backend.computing.backends.numpy_backend`、`backend.computing.backends.python_backend`、`backend.computing.computing_engine`、`backend.computing.computing_profile`
- 被依賴模組：無
- 外部套件：`numpy`

#### `make_registry`

尚未提供函式說明

#### `python_spec`

尚未提供函式說明

#### `test_abstract_interface`

尚未提供函式說明

#### `test_information_contract`

尚未提供函式說明

#### `test_empty_registry`

尚未提供函式說明

#### `test_registration`

尚未提供函式說明

#### `test_duplicate_registration`

尚未提供函式說明

#### `test_conflicting_registration`

尚未提供函式說明

#### `test_invalid_specification`

尚未提供函式說明

#### `test_unknown_backend`

尚未提供函式說明

#### `test_default_discovery`

尚未提供函式說明

#### `test_repeated_discovery`

尚未提供函式說明

#### `test_manifest_discovery`

尚未提供函式說明

#### `test_discovery_atomicity`

尚未提供函式說明

#### `test_lazy_loading_and_instances`

尚未提供函式說明

#### `test_metadata_mismatch`

尚未提供函式說明

#### `setUp`

尚未提供函式說明

#### `check_operation`

尚未提供函式說明

#### `test_sum`

尚未提供函式說明

#### `test_mean`

尚未提供函式說明

#### `test_dot`

尚未提供函式說明

#### `test_add`

尚未提供函式說明

#### `test_multiply`

尚未提供函式說明

#### `test_invalid_inputs`

尚未提供函式說明

#### `test_invalid_arguments`

尚未提供函式說明

#### `test_unsupported_operations`

尚未提供函式說明

#### `test_python_capabilities`

尚未提供函式說明

#### `test_numpy_capabilities`

尚未提供函式說明

#### `test_numba_capabilities`

尚未提供函式說明

#### `test_numba_unavailable`

尚未提供函式說明

#### `test_strategy_capability_dispatch`

尚未提供函式說明

#### `make_profile`

尚未提供函式說明

#### `test_scheduler_backend_selection`

尚未提供函式說明

#### `test_scheduler_unavailable_backend`

尚未提供函式說明

#### `test_scheduler_unsupported_operation`

尚未提供函式說明

#### `test_engine_explicit_backend`

尚未提供函式說明

#### `test_engine_no_automatic_fallback`

尚未提供函式說明

#### `setUp`

尚未提供函式說明

#### `dispatch`

尚未提供函式說明

#### `check_error`

尚未提供函式說明

#### `test_python_dispatch`

尚未提供函式說明

#### `test_numerical_dispatch`

尚未提供函式說明

#### `test_numpy_allowed_fallback`

尚未提供函式說明

#### `test_numpy_forbidden_fallback`

尚未提供函式說明

#### `test_numpy_non_prefix_history`

尚未提供函式說明

#### `test_numba_never_falls_back`

尚未提供函式說明

#### `test_unavailable_backend_rejected`

尚未提供函式說明

#### `test_invalid_backend_settings`

尚未提供函式說明

### tests.test_backtest_task_plan

Verify task planning and identified batch execution.

- 路徑：`tests/test_backtest_task_plan.py`
- 公開函式：`expect_error`、`make_test_markets`、`strategy_entries`、`create_plan`、`test_generator`、`test_environment`、`create_reference`、`verify_execution`、`test_sequential`、`test_process_pool`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_batch_executor`、`backend.backtest.backtest_environment_v2`、`backend.backtest.backtest_task`、`backend.backtest.backtest_task_plan`、`backend.computing.computing_profile`、`benchmarks.benchmark_workers`
- 被依賴模組：`tests.test_factor_cache`、`tests.test_multithreading`、`tests.test_numerical_full_result`、`tests.test_zero_copy`
- 外部套件：`pandas`

#### `expect_error`

尚未提供函式說明

#### `make_test_markets`

尚未提供函式說明

#### `strategy_entries`

尚未提供函式說明

#### `create_plan`

尚未提供函式說明

#### `test_generator`

尚未提供函式說明

#### `test_environment`

尚未提供函式說明

#### `create_reference`

尚未提供函式說明

#### `verify_execution`

尚未提供函式說明

#### `test_sequential`

尚未提供函式說明

#### `test_process_pool`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_builtin_factors

尚未提供模組說明

- 路徑：`tests/test_builtin_factors.py`
- 公開函式：無
- 類別：`MockEnvironment`、`TestBuiltinFactors`
- 依賴模組：`backend.factors.factor_cache`、`backend.factors.factor_engine`、`backend.factors.factor_registry`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `get_history`

尚未提供函式說明

#### `setUp`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `test_discovery`

尚未提供函式說明

#### `test_sma`

尚未提供函式說明

#### `test_ema`

尚未提供函式說明

#### `test_regression_slope`

尚未提供函式說明

#### `test_insufficient_history`

尚未提供函式說明

#### `test_recursive_history`

尚未提供函式說明

#### `test_cache`

尚未提供函式說明

#### `test_prefix_invariance`

尚未提供函式說明

#### `test_invalid_parameters`

尚未提供函式說明

### tests.test_bv17_indicator_roundtrip

尚未提供模組說明

- 路徑：`tests/test_bv17_indicator_roundtrip.py`
- 公開函式：`test_snapshot`、`test_duckdb`
- 類別：無
- 依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.indicator_snapshot`、`backend.backtest.numerical.numerical_full_result`、`backend.research.batch_duckdb`、`backend.strategies.kd_strategy`、`backend.strategies.ma_strategy`、`backend.strategies.macd_strategy`、`backend.strategies.rsi_strategy`
- 被依賴模組：無
- 外部套件：`duckdb`、`numpy`、`pandas`

#### `test_snapshot`

尚未提供函式說明

#### `test_duckdb`

尚未提供函式說明

### tests.test_bv17_p06

P06 smoke tests. Database test exercises populated full-result details.

- 路徑：`tests/test_bv17_p06.py`
- 公開函式：`test_basic`、`test_database`
- 類別：無
- 依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.benchmark_analysis`、`backend.backtest.indicator_snapshot`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_portfolio`、`backend.backtest.position_management`、`backend.research.batch_duckdb`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `test_basic`

尚未提供函式說明

#### `test_database`

尚未提供函式說明

### tests.test_bv17_p08

P08 focused tests. GUI acceptance is separate.

- 路徑：`tests/test_bv17_p08.py`
- 公開函式：`sample`、`test_stats`、`test_periods_selection`、`test_segments`、`test_database`
- 類別：無
- 依賴模組：`backend.research.advanced_statistics`、`backend.research.batch_duckdb`
- 被依賴模組：無
- 外部套件：`duckdb`、`numpy`、`pandas`

#### `sample`

尚未提供函式說明

#### `test_stats`

尚未提供函式說明

#### `test_periods_selection`

尚未提供函式說明

#### `test_segments`

尚未提供函式說明

#### `test_database`

Run on the actual project environment (duckdb + full backend installed).

### tests.test_bv17_p09

P09 values, month boundaries, workbook readback, and metadata-only access.

- 路徑：`tests/test_bv17_p09.py`
- 公開函式：`test_series`、`test_xlsx`、`test_database_metadata`
- 類別：無
- 依賴模組：`backend.research.batch_duckdb`、`backend.research.result_series`、`backend.research.result_xlsx`
- 被依賴模組：無
- 外部套件：`duckdb`、`numpy`、`openpyxl`、`pandas`

#### `test_series`

尚未提供函式說明

#### `test_xlsx`

尚未提供函式說明

#### `test_database_metadata`

尚未提供函式說明

### tests.test_bv17_p09_repair

Focused regression tests: partial predicates, environment edits, numeric labels.

- 路徑：`tests/test_bv17_p09_repair.py`
- 公開函式：`test_parameters`、`test_environment`、`test_labels`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.environment_operations`、`backend.research.result_filter`、`backend.research.result_labels`、`backend.research.result_xlsx`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `test_parameters`

尚未提供函式說明

#### `test_environment`

尚未提供函式說明

#### `test_labels`

尚未提供函式說明

### tests.test_ex12_fast_values

尚未提供模組說明

- 路徑：`tests/test_ex12_fast_values.py`
- 公開函式：`record`
- 類別：`FastValuesTests`
- 依賴模組：`backend.research.indicator_research`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `record`

尚未提供函式說明

#### `test_environment_versions_and_languages`

尚未提供函式說明

#### `test_task_policy`

尚未提供函式說明

### tests.test_ex14_value2

尚未提供模組說明

- 路徑：`tests/test_ex14_value2.py`
- 公開函式：無
- 類別：`Value2Tests`
- 依賴模組：`backend.research.indicator_research`、`backend.research.xlsx_values`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `test_conversion_uses_private_copy_and_publishes_only_on_success`

尚未提供函式說明

#### `test_new_values_uses_same_converter`

尚未提供函式說明

#### `test_native_operation_order`

尚未提供函式說明

### tests.test_excel_header_localization

尚未提供模組說明

- 路徑：`tests/test_excel_header_localization.py`
- 公開函式：無
- 類別：`ExcelHeaderTests`
- 依賴模組：`backend.research.indicator_research`、`backend.settings.app_settings`、`backend.storage.market_excel_export`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `test_blank_gui_default`

尚未提供函式說明

#### `test_environment_empty_and_legacy`

尚未提供函式說明

#### `test_research_headers_and_windows`

尚未提供函式說明

#### `test_value_export`

尚未提供函式說明

#### `test_excel_options_and_persistence`

尚未提供函式說明

#### `test_three_languages_precision_and_fallback`

尚未提供函式說明

#### `test_market_export_headers`

尚未提供函式說明

### tests.test_factor_cache

Verify snapshot factor caching and result equivalence.

- 路徑：`tests/test_factor_cache.py`
- 公開函式：`expect_error`、`test_cache`、`test_snapshot_engine`、`test_indicator_equivalence`、`test_backtest_equivalence`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.factors.factor_cache`、`backend.strategies.strategy_registry`、`benchmarks.benchmark_workers`、`tests.test_backtest_task_plan`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `expect_error`

尚未提供函式說明

#### `test_cache`

尚未提供函式說明

#### `test_snapshot_engine`

尚未提供函式說明

#### `test_indicator_equivalence`

尚未提供函式說明

#### `test_backtest_equivalence`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_factor_engine_cache

尚未提供模組說明

- 路徑：`tests/test_factor_engine_cache.py`
- 公開函式：無
- 類別：`SampleFactor`、`MockEnvironment`、`TestFactorEngineCache`
- 依賴模組：`backend.factors.factor_cache`、`backend.factors.factor_engine`、`backend.factors.factor_interface`、`backend.factors.factor_registry`
- 被依賴模組：無
- 外部套件：`pandas`

#### `normalize_parameters`

尚未提供函式說明

#### `required_history`

尚未提供函式說明

#### `calculate`

尚未提供函式說明

#### `get_history`

尚未提供函式說明

#### `setUp`

尚未提供函式說明

#### `run_factor`

尚未提供函式說明

#### `test_cache_hit`

尚未提供函式說明

#### `test_accuracy`

尚未提供函式說明

#### `test_parameter_isolation`

尚未提供函式說明

#### `test_history_isolation`

尚未提供函式說明

#### `test_data_change`

尚未提供函式說明

#### `test_result_isolation`

尚未提供函式說明

#### `test_cache_disabled`

尚未提供函式說明

#### `test_cache_clear`

尚未提供函式說明

#### `test_statistics`

尚未提供函式說明

### tests.test_git_tools

Isolated Git integration tests; never modify the real project's work tree.

- 路徑：`tests/test_git_tools.py`
- 公開函式：無
- 類別：`GitToolsTest`
- 依賴模組：無
- 被依賴模組：無
- 外部套件：`source_reader`、`update_manager`

#### `setUp`

尚未提供函式說明

#### `git`

尚未提供函式說明

#### `write`

尚未提供函式說明

#### `package`

尚未提供函式說明

#### `test_check_no_changes_then_apply_commit`

尚未提供函式說明

#### `test_failed_test_rolls_back_new_and_modified_files`

尚未提供函式說明

#### `test_dirty_tree_refused`

尚未提供函式說明

#### `test_hash_mismatch_refused`

尚未提供函式說明

#### `test_sync_failure_restores_docs`

尚未提供函式說明

#### `test_untracked_test_output_retained`

尚未提供函式說明

#### `test_read_working_and_history`

尚未提供函式說明

#### `test_bundle_grep_and_diff`

尚未提供函式說明

### tests.test_kd_weekly

Weekly KD correctness and installed-backend acceptance (no network).

- 路徑：`tests/test_kd_weekly.py`
- 公開函式：`fixture`、`normalized`、`test_weekly`、`test_backends`、`test_weekly_cache`
- 類別：無
- 依賴模組：`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.strategies.kd_strategy`、`backend.strategies.kd_weekly_strategy`、`backend.strategies.strategy_registry`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `fixture`

尚未提供函式說明

#### `normalized`

尚未提供函式說明

#### `test_weekly`

尚未提供函式說明

#### `test_backends`

尚未提供函式說明

#### `test_weekly_cache`

尚未提供函式說明

### tests.test_market_data_export

Offline regression for raw market export, no Excel process or network.

- 路徑：`tests/test_market_data_export.py`
- 公開函式：`test_export`
- 類別：無
- 依賴模組：`backend.research.market_data_export`、`backend.settings.app_settings`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `test_export`

尚未提供函式說明

### tests.test_market_excel_export

尚未提供模組說明

- 路徑：`tests/test_market_excel_export.py`
- 公開函式：無
- 類別：`TestMarketExcelExport`
- 依賴模組：`backend.storage.market_excel_export`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `test_export`

尚未提供函式說明

### tests.test_multi_market

Multi-instrument worker verification.

- 路徑：`tests/test_multi_market.py`
- 公開函式：`expect_error`、`make_test_markets`、`test_manager`、`create_test_tasks`、`create_reference`、`test_local_worker`、`test_process_pool`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.backtest_task`、`backend.backtest.worker_market_manager`、`backend.computing.backend_registry`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`benchmarks.benchmark_persistent`、`benchmarks.benchmark_workers`
- 被依賴模組：`benchmarks.benchmark_multi_market`
- 外部套件：`pandas`

#### `expect_error`

尚未提供函式說明

#### `make_test_markets`

尚未提供函式說明

#### `test_manager`

尚未提供函式說明

#### `create_test_tasks`

尚未提供函式說明

#### `create_reference`

尚未提供函式說明

#### `test_local_worker`

尚未提供函式說明

#### `test_process_pool`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_multithreading

Multithreading correctness tests for Backtest_v4.

- 路徑：`tests/test_multithreading.py`
- 公開函式：`passed`、`run_parallel`、`test_worker_initialization`、`test_worker_isolation`、`test_profiler`、`test_shared_market`、`test_factor_cache_concurrency`、`test_single_flight`、`test_single_flight_exception`、`test_jit_initialization`、`test_backtest_equivalence`、`test_session_lifecycle`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_batch_executor`、`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_jit`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.worker_market_manager`、`backend.computing.backends.numpy_backend`、`backend.computing.computing_engine`、`backend.computing.computing_profile`、`backend.factors.factor_cache`、`benchmarks.benchmark_workers`、`tests.test_backtest_task_plan`
- 被依賴模組：`tests.test_zero_copy`
- 外部套件：`numpy`

#### `passed`

尚未提供函式說明

#### `run_parallel`

尚未提供函式說明

#### `test_worker_initialization`

尚未提供函式說明

#### `test_worker_isolation`

尚未提供函式說明

#### `test_profiler`

尚未提供函式說明

#### `test_shared_market`

尚未提供函式說明

#### `test_factor_cache_concurrency`

尚未提供函式說明

#### `test_single_flight`

尚未提供函式說明

#### `test_single_flight_exception`

尚未提供函式說明

#### `test_jit_initialization`

尚未提供函式說明

#### `test_backtest_equivalence`

尚未提供函式說明

#### `test_session_lifecycle`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_normal_market_regression

B5-3.4 R01 normal-market regression.

- 路徑：`tests/test_normal_market_regression.py`
- 公開函式：`close`、`counts`、`order_signature`、`fill_signature`、`compare_full`、`legacy_metrics`、`compare_metrics`、`compare_trade_stats`、`compare_numerical_modes`、`run_legacy`、`timed`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.numerical.numerical_result_adapter`、`backend.backtest.performance_analysis`、`tests.test_numerical_jit`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `close`

尚未提供函式說明

#### `counts`

尚未提供函式說明

#### `order_signature`

尚未提供函式說明

#### `fill_signature`

尚未提供函式說明

#### `compare_full`

尚未提供函式說明

#### `legacy_metrics`

尚未提供函式說明

#### `compare_metrics`

尚未提供函式說明

#### `compare_trade_stats`

尚未提供函式說明

#### `compare_numerical_modes`

尚未提供函式說明

#### `run_legacy`

尚未提供函式說明

#### `timed`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_numerical_full_result

B5-1 Numerical FULL result correctness tests.

- 路徑：`tests/test_numerical_full_result.py`
- 公開函式：`expect_error`、`assert_immutable`、`assert_legacy_equal`、`assert_summary_equal`、`assert_numerical_equal`、`assert_close`、`checked_task`、`load_backend`、`prepare_case`、`run_backend_case`、`build_raw_case`、`synthetic_details`、`synthetic_result`、`test_result_routing`、`test_legacy_routing`、`test_performance_summary`、`test_detail_arrays`、`test_immutable_storage`、`test_lazy_materialization`、`test_cache_reuse`、`test_shared_orders`、`test_equity_copy`、`test_clear_cache`、`test_legacy_conversion`、`test_pickle_roundtrip`、`test_thread_safety`、`process_roundtrip`、`test_process_transmission`、`test_task_settings`、`make_performance`、`test_performance_boundaries`、`test_resource_independence`、`test_invalid_details`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_runner`、`backend.backtest.backtest_task`、`backend.backtest.backtest_task_plan`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_full_result`、`backend.backtest.numerical.numerical_performance`、`backend.backtest.numerical.numerical_portfolio`、`backend.backtest.numerical.numerical_result_adapter`、`backend.backtest.performance_analysis`、`backend.computing.backend_registry`、`backend.strategies.strategy_registry`、`benchmarks.benchmark_workers`、`tests.test_backtest_task_plan`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `expect_error`

尚未提供函式說明

#### `assert_immutable`

尚未提供函式說明

#### `assert_legacy_equal`

尚未提供函式說明

#### `assert_summary_equal`

尚未提供函式說明

#### `assert_numerical_equal`

尚未提供函式說明

#### `assert_close`

尚未提供函式說明

#### `checked_task`

尚未提供函式說明

#### `load_backend`

尚未提供函式說明

#### `prepare_case`

尚未提供函式說明

#### `run_backend_case`

尚未提供函式說明

#### `build_raw_case`

尚未提供函式說明

#### `synthetic_details`

尚未提供函式說明

#### `synthetic_result`

尚未提供函式說明

#### `test_result_routing`

尚未提供函式說明

#### `test_legacy_routing`

尚未提供函式說明

#### `test_performance_summary`

尚未提供函式說明

#### `test_detail_arrays`

尚未提供函式說明

#### `test_immutable_storage`

尚未提供函式說明

#### `test_lazy_materialization`

尚未提供函式說明

#### `test_cache_reuse`

尚未提供函式說明

#### `test_shared_orders`

尚未提供函式說明

#### `test_equity_copy`

尚未提供函式說明

#### `test_clear_cache`

尚未提供函式說明

#### `test_legacy_conversion`

尚未提供函式說明

#### `test_pickle_roundtrip`

尚未提供函式說明

#### `test_thread_safety`

尚未提供函式說明

#### `process_roundtrip`

尚未提供函式說明

#### `test_process_transmission`

尚未提供函式說明

#### `test_task_settings`

尚未提供函式說明

#### `make_performance`

尚未提供函式說明

#### `test_performance_boundaries`

尚未提供函式說明

#### `test_resource_independence`

尚未提供函式說明

#### `test_invalid_details`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_numerical_jit

Independent NumPy / Numba kernel verification.

- 路徑：`tests/test_numerical_jit.py`
- 公開函式：`compare_values`、`compare_results`、`execute`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.numerical.numerical_backtest`、`backend.backtest.numerical.numerical_jit`、`backend.computing.backend_registry`、`backend.strategies.strategy_registry`、`benchmarks.benchmark_workers`
- 被依賴模組：`tests.test_normal_market_regression`
- 外部套件：`numpy`

#### `compare_values`

尚未提供函式說明

#### `compare_results`

尚未提供函式說明

#### `execute`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_numerical_precision

尚未提供模組說明

- 路徑：`tests/test_numerical_precision.py`
- 公開函式：`tx`、`oracle`、`compare`、`run_case`、`build_cases`、`main`
- 類別：無
- 依賴模組：`backend.backtest.numerical.numerical_jit`、`backend.backtest.numerical.numerical_performance`、`backend.backtest.numerical.numerical_portfolio`
- 被依賴模組：無
- 外部套件：`numba`

#### `tx`

尚未提供函式說明

#### `oracle`

尚未提供函式說明

#### `compare`

尚未提供函式說明

#### `run_case`

尚未提供函式說明

#### `build_cases`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_prepared_market

Prepared market context verification.

- 路徑：`tests/test_prepared_market.py`
- 公開函式：`expect_value_error`、`compare_signals`、`verify_isolation`、`verify_backtests`、`main`
- 類別：`MutatingNativeStrategy`
- 依賴模組：`backend.backtest.backtest_environment`、`backend.backtest.numerical.numerical_strategy`、`backend.computing.backend_registry`、`backend.strategies.strategy_registry`、`benchmarks.benchmark_workers`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `expect_value_error`

尚未提供函式說明

#### `compare_signals`

尚未提供函式說明

#### `prepare_numerical_signals`

尚未提供函式說明

#### `verify_isolation`

尚未提供函式說明

#### `verify_backtests`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_r7_performance

尚未提供模組說明

- 路徑：`tests/test_r7_performance.py`
- 公開函式：`fill`
- 類別：`PerformanceTests`
- 依賴模組：`backend.backtest.performance_analysis`、`backend.strategies.strategy_contract`
- 被依賴模組：無
- 外部套件：`pandas`

#### `fill`

尚未提供函式說明

#### `setUp`

尚未提供函式說明

#### `test_fifo_partial_multiple_lots_and_costs`

尚未提供函式說明

#### `test_loss_profit_factor_and_no_fills`

尚未提供函式說明

#### `test_insufficient_and_invalid`

尚未提供函式說明

#### `test_cagr_and_daily_sharpe`

尚未提供函式說明

### tests.test_r7_runner_regression

尚未提供模組說明

- 路徑：`tests/test_r7_runner_regression.py`
- 公開函式：無
- 類別：`RoundTrip`、`RunnerRegression`
- 依賴模組：`backend.backtest.backtest_runner`、`backend.strategies.buy_and_hold`、`backend.strategies.strategy_contract`
- 被依賴模組：無
- 外部套件：`pandas`

#### `on_bar`

尚未提供函式說明

#### `test_r5_and_round_trip`

尚未提供函式說明

### tests.test_r8_yfinance

尚未提供模組說明

- 路徑：`tests/test_r8_yfinance.py`
- 公開函式：無
- 類別：`DownloadTests`、`MissingOHLCVTests`、`MarketPolicyIntegrationTests`、`FormulaEnvironmentTests`
- 依賴模組：`backend.backtest.backtest_market_adapter`、`backend.backtest.backtest_task_plan`、`backend.market.yfinance_backtest`、`backend.research.indicator_research`、`backend.research.stock_research`、`backend.settings.app_settings`、`frontend.pages.backtest_page`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `setUp`

尚未提供函式說明

#### `test_download_snapshot`

尚未提供函式說明

#### `test_missing_session_rejected`

尚未提供函式說明

#### `test_invalid_symbol`

尚未提供函式說明

#### `test_real_calendar_and_adapter`

尚未提供函式說明

#### `test_today_and_future_are_truncated_once`

尚未提供函式說明

#### `test_midnight_and_empty_effective_interval`

尚未提供函式說明

#### `test_taipei_midnight_boundary`

尚未提供函式說明

#### `test_yahoo_empty_distinct_from_no_sessions`

尚未提供函式說明

#### `test_calendar_preserved_and_missing_annotated`

尚未提供函式說明

#### `test_calendar_closed_date_is_rejected`

尚未提供函式說明

#### `test_normal_sessions_remain_required`

尚未提供函式說明

#### `setUp`

尚未提供函式說明

#### `blank`

尚未提供函式說明

#### `fetch`

尚未提供函式說明

#### `assert_rejected`

尚未提供函式說明

#### `test_r06_01_normal_data`

尚未提供函式說明

#### `test_r06_02_blank_last_strict`

尚未提供函式說明

#### `test_r06_03_blank_last_skip`

尚未提供函式說明

#### `test_r06_04_blank_zero_volume`

尚未提供函式說明

#### `test_r06_05_internal_blank`

尚未提供函式說明

#### `test_r06_06_blank_and_absent`

尚未提供函式說明

#### `test_r06_07_partial_missing`

尚未提供函式說明

#### `test_r06_08_invalid_numeric`

尚未提供函式說明

#### `test_r06_09_invalid_ohlc`

尚未提供函式說明

#### `test_r06_10_blank_with_volume`

尚未提供函式說明

#### `test_r06_11_all_blank`

尚未提供函式說明

#### `test_r06_12_closed_blank`

尚未提供函式說明

#### `test_r06_12b_closed_adjusted_price_conflict`

尚未提供函式說明

#### `test_r06_12c_closed_zero_volume_placeholder`

尚未提供函式說明

#### `test_mp10_closed_priced_all_policies`

尚未提供函式說明

#### `test_mp10_reported_2016_rows_adjusted_research`

尚未提供函式說明

#### `test_mp10_invalid_rows_all_policies`

尚未提供函式說明

#### `test_mp10_structural_ambiguity_not_silently_skipped`

尚未提供函式說明

#### `test_r06_13_date_truncation`

尚未提供函式說明

#### `test_r06_14_input_isolation`

尚未提供函式說明

#### `test_r06_15_retry_missing`

尚未提供函式說明

#### `test_r06_16_retry_complete`

尚未提供函式說明

#### `test_r06_17_ask_requires_callback`

尚未提供函式說明

#### `test_r06_18_ask_approved`

尚未提供函式說明

#### `test_r06_19_ask_rejected`

尚未提供函式說明

#### `test_r06_20_retry_provider_failure`

尚未提供函式說明

#### `test_global_and_environment_policy_context`

尚未提供函式說明

#### `test_coverage_shared_policy`

尚未提供函式說明

#### `test_stock_research_uses_one_download_and_policy`

尚未提供函式說明

#### `test_sqlite_and_csv_policy`

尚未提供函式說明

#### `test_mp10_sqlite_csv_closed_and_invalid_rows`

尚未提供函式說明

#### `test_batch_result_and_plan_contract`

尚未提供函式說明

#### `test_no_hardcoded_policy_at_production_download_calls`

尚未提供函式說明

#### `test_formula_environment_roundtrip_and_reject_external`

尚未提供函式說明

#### `test_formula_missing_window_and_symbol_isolation`

尚未提供函式說明

#### `test_xlsx_values_and_legacy_export`

尚未提供函式說明

### tests.test_strategy_parameters

尚未提供模組說明

- 路徑：`tests/test_strategy_parameters.py`
- 公開函式：無
- 類別：`StrategyParameterTests`
- 依賴模組：`backend.strategies.basic_strategies`、`backend.strategies.buy_and_hold`、`backend.strategies.strategy_registry`
- 被依賴模組：無
- 外部套件：無

#### `test_builtin_parameter_definitions`

尚未提供函式說明

#### `test_defaults_and_explicit_parameters`

尚未提供函式說明

#### `test_integer_validation`

尚未提供函式說明

#### `test_unknown_parameter_rejected`

尚未提供函式說明

#### `test_decimal_contract`

尚未提供函式說明

#### `test_factory_with_parameters`

尚未提供函式說明

#### `test_legacy_factory_preserved`

尚未提供函式說明

### tests.test_strategy_registry

尚未提供模組說明

- 路徑：`tests/test_strategy_registry.py`
- 公開函式：無
- 類別：`StrategyRegistryTests`
- 依賴模組：`backend.strategies.basic_strategies`、`backend.strategies.buy_and_hold`、`backend.strategies.strategy_contract`、`backend.strategies.strategy_registry`
- 被依賴模組：無
- 外部套件：`pandas`

#### `test_registered_order_and_labels`

尚未提供函式說明

#### `test_factory_types_and_independence`

尚未提供函式說明

#### `test_reject_unknown_and_invalid_quantity`

尚未提供函式說明

#### `test_missing_data_eligibility`

尚未提供函式說明

#### `test_original_signal_sequence`

尚未提供函式說明

### tests.test_task_batching

Generic task batching verification.

- 路徑：`tests/test_task_batching.py`
- 公開函式：`calculate`、`failing_task`、`nullable_task`、`main`
- 類別：無
- 依賴模組：`backend.computing.computing_engine`、`backend.computing.computing_profile`
- 被依賴模組：無
- 外部套件：無

#### `calculate`

尚未提供函式說明

#### `failing_task`

尚未提供函式說明

#### `nullable_task`

尚未提供函式說明

#### `main`

尚未提供函式說明

### tests.test_technical_indicators

尚未提供模組說明

- 路徑：`tests/test_technical_indicators.py`
- 公開函式：無
- 類別：`TechnicalIndicatorTests`
- 依賴模組：`backend.factors.technical_indicators`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `setUp`

尚未提供函式說明

#### `test_sma`

尚未提供函式說明

#### `test_ema`

尚未提供函式說明

#### `test_kd`

尚未提供函式說明

#### `test_kd_flat_market`

尚未提供函式說明

#### `test_macd`

尚未提供函式說明

#### `test_rsi_rising`

尚未提供函式說明

#### `test_rsi_flat`

尚未提供函式說明

#### `test_invalid_parameters`

尚未提供函式說明

#### `test_prefix_invariance`

尚未提供函式說明

### tests.test_update17_metrics

尚未提供模組說明

- 路徑：`tests/test_update17_metrics.py`
- 公開函式：無
- 類別：`AnnualTradesTests`
- 依賴模組：`backend.backtest.performance_analysis`
- 被依賴模組：無
- 外部套件：無

#### `test_observed_zero_year_and_partial_year`

尚未提供函式說明

#### `test_empty`

尚未提供函式說明

### tests.test_xlsx_safe_update

尚未提供模組說明

- 路徑：`tests/test_xlsx_safe_update.py`
- 公開函式：無
- 類別：`SafeUpdateTests`
- 依賴模組：`backend.research.indicator_research`、`backend.research.xlsx_safe_update`
- 被依賴模組：無
- 外部套件：`openpyxl`、`pandas`

#### `test_preserve_and_refuse`

尚未提供函式說明

### tests.test_zero_copy

Zero-copy market access correctness tests for Backtest_v4.

- 路徑：`tests/test_zero_copy.py`
- 公開函式：`passed`、`expect_error`、`assert_immutable`、`assert_signals_equal`、`assert_zero_copy`、`test_field_view`、`test_market_fields`、`test_factor_fields`、`test_signal_equivalence`、`test_backtest_equivalence`、`test_verification_path`、`test_python_isolation`、`test_multithreading`、`main`
- 類別：無
- 依賴模組：`backend.backtest.backtest_batch_executor`、`backend.backtest.backtest_profiler`、`backend.backtest.backtest_task`、`backend.backtest.numerical.numerical_field_view`、`backend.backtest.numerical.numerical_market_data`、`backend.backtest.numerical.numerical_strategy_adapter`、`backend.backtest.worker_market_manager`、`backend.computing.computing_profile`、`backend.strategies.strategy_registry`、`benchmarks.benchmark_workers`、`tests.test_backtest_task_plan`、`tests.test_multithreading`
- 被依賴模組：無
- 外部套件：`numpy`、`pandas`

#### `passed`

尚未提供函式說明

#### `expect_error`

尚未提供函式說明

#### `assert_immutable`

尚未提供函式說明

#### `assert_signals_equal`

尚未提供函式說明

#### `assert_zero_copy`

尚未提供函式說明

#### `test_field_view`

尚未提供函式說明

#### `test_market_fields`

尚未提供函式說明

#### `test_factor_fields`

尚未提供函式說明

#### `test_signal_equivalence`

尚未提供函式說明

#### `test_backtest_equivalence`

尚未提供函式說明

#### `test_verification_path`

尚未提供函式說明

#### `test_python_isolation`

尚未提供函式說明

#### `test_multithreading`

尚未提供函式說明

#### `main`

尚未提供函式說明

### workspace.d0_tests.test_d0_gui

Run in project root with installed GUI dependencies; no download/backtest.

- 路徑：`workspace/d0_tests/test_d0_gui.py`
- 公開函式：無
- 類別：`SharedTests`、`PageTests`
- 依賴模組：`backend.strategies.strategy_registry`、`frontend.app`、`frontend.components.ui_common`
- 被依賴模組：無
- 外部套件：`PySide6`、`lightweight_charts`、`pandas`

#### `test_order_exact_numeric_missing_ties`

尚未提供函式說明

#### `test_header_click_cycle`

尚未提供函式說明

#### `test_wheel_guard_values_and_scroll`

尚未提供函式說明

#### `test_chart_style_api`

尚未提供函式說明

#### `test_colors`

尚未提供函式說明

#### `setUpClass`

尚未提供函式說明

#### `tearDownClass`

尚未提供函式說明

#### `test_default_source_and_visibility`

尚未提供函式說明

#### `test_settings_advanced_visibility`

尚未提供函式說明

#### `test_table_labels_and_sort`

尚未提供函式說明

#### `test_batch_click_after_sort`

尚未提供函式說明

#### `test_identity_keeps_original_index`

尚未提供函式說明

### workspace.f_tests.test_stock_research

尚未提供模組說明

- 路徑：`workspace/f_tests/test_stock_research.py`
- 公開函式：無
- 類別：`ResearchTests`
- 依賴模組：`backend.research.stock_classification`、`backend.research.stock_features`、`backend.research.stock_research`
- 被依賴模組：無
- 外部套件：`numpy`

#### `test_volatility`

尚未提供函式說明

#### `test_er_trend`

尚未提供函式說明

#### `test_er_reversal`

尚未提供函式說明

#### `test_er_flat`

尚未提供函式說明

#### `test_invalid_prices`

尚未提供函式說明

#### `test_groups`

尚未提供函式說明

#### `test_failed_excluded`

尚未提供函式說明

#### `test_symbols`

尚未提供函式說明

### 最小GUI.parameter_composition_demo

Standalone parameter composition experiment. No Backtest_v4 imports.

- 路徑：`最小GUI/parameter_composition_demo.py`
- 公開函式：`load`、`scores`、`regions`、`compress`、`run`
- 類別：無
- 依賴模組：無
- 被依賴模組：無
- 外部套件：`PySide6`、`matplotlib`、`numpy`、`pandas`

#### `load`

尚未提供函式說明

#### `scores`

Both scores computed from numeric values, not rendered pixels.

#### `regions`

尚未提供函式說明

#### `compress`

尚未提供函式說明

#### `run`

尚未提供函式說明

## 4. 模組依賴方向

A → B 表示 A 依賴 B。

```text
backend.backtest.backtest_batch_executor -> backend.backtest.backtest_task
backend.backtest.backtest_batch_executor -> backend.backtest.backtest_task_plan
backend.backtest.backtest_batch_executor -> backend.backtest.worker_market_manager
backend.backtest.backtest_batch_executor -> backend.computing.computing_engine
backend.backtest.backtest_batch_executor -> backend.computing.computing_profile
backend.backtest.backtest_environment -> backend.backtest.benchmark_analysis
backend.backtest.backtest_environment -> backend.backtest.position_management
backend.backtest.backtest_environment_v2 -> backend.backtest.backtest_environment
backend.backtest.backtest_environment_v2 -> backend.backtest.backtest_task_plan
backend.backtest.backtest_market_adapter -> backend.market.market_calendar
backend.backtest.backtest_market_adapter -> backend.settings.app_settings
backend.backtest.backtest_market_adapter -> backend.storage.market_database
backend.backtest.backtest_runner -> backend.backtest.execution_portfolio
backend.backtest.backtest_runner -> backend.backtest.indicator_snapshot
backend.backtest.backtest_runner -> backend.backtest.performance_analysis
backend.backtest.backtest_runner -> backend.strategies.strategy_contract
backend.backtest.backtest_task -> backend.backtest.backtest_profiler
backend.backtest.backtest_task -> backend.backtest.backtest_runner
backend.backtest.backtest_task -> backend.backtest.position_management
backend.backtest.backtest_task -> backend.backtest.worker_market_manager
backend.backtest.backtest_task -> backend.computing.backend_registry
backend.backtest.backtest_task -> backend.strategies.strategy_registry
backend.backtest.backtest_task_plan -> backend.backtest.position_management
backend.backtest.backtest_task_plan -> backend.strategies.strategy_registry
backend.backtest.benchmark_analysis -> backend.backtest.backtest_market_adapter
backend.backtest.benchmark_analysis -> backend.market.calendar_providers.exchange_provider
backend.backtest.environment_operations -> backend.backtest.backtest_environment
backend.backtest.execution_portfolio -> backend.backtest.numerical.numerical_precision
backend.backtest.execution_portfolio -> backend.strategies.strategy_contract
backend.backtest.numerical.numerical_backtest -> backend.backtest.backtest_profiler
backend.backtest.numerical.numerical_backtest -> backend.backtest.indicator_snapshot
backend.backtest.numerical.numerical_backtest -> backend.backtest.numerical.numerical_jit
backend.backtest.numerical.numerical_backtest -> backend.backtest.numerical.numerical_market_data
backend.backtest.numerical.numerical_backtest -> backend.backtest.numerical.numerical_performance
backend.backtest.numerical.numerical_backtest -> backend.backtest.numerical.numerical_portfolio
backend.backtest.numerical.numerical_backtest -> backend.backtest.numerical.numerical_strategy
backend.backtest.numerical.numerical_full_result -> backend.backtest.backtest_profiler
backend.backtest.numerical.numerical_full_result -> backend.backtest.backtest_runner
backend.backtest.numerical.numerical_full_result -> backend.backtest.execution_portfolio
backend.backtest.numerical.numerical_full_result -> backend.backtest.indicator_snapshot
backend.backtest.numerical.numerical_full_result -> backend.backtest.numerical.numerical_backtest
backend.backtest.numerical.numerical_full_result -> backend.backtest.numerical.numerical_portfolio
backend.backtest.numerical.numerical_full_result -> backend.strategies.strategy_contract
backend.backtest.numerical.numerical_jit -> backend.backtest.numerical.numerical_backtest
backend.backtest.numerical.numerical_jit -> backend.backtest.numerical.numerical_performance
backend.backtest.numerical.numerical_jit -> backend.backtest.numerical.numerical_portfolio
backend.backtest.numerical.numerical_jit -> backend.backtest.numerical.numerical_strategy
backend.backtest.numerical.numerical_market_data -> backend.backtest.backtest_profiler
backend.backtest.numerical.numerical_market_data -> backend.backtest.backtest_runner
backend.backtest.numerical.numerical_market_data -> backend.backtest.numerical.numerical_field_view
backend.backtest.numerical.numerical_market_data -> backend.factors.snapshot_factor_engine
backend.backtest.numerical.numerical_performance -> backend.backtest.numerical.numerical_portfolio
backend.backtest.numerical.numerical_performance -> backend.backtest.numerical.numerical_precision
backend.backtest.numerical.numerical_portfolio -> backend.backtest.numerical.numerical_precision
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.backtest_profiler
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.backtest_runner
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.execution_portfolio
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.numerical.numerical_backtest
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.numerical.numerical_full_result
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.numerical.numerical_market_data
backend.backtest.numerical.numerical_result_adapter -> backend.backtest.numerical.numerical_portfolio
backend.backtest.numerical.numerical_result_adapter -> backend.strategies.strategy_contract
backend.backtest.numerical.numerical_strategy -> backend.backtest.numerical.numerical_portfolio
backend.backtest.numerical.numerical_strategy_adapter -> backend.backtest.backtest_profiler
backend.backtest.numerical.numerical_strategy_adapter -> backend.backtest.indicator_snapshot
backend.backtest.numerical.numerical_strategy_adapter -> backend.backtest.numerical.numerical_field_view
backend.backtest.numerical.numerical_strategy_adapter -> backend.backtest.numerical.numerical_market_data
backend.backtest.numerical.numerical_strategy_adapter -> backend.backtest.numerical.numerical_strategy
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.indicator_strategy
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.indicator_strategy_contract
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.kd_strategy
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.kd_weekly_strategy
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.ma_strategy
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.macd_strategy
backend.backtest.numerical.numerical_strategy_adapter -> backend.strategies.rsi_strategy
backend.backtest.performance_analysis -> backend.backtest.numerical.numerical_precision
backend.backtest.worker_market_manager -> backend.backtest.backtest_profiler
backend.backtest.worker_market_manager -> backend.backtest.numerical.numerical_market_data
backend.computing.adaptive_scheduler -> backend.computing.backend_interface
backend.computing.adaptive_scheduler -> backend.computing.backend_registry
backend.computing.adaptive_scheduler -> backend.computing.computing_profile
backend.computing.backend_registry -> backend.computing.backend_interface
backend.computing.backends.numba_backend -> backend.backtest.numerical.numerical_jit
backend.computing.backends.numba_backend -> backend.computing.backends.numpy_backend
backend.computing.backends.numpy_backend -> backend.backtest.backtest_profiler
backend.computing.backends.numpy_backend -> backend.backtest.backtest_runner
backend.computing.backends.numpy_backend -> backend.backtest.numerical.numerical_backtest
backend.computing.backends.numpy_backend -> backend.backtest.numerical.numerical_market_data
backend.computing.backends.numpy_backend -> backend.backtest.numerical.numerical_result_adapter
backend.computing.backends.numpy_backend -> backend.backtest.numerical.numerical_strategy
backend.computing.backends.numpy_backend -> backend.backtest.numerical.numerical_strategy_adapter
backend.computing.backends.numpy_backend -> backend.computing.backend_interface
backend.computing.backends.python_backend -> backend.computing.backend_interface
backend.computing.computing_engine -> backend.computing.adaptive_scheduler
backend.computing.computing_engine -> backend.computing.backend_registry
backend.computing.computing_engine -> backend.computing.computing_profile
backend.computing.computing_engine -> backend.computing.parallel_executor
backend.computing.computing_engine -> backend.computing.resource_manager
backend.computing.parallel_executor -> backend.computing.computing_profile
backend.computing.resource_manager -> backend.computing.computing_profile
backend.computing.resource_manager -> backend.computing.hardware_detector
backend.factors.factor_engine -> backend.factors.factor_cache
backend.factors.factor_engine -> backend.factors.factor_registry
backend.factors.factor_registry -> backend.factors.factor_interface
backend.factors.registered.ema -> backend.factors.factor_interface
backend.factors.registered.ema -> backend.market.adapters.talib_adapter
backend.factors.registered.regression_slope -> backend.factors.factor_interface
backend.factors.registered.regression_slope -> backend.market.adapters.scipy_adapter
backend.factors.registered.sma -> backend.factors.factor_interface
backend.factors.registered.sma -> backend.market.adapters.talib_adapter
backend.factors.registered.snapshot_factors -> backend.factors.factor_interface
backend.factors.registered.snapshot_factors -> backend.factors.factor_registry
backend.factors.registered.weekly_kd -> backend.factors.factor_interface
backend.factors.registered.weekly_kd -> backend.strategies.kd_weekly_strategy
backend.factors.snapshot_factor_engine -> backend.backtest.backtest_profiler
backend.factors.snapshot_factor_engine -> backend.factors.factor_cache
backend.factors.snapshot_factor_engine -> backend.factors.factor_registry
backend.factors.snapshot_factor_engine -> backend.factors.registered.snapshot_factors
backend.market.adapters.yfinance_adapter -> backend.market.schema
backend.market.availability_model -> backend.market.market_calendar
backend.market.calendar_providers.exchange_provider -> backend.market.market_calendar
backend.market.calendar_providers.json_provider -> backend.market.market_calendar
backend.market.data_sources -> backend.market.data_sources.base
backend.market.data_sources -> backend.market.data_sources.registry
backend.market.data_sources.registry -> backend.market.data_sources.base
backend.market.kline_aggregator -> backend.market.calendar_index
backend.market.kline_aggregator -> backend.market.session_alignment
backend.market.kline_aggregator -> backend.market.timeframe_interface
backend.market.kline_completeness_manager -> backend.market.calendar_index
backend.market.kline_completeness_manager -> backend.market.kline_aggregator
backend.market.kline_completeness_manager -> backend.market.timeframe_interface
backend.market.market_environment -> backend.market.availability_model
backend.market.market_environment -> backend.market.historical_window
backend.market.market_environment -> backend.market.information_guard
backend.market.market_environment -> backend.market.kline_aggregator
backend.market.market_environment -> backend.market.market_state
backend.market.market_environment -> backend.market.session_alignment
backend.market.market_environment -> backend.market.time_engine
backend.market.market_environment -> backend.market.timeframe_cache
backend.market.market_environment -> backend.market.timeframe_interface
backend.market.market_environment -> backend.market.timeframe_synchronizer
backend.market.market_manager -> backend.market.batch_merger
backend.market.market_manager -> backend.market.data_coverage
backend.market.market_manager -> backend.market.incremental_executor
backend.market.market_manager -> backend.market.incremental_planner
backend.market.market_manager -> backend.market.provider_registry
backend.market.market_manager -> backend.storage.market_database
backend.market.market_state -> backend.market.information_guard
backend.market.provider_registry -> backend.market.providers
backend.market.providers.yfinance_provider -> backend.market.adapters.yfinance_adapter
backend.market.providers.yfinance_provider -> backend.market.downloader
backend.market.session_alignment -> backend.market.calendar_index
backend.market.session_alignment -> backend.market.timeframe_interface
backend.market.time_engine -> backend.market.market_calendar
backend.market.timeframe_data_store -> backend.market.calendar_index
backend.market.timeframe_data_store -> backend.market.kline_aggregator
backend.market.timeframe_data_store -> backend.market.kline_completeness_manager
backend.market.timeframe_data_store -> backend.market.timeframe_interface
backend.market.timeframe_synchronizer -> backend.market.kline_completeness_manager
backend.market.timeframe_synchronizer -> backend.market.timeframe_interface
backend.market.validator -> backend.market.schema
backend.market.yfinance_backtest -> backend.backtest.backtest_market_adapter
backend.market.yfinance_backtest -> backend.market.calendar_providers.exchange_provider
backend.market.yfinance_backtest -> backend.settings.app_settings
backend.research.batch_duckdb -> backend.backtest.backtest_runner
backend.research.batch_duckdb -> backend.backtest.execution_portfolio
backend.research.batch_duckdb -> backend.backtest.indicator_snapshot
backend.research.batch_duckdb -> backend.backtest.numerical.numerical_full_result
backend.research.batch_duckdb -> backend.strategies.strategy_contract
backend.research.batch_research_result -> backend.backtest.backtest_runner
backend.research.batch_research_result -> backend.backtest.numerical.numerical_full_result
backend.research.batch_research_result -> backend.backtest.performance_analysis
backend.research.batch_research_result -> backend.backtest.position_management
backend.research.batch_research_result -> backend.research.batch_duckdb
backend.research.batch_research_result -> backend.strategies.strategy_registry
backend.research.indicator_research -> backend.computing.backend_registry
backend.research.indicator_research -> backend.computing.computing_engine
backend.research.indicator_research -> backend.computing.computing_profile
backend.research.indicator_research -> backend.market.yfinance_backtest
backend.research.indicator_research -> backend.research.xlsx_safe_update
backend.research.indicator_research -> backend.research.xlsx_values
backend.research.indicator_research -> backend.settings.app_settings
backend.research.market_data_export -> backend.market.yfinance_backtest
backend.research.market_data_export -> backend.settings.app_settings
backend.research.result_series -> backend.backtest.benchmark_analysis
backend.research.result_xlsx -> backend.backtest.benchmark_analysis
backend.research.result_xlsx -> backend.backtest.indicator_snapshot
backend.research.result_xlsx -> backend.backtest.performance_analysis
backend.research.result_xlsx -> backend.research.result_labels
backend.research.result_xlsx -> backend.research.result_series
backend.research.stock_research -> backend.computing.backend_registry
backend.research.stock_research -> backend.computing.computing_engine
backend.research.stock_research -> backend.computing.computing_profile
backend.research.stock_research -> backend.market.yfinance_backtest
backend.research.stock_research -> backend.research.stock_classification
backend.research.stock_research -> backend.research.stock_features
backend.research.stock_research -> backend.settings.app_settings
backend.research.xlsx_safe_update -> backend.research.indicator_research
backend.settings.app_settings -> backend.backtest.benchmark_analysis
backend.settings.app_settings -> backend.backtest.position_management
backend.storage.market_database -> backend.market.schema
backend.storage.market_database -> backend.market.validator
backend.storage.market_excel_export -> backend.storage.market_database
backend.strategies.basic_strategies -> backend.strategies.strategy_contract
backend.strategies.buy_and_hold -> backend.strategies.strategy_contract
backend.strategies.indicator_strategy -> backend.strategies.strategy_contract
backend.strategies.kd_weekly_strategy -> backend.market.calendar_providers.exchange_provider
backend.strategies.kd_weekly_strategy -> backend.strategies.kd_strategy
backend.strategies.strategy_registry -> backend.strategies.basic_strategies
backend.strategies.strategy_registry -> backend.strategies.buy_and_hold
backend.strategies.strategy_registry -> backend.strategies.indicator_strategy
backend.strategies.strategy_registry -> backend.strategies.kd_strategy
backend.strategies.strategy_registry -> backend.strategies.kd_weekly_strategy
backend.strategies.strategy_registry -> backend.strategies.ma_strategy
backend.strategies.strategy_registry -> backend.strategies.macd_strategy
backend.strategies.strategy_registry -> backend.strategies.rsi_strategy
backend.strategies.strategy_registry -> backend.strategies.strategy_contract
benchmarks.benchmark_batching -> backend.backtest.backtest_environment
benchmarks.benchmark_batching -> backend.backtest.backtest_task
benchmarks.benchmark_batching -> backend.computing.computing_engine
benchmarks.benchmark_batching -> backend.computing.computing_profile
benchmarks.benchmark_batching -> benchmarks.benchmark_persistent
benchmarks.benchmark_batching -> benchmarks.benchmark_workers
benchmarks.benchmark_multi_market -> backend.backtest.backtest_environment
benchmarks.benchmark_multi_market -> backend.backtest.backtest_profiler
benchmarks.benchmark_multi_market -> backend.backtest.backtest_task
benchmarks.benchmark_multi_market -> backend.computing.computing_engine
benchmarks.benchmark_multi_market -> backend.computing.computing_profile
benchmarks.benchmark_multi_market -> benchmarks.benchmark_batching
benchmarks.benchmark_multi_market -> benchmarks.benchmark_persistent
benchmarks.benchmark_multi_market -> benchmarks.benchmark_workers
benchmarks.benchmark_multi_market -> tests.test_multi_market
benchmarks.benchmark_multithreading -> backend.backtest.backtest_environment
benchmarks.benchmark_multithreading -> backend.backtest.backtest_profiler
benchmarks.benchmark_multithreading -> backend.backtest.backtest_task
benchmarks.benchmark_multithreading -> backend.backtest.worker_market_manager
benchmarks.benchmark_multithreading -> backend.computing.computing_engine
benchmarks.benchmark_multithreading -> backend.computing.computing_profile
benchmarks.benchmark_multithreading -> benchmarks.benchmark_persistent
benchmarks.benchmark_multithreading -> benchmarks.benchmark_workers
benchmarks.benchmark_numerical_full_result -> backend.backtest.backtest_environment
benchmarks.benchmark_numerical_full_result -> backend.backtest.backtest_runner
benchmarks.benchmark_numerical_full_result -> backend.backtest.numerical.numerical_full_result
benchmarks.benchmark_numerical_full_result -> benchmarks.benchmark_multithreading
benchmarks.benchmark_numerical_full_result -> benchmarks.benchmark_persistent
benchmarks.benchmark_numerical_full_result -> benchmarks.benchmark_workers
benchmarks.benchmark_numerical_full_result -> benchmarks.benchmark_zero_copy
benchmarks.benchmark_persistent -> backend.backtest.backtest_environment
benchmarks.benchmark_persistent -> backend.backtest.backtest_profiler
benchmarks.benchmark_persistent -> backend.backtest.backtest_task
benchmarks.benchmark_persistent -> backend.computing.computing_engine
benchmarks.benchmark_persistent -> backend.computing.computing_profile
benchmarks.benchmark_persistent -> benchmarks.benchmark_workers
benchmarks.benchmark_workers -> backend.backtest.backtest_environment
benchmarks.benchmark_workers -> backend.backtest.backtest_profiler
benchmarks.benchmark_workers -> backend.backtest.backtest_runner
benchmarks.benchmark_workers -> backend.backtest.backtest_task
benchmarks.benchmark_workers -> backend.backtest.numerical.numerical_full_result
benchmarks.benchmark_workers -> backend.backtest.performance_analysis
benchmarks.benchmark_workers -> backend.computing.backend_registry
benchmarks.benchmark_workers -> backend.computing.computing_engine
benchmarks.benchmark_workers -> backend.computing.computing_profile
benchmarks.benchmark_workers -> backend.market.yfinance_backtest
benchmarks.benchmark_workers -> backend.strategies.strategy_registry
benchmarks.benchmark_workers -> frontend.pages.backtest_page
benchmarks.benchmark_zero_copy -> backend.backtest.backtest_environment
benchmarks.benchmark_zero_copy -> benchmarks.benchmark_multithreading
development.debug.console -> development.debug.discovery
development.debug.console -> development.debug.executor
development.gui -> development.gui.app
development.gui.__main__ -> development.gui.app
development.gui.app -> development.debug.discovery
development.gui.app -> development.debug.executor
development.management.dependency_manager -> development.management.external_dependency_scanner
development.management.self_checker_gui -> development.management.self_checker
frontend.app -> backend.settings.app_settings
frontend.app -> frontend.components.research_views
frontend.app -> frontend.components.result_export_dialog
frontend.app -> frontend.components.ui_common
frontend.app -> frontend.pages.advanced_analysis_page
frontend.app -> frontend.pages.backtest_page
frontend.app -> frontend.pages.indicator_research_page
frontend.app -> frontend.pages.market_data_page
frontend.app -> frontend.pages.settings_editor
frontend.app -> frontend.pages.stock_research_page
frontend.app -> frontend.pages.task_queue_page
frontend.charts.equity_chart -> backend.backtest.benchmark_analysis
frontend.charts.equity_chart -> backend.research.result_series
frontend.charts.equity_chart -> frontend.charts.interactive_canvas
frontend.charts.equity_chart -> frontend.charts.result_lightweight
frontend.charts.equity_chart -> frontend.components.result_format
frontend.charts.indicator_chart -> backend.backtest.indicator_snapshot
frontend.charts.indicator_chart -> frontend.charts.interactive_canvas
frontend.charts.indicator_chart -> frontend.charts.result_lightweight
frontend.charts.indicator_chart -> frontend.components.result_format
frontend.charts.lightweight_chart -> frontend.components.ui_common
frontend.charts.performance_charts -> backend.backtest.benchmark_analysis
frontend.charts.performance_charts -> backend.research.result_series
frontend.charts.performance_charts -> frontend.charts.interactive_canvas
frontend.charts.performance_charts -> frontend.charts.result_lightweight
frontend.charts.performance_charts -> frontend.components.result_format
frontend.charts.result_lightweight -> frontend.components.result_format
frontend.components.environment_manager -> backend.backtest.backtest_environment
frontend.components.environment_manager -> backend.backtest.environment_operations
frontend.components.environment_manager -> backend.research.result_labels
frontend.components.research_views -> backend.research.batch_duckdb
frontend.components.research_views -> backend.research.batch_research_result
frontend.components.research_views -> backend.research.result_labels
frontend.components.research_views -> frontend.charts.interactive_canvas
frontend.components.research_views -> frontend.components.result_format
frontend.components.result_export_dialog -> backend.backtest.benchmark_analysis
frontend.components.result_export_dialog -> backend.research.batch_duckdb
frontend.components.result_export_dialog -> backend.research.batch_research_result
frontend.components.result_export_dialog -> backend.research.result_xlsx
frontend.components.result_format -> backend.research.result_labels
frontend.pages.advanced_analysis_page -> backend.backtest.backtest_environment
frontend.pages.advanced_analysis_page -> backend.research.advanced_statistics
frontend.pages.advanced_analysis_page -> backend.research.batch_duckdb
frontend.pages.advanced_analysis_page -> backend.research.batch_research_result
frontend.pages.advanced_analysis_page -> frontend.charts.interactive_canvas
frontend.pages.advanced_analysis_page -> frontend.components.research_views
frontend.pages.advanced_analysis_page -> frontend.components.result_format
frontend.pages.backtest_page -> backend.backtest.backtest_batch_executor
frontend.pages.backtest_page -> backend.backtest.backtest_environment
frontend.pages.backtest_page -> backend.backtest.backtest_market_adapter
frontend.pages.backtest_page -> backend.backtest.backtest_runner
frontend.pages.backtest_page -> backend.backtest.backtest_task
frontend.pages.backtest_page -> backend.backtest.backtest_task_plan
frontend.pages.backtest_page -> backend.backtest.benchmark_analysis
frontend.pages.backtest_page -> backend.backtest.numerical.numerical_full_result
frontend.pages.backtest_page -> backend.backtest.performance_analysis
frontend.pages.backtest_page -> backend.backtest.position_management
frontend.pages.backtest_page -> backend.computing.backend_registry
frontend.pages.backtest_page -> backend.computing.computing_engine
frontend.pages.backtest_page -> backend.computing.computing_profile
frontend.pages.backtest_page -> backend.market.calendar_providers.exchange_provider
frontend.pages.backtest_page -> backend.market.yfinance_backtest
frontend.pages.backtest_page -> backend.research.batch_duckdb
frontend.pages.backtest_page -> backend.research.batch_research_result
frontend.pages.backtest_page -> backend.research.indicator_research
frontend.pages.backtest_page -> backend.research.result_filter
frontend.pages.backtest_page -> backend.settings.app_settings
frontend.pages.backtest_page -> backend.storage.market_database
frontend.pages.backtest_page -> backend.strategies.strategy_registry
frontend.pages.backtest_page -> frontend.charts.equity_chart
frontend.pages.backtest_page -> frontend.charts.indicator_chart
frontend.pages.backtest_page -> frontend.charts.lightweight_chart
frontend.pages.backtest_page -> frontend.charts.performance_charts
frontend.pages.backtest_page -> frontend.components.environment_manager
frontend.pages.backtest_page -> frontend.components.research_views
frontend.pages.backtest_page -> frontend.components.result_format
frontend.pages.backtest_page -> frontend.components.ui_common
frontend.pages.benchmark_page -> backend.backtest.backtest_environment
frontend.pages.benchmark_page -> benchmarks.benchmark_workers
frontend.pages.benchmark_page -> frontend.components.ui_common
frontend.pages.indicator_research_page -> backend.market.date_range_rules
frontend.pages.indicator_research_page -> backend.research.indicator_research
frontend.pages.indicator_research_page -> backend.research.market_data_export
frontend.pages.indicator_research_page -> frontend.components.ui_common
frontend.pages.indicator_research_page -> frontend.pages.backtest_page
frontend.pages.market_data_page -> backend.storage.market_database
frontend.pages.market_data_page -> backend.storage.market_excel_export
frontend.pages.settings_editor -> backend.settings.app_settings
frontend.pages.settings_editor -> frontend.components.ui_common
frontend.pages.stock_research_page -> backend.research.indicator_research
frontend.pages.stock_research_page -> backend.research.stock_research
frontend.pages.stock_research_page -> frontend.components.ui_common
frontend.pages.stock_research_page -> frontend.pages.backtest_page
frontend.pages.task_queue_page -> backend.backtest.backtest_environment
frontend.pages.task_queue_page -> backend.research.advanced_statistics
launchers.dev -> development.debug.console
launchers.dev -> development.gui
launchers.dev -> development.management.logger
launchers.start_benchmark -> frontend.pages.benchmark_page
launchers.start_gui -> frontend.app
tests._temp_computing_test -> backend.computing.computing_engine
tests._temp_computing_test -> backend.computing.computing_profile
tests.test_R01_cache_warmup -> benchmarks.benchmark_numerical_full_result
tests.test_R01_local_performance -> benchmarks.benchmark_numerical_full_result
tests.test_backends -> backend.backtest.backtest_task
tests.test_backends -> backend.computing.adaptive_scheduler
tests.test_backends -> backend.computing.backend_interface
tests.test_backends -> backend.computing.backend_registry
tests.test_backends -> backend.computing.backends.numba_backend
tests.test_backends -> backend.computing.backends.numpy_backend
tests.test_backends -> backend.computing.backends.python_backend
tests.test_backends -> backend.computing.computing_engine
tests.test_backends -> backend.computing.computing_profile
tests.test_backtest_task_plan -> backend.backtest.backtest_batch_executor
tests.test_backtest_task_plan -> backend.backtest.backtest_environment_v2
tests.test_backtest_task_plan -> backend.backtest.backtest_task
tests.test_backtest_task_plan -> backend.backtest.backtest_task_plan
tests.test_backtest_task_plan -> backend.computing.computing_profile
tests.test_backtest_task_plan -> benchmarks.benchmark_workers
tests.test_builtin_factors -> backend.factors.factor_cache
tests.test_builtin_factors -> backend.factors.factor_engine
tests.test_builtin_factors -> backend.factors.factor_registry
tests.test_bv17_indicator_roundtrip -> backend.backtest.backtest_runner
tests.test_bv17_indicator_roundtrip -> backend.backtest.indicator_snapshot
tests.test_bv17_indicator_roundtrip -> backend.backtest.numerical.numerical_full_result
tests.test_bv17_indicator_roundtrip -> backend.research.batch_duckdb
tests.test_bv17_indicator_roundtrip -> backend.strategies.kd_strategy
tests.test_bv17_indicator_roundtrip -> backend.strategies.ma_strategy
tests.test_bv17_indicator_roundtrip -> backend.strategies.macd_strategy
tests.test_bv17_indicator_roundtrip -> backend.strategies.rsi_strategy
tests.test_bv17_p06 -> backend.backtest.backtest_runner
tests.test_bv17_p06 -> backend.backtest.benchmark_analysis
tests.test_bv17_p06 -> backend.backtest.indicator_snapshot
tests.test_bv17_p06 -> backend.backtest.numerical.numerical_full_result
tests.test_bv17_p06 -> backend.backtest.numerical.numerical_portfolio
tests.test_bv17_p06 -> backend.backtest.position_management
tests.test_bv17_p06 -> backend.research.batch_duckdb
tests.test_bv17_p08 -> backend.research.advanced_statistics
tests.test_bv17_p08 -> backend.research.batch_duckdb
tests.test_bv17_p09 -> backend.research.batch_duckdb
tests.test_bv17_p09 -> backend.research.result_series
tests.test_bv17_p09 -> backend.research.result_xlsx
tests.test_bv17_p09_repair -> backend.backtest.backtest_environment
tests.test_bv17_p09_repair -> backend.backtest.environment_operations
tests.test_bv17_p09_repair -> backend.research.result_filter
tests.test_bv17_p09_repair -> backend.research.result_labels
tests.test_bv17_p09_repair -> backend.research.result_xlsx
tests.test_ex12_fast_values -> backend.research.indicator_research
tests.test_ex14_value2 -> backend.research.indicator_research
tests.test_ex14_value2 -> backend.research.xlsx_values
tests.test_excel_header_localization -> backend.research.indicator_research
tests.test_excel_header_localization -> backend.settings.app_settings
tests.test_excel_header_localization -> backend.storage.market_excel_export
tests.test_factor_cache -> backend.backtest.backtest_profiler
tests.test_factor_cache -> backend.backtest.backtest_task
tests.test_factor_cache -> backend.backtest.numerical.numerical_market_data
tests.test_factor_cache -> backend.backtest.numerical.numerical_strategy_adapter
tests.test_factor_cache -> backend.factors.factor_cache
tests.test_factor_cache -> backend.strategies.strategy_registry
tests.test_factor_cache -> benchmarks.benchmark_workers
tests.test_factor_cache -> tests.test_backtest_task_plan
tests.test_factor_engine_cache -> backend.factors.factor_cache
tests.test_factor_engine_cache -> backend.factors.factor_engine
tests.test_factor_engine_cache -> backend.factors.factor_interface
tests.test_factor_engine_cache -> backend.factors.factor_registry
tests.test_kd_weekly -> backend.backtest.backtest_profiler
tests.test_kd_weekly -> backend.backtest.backtest_task
tests.test_kd_weekly -> backend.backtest.numerical.numerical_market_data
tests.test_kd_weekly -> backend.backtest.numerical.numerical_strategy_adapter
tests.test_kd_weekly -> backend.strategies.kd_strategy
tests.test_kd_weekly -> backend.strategies.kd_weekly_strategy
tests.test_kd_weekly -> backend.strategies.strategy_registry
tests.test_market_data_export -> backend.research.market_data_export
tests.test_market_data_export -> backend.settings.app_settings
tests.test_market_excel_export -> backend.storage.market_excel_export
tests.test_multi_market -> backend.backtest.backtest_environment
tests.test_multi_market -> backend.backtest.backtest_task
tests.test_multi_market -> backend.backtest.worker_market_manager
tests.test_multi_market -> backend.computing.backend_registry
tests.test_multi_market -> backend.computing.computing_engine
tests.test_multi_market -> backend.computing.computing_profile
tests.test_multi_market -> benchmarks.benchmark_persistent
tests.test_multi_market -> benchmarks.benchmark_workers
tests.test_multithreading -> backend.backtest.backtest_batch_executor
tests.test_multithreading -> backend.backtest.backtest_profiler
tests.test_multithreading -> backend.backtest.backtest_task
tests.test_multithreading -> backend.backtest.numerical.numerical_jit
tests.test_multithreading -> backend.backtest.numerical.numerical_market_data
tests.test_multithreading -> backend.backtest.worker_market_manager
tests.test_multithreading -> backend.computing.backends.numpy_backend
tests.test_multithreading -> backend.computing.computing_engine
tests.test_multithreading -> backend.computing.computing_profile
tests.test_multithreading -> backend.factors.factor_cache
tests.test_multithreading -> benchmarks.benchmark_workers
tests.test_multithreading -> tests.test_backtest_task_plan
tests.test_normal_market_regression -> backend.backtest.backtest_runner
tests.test_normal_market_regression -> backend.backtest.numerical.numerical_result_adapter
tests.test_normal_market_regression -> backend.backtest.performance_analysis
tests.test_normal_market_regression -> tests.test_numerical_jit
tests.test_numerical_full_result -> backend.backtest.backtest_runner
tests.test_numerical_full_result -> backend.backtest.backtest_task
tests.test_numerical_full_result -> backend.backtest.backtest_task_plan
tests.test_numerical_full_result -> backend.backtest.numerical.numerical_backtest
tests.test_numerical_full_result -> backend.backtest.numerical.numerical_full_result
tests.test_numerical_full_result -> backend.backtest.numerical.numerical_performance
tests.test_numerical_full_result -> backend.backtest.numerical.numerical_portfolio
tests.test_numerical_full_result -> backend.backtest.numerical.numerical_result_adapter
tests.test_numerical_full_result -> backend.backtest.performance_analysis
tests.test_numerical_full_result -> backend.computing.backend_registry
tests.test_numerical_full_result -> backend.strategies.strategy_registry
tests.test_numerical_full_result -> benchmarks.benchmark_workers
tests.test_numerical_full_result -> tests.test_backtest_task_plan
tests.test_numerical_jit -> backend.backtest.backtest_environment
tests.test_numerical_jit -> backend.backtest.numerical.numerical_backtest
tests.test_numerical_jit -> backend.backtest.numerical.numerical_jit
tests.test_numerical_jit -> backend.computing.backend_registry
tests.test_numerical_jit -> backend.strategies.strategy_registry
tests.test_numerical_jit -> benchmarks.benchmark_workers
tests.test_numerical_precision -> backend.backtest.numerical.numerical_jit
tests.test_numerical_precision -> backend.backtest.numerical.numerical_performance
tests.test_numerical_precision -> backend.backtest.numerical.numerical_portfolio
tests.test_prepared_market -> backend.backtest.backtest_environment
tests.test_prepared_market -> backend.backtest.numerical.numerical_strategy
tests.test_prepared_market -> backend.computing.backend_registry
tests.test_prepared_market -> backend.strategies.strategy_registry
tests.test_prepared_market -> benchmarks.benchmark_workers
tests.test_r7_performance -> backend.backtest.performance_analysis
tests.test_r7_performance -> backend.strategies.strategy_contract
tests.test_r7_runner_regression -> backend.backtest.backtest_runner
tests.test_r7_runner_regression -> backend.strategies.buy_and_hold
tests.test_r7_runner_regression -> backend.strategies.strategy_contract
tests.test_r8_yfinance -> backend.backtest.backtest_market_adapter
tests.test_r8_yfinance -> backend.backtest.backtest_task_plan
tests.test_r8_yfinance -> backend.market.yfinance_backtest
tests.test_r8_yfinance -> backend.research.indicator_research
tests.test_r8_yfinance -> backend.research.stock_research
tests.test_r8_yfinance -> backend.settings.app_settings
tests.test_r8_yfinance -> frontend.pages.backtest_page
tests.test_strategy_parameters -> backend.strategies.basic_strategies
tests.test_strategy_parameters -> backend.strategies.buy_and_hold
tests.test_strategy_parameters -> backend.strategies.strategy_registry
tests.test_strategy_registry -> backend.strategies.basic_strategies
tests.test_strategy_registry -> backend.strategies.buy_and_hold
tests.test_strategy_registry -> backend.strategies.strategy_contract
tests.test_strategy_registry -> backend.strategies.strategy_registry
tests.test_task_batching -> backend.computing.computing_engine
tests.test_task_batching -> backend.computing.computing_profile
tests.test_technical_indicators -> backend.factors.technical_indicators
tests.test_update17_metrics -> backend.backtest.performance_analysis
tests.test_xlsx_safe_update -> backend.research.indicator_research
tests.test_xlsx_safe_update -> backend.research.xlsx_safe_update
tests.test_zero_copy -> backend.backtest.backtest_batch_executor
tests.test_zero_copy -> backend.backtest.backtest_profiler
tests.test_zero_copy -> backend.backtest.backtest_task
tests.test_zero_copy -> backend.backtest.numerical.numerical_field_view
tests.test_zero_copy -> backend.backtest.numerical.numerical_market_data
tests.test_zero_copy -> backend.backtest.numerical.numerical_strategy_adapter
tests.test_zero_copy -> backend.backtest.worker_market_manager
tests.test_zero_copy -> backend.computing.computing_profile
tests.test_zero_copy -> backend.strategies.strategy_registry
tests.test_zero_copy -> benchmarks.benchmark_workers
tests.test_zero_copy -> tests.test_backtest_task_plan
tests.test_zero_copy -> tests.test_multithreading
workspace.d0_tests.test_d0_gui -> backend.strategies.strategy_registry
workspace.d0_tests.test_d0_gui -> frontend.app
workspace.d0_tests.test_d0_gui -> frontend.components.ui_common
workspace.f_tests.test_stock_research -> backend.research.stock_classification
workspace.f_tests.test_stock_research -> backend.research.stock_features
workspace.f_tests.test_stock_research -> backend.research.stock_research
```

## 5. 外部套件

- `PySide6`
- `duckdb`
- `exchange_calendars`
- `lightweight_charts`
- `llvmlite`
- `matplotlib`
- `numba`
- `numpy`
- `openpyxl`
- `pandas`
- `psutil`
- `scipy`
- `source_reader`
- `talib`
- `update_manager`
- `yfinance`

## 6. 架構診斷

- 循環依賴數量：3
- 掃描錯誤數量：0

### 循環依賴

- ['backend.backtest.benchmark_analysis', 'backend.backtest.backtest_market_adapter', 'backend.settings.app_settings', 'backend.backtest.benchmark_analysis']
- ['backend.backtest.numerical.numerical_backtest', 'backend.backtest.numerical.numerical_jit', 'backend.backtest.numerical.numerical_backtest']
- ['backend.research.indicator_research', 'backend.research.xlsx_safe_update', 'backend.research.indicator_research']

### 分析限制

本文件依據靜態依賴分析結果生成。
不保證完整涵蓋動態匯入、執行期依賴及資料流向。
架構設計原則另由 RULES.md 定義。
