
"""Backtest_v4 independent benchmark engine."""

from __future__ import annotations

import os
import json
from itertools import combinations
import math

from backend.backtest.performance_analysis import (
    analyze_equity,
    analyze_advanced,
)
import time
import statistics
import threading

from decimal import Decimal
from numbers import Integral, Real

from backend.computing.computing_profile import ComputingBackend

from datetime import date
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from backend.backtest.backtest_environment import load_environment
from backend.backtest.backtest_runner import (
    BacktestResult,
    BacktestSummary,
)

from backend.backtest.numerical.numerical_full_result import (
    NumericalFullResult,
)
from backend.backtest.backtest_profiler import (
    aggregate_profiles,
)
from backend.computing.computing_engine import ComputingEngine
from backend.computing.computing_profile import (
    ComputingProfile,
    ExecutionMode,
)
from backend.backtest.backtest_task import (
    run_backtest_task,
    initialize_backtest_worker,
    run_initialized_backtest_task,
    run_profiled_backtest_task,
    run_profiled_initialized_backtest_task,
)

try:
    import psutil
except ImportError:
    psutil = None


TAIPEI = ZoneInfo("Asia/Taipei")


# ==========================================
# 行情載入
# ==========================================

def resolve_instrument_id(params):
    instrument = params["instrument"]

    if params["source_mode"] == "yfinance":
        symbol = instrument.strip().upper()

        if not symbol.endswith(".TW") or not symbol[:-3].isdigit():
            raise ValueError(
                f"無效的 TWSE 股票代碼：{instrument}"
            )

        return "TWSE:" + symbol[:-3]

    return instrument


def load_market_data(params):

    source = params["source_mode"]
    instrument = params["instrument"]

    start = date.fromisoformat(params["start_date"])
    end = date.fromisoformat(params["end_date"])

    if source == "yfinance":

        from backend.market.yfinance_backtest import (
            download_twse_snapshot,
        )

        frame, audit = download_twse_snapshot(
            instrument.strip().upper(),
            start,
            end,
            missing_data_policy=params["missing_data_policy"],
        )

        expected_instrument = resolve_instrument_id(params)

        if not frame["instrument_id"].eq(
            expected_instrument
        ).fillna(False).all():

            raise ValueError(
                f"下載股票代碼與回測標的不一致。\n"
                f"預期：{expected_instrument!r}\n"
                f"實際：{frame['instrument_id'].unique().tolist()!r}"
            )

    elif source == "sqlite":

        from frontend.pages.backtest_page import load_ioc_sqlite_bars

        selected_instrument, provider, batch_id = (
            params["batch_selection"]
        )

        if selected_instrument != instrument:
            raise ValueError("SQLite 股票代碼不一致。")

        frame, exclusions = load_ioc_sqlite_bars(
            filename=params["database_filename"],
            instrument_id=selected_instrument,
            source=provider,
            batch_id=batch_id,
            delay_seconds=0,
        )

    elif source == "csv":

        frame = pd.read_csv(
            params["csv_filename"],
            dtype={
                "instrument_id": "string",
                "open": "string",
                "close": "string",
            },
        )

    else:

        raise ValueError(f"不支援的資料來源：{source}")

    if params["filter_dates"]:

        if source in ("sqlite", "yfinance"):

            local_dates = pd.to_datetime(
                frame["trading_date"],
                errors="raise",
            ).dt.date

        else:

            for value in frame["timestamp"]:

                if pd.Timestamp(value).tzinfo is None:
                    raise ValueError("timestamp 必須包含時區。")

            local_dates = pd.to_datetime(
                frame["timestamp"],
                utc=True,
            ).dt.tz_convert(TAIPEI).dt.date

        mask = (
            (local_dates >= start)
            & (local_dates <= end)
        )

        frame = frame.loc[mask].copy()

        for column in (
            "open_at",
            "timestamp",
            "available_at",
        ):

            event_dates = pd.to_datetime(
                frame[column],
                utc=True,
                errors="raise",
            ).dt.tz_convert(TAIPEI).dt.date

            if not event_dates.between(start, end).all():

                raise ValueError(
                    f"{column} 包含日期篩選範圍外的事件。"
                )

    if frame.empty:
        raise ValueError("選取期間沒有行情資料。")

    return frame


# ==========================================
# CPU 與記憶體監控
# ==========================================

