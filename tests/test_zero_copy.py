
"""Zero-copy market access correctness tests for Backtest_v4."""

from __future__ import annotations

import time
import threading

import numpy as np
import pandas as pd

from backend.backtest.numerical.numerical_field_view import (
    NumericalFieldView,
)

from backend.backtest.numerical.numerical_market_data import (
    PreparedMarketContext,
)

from backend.backtest.numerical.numerical_strategy_adapter import (
    adapt_indicator_strategy,
    supports_zero_copy_indicator_adapter,
)

from backend.strategies.strategy_registry import (
    create_strategy_with_parameters,
)

from backend.backtest.worker_market_manager import (
    WorkerMarketManager,
)

from backend.backtest.backtest_profiler import (
    BacktestProfiler,
    activate_profiler,
    aggregate_profiles,
)

from backend.backtest.backtest_task import (
    initialize_backtest_worker,
    initialize_shared_backtest_worker,
    run_profiled_initialized_backtest_task,
)

from backend.backtest.backtest_batch_executor import (
    BacktestBatchExecutor,
)

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)

from benchmarks.benchmark_workers import (
    compare_results,
    compare_output_modes,
)

from tests.test_backtest_task_plan import (
    make_test_markets,
    create_plan,
    create_reference,
    verify_execution,
)

from tests.test_multithreading import (
    run_parallel,
    WORKERS,
    TIMEOUT,
)


def passed(message):

    print(f"{message}: PASS", flush=True)


def expect_error(function, exception):

    try:
        function()

    except exception:
        return

    raise AssertionError(
        f"Expected {exception.__name__}"
    )


def assert_immutable(array):

    assert not array.flags.writeable

    expect_error(
        lambda: array.setflags(write=True),
        ValueError,
    )

    expect_error(
        lambda: array.__setitem__(0, 999),
        ValueError,
    )


def assert_signals_equal(reference, actual):

    for name in (
        "entry_signals",
        "exit_signals",
        "order_quantities",
        "valid_signals",
    ):

        np.testing.assert_array_equal(
            getattr(reference, name),
            getattr(actual, name),
        )

    assert (
        reference.liquidate_at_final_open
        == actual.liquidate_at_final_open
    )


def assert_zero_copy(report, expected=1):

    counters = report["counters"]

    assert counters.get(
        "history_zero_copy_used", 0
    ) == expected, counters

    assert counters.get(
        "history_copy_fallback", 0
    ) == 0, counters

    assert counters.get(
        "prepared_market_reuse", 0
    ) == expected, counters

    assert counters.get(
        "factor_strategy_used", 0
    ) == expected, counters

    stages = report["stages"]

    for stage in stages:

        stage_name = (
            stage if isinstance(stage, str)
            else stage["stage"]
        )

        assert stage_name not in (
            "prepared_history_copy",
            "history_lock_wait",
        ), stage


# ==========================================
# T01-T03: Numerical field isolation
# ==========================================

def test_field_view():

    original = np.array(
        [1.0, 2.0, 3.0],
        dtype=np.float64,
    )

    immutable = np.frombuffer(
        original.tobytes(),
        dtype=np.float64,
    )

    view = NumericalFieldView(
        {"close": immutable},
        3,
    )

    values = view["close"]

    assert len(view) == 3
    assert view.bar_count == 3
    assert view.field_count == 1
    assert view.columns == ("close",)
    assert "close" in view

    assert_immutable(values)

    expect_error(
        lambda: setattr(
            view, "_bar_count", 100
        ),
        AttributeError,
    )

    expect_error(
        lambda: view["missing"],
        KeyError,
    )

    assert view.get("missing") is None

    passed("T01 Immutable field container")

    assert np.shares_memory(
        immutable,
        values,
    )

    assert view["close"] is not values

    values = values.reshape(3, 1)

    assert view["close"].shape == (3,)

    passed("T02 Immutable array zero-copy")

    mutable = np.array(
        [10.0, 20.0, 30.0]
    )

    isolated = NumericalFieldView(
        {"value": mutable},
        3,
    )

    assert not np.shares_memory(
        mutable,
        isolated["value"],
    )

    mutable[0] = 999.0

    np.testing.assert_array_equal(
        isolated["value"],
        [10.0, 20.0, 30.0],
    )

    assert_immutable(isolated["value"])

    # Read-only flags alone do not guarantee
    # immutable underlying storage.

    owner = np.array([1.0, 2.0, 3.0])
    readonly = owner.view()
    readonly.setflags(write=False)

    protected = NumericalFieldView(
        {"value": readonly},
        3,
    )

    owner[0] = 999.0

    assert protected["value"][0] == 1.0

    expect_error(
        lambda: NumericalFieldView(
            {"value": np.zeros(4)},
            3,
        ),
        ValueError,
    )

    expect_error(
        lambda: NumericalFieldView(
            {"value": np.zeros((3, 1))},
            3,
        ),
        ValueError,
    )

    expect_error(
        lambda: NumericalFieldView(
            {"value": ["a", "b", "c"]},
            3,
        ),
        TypeError,
    )

    passed("T03 Mutable array isolation")


