
"""B5-1 Numerical FULL result correctness tests."""

from __future__ import annotations

import gc
import json
import math
import multiprocessing
import pickle
import threading
import time
import traceback

from concurrent.futures import (
    ThreadPoolExecutor,
    ProcessPoolExecutor,
)

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from backend.backtest.backtest_runner import (
    BacktestResult,
    BacktestSummary,
)

from backend.backtest.numerical.numerical_full_result import (
    NumericalFullResult,
    DETAIL_NAMES,
)

from backend.backtest.numerical.numerical_backtest import (
    NumericalBacktestResult,
)

from backend.backtest.numerical.numerical_result_adapter import (
    convert_to_backtest_result,
    convert_to_backtest_summary,
    convert_to_numerical_full_result,
    adapt_numerical_result,
)

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_BUY,
    ACTION_SELL,
    STATUS_INSUFFICIENT_CASH,
)

from backend.backtest.numerical.numerical_performance import (
    initialize_performance,
    update_equity,
    update_fill,
    build_performance_summary,
)

from backend.computing.backend_registry import BackendRegistry

from backend.backtest.backtest_task import (
    run_backtest_task,
    initialize_backtest_worker,
    run_initialized_backtest_task,
)

from backend.backtest.backtest_task_plan import normalize_settings

from backend.strategies.strategy_registry import (
    create_strategy_with_parameters,
)

from backend.backtest.performance_analysis import (
    analyze_equity,
    analyze_advanced,
)

from benchmarks.benchmark_workers import (
    compare_backend_results,
    compare_output_modes,
)

from tests.test_backtest_task_plan import (
    make_test_markets,
    create_plan,
)


__version__ = "1.0.0"

WORKERS = 8
TIMEOUT = 120

DETAIL_PROPERTIES = (
    "orders",
    "fills",
    "rejections",
    "pending_orders",
    "equity_curve",
)

COUNT_FIELDS = (
    "order_count",
    "fill_count",
    "rejection_count",
    "pending_order_count",
)

OUTPUT_PATH = Path(
    "benchmark_results/test_numerical_full_result.json"
)


# ==========================================
# Assertion helpers
# ==========================================

def expect_error(function, exception):

    try:
        function()

    except exception:
        return

    raise AssertionError(
        f"Expected {exception.__name__}"
    )


def assert_immutable(array):

    assert isinstance(array, np.ndarray)
    assert not array.flags.writeable

    expect_error(
        lambda: array.setflags(write=True),
        ValueError,
    )

    if array.size:

        expect_error(
            lambda: array.flat.__setitem__(0, 999),
            ValueError,
        )


def assert_legacy_equal(expected, actual):

    assert isinstance(expected, BacktestResult)
    assert isinstance(actual, BacktestResult)

    for name in (
        "orders",
        "fills",
        "rejections",
        "pending_orders",
        "final_cash",
        "final_positions",
    ):

        assert getattr(expected, name) == getattr(
            actual, name
        ), name

    pd.testing.assert_frame_equal(
        expected.equity_curve,
        actual.equity_curve,
        check_exact=True,
    )


def assert_summary_equal(expected, actual):

    assert isinstance(expected, BacktestSummary)
    assert isinstance(actual, BacktestSummary)

    assert expected.performance == actual.performance
    assert expected.final_cash == actual.final_cash

    assert (
        expected.final_positions
        == actual.final_positions
    )

    for name in COUNT_FIELDS:

        assert getattr(expected, name) == getattr(
            actual, name
        ), name


def assert_numerical_equal(expected, actual):

    assert isinstance(actual, NumericalFullResult)

    assert expected.instrument_id == actual.instrument_id

    assert (
        expected.terminal_open_at
        == actual.terminal_open_at
    )

    assert expected.equity_count == actual.equity_count

    assert_summary_equal(
        expected.to_summary(),
        actual.to_summary(),
    )

    for name in DETAIL_NAMES:

        left = expected.get_detail(name)
        right = actual.get_detail(name)

        assert left.dtype == right.dtype
        assert left.shape == right.shape

        np.testing.assert_array_equal(
            left, right
        )


