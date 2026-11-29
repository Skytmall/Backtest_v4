
"""Prepared market context verification."""

from __future__ import annotations

import argparse
import multiprocessing

import numpy as np
import pandas as pd

from benchmarks.benchmark_workers import (
    load_market_data,
    resolve_instrument_id,
    compare_results,
)

from backend.backtest.backtest_environment import (
    load_environment,
)

from backend.computing.backend_registry import (
    BackendRegistry,
)

from backend.strategies.strategy_registry import (
    create_strategy_with_parameters,
)

from backend.backtest.numerical.numerical_strategy import (
    create_numerical_signals,
)


def expect_value_error(function, message):

    try:

        function()

    except ValueError as exc:

        if message not in str(exc):

            raise AssertionError(
                f"Unexpected error: {exc}"
            ) from exc

    else:

        raise AssertionError(
            "Expected ValueError was not raised."
        )


def compare_signals(expected, actual):

    for field in (

        "entry_signals",

        "exit_signals",

        "order_quantities",

        "valid_signals",

    ):

        left = getattr(expected, field)
        right = getattr(actual, field)

        assert left.dtype == right.dtype

        np.testing.assert_array_equal(
            left,
            right,
        )

    assert (
        expected.liquidate_at_final_open
        == actual.liquidate_at_final_open
    )


class MutatingNativeStrategy:

    def prepare_numerical_signals(self, history):

        history["close"] = 1.0

        history["test_mutation"] = True

        if "nested_test" in history.columns:

            history.iloc[0]["nested_test"].append(
                "modified"
            )

        return create_numerical_signals(
            entry_signals=np.zeros(
                len(history),
                dtype=np.bool_,
            ),
            exit_signals=np.zeros(
                len(history),
                dtype=np.bool_,
            ),
            quantity=1,
        )


def verify_isolation(
    backend,
    instrument,
    frame,
    params,
):

    source = frame.copy(deep=True)

    source["nested_test"] = [
        [index]
        for index in range(len(source))
    ]

    context = backend.execute(
        "prepare_backtest_context",
        instrument,
        source,
    )

    market_data = context.market_data

    expected = context.copy_history(
        market_data
    )

    # Modify the original source after preparation.

    source["close"] = 999999.0

    source.iloc[0]["nested_test"].append(
        "source mutation"
    )

    pd.testing.assert_frame_equal(
        expected,
        context.copy_history(market_data),
        check_exact=True,
    )

    # Modify the strategy's private history.

    backend.execute(
        "prepare_strategy_signals",
        MutatingNativeStrategy(),
        context,
        market_data,
    )

    actual = context.copy_history(
        market_data
    )

    pd.testing.assert_frame_equal(
        expected,
        actual,
        check_exact=True,
    )

    assert "test_mutation" not in actual.columns

    assert actual.iloc[0]["nested_test"] == [0]

    print(
        "Source and strategy isolation: PASS",
        flush=True,
    )

    # Verify immutable numerical arrays.

    for name in (

        "open_at",
        "timestamp",
        "available_at",
        "open_prices",
        "close_prices",
        "event_times",
        "event_kinds",
        "event_rows",
        "decision_mask",
        "visible_ends",
        "valuation_rows",
        "valuation_days",

    ):

        array = getattr(
            market_data,
            name,
        )

        assert not array.flags.writeable

        expect_value_error(
            lambda: array.setflags(write=True),
            "",
        )

    print(
        "Immutable market arrays: PASS",
        flush=True,
    )

    parameters = params["parameter_sets"][0]

    def make_strategy():

        return create_strategy_with_parameters(
            params["strategy_key"],
            parameters,
        )

    # Another instrument with identical bar count.

    other_instrument = (
        instrument + "_TEST"
    )

    other_frame = frame.copy(deep=True)

    other_frame["instrument_id"] = (
        other_instrument
    )

    other_context = backend.execute(
        "prepare_backtest_context",
        other_instrument,
        other_frame,
    )

    expect_value_error(

        lambda: backend.execute(
            "prepare_strategy_signals",
            make_strategy(),
            context,
            other_context.market_data,
        ),

        "Prepared market context mismatch.",

    )

    print(
        "Cross-instrument mismatch rejection: PASS",
        flush=True,
    )

    # Same instrument but different data snapshot.

    changed_frame = frame.copy(deep=True)

    changed_frame["close"] = (
        pd.to_numeric(changed_frame["close"])
        .astype("float64")
        + 1.0
    )

    changed_context = backend.execute(
        "prepare_backtest_context",
        instrument,
        changed_frame,
    )

    expect_value_error(

        lambda: backend.execute(
            "prepare_strategy_signals",
            make_strategy(),
            context,
            changed_context.market_data,
        ),

        "Prepared market context mismatch.",

    )

    print(
        "Different snapshot rejection: PASS",
        flush=True,
    )

    # The public DataFrame path must retain validation.

    history, raw_market = backend.execute(
        "prepare_backtest_data",
        instrument,
        frame,
    )

    bad_price = history.copy(deep=True)

    bad_price["close"] = (
        pd.to_numeric(bad_price["close"])
        .astype("float64")
        + 1.0
    )

    expect_value_error(

        lambda: backend.execute(
            "prepare_strategy_signals",
            make_strategy(),
            bad_price,
            raw_market,
        ),

        "Market price mismatch",

    )

    bad_time = history.copy(deep=True)

    bad_time.loc[0, "available_at"] = (
        bad_time.loc[0, "available_at"]
        + pd.Timedelta(seconds=1)
    )

    expect_value_error(

        lambda: backend.execute(
            "prepare_strategy_signals",
            make_strategy(),
            bad_time,
            raw_market,
        ),

        "Market alignment mismatch",

    )

    bad_instrument = history.copy(deep=True)

    bad_instrument["instrument_id"] = (
        other_instrument
    )

    expect_value_error(

        lambda: backend.execute(
            "prepare_strategy_signals",
            make_strategy(),
            bad_instrument,
            raw_market,
        ),

        "Market instrument mismatch",

    )

    print(
        "Original validation path: PASS",
        flush=True,
    )