class ResourceMonitor:

    def __init__(
        self,
        enabled=True,
        interval=0.5,
    ):

        self.enabled = enabled and psutil is not None
        self.interval = interval

        self._stop = threading.Event()
        self._thread = None

        self._processes = {}
        self.cpu_samples = []
        self.peak_rss = 0
        self.peak_processes = 0

    def _sample(self):

        root = psutil.Process(os.getpid())

        while not self._stop.is_set():

            try:

                processes = [
                    root,
                    *root.children(recursive=True),
                ]

                total_cpu = 0.0
                total_rss = 0
                active = set()

                for process in processes:

                    try:

                        pid = process.pid

                        active.add(pid)

                        if pid not in self._processes:

                            self._processes[pid] = process
                            process.cpu_percent(None)

                        tracked = self._processes[pid]

                        total_cpu += tracked.cpu_percent(None)

                        total_rss += (
                            tracked.memory_info().rss
                        )

                    except (
                        psutil.NoSuchProcess,
                        psutil.AccessDenied,
                    ):
                        continue

                self._processes = {
                    pid: process
                    for pid, process
                    in self._processes.items()
                    if pid in active
                }

                logical_cores = os.cpu_count() or 1

                self.cpu_samples.append(
                    total_cpu / logical_cores
                )

                self.peak_rss = max(
                    self.peak_rss,
                    total_rss,
                )

                self.peak_processes = max(
                    self.peak_processes,
                    len(processes),
                )

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
            ):
                pass

            self._stop.wait(self.interval)

    def start(self):

        if not self.enabled:
            return

        self._thread = threading.Thread(
            target=self._sample,
            daemon=True,
        )

        self._thread.start()

    def stop(self):

        if not self.enabled:
            return

        self._stop.set()

        if self._thread is not None:
            self._thread.join()

    def report(self):

        if not self.enabled:

            return {
                "cpu_percent": None,
                "peak_rss_mb": None,
                "peak_processes": None,
            }

        samples = self.cpu_samples[1:]

        return {
            "cpu_percent": (
                statistics.mean(samples)
                if samples else None
            ),
            "peak_rss_mb": (
                self.peak_rss / 1024**2
            ),
            "peak_processes": self.peak_processes,
        }


# ==========================================
# 結果一致性
# ==========================================

def compare_results(reference, current):

    if len(reference) != len(current):
        raise AssertionError("結果數量不一致。")

    fields = (
        "final_cash",
        "final_positions",
        "orders",
        "fills",
        "rejections",
        "pending_orders",
    )

    for expected, actual in zip(reference, current):

        params_a, result_a, error_a = expected
        params_b, result_b, error_b = actual

        if params_a != params_b:
            raise AssertionError("參數順序不一致。")

        if error_a or error_b:
            raise AssertionError("回測包含失敗任務。")

        if (
            isinstance(result_a, BacktestSummary)
            or isinstance(result_b, BacktestSummary)
        ):
            if not (
                isinstance(result_a, BacktestSummary)
                and isinstance(result_b, BacktestSummary)
            ):
                raise AssertionError(
                    "回測結果輸出模式不一致。"
                )

            if result_a != result_b:
                raise AssertionError(
                    f"{params_a}：摘要結果不一致。"
                )

            continue

        for field in fields:

            if getattr(result_a, field) != getattr(
                result_b, field
            ):

                raise AssertionError(
                    f"{params_a}：{field} 不一致。"
                )

        pd.testing.assert_frame_equal(
            result_a.equity_curve,
            result_b.equity_curve,
            check_exact=True,
        )

    return True


# ==========================================
# 單輪效能測試
# ==========================================

BACKEND_REL_TOL = 1e-9
BACKEND_ABS_TOL = 1e-8

def _compare_value(
    expected,
    actual,
    path,
    approximate=True,
):

    if expected is None or actual is None:

        consistent = expected is actual

    elif isinstance(expected, dict):

        if not isinstance(actual, dict):
            raise AssertionError(
                f"{path}: 類型不一致"
            )

        if expected.keys() != actual.keys():
            raise AssertionError(
                f"{path}: 欄位不一致"
            )

        for key in expected:

            _compare_value(
                expected[key],
                actual[key],
                f"{path}.{key}",
                approximate,
            )

        return

    elif isinstance(expected, bool):

        consistent = (
            isinstance(actual, bool)
            and expected == actual
        )

    elif isinstance(expected, Integral):

        consistent = expected == actual

    elif (
        approximate
        and isinstance(expected, (Decimal, Real))
        and isinstance(actual, (Decimal, Real))
    ):

        consistent = math.isclose(
            float(expected),
            float(actual),
            rel_tol=BACKEND_REL_TOL,
            abs_tol=BACKEND_ABS_TOL,
        )

    else:

        consistent = expected == actual

    if not consistent:

        raise AssertionError(
            f"{path}: Python={expected!r}, "
            f"NumPy={actual!r}"
        )

def _compare_order(expected, actual, path):

    for field in (
        "order_id",
        "instrument_id",
        "action",
        "quantity",
        "placed_at",
    ):

        _compare_value(
            getattr(expected, field),
            getattr(actual, field),
            f"{path}.{field}",
            approximate=False,
        )

def _compare_fill(expected, actual, path):

    exact_fields = (
        "order_id",
        "instrument_id",
        "action",
        "quantity",
        "filled_at",
    )

    numeric_fields = (
        "price",
        "fee",
        "tax",
    )

    for field in exact_fields:

        _compare_value(
            getattr(expected, field),
            getattr(actual, field),
            f"{path}.{field}",
            approximate=False,
        )

    for field in numeric_fields:

        _compare_value(
            getattr(expected, field),
            getattr(actual, field),
            f"{path}.{field}",
        )

def _compare_sequences(
    expected,
    actual,
    comparator,
    path,
):

    if len(expected) != len(actual):

        raise AssertionError(
            f"{path}: 紀錄數量不一致"
        )

    for index, (left, right) in enumerate(
        zip(expected, actual)
    ):

        comparator(
            left,
            right,
            f"{path}[{index}]",
        )

