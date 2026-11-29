
"""Multi-instrument worker verification."""

from __future__ import annotations

import argparse
import multiprocessing

import pandas as pd

from benchmarks.benchmark_workers import (
    load_market_data,
    resolve_instrument_id,
    compare_results,
)

from benchmarks.benchmark_persistent import (
    create_settings,
    validate_task_results,
)

from backend.backtest.backtest_environment import load_environment

from backend.computing.backend_registry import BackendRegistry

from backend.backtest.worker_market_manager import WorkerMarketManager

from backend.backtest.backtest_task import (
    initialize_backtest_worker,
    run_initialized_backtest_task,
    run_backtest_task,
    get_initialized_worker_market_info,
)

from backend.computing.computing_engine import ComputingEngine

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)


def expect_error(function, exception):

    try:

        function()

    except exception:

        return

    raise AssertionError(
        f"Expected {exception.__name__}."
    )


def make_test_markets(params):

    instrument = resolve_instrument_id(params)

    first = load_market_data(params)

    first = first.copy(deep=True)

    first["instrument_id"] = instrument

    second_id = instrument + "_TEST"

    second = first.copy(deep=True)

    second["instrument_id"] = second_id

    # Use different prices and retain OHLC relationships.

    for column in (
        "open", "high", "low", "close",
    ):

        if column in second.columns:

            second[column] = (

                pd.to_numeric(
                    second[column],
                    errors="raise",
                ).astype("float64") * 1.5
            )

    return {
        instrument: first,
        second_id: second,
    }


def test_manager(markets):

    registry = BackendRegistry()
    registry.discover()

    backend = registry.create_backend("numpy")

    first, second = tuple(markets)

    manager = WorkerMarketManager(markets)

    assert manager.get_info()["instrument_count"] == 2

    assert manager.get_info()["prepared_count"] == 0

    a = manager.prepare(backend, first)

    b = manager.prepare(backend, second)

    assert a[0].instrument_id == first

    assert b[0].instrument_id == second

    assert a[0] is not b[0]

    assert manager.prepare(
        backend, first
    )[0] is a[0]

    assert manager.prepare(
        backend, second
    )[0] is b[0]

    assert manager.get_info()["prepared_count"] == 2

    print("Independent lazy caches: PASS")

    # Reject unknown instruments.

    expect_error(
        lambda: manager.get_frame("UNKNOWN"),
        KeyError,
    )

    # Reject a frame registered under the wrong identifier.

    expect_error(
        lambda: manager.register(
            first, markets[second]
        ),
        ValueError,
    )

    assert manager.prepare(
        backend, first
    )[0] is a[0]

    print("Instrument validation: PASS")

    # Replace one snapshot.

    old_id = manager.get_snapshot_id(first)

    changed = markets[first].copy(deep=True)

    changed["close"] = (

        pd.to_numeric(changed["close"])
        .astype("float64") + 1.0
    )

    new_id = manager.register(
        first,
        changed,
    )

    assert old_id != new_id

    assert manager.get_info()["prepared_count"] == 1

    new_a = manager.prepare(
        backend, first
    )

    assert new_a[0] is not a[0]

    assert manager.prepare(
        backend, second
    )[0] is b[0]

    assert new_a[1].close_prices[0] != (
        a[1].close_prices[0]
    )

    print("Selective snapshot invalidation: PASS")

    # Source mutations must not alter stored snapshots.

    before = manager.get_frame(
        first
    )["close"].iloc[0]

    changed["close"] = 999999.0

    assert manager.get_frame(
        first
    )["close"].iloc[0] == before

    print("Source isolation: PASS")

    # Single-frame compatibility.

    single = WorkerMarketManager(
        markets[first]
    )

    assert single.get_snapshot(
        first
    ).instrument_id == first

    expect_error(
        lambda: single.get_frame(second),
        KeyError,
    )

    # An unlabeled legacy frame binds to one instrument.

    unlabeled = markets[first].drop(
        columns=["instrument_id"]
    )

    legacy = WorkerMarketManager(unlabeled)

    assert legacy.get_snapshot(
        first
    ).instrument_id == first

    expect_error(
        lambda: legacy.get_frame(second),
        KeyError,
    )

    print("Single-frame compatibility: PASS")

    manager.clear_prepared()

    assert manager.get_info()["prepared_count"] == 0

    print("Cache clearing: PASS")