def verify_backtests(
    backend,
    instrument,
    frame,
    params,
):

    history, market_data = backend.execute(
        "prepare_backtest_data",
        instrument,
        frame,
    )

    context = backend.execute(
        "prepare_backtest_context",
        instrument,
        frame,
    )

    prepared_market = context.market_data

    total = len(params["parameter_sets"])

    for index, parameters in enumerate(
        params["parameter_sets"],
        1,
    ):

        raw_strategy = (
            create_strategy_with_parameters(
                params["strategy_key"],
                parameters,
            )
        )

        prepared_strategy = (
            create_strategy_with_parameters(
                params["strategy_key"],
                parameters,
            )
        )

        raw_signals = backend.execute(
            "prepare_strategy_signals",
            raw_strategy,
            history,
            market_data,
        )

        prepared_signals = backend.execute(
            "prepare_strategy_signals",
            prepared_strategy,
            context,
            prepared_market,
        )

        compare_signals(
            raw_signals,
            prepared_signals,
        )

        for mode in ("summary", "full"):

            raw_result = backend.execute(
                "backtest",
                market_data,
                raw_signals,
                params["initial_cash"],
                params["commission_rate"],
                params["sell_tax_rate"],
                mode,
            )

            prepared_result = backend.execute(
                "backtest",
                prepared_market,
                prepared_signals,
                params["initial_cash"],
                params["commission_rate"],
                params["sell_tax_rate"],
                mode,
            )

            compare_results(

                [
                    (
                        parameters,
                        raw_result,
                        None,
                    )
                ],

                [
                    (
                        parameters,
                        prepared_result,
                        None,
                    )
                ],

            )

        if index % 20 == 0 or index == total:

            print(
                f"{backend.name}: "
                f"{index}/{total} PASS",
                flush=True,
            )

    print(
        f"{backend.name} signal and result "
        f"equivalence: PASS",
        flush=True,
    )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--environment",
        required=True,
    )

    args = parser.parse_args()

    params = load_environment(
        args.environment
    )

    frame = load_market_data(
        params
    )

    instrument = resolve_instrument_id(
        params
    )

    if not params["parameter_sets"]:

        raise ValueError(
            "No parameter sets."
        )

    registry = BackendRegistry()

    registry.discover()

    for name in ("numpy", "numba"):

        backend = registry.create_backend(
            name
        )

        if not backend.is_available():

            raise RuntimeError(
                f"Backend unavailable: {name}"
            )

        print(
            f"\n===== {name.upper()} =====",
            flush=True,
        )

        verify_isolation(
            backend,
            instrument,
            frame,
            params,
        )

        verify_backtests(
            backend,
            instrument,
            frame,
            params,
        )

    print(
        "\nALL TESTS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