def assert_close(expected, actual):

    if expected is None or actual is None:

        assert expected is actual
        return

    assert math.isclose(
        float(expected),
        float(actual),
        rel_tol=1e-9,
        abs_tol=1e-8,
    ), (expected, actual)


def checked_task(row):

    parameters, result, error = row

    assert error is None, error
    assert result is not None

    return result


# ==========================================
# Backend fixtures
# ==========================================

def load_backend(name):

    registry = BackendRegistry()
    registry.discover()

    backend = registry.create_backend(name)

    assert backend.is_available(), name

    return backend


def prepare_case(markets, backend_name):

    plan = create_plan(
        markets,
        backend_name,
        "full",
    )

    task = plan.tasks[0]

    backend = load_backend(backend_name)

    history, market = backend.execute(
        "prepare_backtest_data",
        task.instrument,
        markets[task.instrument],
    )

    strategy = create_strategy_with_parameters(
        task.strategy_key,
        task.parameters,
    )

    signals = backend.execute(
        "prepare_strategy_signals",
        strategy,
        history,
        market,
    )

    return backend, market, signals, task


def run_backend_case(case, mode="full", **kwargs):

    backend, market, signals, task = case

    settings = task.settings

    return backend.execute(
        "backtest",
        market,
        signals,
        settings["initial_cash"],
        settings["commission_rate"],
        settings["sell_tax_rate"],
        mode,
        **kwargs,
    )


def build_raw_case(case):

    result = run_backend_case(
        case,
        raw_result=True,
    )

    assert isinstance(
        result,
        NumericalBacktestResult,
    )

    return result


# ==========================================
# Synthetic FULL fixture
# ==========================================

def synthetic_details():

    start = pd.Timestamp(
        "2024-01-02T01:00:00Z"
    ).value

    step = 86_400_000_000_000

    times = [
        start + index * step
        for index in range(5)
    ]

    details = {

        "order_meta": np.array(
            [
                [1, times[0], ACTION_BUY],
                [2, times[1], ACTION_SELL],
                [3, times[2], ACTION_BUY],
                [4, times[3], ACTION_BUY],
            ],
            dtype=np.int64,
        ),

        "order_quantities": np.array(
            [10, 10, 20, 30],
            dtype=np.float64,
        ),

        "fill_meta": np.array(
            [
                [1, times[1], ACTION_BUY],
                [2, times[2], ACTION_SELL],
            ],
            dtype=np.int64,
        ),

        "fill_values": np.array(
            [
                [10, 100, 0, 0],
                [10, 110, 0, 0],
            ],
            dtype=np.float64,
        ),

        "rejection_meta": np.array(
            [
                [
                    3,
                    times[3],
                    STATUS_INSUFFICIENT_CASH,
                ]
            ],
            dtype=np.int64,
        ),

        "pending_order_ids": np.array(
            [4],
            dtype=np.int64,
        ),

        "equity_times": np.array(
            times,
            dtype=np.int64,
        ),

        "equity_values": np.array(
            [
                [10000, 10000],
                [9000, 10000],
                [10100, 10100],
                [10100, 10100],
                [10100, 10100],
            ],
            dtype=np.float64,
        ),
    }

    return details


def synthetic_result():

    details = synthetic_details()

    summary = BacktestSummary(
        performance={
            "equity_points": 5,
            "fill_count": 2,
            "final_equity": Decimal("10100"),
            "open_positions": {},
        },
        final_cash=Decimal("10100"),
        final_positions={},
        order_count=4,
        fill_count=2,
        rejection_count=1,
        pending_order_count=1,
    )

    result = NumericalFullResult(
        instrument_id="TWSE:2330",
        terminal_open_at=int(
            details["equity_times"][-1]
        ),
        summary=summary,
        details=details,
    )

    return result, summary, details


# ==========================================
# T01: Result routing
# ==========================================

def test_result_routing(cases):

    for name, case in cases.items():

        full = run_backend_case(
            case, "full"
        )

        summary = run_backend_case(
            case, "summary"
        )

        assert isinstance(
            full, NumericalFullResult
        ), name

        assert isinstance(
            summary, BacktestSummary
        ), name

        assert full.result_mode == "full"
        assert full.has_details is True

        assert full.get_materialized_details() == ()

        for mode in ("full", "summary"):

            raw = run_backend_case(
                case,
                mode,
                raw_result=True,
                legacy_full_result=True,
            )

            assert isinstance(
                raw, NumericalBacktestResult
            )

            assert raw.result_mode == mode

            assert raw.has_details == (
                mode == "full"
            )