def _compare_rejection(expected, actual, path):

    _compare_order(
        expected.order,
        actual.order,
        path,
    )

    _compare_value(
        expected.reason,
        actual.reason,
        f"{path}.reason",
        approximate=False,
    )

def compare_backend_results(
    reference,
    current,
    initial_cash,
):

    if len(reference) != len(current):
        raise AssertionError("結果數量不一致。")

    metric_keys = (
        "initial_equity",
        "final_equity",
        "absolute_return",
        "total_return_pct",
        "max_drawdown_pct",
        "highest_equity",
        "lowest_equity",
        "equity_points",
        "cagr",
        "sharpe",
        "completed_trades",
        "win_rate",
        "average_trade_return_pct",
        "profit_factor",
        "open_positions",
    )

    for expected, actual in zip(
        reference,
        current,
    ):

        params_a, a, error_a = expected
        params_b, b, error_b = actual

        if params_a != params_b:
            raise AssertionError(
                "參數順序不一致。"
            )

        if error_a or error_b:
            raise AssertionError(
                "回測包含失敗任務。"
            )

        full_result_types = (
            BacktestResult,
            NumericalFullResult,
        )

        a_is_summary = isinstance(
            a, BacktestSummary
        )

        b_is_summary = isinstance(
            b, BacktestSummary
        )

        a_is_full = isinstance(
            a, full_result_types
        )

        b_is_full = isinstance(
            b, full_result_types
        )

        if not (
            a_is_summary or a_is_full
        ):

            raise AssertionError(
                f"不支援的參考結果類型："
                f"{type(a).__name__}"
            )

        if not (
            b_is_summary or b_is_full
        ):

            raise AssertionError(
                f"不支援的比較結果類型："
                f"{type(b).__name__}"
            )

        if not (
            (a_is_summary and b_is_summary)
            or (a_is_full and b_is_full)
        ):

            raise AssertionError(
                "回測結果輸出模式不一致。"
            )

        path = str(params_a)

        _compare_value(
            a.final_cash,
            b.final_cash,
            f"{path}.final_cash",
        )

        _compare_value(
            a.final_positions,
            b.final_positions,
            f"{path}.final_positions",
            approximate=False,
        )

        if isinstance(a, BacktestSummary):

            for key in (
                "order_count",
                "fill_count",
                "rejection_count",
                "pending_order_count",
            ):

                _compare_value(
                    getattr(a, key),
                    getattr(b, key),
                    f"{path}.{key}",
                    approximate=False,
                )

            metrics_a = a.performance
            metrics_b = b.performance

            if metrics_a.keys() == metrics_b.keys():

                _compare_value(
                    metrics_a,
                    metrics_b,
                    f"{path}.performance",
                )

        else:

            _compare_sequences(
                a.orders,
                b.orders,
                _compare_order,
                f"{path}.orders",
            )

            _compare_sequences(
                a.fills,
                b.fills,
                _compare_fill,
                f"{path}.fills",
            )

            _compare_sequences(
                a.rejections,
                b.rejections,
                _compare_rejection,
                f"{path}.rejections",
            )

            _compare_sequences(
                a.pending_orders,
                b.pending_orders,
                _compare_order,
                f"{path}.pending_orders",
            )

            equity_a = a.equity_curve
            equity_b = b.equity_curve

            if len(equity_a) != len(equity_b):

                raise AssertionError(
                    f"{path}: 資產曲線長度不一致"
                )

            for index, (left, right) in enumerate(
                zip(
                    equity_a.itertuples(index=False),
                    equity_b.itertuples(index=False),
                )
            ):

                _compare_value(
                    left.as_of,
                    right.as_of,
                    f"{path}.equity[{index}].as_of",
                    approximate=False,
                )

                for field in ("cash", "equity"):

                    _compare_value(
                        getattr(left, field),
                        getattr(right, field),
                        f"{path}.equity[{index}].{field}",
                    )

            metrics_a = {
                **analyze_equity(
                    equity_a,
                    initial_cash,
                ),
                **analyze_advanced(
                    equity_a,
                    a.fills,
                ),
            }

            metrics_b = {
                **analyze_equity(
                    equity_b,
                    initial_cash,
                ),
                **analyze_advanced(
                    equity_b,
                    b.fills,
                ),
            }

        for key in metric_keys:

            _compare_value(
                metrics_a[key],
                metrics_b[key],
                f"{path}.{key}",
                approximate=(
                    key != "open_positions"
                ),
            )

    return True

