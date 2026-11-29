
"""Verify snapshot factor caching and result equivalence."""

from __future__ import annotations

import numpy as np
import pandas as pd

from backend.factors.factor_cache import FactorCache

from backend.backtest.numerical.numerical_market_data import (
    PreparedMarketContext,
)

from backend.strategies.strategy_registry import (
    create_strategy_with_parameters,
)

from backend.backtest.numerical.numerical_strategy_adapter import (
    adapt_indicator_strategy,
)

from backend.backtest.backtest_profiler import (
    BacktestProfiler,
    activate_profiler,
)

from backend.backtest.backtest_task import (

    initialize_backtest_worker,

    run_backtest_task,

    run_profiled_initialized_backtest_task,
)

from benchmarks.benchmark_workers import compare_results

from tests.test_backtest_task_plan import (
    make_test_markets,
    create_plan,
)


def expect_error(function, exception):

    try:

        function()

    except exception:

        return

    raise AssertionError(
        f"Expected {exception.__name__}"
    )


def test_cache():

    cache = FactorCache(

        max_entries=2,

        max_bytes=1024,
    )

    source = np.array(

        [1.0, 2.0, 3.0],

        dtype=np.float64,
    )

    assert cache.put(
        "array", source
    )

    source[0] = 999.0

    values = cache.get("array")

    np.testing.assert_array_equal(

        values,

        [1.0, 2.0, 3.0],
    )

    assert not values.flags.writeable

    expect_error(

        lambda: values.setflags(write=True),

        ValueError,
    )

    # Changing the shape of a returned view must
    # not change the stored shape.

    reshaped = values.reshape(3, 1)

    assert reshaped.shape == (3, 1)

    assert np.shares_memory(
        values,
        reshaped,
    )

    assert not reshaped.flags.writeable

    assert values.shape == (3,)

    np.testing.assert_array_equal(
        reshaped,
        [[1.0], [2.0], [3.0]],
    )

    assert cache.get("array").shape == (3,)

    print(
        "Immutable ndarray cache: PASS",
        flush=True,
    )

    series = pd.Series(

        [10.0, 20.0, 30.0]
    )

    assert cache.put(
        "series", series
    )

    series.iloc[0] = 500.0

    copied = cache.get("series")

    copied.iloc[0] = 999.0

    assert cache.get(
        "series"
    ).iloc[0] == 10.0

    print(
        "Legacy Pandas cache: PASS",
        flush=True,
    )

    # Array entry is now the least recently used.

    assert cache.put(

        "new",

        np.array([4.0, 5.0]),
    )

    assert not cache.contains("array")

    assert cache.contains("series")

    assert cache.get_statistics()[
        "evictions"
    ] == 1

    assert not cache.put(

        "object",

        np.array(
            ["invalid"],
            dtype=object,
        ),
    )

    assert not cache.put(

        "oversized",

        np.zeros(1024),
    )

    assert cache.get_statistics()[
        "rejected"
    ] == 2

    assert cache.get_statistics()[
        "used_bytes"
    ] <= 1024

    print(
        "LRU and capacity limits: PASS",
        flush=True,
    )

    cache.clear()

    assert cache.get_statistics()[
        "entries"
    ] == 0

    assert cache.get_statistics()[
        "used_bytes"
    ] == 0

    cache.reset_statistics()

    assert cache.get_statistics()[
        "hits"
    ] == 0

    print(
        "Cache clearing: PASS",
        flush=True,
    )


def test_snapshot_engine(markets):

    instrument = next(iter(markets))

    frame = markets[instrument]

    context = PreparedMarketContext(

        instrument,

        frame,
    )

    market_data = context.market_data

    assert not context.get_factor_cache_statistics()[
        "enabled"
    ]

    factors = context.get_factor_engine(
        market_data
    )

    assert context.get_factor_engine(
        market_data
    ) is factors

    close = factors.field("close")

    volume = factors.field("volume")

    close_ma = factors.factor(

        "pandas_sma",

        {"value": close},

        {"period": 5},
    )

    volume_ma = factors.factor(

        "pandas_sma",

        {"value": volume},

        {"period": 5},
    )

    profiler = BacktestProfiler()

    with activate_profiler(profiler):

        a = factors.evaluate(close_ma)

        b = factors.evaluate(close_ma)

        v = factors.evaluate(volume_ma)

    counters = profiler.report()["counters"]

    assert counters["factor_cache_hit"] == 1

    assert counters["factor_cache_miss"] == 2

    assert counters["factor_calculated"] == 2

    np.testing.assert_array_equal(a, b)

    history = context.copy_history(
        market_data
    )

    expected_close = pd.to_numeric(

        history["close"],

        errors="coerce",

    ).rolling(

        5,

        min_periods=5,

    ).mean().to_numpy()

    expected_volume = pd.to_numeric(

        history["volume"],

        errors="coerce",

    ).rolling(

        5,

        min_periods=5,

    ).mean().to_numpy()

    np.testing.assert_array_equal(

        a,

        expected_close,
    )

    np.testing.assert_array_equal(

        v,

        expected_volume,
    )

    assert not np.array_equal(

        a,

        v,

        equal_nan=True,
    )

    print(
        "Independent input fields: PASS",
        flush=True,
    )

    # Equivalent parameter definitions.

    default_request = factors.factor(

        "pandas_sma",

        {"value": close},
    )

    explicit_request = factors.factor(

        "pandas_sma",

        {"value": close},

        {"period": 20},
    )

    assert default_request.identity == (
        explicit_request.identity
    )

    print(
        "Normalized factor identity: PASS",
        flush=True,
    )

    # Nested factor dependencies.

    nested = factors.factor(

        "pandas_sma",

        {"value": close_ma},

        {"period": 3},
    )

    expected_nested = pd.Series(

        expected_close

    ).rolling(

        3,

        min_periods=3,

    ).mean().to_numpy()

    np.testing.assert_array_equal(

        factors.evaluate(nested),

        expected_nested,
    )

    profiler = BacktestProfiler()

    with activate_profiler(profiler):

        factors.evaluate(nested)

    counters = profiler.report()["counters"]

    assert counters["factor_cache_hit"] == 1

    assert counters.get(
        "factor_cache_miss", 0
    ) == 0

    assert counters.get(
        "factor_calculated", 0
    ) == 0

    print(
        "Factor dependency reuse: PASS",
        flush=True,
    )

    # A new context must have independent cache data.

    updated = frame.copy(deep=True)

    for column in (
        "open", "high", "low", "close"
    ):

        updated[column] = (
            pd.to_numeric(updated[column]) * 2
        )

    new_context = PreparedMarketContext(

        instrument,

        updated,
    )

    new_factors = new_context.get_factor_engine(

        new_context.market_data
    )

    assert new_factors.snapshot_id != (
        factors.snapshot_id
    )

    assert new_factors.get_cache_statistics()[
        "entries"
    ] == 0

    updated_result = new_factors.evaluate(
        close_ma
    )

    expected_updated = pd.to_numeric(

        updated["close"]

    ).rolling(

        5,

        min_periods=5,

    ).mean().to_numpy()

    np.testing.assert_array_equal(

        updated_result,

        expected_updated,
    )

    np.testing.assert_array_equal(

        factors.evaluate(close_ma),

        expected_close,
    )

    expect_error(

        lambda: context.get_factor_engine(
            new_context.market_data
        ),

        ValueError,
    )

    print(
        "Snapshot isolation: PASS",
        flush=True,
    )