# ==========================================
# T02: Legacy routing
# ==========================================

def test_legacy_routing(cases):

    for case in cases.values():

        legacy = run_backend_case(
            case,
            "full",
            legacy_full_result=True,
        )

        assert isinstance(
            legacy, BacktestResult
        )

        summary = run_backend_case(
            case,
            "summary",
            legacy_full_result=True,
        )

        assert isinstance(
            summary, BacktestSummary
        )

        expected = run_backend_case(
            case, "summary"
        )

        assert_summary_equal(
            expected, summary
        )


# ==========================================
# T03: Complete performance
# ==========================================

def test_performance_summary(cases):

    for case in cases.values():

        raw = build_raw_case(case)

        result = convert_to_numerical_full_result(
            raw, case[1]
        )

        expected = convert_to_backtest_summary(
            raw
        )

        assert len(result.performance) == 33

        assert_summary_equal(
            expected,
            result.to_summary(),
        )

        assert_summary_equal(
            expected,
            result.summary,
        )

        summary = run_backend_case(
            case, "summary"
        )

        assert_summary_equal(
            expected, summary
        )

        copied = result.performance
        copied.clear()

        assert len(result.performance) == 33

        positions = result.final_positions
        positions["INVALID"] = Decimal(1)

        assert "INVALID" not in result.final_positions

        assert result.get_materialized_details() == ()


# ==========================================
# T04: Numerical detail correctness
# ==========================================

def test_detail_arrays(cases):

    for case in cases.values():

        raw = build_raw_case(case)
        market = case[1]

        full = convert_to_numerical_full_result(
            raw, market
        )

        assert set(full.details) == set(DETAIL_NAMES)

        for name in DETAIL_NAMES:

            if name == "equity_times":

                expected = market.event_times[
                    raw.details["equity_events"]
                ]

            else:

                expected = raw.details[name].copy()

                if name in (
                    "order_meta",
                    "fill_meta",
                    "rejection_meta",
                ):

                    expected[:, 1] = (
                        market.event_times[
                            expected[:, 1]
                        ]
                    )

            actual = full.get_detail(name)

            assert actual.dtype == expected.dtype

            np.testing.assert_array_equal(
                expected, actual
            )

        assert full.detail_memory_bytes == sum(
            array.nbytes
            for array in full.details.values()
        )

        assert sum(
            full.get_detail_memory_info().values()
        ) == full.detail_memory_bytes

        assert (
            full.order_count
            == full.fill_count
            + full.rejection_count
            + full.pending_order_count
        )

        assert full.get_materialized_details() == ()


# ==========================================
# T05: Immutable storage
# ==========================================

def test_immutable_storage():

    result, summary, details = synthetic_result()

    snapshots = {
        name: value.copy()
        for name, value in details.items()
    }

    for name in DETAIL_NAMES:

        assert_immutable(
            result.get_detail(name)
        )

        details[name].fill(0)

        np.testing.assert_array_equal(
            result.get_detail(name),
            snapshots[name],
        )

    summary.performance.clear()

    assert result.performance["equity_points"] == 5

    copied = result.performance
    copied["open_positions"]["INVALID"] = Decimal(1)

    assert (
        result.performance["open_positions"] == {}
    )

    expect_error(
        lambda: result.get_detail("invalid"),
        KeyError,
    )


# ==========================================
# T06: Lazy conversion
# ==========================================

def test_lazy_materialization():

    result, _, _ = synthetic_result()

    assert result.get_materialized_details() == ()

    result.to_summary()
    result.get_info()
    result.get_detail_memory_info()
    repr(result)
    result.details

    assert result.get_materialized_details() == ()

    for name in DETAIL_PROPERTIES:

        result.clear_detail_cache()

        getattr(result, name)

        assert result.get_materialized_details() == (
            name,
        ), name

    result.clear_detail_cache()

    for name in DETAIL_PROPERTIES:

        getattr(result, name)

    assert (
        result.get_materialized_details()
        == DETAIL_PROPERTIES
    )