def create_test_tasks(markets, params, backend, mode):

    settings = create_settings(params)

    settings["backend"] = backend
    settings["result_mode"] = mode

    parameter_sets = {

        "ma": [
            {
                "quantity": 100,
                "short_window": 5,
                "long_window": 20,
            },
            {
                "quantity": 100,
                "short_window": 10,
                "long_window": 30,
            },
        ],

        "kd": [
            {"quantity": 100},
            {"quantity": 100, "window": 12},
        ],

        "macd": [
            {"quantity": 100},
            {"quantity": 100, "fast": 10},
        ],

        "rsi": [
            {"quantity": 100},
            {"quantity": 100, "period": 10},
        ],
    }

    if backend == "python":

        parameter_sets = {
            "ma": parameter_sets["ma"][:1]
        }

    tasks = []

    # Interleave instruments deliberately.

    for strategy, combinations in parameter_sets.items():

        for parameters in combinations:

            for instrument in markets:

                tasks.append((
                    instrument,
                    strategy,
                    dict(parameters),
                    dict(settings),
                ))

    return tasks


def create_reference(markets, tasks):

    results = [

        run_backtest_task(
            instrument,
            markets[instrument],
            strategy,
            parameters,
            settings,
        )

        for instrument, strategy, parameters, settings
        in tasks
    ]

    validate_task_results(results)

    return results


def test_local_worker(markets, params):

    tasks = create_test_tasks(
        markets,
        params,
        "numpy",
        "summary",
    )

    reference = create_reference(
        markets, tasks
    )

    initialize_backtest_worker(markets)

    results = [

        run_initialized_backtest_task(*task)

        for task in tasks
    ]

    compare_results(reference, results)

    info = get_initialized_worker_market_info()

    assert info["instrument_count"] == 2

    assert info["prepared_count"] == 2

    first = tasks[0]

    unknown_task = (
        "UNKNOWN",
        *first[1:],
    )

    _, result, error = (
        run_initialized_backtest_task(
            *unknown_task
        )
    )

    assert result is None
    assert "Market data unavailable" in error

    # A failed task must not contaminate later tasks.

    compare_results(
        [reference[0]],
        [run_initialized_backtest_task(*first)],
    )

    print("Local worker routing and recovery: PASS")

    # Reinitialize to a different market snapshot.

    instrument = first[0]

    changed = markets[instrument].copy(deep=True)

    changed["close"] = (

        pd.to_numeric(changed["close"])
        .astype("float64") + 2.0
    )

    old_snapshot = info["snapshots"][instrument]

    initialize_backtest_worker({
        instrument: changed,
    })

    expected = run_backtest_task(
        instrument,
        changed,
        *first[1:],
    )

    actual = run_initialized_backtest_task(*first)

    compare_results([expected], [actual])

    updated = get_initialized_worker_market_info()

    assert updated["instrument_count"] == 1

    assert updated["prepared_count"] == 1

    assert updated["snapshots"][instrument] != (
        old_snapshot
    )

    print("Worker reinitialization: PASS")


def test_process_pool(markets, params, backend, mode):

    tasks = create_test_tasks(
        markets,
        params,
        backend,
        mode,
    )

    reference = create_reference(
        markets,
        tasks,
    )

    profile = ComputingProfile(

        backend=ComputingBackend(backend),

        execution=ExecutionMode.MULTIPROCESSING,

        max_workers=8,
    )

    with ComputingEngine(

        profile,

        initializer=initialize_backtest_worker,

        initargs=(markets,),

    ) as engine:

        for batch_size in (1, 4, 16):

            progress = []

            execution = engine.execute_tasks(

                run_initialized_backtest_task,

                tasks,

                progress_callback=lambda done, total:
                    progress.append((done, total)),

                batch_size=batch_size,
            )

            compare_results(

                reference,

                execution["results"],
            )

            assert execution["task_count"] == len(tasks)

            assert progress[-1] == (
                len(tasks), len(tasks)
            )

            print(
                f"{backend.upper()} | "
                f"{mode.upper()} | "
                f"Batch={batch_size} | "
                f"{len(tasks)} tasks: PASS",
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

    markets = make_test_markets(params)

    test_manager(markets)

    test_local_worker(markets, params)

    for backend in ("numpy", "numba"):

        for mode in ("summary", "full"):

            test_process_pool(
                markets,
                params,
                backend,
                mode,
            )

    test_process_pool(
        markets,
        params,
        "python",
        "summary",
    )

    print("\nALL TESTS PASSED")


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