def compare_output_modes(
    full_results,
    summary_results,
    initial_cash,
    approximate=False,
):
    if len(full_results) != len(summary_results):
        raise AssertionError("結果數量不一致。")

    for full_row, summary_row in zip(
        full_results, summary_results
    ):
        params_a, full, error_a = full_row
        params_b, summary, error_b = summary_row

        if params_a != params_b:
            raise AssertionError("參數順序不一致。")

        if error_a or error_b:
            raise AssertionError("回測包含失敗任務。")

        if not isinstance(summary, BacktestSummary):
            raise AssertionError("摘要結果類型錯誤。")

        expected = {
            "final_cash": full.final_cash,
            "final_positions": full.final_positions,
            "order_count": len(full.orders),
            "fill_count": len(full.fills),
            "rejection_count": len(full.rejections),
            "pending_order_count": len(full.pending_orders),
        }

        for key, value in expected.items():
            if approximate and key == "final_cash":
                _compare_value(
                    value,
                    summary.final_cash,
                    f"{params_a}.{key}",
                )
                continue

            if getattr(summary, key) != value:
                raise AssertionError(
                    f"{params_a}：{key} 不一致。"
                )

        basic = analyze_equity(
            full.equity_curve,
            initial_cash,
        )

        advanced = analyze_advanced(
            full.equity_curve,
            full.fills,
        )

        expected_metrics = dict(basic)

        for key in (
            "cagr",
            "sharpe",
            "completed_trades",
            "win_rate",
            "average_trade_return_pct",
            "profit_factor",
            "open_positions",
        ):
            expected_metrics[key] = advanced[key]

        for key, expected_value in expected_metrics.items():
            actual_value = summary.performance[key]

            if approximate:
                _compare_value(
                    expected_value,
                    actual_value,
                    f"{params_a}.{key}",
                    approximate=(
                        key != "open_positions"
                    ),
                )

                continue

            if (
                expected_value is None
                or actual_value is None
            ):
                consistent = (
                    expected_value is actual_value
                )

            elif isinstance(expected_value, float):
                consistent = math.isclose(
                    expected_value,
                    float(actual_value),
                    rel_tol=1e-9,
                    abs_tol=1e-12,
                )

            else:
                consistent = expected_value == actual_value

            if not consistent:
                raise AssertionError(
                    f"{params_a}：{key} 不一致，"
                    f"FULL={expected_value!r}，"
                    f"SUMMARY={actual_value!r}"
                )

    return True

def run_single_benchmark(
    params,
    frame,
    mode,
    workers,
    monitor_resources,
    progress_callback=None,
):

    preparation_start = time.perf_counter()

    parameter_sets = params["parameter_sets"]

    profiling = params.get(
        "profiling", False
    )

    if profiling and mode != "multiprocessing":

        raise ValueError(
            "Profiling currently requires multiprocessing."
        )

    if profiling and not parameter_sets:

        raise ValueError(
            "Profiling requires at least one task."
        )

    instrument_id = resolve_instrument_id(params)

    settings = {
        "initial_cash": params["initial_cash"],
        "commission_rate": params["commission_rate"],
        "sell_tax_rate": params["sell_tax_rate"],
        "backend": params.get(
            "backend", "python"
        ),

        "allow_backend_fallback": False,

        "verify_signals": params.get(
            "verify_signals", False
        ),
        "result_mode": params.get(
            "result_mode", "full"
        ),
    }

    profile = ComputingProfile(
        backend=ComputingBackend(
            settings["backend"]
        ),
        execution=ExecutionMode(mode),
        max_workers=workers,
    )

    if mode == "multiprocessing":

        task_function = run_initialized_backtest_task

        tasks = [
            (
                instrument_id,
                params["strategy_key"],
                parameters,
                settings,
            )
            for parameters in parameter_sets
        ]

        engine_options = {
            "initializer": initialize_backtest_worker,
            "initargs": (frame,),
        }

    else:

        task_function = run_backtest_task

        tasks = [
            (
                instrument_id,
                frame,
                params["strategy_key"],
                parameters,
                settings,
            )
            for parameters in parameter_sets
        ]

        engine_options = {}

    if profiling:

        task_function = (
            run_profiled_initialized_backtest_task
        )

    preparation_seconds = (
        time.perf_counter() - preparation_start
    )

    monitor = ResourceMonitor(
        enabled=monitor_resources,
    )

    monitor.start()

    start = time.perf_counter()

    round_started_ns = time.perf_counter_ns()

    engine_start_seconds = None

    execution_seconds = None

    shutdown_seconds = None

    execution_started_ns = None

    execution_finished_ns = None

    try:

        startup_begin = time.perf_counter()

        with ComputingEngine(
            profile,
            **engine_options,
        ) as engine:

            engine_start_seconds = (
                time.perf_counter()
                - startup_begin
            )

            execution_started_ns = (
                time.perf_counter_ns()
            )

            results = engine.execute_tasks(
                task_function,
                tasks,
                progress_callback=progress_callback,
            )["results"]

            execution_finished_ns = (
                time.perf_counter_ns()
            )

            execution_seconds = (
                execution_finished_ns
                - execution_started_ns
            ) / 1e9

        shutdown_seconds = (
            time.perf_counter_ns()
            - execution_finished_ns
        ) / 1e9

    finally:

        elapsed = (
            time.perf_counter()
            - start
        )

        monitor.stop()

    profiling_report = None

    if profiling:

        profiles = [
            report
            for _, report in results
        ]

        results = [
            row
            for row, _ in results
        ]

        profiling_report = (
            aggregate_profiles(profiles)
        )

        first_task_ns = min(
            row["task_started_ns"]
            for row in profiles
        )

        last_task_ns = max(
            row["task_finished_ns"]
            for row in profiles
        )

        initialization_times = {}

        for item in profiles:

            timestamp = item.get(
                "worker_initialized_at_ns"
            )

            if timestamp is not None:

                initialization_times[
                    item["pid"]
                ] = timestamp

        profiling_report.update({

            "engine_start_seconds":
                engine_start_seconds,

            "execution_seconds":
                execution_seconds,

            "shutdown_seconds":
                shutdown_seconds,

            "time_to_first_task_seconds":
                (
                    first_task_ns
                    - round_started_ns
                ) / 1e9,

            "worker_active_span_seconds":
                (
                    last_task_ns
                    - first_task_ns
                ) / 1e9,

            "last_task_to_results_seconds":
                (
                    execution_finished_ns
                    - last_task_ns
                ) / 1e9,

            "first_worker_ready_seconds":
                (
                    (
                        min(initialization_times.values())
                        - round_started_ns
                    ) / 1e9
                    if initialization_times
                    else None
                ),

            "last_worker_ready_seconds":
                (
                    (
                        max(initialization_times.values())
                        - round_started_ns
                    ) / 1e9
                    if initialization_times
                    else None
                ),

            "wall_seconds":
                elapsed,
        })

        profiling_report[
            "worker_task_occupancy"
        ] = (
            profiling_report["total_task_seconds"]
            / (workers * execution_seconds)
            if execution_seconds
            else None
        )

    errors = [
        str(error or "Missing result")
        for _, result, error in results
        if result is None or error is not None
    ]

    success_count = sum(
        result is not None and error is None
        for _, result, error in results
    )

    record = {
        "profiling": profiling,

        "engine_start_seconds":
            engine_start_seconds,

        "execution_seconds":
            execution_seconds,

        "shutdown_seconds":
            shutdown_seconds,

        "profiling_report":
            profiling_report,

        "backend": settings["backend"],

        "actual_backend": (
            settings["backend"]
            if success_count == len(tasks)
            else None
        ),

        "cross_backend_consistent": None,
        "mode": mode,
        "result_mode": settings["result_mode"],
        "workers": workers,
        "seconds": elapsed,
        "preparation_seconds": preparation_seconds,
        "task_count": len(tasks),
        "success_count": success_count,
        "failed_count": len(tasks) - success_count,
        "consistent": None,
        "error": "; ".join(errors[:3]),
        **monitor.report(),
    }

    return record, results