# ==========================================
# T07: Detail cache reuse
# ==========================================

def test_cache_reuse():

    result, _, _ = synthetic_result()

    for name in DETAIL_PROPERTIES[:-1]:

        first = getattr(result, name)
        second = getattr(result, name)

        assert first is second, name

    first = result.equity_curve
    second = result.equity_curve

    assert first is not second

    pd.testing.assert_frame_equal(
        first, second, check_exact=True
    )

    assert (
        result.get_info()["materialized_detail_count"]
        == 5
    )


# ==========================================
# T08: Shared order objects
# ==========================================

def test_shared_orders():

    result, _, _ = synthetic_result()

    rejected = result.rejections
    pending = result.pending_orders

    assert result.get_materialized_details() == (
        "rejections",
        "pending_orders",
    )

    assert len(rejected) == 1
    assert len(pending) == 1

    orders = {
        order.order_id: order
        for order in result.orders
    }

    for entry in rejected:

        assert entry.order is orders[
            entry.order.order_id
        ]

    for order in pending:

        assert order is orders[
            order.order_id
        ]

    assert len(result._detail_cache["_order_objects"]) == 4

    assert "_order_lookup" in result._detail_cache


# ==========================================
# T09: Equity defensive copy
# ==========================================

def test_equity_copy():

    result, _, _ = synthetic_result()

    original = result.equity_curve

    modified = result.equity_curve

    assert original is not modified

    modified.loc[0, "cash"] = Decimal("999")
    modified.loc[0, "equity"] = Decimal("888")

    modified["extra"] = 0

    assert modified.loc[0, "cash"] == Decimal("999")
    assert modified.loc[0, "equity"] == Decimal("888")
    assert "extra" in modified.columns

    # Verify direct mutations before creating new frames.

    pd.testing.assert_frame_equal(
        original,
        result.equity_curve,
        check_exact=True,
    )

    # Avoid deprecated inplace operations.

    modified = modified.drop(index=1)

    modified = modified.rename(
        columns={"cash": "modified_cash"},
    )

    assert 1 not in modified.index
    assert "cash" not in modified.columns
    assert "modified_cash" in modified.columns

    pd.testing.assert_frame_equal(
        original,
        result.equity_curve,
        check_exact=True,
    )

    # Independently verify direct axis replacement.

    structural = result.equity_curve

    structural.columns = [
        f"modified_{name}"
        for name in structural.columns
    ]

    structural.index = pd.RangeIndex(
        start=100,
        stop=100 + len(structural),
    )

    assert "modified_cash" in structural.columns
    assert structural.index[0] == 100

    pd.testing.assert_frame_equal(
        original,
        result.equity_curve,
        check_exact=True,
    )


# ==========================================
# T10: Cache clearing
# ==========================================

def test_clear_cache():

    result, _, _ = synthetic_result()

    original_orders = result.orders

    original = result.to_backtest_result()

    assert len(
        result.get_materialized_details()
    ) == 5

    result.clear_detail_cache()

    assert result.get_materialized_details() == ()

    assert not result._detail_cache

    rebuilt = result.orders

    assert rebuilt == original_orders

    assert rebuilt is not original_orders

    assert rebuilt[0] is not original_orders[0]

    assert_legacy_equal(
        original,
        result.to_backtest_result(),
    )


# ==========================================
# T11: Legacy conversion
# ==========================================

def test_legacy_conversion(cases):

    for case in cases.values():

        raw = build_raw_case(case)
        market = case[1]

        expected = convert_to_backtest_result(
            raw, market
        )

        full = convert_to_numerical_full_result(
            raw, market
        )

        assert full.get_materialized_details() == ()

        actual = full.to_backtest_result()

        assert_legacy_equal(
            expected, actual
        )

        assert_legacy_equal(
            expected,
            adapt_numerical_result(raw, market),
        )

        assert (
            full.get_materialized_details()
            == DETAIL_PROPERTIES
        )


# ==========================================
# T12: Pickle round trip
# ==========================================