# ==========================================
# T04-T05: Prepared market and factor fields
# ==========================================

def test_market_fields(markets):

    for instrument, frame in markets.items():

        context = PreparedMarketContext(
            instrument,
            frame,
        )

        market = context.market_data

        fields = context.get_numerical_fields(
            market
        )

        expected = {
            "open": market.open_prices,
            "close": market.close_prices,
            "open_at": market.open_at,
            "timestamp": market.timestamp,
            "available_at": market.available_at,
        }

        for name, source in expected.items():

            values = fields[name]

            assert_immutable(values)

            assert np.shares_memory(
                values,
                source,
            )

            np.testing.assert_array_equal(
                values,
                source,
            )

        other = PreparedMarketContext(
            instrument,
            frame,
        )

        expect_error(
            lambda: context.get_numerical_fields(
                other.market_data
            ),
            ValueError,
        )

    passed("T04 Market field alignment and identity")


def test_factor_fields(markets):

    instrument = next(iter(markets))

    context = PreparedMarketContext(
        instrument,
        markets[instrument],
    )

    market = context.market_data

    factors = context.get_factor_engine(
        market
    )

    request = factors.factor(
        "pandas_sma",
        {"value": factors.field("close")},
        {"period": 10},
    )

    factors.evaluate(request)

    cached = factors.evaluate(request)

    profiler = BacktestProfiler()

    with activate_profiler(profiler):

        fields = context.get_factor_fields(
            market,
            {"MA": request},
        )

    values = fields["MA"]

    assert_immutable(values)

    assert np.shares_memory(
        values,
        cached,
    )

    np.testing.assert_array_equal(
        values,
        cached,
    )

    counters = profiler.report()["counters"]

    assert counters["factor_cache_hit"] == 1

    assert counters.get(
        "factor_cache_miss", 0
    ) == 0

    assert counters.get(
        "factor_calculated", 0
    ) == 0

    assert counters[
        "factor_field_view_created"
    ] == 1

    other = PreparedMarketContext(
        instrument,
        markets[instrument],
    )

    expect_error(
        lambda: context.get_factor_fields(
            other.market_data,
            {"MA": request},
        ),
        ValueError,
    )

    # Existing views must remain valid after
    # the cache releases its stored reference.

    expected = values.copy()

    factors.clear_cache()

    np.testing.assert_array_equal(
        values,
        expected,
    )

    passed("T05 Factor field zero-copy and lifetime")


# ==========================================
# T06: Exact signal equivalence
# ==========================================

def test_signal_equivalence(markets):

    contexts = {
        instrument: PreparedMarketContext(
            instrument,
            frame,
        )
        for instrument, frame in markets.items()
    }

    plan = create_plan(
        markets,
        "numpy",
        "summary",
    )

    for task in plan.tasks:

        context = contexts[task.instrument]
        market = context.market_data

        strategy = create_strategy_with_parameters(
            task.strategy_key,
            task.parameters,
        )

        assert supports_zero_copy_indicator_adapter(
            strategy
        ), task.strategy_key

        reference = adapt_indicator_strategy(
            strategy,
            context.copy_history(market),
            market,
            mode="fast",
        )

        profiler = BacktestProfiler()

        with activate_profiler(profiler):

            actual = adapt_indicator_strategy(
                strategy,
                context,
                market,
                mode="fast",
                verify=False,
            )

        assert_signals_equal(
            reference,
            actual,
        )

        assert_zero_copy(
            profiler.report()
        )

        # Repeat with a warmed factor cache.

        profiler = BacktestProfiler()

        with activate_profiler(profiler):

            repeated = adapt_indicator_strategy(
                strategy,
                context,
                market,
                mode="fast",
                verify=False,
            )

        assert_signals_equal(
            reference,
            repeated,
        )

        report = profiler.report()

        assert_zero_copy(report)

        assert report["counters"].get(
            "factor_cache_miss", 0
        ) == 0

        assert report["counters"].get(
            "factor_calculated", 0
        ) == 0

    passed(
        f"T06 Exact strategy signals "
        f"({plan.task_count} parameter sets)"
    )