# ==========================================
# 完整測試流程
# ==========================================

def run_benchmark_suite(
    params,
    worker_counts,
    repeats=3,
    include_sequential=False,
    verify_results=True,
    monitor_resources=True,
    stop_event=None,
    status_callback=None,
    progress_callback=None,
    record_callback=None,
    result_modes=None,
    backends=None,
    verify_signals=False,
):

    if result_modes is None:

        result_modes = (
            params.get("result_mode", "full"),
        )

    result_modes = tuple(
        dict.fromkeys(result_modes)
    )

    if (
        not result_modes
        or any(
            value not in ("full", "summary")
            for value in result_modes
        )
    ):

        raise ValueError("Invalid result_modes.")

    result_modes = tuple(
        value
        for value in ("full", "summary")
        if value in result_modes
    )

    if backends is None:

        backends = (
            params.get("backend", "python"),
        )

    backends = tuple(
        dict.fromkeys(backends)
    )

    if (
        not backends
        or any(
            value not in ("python", "numpy", "numba")
            for value in backends
        )
    ):

        raise ValueError("Invalid backends.")

    backends = tuple(
        value
        for value in ("python", "numpy", "numba")
        if value in backends
    )

    if repeats < 1:

        raise ValueError(
            "測試次數必須大於零。"
        )

    worker_counts = sorted(
        set(worker_counts)
    )

    if any(
        type(w) is not int
        or not 1 <= w <= 61
        for w in worker_counts
    ):

        raise ValueError(
            "Worker 數量必須介於 1～61。"
        )

    configurations = []

    if include_sequential:

        configurations.append(
            ("sequential", 1)
        )

    configurations.extend(
        ("multiprocessing", workers)
        for workers in worker_counts
    )

    if not configurations:

        raise ValueError(
            "沒有選擇任何運算配置。"
        )

    if stop_event is None:

        stop_event = threading.Event()

    def status(message):

        if status_callback:
            status_callback(message)

    status("正在載入並固定行情資料……")

    load_start = time.perf_counter()

    frame = load_market_data(params)

    load_seconds = (
        time.perf_counter() - load_start
    )

    status(
        f"行情載入完成：{len(frame)} 筆，"
        f"耗時 {load_seconds:.2f} 秒"
    )

    signal_verification_seconds = None

    signal_consistent = None

    # Signal verification runs outside the
    # timed benchmark rounds.

    if verify_signals and any(
        name in backends
        for name in ("numpy", "numba")
    ):

        status("正在獨立驗證數值化策略訊號……")

        from backend.computing.backend_registry import (
            BackendRegistry,
        )

        from backend.strategies.strategy_registry import (
            create_strategy_with_parameters,
        )

        registry = BackendRegistry()
        registry.discover()

        backend = registry.create_backend(
            "numpy"
        )

        verify_start = time.perf_counter()

        instrument = resolve_instrument_id(
            params
        )

        history, market_data = (
            backend.execute(
                "prepare_backtest_data",
                instrument,
                frame,
            )
        )

        for parameters in params["parameter_sets"]:

            if stop_event.is_set():
                return []

            strategy = create_strategy_with_parameters(
                params["strategy_key"],
                parameters,
            )

            backend.execute(
                "prepare_strategy_signals",
                strategy,
                history,
                market_data,
                verify=True,
            )

        signal_verification_seconds = (
            time.perf_counter() - verify_start
        )

        signal_consistent = True

        del history, market_data

    records = []

    references = {}
    backend_pair_checks = {}

    total_rounds = (
        len(configurations)
        * repeats
        * len(result_modes)
        * len(backends)
    )

    current_round = 0

    for repeat in range(1, repeats + 1):

        for mode, workers in configurations:

            for backend_name in backends:

                for result_mode in result_modes:

                    if stop_event.is_set():
                        return records

                    current_round += 1

                    status(
                        f"第 {current_round}/"
                        f"{total_rounds} 輪 | "
                        f"{backend_name.upper()} | "
                        f"{result_mode.upper()} | "
                        f"{mode} | {workers} Workers"
                    )

                    round_params = dict(params)

                    round_params["backend"] = (
                        backend_name
                    )

                    round_params["result_mode"] = (
                        result_mode
                    )

                    round_params["verify_signals"] = False

                    def progress(completed, total):

                        if progress_callback:

                            progress_callback(
                                completed,
                                total,
                                current_round,
                                total_rounds,
                            )

                    try:

                        record, results = (
                            run_single_benchmark(
                                round_params,
                                frame,
                                mode,
                                workers,
                                monitor_resources,
                                progress_callback=progress,
                            )
                        )

                        verify_start = (
                            time.perf_counter()
                        )

                        record[
                            "cross_mode_consistent"
                        ] = None

                        record[
                            "cross_backend_consistent"
                        ] = None

                        if (
                            verify_results
                            and record["failed_count"] == 0
                        ):

                            key = (
                                backend_name,
                                result_mode,
                            )

                            try:

                                if key in references:

                                    compare_results(
                                        references[key],
                                        results,
                                    )

                                else:

                                    references[key] = results

                                record["consistent"] = True

                            except AssertionError as exc:

                                record["consistent"] = False
                                record["error"] = str(exc)

                        record["verification_seconds"] = (
                            time.perf_counter()
                            - verify_start
                        )

                        del results

                    except Exception as exc:

                        record = {
                            "mode": mode,
                            "workers": workers,
                            "seconds": None,
                            "task_count": len(
                                params["parameter_sets"]
                            ),
                            "success_count": 0,
                            "failed_count": len(
                                params["parameter_sets"]
                            ),
                            "consistent": None,
                            "cross_mode_consistent": None,
                            "cross_backend_consistent": None,
                            "actual_backend": None,
                            "error": str(exc),
                        }

                    record["backend"] = backend_name
                    record["result_mode"] = result_mode
                    record["repeat"] = repeat
                    record["round"] = current_round
                    record["load_seconds"] = load_seconds

                    record[
                        "signal_consistent"
                    ] = (
                        signal_consistent
                        if backend_name in ("numpy", "numba")
                        else None
                    )

                    record[
                        "signal_verification_seconds"
                    ] = (
                        signal_verification_seconds
                        if backend_name in ("numpy", "numba")
                        else None
                    )

                    records.append(record)

                    # Compare each available reference
                    # pair outside benchmark timing.

                    if verify_results:

                        for selected_backend in backends:

                            full_key = (
                                selected_backend,
                                "full",
                            )

                            summary_key = (
                                selected_backend,
                                "summary",
                            )

                            if (
                                full_key not in references
                                or summary_key not in references
                            ):
                                continue

                            affected = [
                                item
                                for item in records
                                if (
                                    item["backend"]
                                    == selected_backend
                                    and item.get(
                                        "consistent"
                                    ) is True
                                )
                            ]

                            checked = [
                                item
                                for item in affected
                                if item.get(
                                    "cross_mode_consistent"
                                ) is not None
                            ]

                            if checked:

                                valid = checked[0][
                                    "cross_mode_consistent"
                                ]

                                message = checked[0].get(
                                    "cross_mode_error"
                                )

                            else:

                                valid = True
                                message = None

                                try:

                                    compare_output_modes(
                                        references[full_key],
                                        references[summary_key],
                                        params["initial_cash"],
                                        approximate=(
                                            selected_backend
                                            in ("numpy", "numba")
                                        ),
                                    )

                                except AssertionError as exc:

                                    valid = False
                                    message = str(exc)

                            for item in affected:

                                item[
                                    "cross_mode_consistent"
                                ] = valid

                                item[
                                    "cross_mode_error"
                                ] = message

                        for selected_mode in result_modes:

                            available = [
                                name
                                for name in backends
                                if (
                                    name,
                                    selected_mode,
                                ) in references
                            ]

                            expected_pairs = list(
                                combinations(
                                    backends,
                                    2,
                                )
                            )

                            for left, right in combinations(
                                available,
                                2,
                            ):

                                pair_key = (
                                    selected_mode,
                                    left,
                                    right,
                                )

                                if pair_key in backend_pair_checks:
                                    continue

                                try:

                                    compare_backend_results(
                                        references[
                                            (left, selected_mode)
                                        ],
                                        references[
                                            (right, selected_mode)
                                        ],
                                        params["initial_cash"],
                                    )

                                    backend_pair_checks[
                                        pair_key
                                    ] = {
                                        "consistent": True,
                                        "error": None,
                                    }

                                except AssertionError as exc:

                                    backend_pair_checks[
                                        pair_key
                                    ] = {
                                        "consistent": False,
                                        "error": str(exc),
                                    }

                            for item in records:

                                if (
                                    item["result_mode"]
                                    != selected_mode
                                    or item.get("consistent")
                                    is not True
                                ):
                                    continue

                                name = item["backend"]

                                checks = {}

                                for left, right in expected_pairs:

                                    if name not in (
                                        left, right
                                    ):
                                        continue

                                    other = (
                                        right
                                        if name == left
                                        else left
                                    )

                                    checks[other] = (
                                        backend_pair_checks.get(
                                            (
                                                selected_mode,
                                                left,
                                                right,
                                            )
                                        )
                                    )

                                item["cross_backend_checks"] = checks

                                failures = [
                                    check["error"]
                                    for check in checks.values()
                                    if check is not None
                                    and not check["consistent"]
                                ]

                                if failures:

                                    item[
                                        "cross_backend_consistent"
                                    ] = False

                                    item[
                                        "cross_backend_error"
                                    ] = "; ".join(failures)

                                elif checks and all(
                                    check is not None
                                    for check in checks.values()
                                ):

                                    item[
                                        "cross_backend_consistent"
                                    ] = True

                                    item[
                                        "cross_backend_error"
                                    ] = None

                                else:

                                    item[
                                        "cross_backend_consistent"
                                    ] = None

                                    item[
                                        "cross_backend_error"
                                    ] = None

                    if record_callback:

                        record_callback(record.copy())

    return records