def test_pickle_roundtrip(cases):

    results = [
        synthetic_result()[0]
    ]

    results.extend(
        run_backend_case(case)
        for case in cases.values()
    )

    for result in results:

        cold_payload = pickle.dumps(
            result,
            protocol=pickle.HIGHEST_PROTOCOL,
        )

        assert result.get_materialized_details() == ()

        legacy = result.to_backtest_result()

        warm_payload = pickle.dumps(
            result,
            protocol=pickle.HIGHEST_PROTOCOL,
        )

        assert cold_payload == warm_payload

        restored = pickle.loads(warm_payload)

        assert restored.get_materialized_details() == ()

        assert not restored._detail_cache

        assert (
            restored._detail_cache_lock
            is not result._detail_cache_lock
        )

        assert_numerical_equal(
            result, restored
        )

        for name in DETAIL_NAMES:

            assert_immutable(
                restored.get_detail(name)
            )

        assert restored.get_materialized_details() == ()

        assert_legacy_equal(
            legacy,
            restored.to_backtest_result(),
        )


# ==========================================
# T13: Shared thread-safe cache
# ==========================================

def test_thread_safety():

    result, _, _ = synthetic_result()

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        barrier.wait(timeout=TIMEOUT)

        if index % 2:

            pending = result.pending_orders
            rejections = result.rejections
            orders = result.orders

        else:

            orders = result.orders
            rejections = result.rejections
            pending = result.pending_orders

        fills = result.fills
        equity = result.equity_curve

        equity.loc[0, "equity"] = Decimal(index)

        return (
            orders,
            fills,
            rejections,
            pending,
            equity,
        )

    with ThreadPoolExecutor(
        max_workers=WORKERS
    ) as executor:

        futures = [
            executor.submit(worker, index)
            for index in range(WORKERS)
        ]

        values = [
            future.result(timeout=TIMEOUT)
            for future in futures
        ]

    reference = values[0]

    for index, value in enumerate(values):

        for column in range(4):

            assert value[column] is reference[column]

        assert value[4].loc[
            0, "equity"
        ] == Decimal(index)

    assert result.equity_curve.loc[
        0, "equity"
    ] == Decimal("10000")

    assert (
        result.get_materialized_details()
        == DETAIL_PROPERTIES
    )

    assert len(
        result._detail_cache["_order_objects"]
    ) == 4


# ==========================================
# T14: Process transmission
# ==========================================

def process_roundtrip(result):

    initial_state = result.get_materialized_details()

    assert initial_state == ()

    result.to_backtest_result()

    return (
        result,
        initial_state,
        result.get_materialized_details(),
    )


def test_process_transmission(markets, cases):

    context = multiprocessing.get_context("spawn")

    fixture = synthetic_result()[0]

    expected = fixture.to_backtest_result()

    with ProcessPoolExecutor(
        max_workers=WORKERS,
        mp_context=context,
    ) as executor:

        futures = [
            executor.submit(
                process_roundtrip,
                fixture,
            )
            for _ in range(WORKERS)
        ]

        for future in futures:

            result, before, after = future.result(
                timeout=TIMEOUT
            )

            assert before == ()
            assert after == DETAIL_PROPERTIES

            assert result.get_materialized_details() == ()

            assert_numerical_equal(
                fixture, result
            )

            assert_legacy_equal(
                expected,
                result.to_backtest_result(),
            )

    # Actual initialized backtest worker path.

    with ProcessPoolExecutor(
        max_workers=WORKERS,
        mp_context=context,
        initializer=initialize_backtest_worker,
        initargs=(markets,),
    ) as executor:

        jobs = []

        for backend_name, case in cases.items():

            task = case[3]

            settings = dict(task.settings)

            settings["backend"] = backend_name
            settings["result_mode"] = "full"
            settings["legacy_full_result"] = False

            for _ in range(WORKERS):

                future = executor.submit(
                    run_initialized_backtest_task,
                    task.instrument,
                    task.strategy_key,
                    task.parameters,
                    settings,
                )

                jobs.append(
                    (backend_name, future)
                )

        references = {
            name: run_backend_case(case)
            for name, case in cases.items()
        }

        for name, future in jobs:

            result = checked_task(
                future.result(timeout=TIMEOUT)
            )

            assert result.get_materialized_details() == ()

            assert_numerical_equal(
                references[name], result
            )