# ==========================================
# T07-T09: Exact backtest equivalence
# ==========================================

def test_backtest_equivalence(markets, backend):

    initialize_backtest_worker(markets)

    results = {}
    plans = {}

    for mode in ("summary", "full"):

        plan = create_plan(
            markets,
            backend,
            mode,
        )

        plans[mode] = plan

        reference = create_reference(
            markets,
            plan,
        )

        current = []

        for task in plan.tasks:

            row, report = (
                run_profiled_initialized_backtest_task(
                    *task.worker_arguments()
                )
            )

            assert row[2] is None, row[2]
            assert row[1] is not None

            assert_zero_copy(report)

            current.append(row)

        assert compare_results(
            reference,
            current,
        )

        results[mode] = current

        passed(
            f"{backend.upper()} | "
            f"{mode.upper()} | "
            f"{plan.task_count} tasks"
        )

    number = (
        "T07" if backend == "numpy"
        else "T08"
    )

    passed(
        f"{number} {backend.upper()} exact results"
    )

    for task, full, summary in zip(
        plans["full"].tasks,
        results["full"],
        results["summary"],
    ):

        assert compare_output_modes(
            [full],
            [summary],
            task.settings["initial_cash"],
            approximate=True,
        )

    passed(
        f"T09 {backend.upper()} output mode equivalence"
    )


# ==========================================
# T10: Verification and fallback paths
# ==========================================

def test_verification_path(markets):

    contexts = {
        instrument: PreparedMarketContext(
            instrument,
            frame,
        )
        for instrument, frame in markets.items()
    }

    plan = create_plan(
        markets,
        "numpy",
        "summary",
    )

    for task in plan.tasks:

        context = contexts[task.instrument]
        market = context.market_data

        strategy = create_strategy_with_parameters(
            task.strategy_key,
            task.parameters,
        )

        fast = adapt_indicator_strategy(
            strategy,
            context,
            market,
        )

        profiler = BacktestProfiler()

        with activate_profiler(profiler):

            verified = adapt_indicator_strategy(
                strategy,
                context,
                market,
                mode="fast",
                verify=True,
            )

        assert_signals_equal(
            fast,
            verified,
        )

        counters = profiler.report()["counters"]

        assert counters.get(
            "history_zero_copy_used", 0
        ) == 0

        assert counters[
            "history_copy_fallback"
        ] == 1

        profiler = BacktestProfiler()

        with activate_profiler(profiler):

            reference = adapt_indicator_strategy(
                strategy,
                context,
                market,
                mode="reference",
            )

        assert_signals_equal(
            fast,
            reference,
        )

        counters = profiler.report()["counters"]

        assert counters.get(
            "history_zero_copy_used", 0
        ) == 0

        assert counters[
            "history_copy_fallback"
        ] == 1

    passed("T10 Verify and reference isolation")


# ==========================================
# T11: Python worker history isolation
# ==========================================