# ==========================================
# 統計摘要
# ==========================================

def summarize_records(records):

    groups = {}

    for record in records:

        if record.get("profiling", False):
            continue

        if record.get("error"):
            continue

        if record.get("failed_count", 0):
            continue

        if record.get("consistent") is False:
            continue

        if record.get("cross_mode_consistent") is False:
            continue

        if record.get("cross_backend_consistent") is False:
            continue

        if record.get("signal_consistent") is False:
            continue

        if record.get("seconds") is None:
            continue

        key = (
            record.get("backend", "python"),
            record.get("result_mode", "full"),
            record["mode"],
            record["workers"],
        )

        groups.setdefault(key, []).append(record)

    summary = []

    for (
        backend,
        result_mode,
        mode,
        workers,
    ), rows in groups.items():

        baseline_records = groups.get(
            (
                backend,
                result_mode,
                "multiprocessing",
                1,
            ),
            [],
        )

        baseline = (
            statistics.median(
                r["seconds"]
                for r in baseline_records
            )
            if baseline_records else None
        )

        times = [
            row["seconds"] for row in rows
        ]

        cpu_values = [
            row["cpu_percent"]
            for row in rows
            if row.get("cpu_percent") is not None
        ]

        memory_values = [
            row["peak_rss_mb"]
            for row in rows
            if row.get("peak_rss_mb") is not None
        ]

        median = statistics.median(times)

        speedup = (
            baseline / median
            if baseline and median > 0 else None
        )

        summary.append({
            "backend": backend,
            "result_mode": result_mode,
            "mode": mode,
            "workers": workers,
            "runs": len(times),
            "mean_seconds": statistics.mean(times),
            "median_seconds": median,
            "std_seconds": (
                statistics.stdev(times)
                if len(times) > 1 else None
            ),
            "min_seconds": min(times),
            "max_seconds": max(times),
            "speedup": speedup,
            "efficiency_percent": (
                speedup / workers * 100
                if speedup is not None
                and mode == "multiprocessing"
                else None
            ),
            "mean_cpu_percent": (
                statistics.mean(cpu_values)
                if cpu_values else None
            ),
            "peak_rss_mb": (
                max(memory_values)
                if memory_values else None
            ),
        })

    lookup = {
        (
            row["backend"],
            row["result_mode"],
            row["mode"],
            row["workers"],
        ): row
        for row in summary
    }

    for row in summary:

        full = lookup.get(
            (row["backend"], "full", row["mode"], row["workers"])
        )

        compact = lookup.get(
            (row["backend"], "summary", row["mode"], row["workers"])
        )

        row["output_speedup"] = None
        row["memory_reduction_mb"] = None
        row["memory_reduction_pct"] = None

        if (
            full is None
            or compact is None
            or row["result_mode"] != "summary"
        ):
            continue

        if compact["median_seconds"] > 0:
            row["output_speedup"] = (
                full["median_seconds"]
                / compact["median_seconds"]
            )

        full_memory = full.get("peak_rss_mb")
        compact_memory = compact.get("peak_rss_mb")

        if (
            full_memory is not None
            and compact_memory is not None
        ):
            row["memory_reduction_mb"] = (
                full_memory - compact_memory
            )

            if full_memory > 0:
                row["memory_reduction_pct"] = (
                    (full_memory - compact_memory)
                    / full_memory * 100
                )

    for row in summary:

        row["backend_speedup"] = None

        row["backend_memory_reduction_pct"] = None

        if row["backend"] != "numpy":
            continue

        reference = lookup.get((
            "python",
            row["result_mode"],
            row["mode"],
            row["workers"],
        ))

        if reference is None:
            continue

        if row["median_seconds"] > 0:

            row["backend_speedup"] = (
                reference["median_seconds"]
                / row["median_seconds"]
            )

        old_memory = reference.get(
            "peak_rss_mb"
        )

        new_memory = row.get(
            "peak_rss_mb"
        )

        if (
            old_memory is not None
            and new_memory is not None
            and old_memory > 0
        ):

            row[
                "backend_memory_reduction_pct"
            ] = (
                (old_memory - new_memory)
                / old_memory * 100
            )

    for row in summary:

        row["jit_speedup"] = None

        if row["backend"] != "numba":
            continue

        reference = lookup.get((
            "numpy",
            row["result_mode"],
            row["mode"],
            row["workers"],
        ))

        if (
            reference is not None
            and row["median_seconds"] > 0
        ):

            row["jit_speedup"] = (
                reference["median_seconds"]
                / row["median_seconds"]
            )

    return summary