# ==========================================
# T15: Task settings
# ==========================================

def test_task_settings(markets):

    assert normalize_settings({})[
        "legacy_full_result"
    ] is False

    assert normalize_settings({
        "legacy_full_result": True,
    })["legacy_full_result"] is True

    for invalid in (0, 1, "true", None):

        expect_error(
            lambda: normalize_settings({
                "legacy_full_result": invalid,
            }),
            TypeError,
        )

    expect_error(
        lambda: normalize_settings({
            "unknown_setting": True,
        }),
        ValueError,
    )

    initialize_backtest_worker(markets)

    for backend_name in (
        "python", "numpy", "numba"
    ):

        plan = create_plan(
            markets,
            backend_name,
            "full",
        )

        task = plan.tasks[0]

        for mode in ("full", "summary"):

            for legacy in (False, True):

                settings = dict(task.settings)

                settings["result_mode"] = mode
                settings["legacy_full_result"] = legacy

                expected_type = (
                    BacktestSummary
                    if mode == "summary"
                    else (
                        BacktestResult
                        if legacy or backend_name == "python"
                        else NumericalFullResult
                    )
                )

                independent = checked_task(
                    run_backtest_task(
                        task.instrument,
                        markets[task.instrument],
                        task.strategy_key,
                        task.parameters,
                        settings,
                    )
                )

                initialized = checked_task(
                    run_initialized_backtest_task(
                        task.instrument,
                        task.strategy_key,
                        task.parameters,
                        settings,
                    )
                )

                assert isinstance(
                    independent,
                    expected_type,
                )

                assert isinstance(
                    initialized,
                    expected_type,
                )

                if expected_type is NumericalFullResult:

                    assert_numerical_equal(
                        independent, initialized
                    )

                    assert (
                        initialized.get_materialized_details()
                        == ()
                    )

                elif expected_type is BacktestSummary:

                    assert_summary_equal(
                        independent, initialized
                    )

                else:

                    assert_legacy_equal(
                        independent, initialized
                    )


# ==========================================
# T16: Performance edge cases
# ==========================================

def make_performance(values, trades=()):

    floats, integers, quantities, costs = (
        initialize_performance(
            10000,
            fifo_capacity=16,
        )
    )

    start = pd.Timestamp(
        "2024-01-02T01:00:00Z"
    ).value

    for index, value in enumerate(values):

        update_equity(
            floats,
            integers,
            start + index * 86_400_000_000_000,
            19724 + index,
            float(value),
        )

    for action, quantity, price, fee, tax in trades:

        update_fill(
            floats,
            integers,
            quantities,
            costs,
            action,
            float(quantity),
            float(price),
            float(fee),
            float(tax),
        )

    return build_performance_summary(
        floats,
        integers,
        "TWSE:2330",
    )