def test_indicator_equivalence(markets):

    contexts = {

        instrument: PreparedMarketContext(
            instrument,
            frame,
        )

        for instrument, frame
        in markets.items()
    }

    plan = create_plan(

        markets,

        "numpy",

        "summary",
    )

    for task in plan.tasks:

        context = contexts[task.instrument]

        strategy = create_strategy_with_parameters(

            task.strategy_key,

            task.parameters,
        )

        # Reference uses the original indicator formula.

        raw = adapt_indicator_strategy(

            strategy,

            context.copy_history(
                context.market_data
            ),

            context.market_data,

            mode="fast",
        )

        # Cached execution also verifies original
        # indicator values and reference signal methods.

        cached = adapt_indicator_strategy(

            strategy,

            context,

            context.market_data,

            mode="fast",

            verify=True,
        )

        for field in (

            "entry_signals",

            "exit_signals",

            "order_quantities",

            "valid_signals",
        ):

            np.testing.assert_array_equal(

                getattr(raw, field),

                getattr(cached, field),
            )

        assert raw.liquidate_at_final_open == (
            cached.liquidate_at_final_open
        )

    print(

        f"Exact indicator and signal equivalence: "

        f"{plan.task_count} tasks PASS",

        flush=True,
    )


def test_backtest_equivalence(markets, backend):

    initialize_backtest_worker(markets)

    for mode in (
        "summary",
        "full",
    ):

        plan = create_plan(

            markets,

            backend,

            mode,
        )

        total_hits = 0

        total_misses = 0

        total_calculated = 0

        for task in plan.tasks:

            reference = run_backtest_task(

                task.instrument,

                markets[task.instrument],

                task.strategy_key,

                task.parameters,

                task.settings,
            )

            if reference[2] is not None:

                raise RuntimeError(
                    reference[2]
                )

            cached, report = (
                run_profiled_initialized_backtest_task(

                    *task.worker_arguments()
                )
            )

            if cached[2] is not None:

                raise RuntimeError(
                    cached[2]
                )

            compare_results(

                [reference],

                [cached],
            )

            counters = report["counters"]

            total_hits += counters.get(

                "factor_cache_hit", 0
            )

            total_misses += counters.get(

                "factor_cache_miss", 0
            )

            total_calculated += counters.get(

                "factor_calculated", 0
            )

            assert counters.get(

                "factor_strategy_used", 0

            ) == 1

        assert total_hits > 0

        if mode == "summary":

            assert total_misses > 0

            assert total_calculated == total_misses

        else:

            # Same parameters and market contexts.
            # Switching output mode must not recalculate
            # cached factors.

            assert total_misses == 0

            assert total_calculated == 0

        print(

            f"{backend.upper()} | "

            f"{mode.upper()} | "

            f"Tasks={plan.task_count} | "

            f"Hits={total_hits} | "

            f"Misses={total_misses} | "

            f"Calculated={total_calculated} | "

            f"PASS",

            flush=True,
        )


def main():

    print(
        "[1/4] Cache storage...",
        flush=True,
    )

    test_cache()

    markets = make_test_markets()

    print(
        "[2/4] Snapshot factor engine...",
        flush=True,
    )

    test_snapshot_engine(markets)

    print(
        "[3/4] Indicator equivalence...",
        flush=True,
    )

    test_indicator_equivalence(markets)

    print(
        "[4/4] Backtest equivalence...",
        flush=True,
    )

    for backend in (
        "numpy",
        "numba",
    ):

        test_backtest_equivalence(

            markets,

            backend,
        )

    print(
        "\nALL TESTS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    main()