# ==========================================
# 匯出報告
# ==========================================

def export_report(directory, records):

    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)

    raw_path = directory / "benchmark_raw.csv"
    summary_path = directory / "benchmark_summary.csv"

    pd.DataFrame(records).to_csv(
        raw_path,
        index=False,
        encoding="utf-8-sig",
    )

    pd.DataFrame(
        summarize_records(records)
    ).to_csv(
        summary_path,
        index=False,
        encoding="utf-8-sig",
    )

    profiling_records = [
        record
        for record in records
        if record.get("profiling_report")
        is not None
    ]

    if profiling_records:

        profile_path = (
            directory
            / "benchmark_profiling.json"
        )

        profile_path.write_text(
            json.dumps(
                profiling_records,
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        stage_rows = []

        worker_rows = []

        round_rows = []

        for record in profiling_records:

            report = record[
                "profiling_report"
            ]

            metadata = {
                "round": record["round"],
                "backend": record["backend"],
                "result_mode": record["result_mode"],
                "workers": record["workers"],
            }

            for stage in report["stages"]:

                stage_rows.append({
                    **metadata,
                    **stage,
                })

            for worker in report["workers"]:

                worker_rows.append({
                    **metadata,
                    **worker,
                })

            round_rows.append({
                **metadata,

                **{
                    key: value

                    for key, value
                    in report.items()

                    if key not in (
                        "stages",
                        "workers",
                        "counters",
                    )
                },

                **report["counters"],
            })

        for filename, rows in (

            (
                "benchmark_profile_stages.csv",
                stage_rows,
            ),

            (
                "benchmark_profile_workers.csv",
                worker_rows,
            ),

            (
                "benchmark_profile_rounds.csv",
                round_rows,
            ),
        ):

            pd.DataFrame(rows).to_csv(
                directory / filename,

                index=False,

                encoding="utf-8-sig",
            )

    return raw_path, summary_path


# ==========================================
# CLI 入口
# ==========================================

def main():

    import argparse

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--environment",
        required=True,
    )

    parser.add_argument(
        "--workers",
        nargs="+",
        type=int,
        default=[8, 12, 16],
    )

    parser.add_argument(
        "--repeats",
        type=int,
        default=3,
    )

    parser.add_argument(
        "--sequential",
        action="store_true",
    )

    parser.add_argument(
        "--result-mode",
        choices=("full", "summary", "both"),
        default="full",
    )

    parser.add_argument(
        "--backends",
        nargs="+",
        choices=("python", "numpy", "numba"),
        default=["python"],
    )

    parser.add_argument(
        "--verify-signals",
        action="store_true",
    )

    parser.add_argument(
        "--profile",
        action="store_true",
    )

    args = parser.parse_args()

    params = load_environment(args.environment)
    result_modes = (
        ("full", "summary")
        if args.result_mode == "both"
        else (args.result_mode,)
    )

    params["result_mode"] = result_modes[0]
    params["profiling"] = args.profile

    records = run_benchmark_suite(
        params=params,
        worker_counts=args.workers,
        result_modes=result_modes,
        backends=args.backends,
        verify_signals=args.verify_signals,
        repeats=args.repeats,
        include_sequential=args.sequential,
        status_callback=print,
        record_callback=print,
    )

    print(
        pd.DataFrame(
            summarize_records(records)
        ).to_string(index=False)
    )

    export_report("benchmark_results", records)


if __name__ == "__main__":

    import multiprocessing

    multiprocessing.freeze_support()
    main()