def test_performance_boundaries(cases):

    flat = make_performance(
        [10000, 10000, 10000]
    )

    assert flat["total_return_pct"] == 0
    assert flat["max_drawdown_pct"] == 0
    assert flat["volatility"] == 0
    assert flat["sharpe"] is None
    assert flat["completed_trades"] == 0
    assert flat["win_rate"] is None
    assert flat["profit_factor"] is None

    single = make_performance([10000])

    assert single["cagr"] is None
    assert single["sharpe"] is None

    zero = make_performance(
        [10000, 5000, 0]
    )

    assert_close(
        -100, zero["max_drawdown_pct"]
    )

    assert_close(-1, zero["cagr"])

    breakeven = make_performance(
        [10000, 10000, 10000],
        [
            (ACTION_BUY, 10, 100, 0, 0),
            (ACTION_SELL, 10, 100, 0, 0),
        ],
    )

    assert breakeven["completed_trades"] == 1
    assert breakeven["winning_trades"] == 0
    assert breakeven["losing_trades"] == 0
    assert breakeven["breakeven_trades"] == 1
    assert breakeven["win_rate"] == 0
    assert breakeven["profit_factor"] is None

    mixed = make_performance(
        [10000, 10100, 9950],
        [
            (ACTION_BUY, 10, 100, 0, 0),
            (ACTION_SELL, 10, 110, 0, 0),
            (ACTION_BUY, 10, 100, 0, 0),
            (ACTION_SELL, 10, 85, 0, 0),
        ],
    )

    assert mixed["completed_trades"] == 2
    assert mixed["winning_trades"] == 1
    assert mixed["losing_trades"] == 1

    assert_close(50, mixed["win_rate"])
    assert_close(100, mixed["gross_profit"])
    assert_close(150, mixed["gross_loss"])

    assert_close(
        100 / 150,
        mixed["profit_factor"],
    )

    assert_close(
        -50,
        mixed["net_realized_profit"],
    )

    # Exact decimal breakeven represented by
    # potentially inexact binary floating point.

    decimal_boundary = make_performance(
        [10000, 10000, 10000],
        [
            (ACTION_BUY, 1, 0.1, 0.2, 0),
            (ACTION_SELL, 1, 0.3, 0, 0),
        ],
    )

    boundary = {
        "expected_breakeven_trades": 1,
        "actual_breakeven_trades":
            decimal_boundary["breakeven_trades"],
        "actual_winning_trades":
            decimal_boundary["winning_trades"],
        "actual_losing_trades":
            decimal_boundary["losing_trades"],
        "net_realized_profit":
            decimal_boundary["net_realized_profit"],
    }

    print(
        "Floating-point boundary:",
        boundary,
        flush=True,
    )

    # Compare real numerical results against
    # independent legacy performance analysis.

    for case in cases.values():

        task = case[3]

        full = run_backend_case(case, "full")

        summary = run_backend_case(case, "summary")

        compare_output_modes(
            [(task.parameters, full, None)],
            [(task.parameters, summary, None)],
            task.settings["initial_cash"],
            approximate=True,
        )

        equity = full.equity_curve

        legacy_metrics = {
            **analyze_equity(
                equity,
                task.settings["initial_cash"],
            ),
            **analyze_advanced(
                equity,
                full.fills,
            ),
        }

        numerical = full.performance

        for key in (
            "total_return_pct",
            "max_drawdown_pct",
            "cagr",
            "sharpe",
            "win_rate",
            "profit_factor",
            "average_trade_return_pct",
        ):

            assert_close(
                legacy_metrics[key],
                numerical[key],
            )

        assert (
            legacy_metrics["completed_trades"]
            == numerical["completed_trades"]
        )

    return {
        "floating_point_boundary": boundary,
        "boundary_equivalent": (
            decimal_boundary["breakeven_trades"] == 1
        ),
    }


# ==========================================
# T17: Resource independence
# ==========================================

def test_resource_independence(markets):

    case = prepare_case(markets, "numpy")

    raw = build_raw_case(case)
    market = case[1]

    result = convert_to_numerical_full_result(
        raw, market
    )

    expected = convert_to_backtest_result(
        raw, market
    )

    snapshots = {
        name: array.copy()
        for name, array in result.details.items()
    }

    for array in raw.details.values():

        if array.flags.writeable:

            array.fill(0)

    del raw
    del market
    del case

    gc.collect()

    assert result.get_materialized_details() == ()

    for name, expected_array in snapshots.items():

        np.testing.assert_array_equal(
            result.get_detail(name),
            expected_array,
        )

    assert_legacy_equal(
        expected,
        result.to_backtest_result(),
    )


# ==========================================
# Additional adapter validation
# ==========================================

def test_invalid_details(cases):

    case = cases["numpy"]

    raw = build_raw_case(case)
    market = case[1]

    def convert_modified(name, modify):

        details = {
            key: array.copy()
            for key, array in raw.details.items()
        }

        details[name] = modify(details[name])

        modified = replace(
            raw,
            details=details,
        )

        return convert_to_numerical_full_result(
            modified, market
        )

    expect_error(
        lambda: convert_modified(
            "equity_values",
            lambda array: array.astype(np.float32),
        ),
        TypeError,
    )

    def invalid_equity(array):

        array[0, 1] = np.nan
        return array

    expect_error(
        lambda: convert_modified(
            "equity_values",
            invalid_equity,
        ),
        ValueError,
    )

    def invalid_event(array):

        array[0] = market.event_count
        return array

    expect_error(
        lambda: convert_modified(
            "equity_events",
            invalid_event,
        ),
        IndexError,
    )

    summary = run_backend_case(
        case,
        "summary",
        raw_result=True,
    )

    expect_error(
        lambda: convert_to_numerical_full_result(
            summary, market
        ),
        ValueError,
    )