def test_python_isolation(markets):

    instrument = next(iter(markets))

    frame = markets[instrument].copy(
        deep=True
    )

    frame["metadata"] = [
        {"values": [index]}
        for index in range(len(frame))
    ]

    manager = WorkerMarketManager(
        {instrument: frame}
    )

    # Verify ownership of nested mutable objects.

    frame.iloc[0]["metadata"]["values"][0] = 999

    isolated = manager.copy_frame(
        instrument
    )

    assert (
        isolated.iloc[0]["metadata"]["values"][0]
        == 0
    )

    isolated.iloc[0]["metadata"]["values"][0] = 888

    again = manager.copy_frame(
        instrument
    )

    assert (
        again.iloc[0]["metadata"]["values"][0]
        == 0
    )

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        barrier.wait(timeout=TIMEOUT)

        copy = manager.copy_frame(
            instrument
        )

        copy.iloc[0]["metadata"]["values"][0] = (
            index + 100
        )

        return copy.iloc[0]["metadata"]["values"][0]

    values = run_parallel(worker)

    assert values == [
        index + 100
        for index in range(WORKERS)
    ]

    assert (
        manager.copy_frame(
            instrument
        ).iloc[0]["metadata"]["values"][0]
        == 0
    )

    plan = create_plan(
        markets,
        "python",
        "summary",
    )

    reference = create_reference(
        markets,
        plan,
    )

    initialize_shared_backtest_worker(
        WorkerMarketManager(markets)
    )

    current = []

    for task in plan.tasks:

        row, report = (
            run_profiled_initialized_backtest_task(
                *task.worker_arguments()
            )
        )

        assert row[2] is None, row[2]

        counters = report["counters"]

        assert counters[
            "python_history_isolation_used"
        ] == 1

        assert counters[
            "worker_market_frame_copied"
        ] == 1

        assert counters.get(
            "history_zero_copy_used", 0
        ) == 0

        current.append(row)

    assert compare_results(
        reference,
        current,
    )

    passed("T11 Python worker isolation")


# ==========================================
# T12: Shared multithreading execution
# ==========================================

def test_multithreading(markets, backend):

    profile = ComputingProfile(
        backend=ComputingBackend(backend),
        execution=ExecutionMode.MULTITHREADING,
        max_workers=WORKERS,
        batch_size=1,
    )

    with BacktestBatchExecutor(
        markets,
        profile,
    ) as executor:

        for mode in ("summary", "full"):

            plan = create_plan(
                markets,
                backend,
                mode,
            )

            reference = create_reference(
                markets,
                plan,
            )

            for batch_size in (1, 4, 16):

                report = executor.execute(
                    plan,
                    batch_size=batch_size,
                    profiling=True,
                )

                verify_execution(
                    plan,
                    report,
                    reference,
                )

                assert report["execution"] == (
                    "multithreading"
                )

                assert report["workers"] == WORKERS

                profiles = [
                    item.profiling_report
                    for item in report["results"]
                ]

                for item in profiles:

                    assert_zero_copy(item)

                combined = aggregate_profiles(
                    profiles
                )

                assert_zero_copy(
                    combined,
                    expected=plan.task_count,
                )

                if mode == "full" or batch_size != 1:

                    counters = combined["counters"]

                    assert counters.get(
                        "factor_cache_miss", 0
                    ) == 0

                    assert counters.get(
                        "factor_calculated", 0
                    ) == 0

                passed(
                    f"T12 {backend.upper()} | "
                    f"{mode.upper()} | "
                    f"Batch={batch_size} | "
                    f"Tasks={plan.task_count} | "
                    f"Seconds="
                    f"{report['execution_seconds']:.6f}"
                )

        assert executor.get_shared_market_info()[
            "prepared_count"
        ] == len(markets)

    assert not executor.get_shared_market_info()[
        "enabled"
    ]


# ==========================================
# Main
# ==========================================

def main():

    start = time.perf_counter()

    markets = make_test_markets()

    print(
        f"Workers: {WORKERS}",
        flush=True,
    )

    print(
        f"Markets: {len(markets)}",
        flush=True,
    )

    print(
        "\n[1/8] Numerical field container...",
        flush=True,
    )

    test_field_view()

    print(
        "\n[2/8] Prepared market fields...",
        flush=True,
    )

    test_market_fields(markets)

    print(
        "\n[3/8] Factor fields...",
        flush=True,
    )

    test_factor_fields(markets)

    print(
        "\n[4/8] Strategy signal equivalence...",
        flush=True,
    )

    test_signal_equivalence(markets)

    print(
        "\n[5/8] Backtest result equivalence...",
        flush=True,
    )

    for backend in ("numpy", "numba"):

        test_backtest_equivalence(
            markets,
            backend,
        )

    print(
        "\n[6/8] Verification paths...",
        flush=True,
    )

    test_verification_path(markets)

    print(
        "\n[7/8] Python history isolation...",
        flush=True,
    )

    test_python_isolation(markets)

    print(
        "\n[8/8] Multithreading zero-copy...",
        flush=True,
    )

    for backend in ("numpy", "numba"):

        test_multithreading(
            markets,
            backend,
        )

    print(
        f"\nElapsed: "
        f"{time.perf_counter() - start:.6f}s",
        flush=True,
    )

    print(
        "ALL ZERO-COPY TESTS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    main()