# ==========================================
# Test runner and report
# ==========================================

def main():

    started = time.perf_counter()

    if OUTPUT_PATH.exists():

        raise FileExistsError(
            f"Report already exists: {OUTPUT_PATH}"
        )

    markets = make_test_markets()

    cases = {
        name: prepare_case(markets, name)
        for name in ("numpy", "numba")
    }

    tests = [

        ("T01", "Result routing",
         lambda: test_result_routing(cases)),

        ("T02", "Legacy routing",
         lambda: test_legacy_routing(cases)),

        ("T03", "Performance summary",
         lambda: test_performance_summary(cases)),

        ("T04", "Numerical details",
         lambda: test_detail_arrays(cases)),

        ("T05", "Immutable storage",
         test_immutable_storage),

        ("T06", "Lazy materialization",
         test_lazy_materialization),

        ("T07", "Cache reuse",
         test_cache_reuse),

        ("T08", "Shared order objects",
         test_shared_orders),

        ("T09", "Equity defensive copy",
         test_equity_copy),

        ("T10", "Cache clearing",
         test_clear_cache),

        ("T11", "Legacy conversion",
         lambda: test_legacy_conversion(cases)),

        ("T12", "Pickle roundtrip",
         lambda: test_pickle_roundtrip(cases)),

        ("T13", "Thread safety",
         test_thread_safety),

        ("T14", "Process transmission",
         lambda: test_process_transmission(
             markets, cases
         )),

        ("T15", "Task settings",
         lambda: test_task_settings(markets)),

        ("T16", "Performance boundaries",
         lambda: test_performance_boundaries(cases)),

        ("T17", "Resource independence",
         lambda: test_resource_independence(markets)),

        ("T18", "Adapter validation",
         lambda: test_invalid_details(cases)),
    ]

    records = []

    print(
        f"B5-1 | Workers={WORKERS} | "
        f"Tests={len(tests)}",
        flush=True,
    )

    for test_id, name, function in tests:

        begin = time.perf_counter()

        record = {
            "id": test_id,
            "name": name,
            "passed": False,
        }

        try:

            details = function()

            record["passed"] = True

            if details is not None:

                record["details"] = details

        except Exception:

            record["error"] = traceback.format_exc()

        record["seconds"] = (
            time.perf_counter() - begin
        )

        records.append(record)

        status = (
            "PASS"
            if record["passed"]
            else "FAIL"
        )

        print(
            f"{test_id} {name}: "
            f"{status} "
            f"({record['seconds']:.6f}s)",
            flush=True,
        )

        if not record["passed"]:

            print(
                record["error"],
                flush=True,
            )

    passed = sum(
        record["passed"]
        for record in records
    )

    report = {

        "stage": "B5-1",

        "version": __version__,

        "workers": WORKERS,

        "test_count": len(records),

        "passed_count": passed,

        "failed_count": len(records) - passed,

        "all_tests_passed": (
            passed == len(records)
        ),

        "elapsed_seconds": (
            time.perf_counter() - started
        ),

        "results": records,
    }

    OUTPUT_PATH.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    with OUTPUT_PATH.open(
        "x",
        encoding="utf-8",
    ) as output:

        json.dump(
            report,
            output,
            ensure_ascii=False,
            indent=2,
        )

    print(
        f"\nPassed: {passed}/{len(records)}",
        flush=True,
    )

    print(
        f"Elapsed: "
        f"{report['elapsed_seconds']:.6f}s",
        flush=True,
    )

    print(
        f"Report: {OUTPUT_PATH}",
        flush=True,
    )

    return (
        0 if report["all_tests_passed"]
        else 1
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    raise SystemExit(main())
