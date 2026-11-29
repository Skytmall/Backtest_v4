
"""Verify task planning and identified batch execution."""

from __future__ import annotations

import argparse
import multiprocessing
import json
import pickle

from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from time import perf_counter

import pandas as pd

from backend.backtest.backtest_task_plan import (
    BacktestTaskGenerator,
)

from backend.backtest.backtest_environment_v2 import (
    load_batch_environment,
    parse_batch_environment,
    convert_legacy_environment,
)

from backend.backtest.backtest_batch_executor import (
    BacktestBatchExecutor,
    collect_task_results,
)

from backend.backtest.backtest_task import run_backtest_task

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)

from benchmarks.benchmark_workers import compare_results


def expect_error(function, exception):

    try:
        function()

    except exception:
        return

    raise AssertionError(
        f"Expected {exception.__name__}"
    )


def make_test_markets():

    markets = {}

    timestamps = pd.date_range(
        "2024-01-01",
        periods=180,
        freq="D",
        tz="UTC",
    )

    for index, instrument in enumerate((
        "TEST:A",
        "TEST:B",
    )):

        close = pd.Series([

            (
                100.0
                + i * 0.2
                + ((i % 7) - 3) * 0.8
            ) * (1.0 + index * 0.5)

            for i in range(len(timestamps))
        ])

        markets[instrument] = pd.DataFrame({

            "instrument_id": instrument,

            "open_at":
                timestamps - pd.Timedelta(hours=1),

            "timestamp":
                timestamps,

            "available_at":
                timestamps + pd.Timedelta(hours=1),

            "open": close,

            "high": close + 2.0,

            "low": close - 2.0,

            "close": close,

            "volume": 100000,

        })

    return markets


def strategy_entries():

    return [

        {
            "strategy_key": "ma",

            "parameter_specifications": {

                "short_window": {
                    "mode": "range",
                    "fields": ["5", "10", "5"],
                },

                "long_window": {
                    "mode": "fixed",
                    "fields": ["30"],
                },
            },
        },

        {
            "strategy_key": "kd",

            "parameter_sets": [
                {"window": 9},
                {"window": 12},
            ],
        },

        {
            "strategy_key": "macd",

            "parameter_sets": [
                {"fast": 10},
                {"fast": 12},
            ],
        },

        {
            "strategy_key": "rsi",

            "parameter_specifications": {

                "period": {
                    "mode": "list",
                    "fields": ["10,14"],
                }
            },
        },
    ]


def create_plan(
    instruments,
    backend="numpy",
    mode="summary",
):

    return BacktestTaskGenerator().generate(

        instruments=list(instruments),

        strategies=strategy_entries(),

        settings={
            "backend": backend,
            "result_mode": mode,
        },
    )


def test_generator():

    plan = create_plan([
        "TEST:A",
        "TEST:B",
    ])

    assert plan.task_count == 16

    assert len(plan.strategy_keys) == 4

    assert len({
        task.task_id for task in plan.tasks
    }) == 16

    assert all(
        task.parameters["quantity"] == 100
        for task in plan.tasks
    )

    # Returned parameter dictionaries must be isolated.

    parameters = plan.tasks[0].parameters

    parameters["quantity"] = 999

    assert plan.tasks[0].parameters["quantity"] == 100

    # Windows multiprocessing serialization.

    restored = pickle.loads(
        pickle.dumps(plan)
    )

    assert restored == plan

    print("Task generation: PASS", flush=True)

    # Equivalent typed parameters must be deduplicated.

    duplicate_plan = BacktestTaskGenerator().generate(

        instruments=[
            "TEST:A",
            "TEST:A",
            "TEST:B",
        ],

        strategies=[

            {
                "strategy_key": "kd",

                "parameter_sets": [

                    {"oversold": "20"},

                    {"oversold": Decimal("20.00")},

                    {},
                ],
            },

            {
                "strategy_key": "kd",

                "parameter_sets": [
                    {"quantity": 100}
                ],
            },
        ],

        settings={},
    )

    assert duplicate_plan.task_count == 2

    assert duplicate_plan.duplicate_instruments == 1

    assert duplicate_plan.duplicate_combinations == 3

    print("Task deduplication: PASS", flush=True)

    # Strict validation.

    expect_error(

        lambda: BacktestTaskGenerator().generate(

            ["TEST:A"],

            [{
                "strategy_key": "ma",
                "parameter_sets": [
                    {"quantity": 0}
                ],
            }],

            {},
        ),

        ValueError,
    )

    # Explicit exclusion of invalid combinations.

    filtered = BacktestTaskGenerator(

        skip_invalid=True

    ).generate(

        ["TEST:A"],

        [{
            "strategy_key": "ma",
            "parameter_sets": [
                {"quantity": 0},
                {"quantity": 100},
            ],
        }],

        {},
    )

    assert filtered.task_count == 1

    assert len(filtered.rejected) == 1

    print("Parameter validation: PASS", flush=True)

    # Candidate limit.

    expect_error(

        lambda: BacktestTaskGenerator(

            max_tasks=3

        ).generate(

            ["TEST:A", "TEST:B"],

            strategy_entries(),

            {},
        ),

        ValueError,
    )

    print("Candidate limit: PASS", flush=True)

    # Result mapping does not depend on completion order.

    responses = [

        (
            task.task_id,
            (task.parameters, index, None),
            None,
        )

        for index, task in enumerate(plan.tasks)
    ]

    mapped = collect_task_results(

        plan,

        list(reversed(responses)),
    )

    assert [
        item.result for item in mapped
    ] == list(range(16))

    assert all(
        item.success
        for item in mapped
    )

    expect_error(

        lambda: collect_task_results(

            plan,

            responses[:-1] + [responses[0]],
        ),

        RuntimeError,
    )

    expect_error(

        lambda: collect_task_results(

            plan,

            responses[:-1],
        ),

        RuntimeError,
    )

    expect_error(

        lambda: collect_task_results(

            plan,

            responses[:-1] + [(
                "UNKNOWN",
                responses[-1][1],
                None,
            )],
        ),

        RuntimeError,
    )

    print("Result identity validation: PASS", flush=True)


def test_environment(path):

    document = json.loads(

        Path(path).read_text(
            encoding="utf-8-sig"
        )
    )

    original = document["parameters"]

    markets, plan = load_batch_environment(path)

    assert plan.task_count == len(
        original["parameter_sets"]
    )

    assert plan.settings["backend"] == "python"

    assert plan.settings["result_mode"] == "full"

    assert [
        task.parameters
        for task in plan.tasks
    ] == original["parameter_sets"]

    print("Legacy environment import: PASS", flush=True)

    version2 = convert_legacy_environment(
        document
    )

    first = version2["markets"][0]

    assert first["source_mode"] == "yfinance"

    second = deepcopy(first)

    second["instrument"] = "2317.TW"

    version2["markets"].append(second)

    version2["strategies"] = strategy_entries()

    markets, plan = parse_batch_environment(

        version2,

        settings_override={

            "backend": "numba",

            "result_mode": "summary",
        },
    )

    assert len(markets) == 2

    assert plan.task_count == 16

    assert len(plan.strategy_keys) == 4

    assert plan.settings["backend"] == "numba"

    assert plan.settings["result_mode"] == "summary"

    print("Environment V2: PASS", flush=True)

    # Reject ambiguous duplicate market sources.

    version2["markets"].append(
        deepcopy(first)
    )

    expect_error(

        lambda: parse_batch_environment(
            version2
        ),

        ValueError,
    )

    print("Market source validation: PASS", flush=True)


def create_reference(markets, plan):

    rows = []

    for task in plan.tasks:

        row = run_backtest_task(

            task.instrument,

            markets[task.instrument],

            task.strategy_key,

            task.parameters,

            task.settings,
        )

        if row[2] is not None or row[1] is None:

            raise RuntimeError(

                f"Reference failed: "
                f"{task.instrument} | "
                f"{task.strategy_key} | "
                f"{task.parameters} | "
                f"{row[2]}"
            )

        rows.append(row)

    return rows


def verify_execution(plan, report, reference):

    assert report["task_count"] == plan.task_count

    assert report["success_count"] == plan.task_count

    assert report["failed_count"] == 0

    assert report["plan_id"] == plan.plan_id

    results = report["results"]

    assert len(results) == plan.task_count

    for task, item in zip(plan.tasks, results):

        assert item.task_id == task.task_id

        assert item.instrument == task.instrument

        assert item.strategy_key == task.strategy_key

        assert item.parameters == task.parameters

        assert item.success

    compare_results(

        reference,

        [item.legacy_row() for item in results],
    )


def test_sequential(markets):

    plan = create_plan(
        markets,
        "numpy",
        "summary",
    )

    reference = create_reference(
        markets,
        plan,
    )

    profile = ComputingProfile(

        backend=ComputingBackend.NUMPY,

        execution=ExecutionMode.SEQUENTIAL,

        max_workers=1,
    )

    with BacktestBatchExecutor(
        markets, profile
    ) as executor:

        report = executor.execute(
            plan,
            profiling=True,
        )

        verify_execution(
            plan,
            report,
            reference,
        )

        assert all(

            item.profiling_report is not None

            for item in report["results"]
        )

        missing = create_plan(["UNKNOWN"])

        expect_error(

            lambda: executor.execute(missing),

            ValueError,
        )

    print("Sequential execution: PASS", flush=True)


def test_process_pool(markets, backend):

    profile = ComputingProfile(

        backend=ComputingBackend(backend),

        execution=ExecutionMode.MULTIPROCESSING,

        max_workers=8,

        batch_size=1,
    )

    modes = (

        ("summary",)

        if backend == "python"

        else ("summary", "full")
    )

    with BacktestBatchExecutor(
        markets, profile
    ) as executor:

        for mode in modes:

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

                progress = []

                report = executor.execute(

                    plan,

                    batch_size=batch_size,

                    profiling=True,

                    progress_callback=lambda done, total:
                        progress.append((done, total)),
                )

                verify_execution(

                    plan,

                    report,

                    reference,
                )

                assert progress[-1] == (
                    plan.task_count,
                    plan.task_count,
                )

                assert report["batch_count"] == (

                    plan.task_count + batch_size - 1

                ) // batch_size

                assert all(

                    item.profiling_report is not None

                    for item in report["results"]
                )

                print(

                    f"{backend.upper()} | "
                    f"{mode.upper()} | "
                    f"Batch={batch_size} | "
                    f"Tasks={plan.task_count} | "
                    f"Prepare="
                    f"{report['preparation_seconds']:.6f}s | "
                    f"Execute="
                    f"{report['execution_seconds']:.6f}s | "
                    f"Collect="
                    f"{report['collection_seconds']:.6f}s | "
                    f"PASS",

                    flush=True,
                )


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--environment",
        required=True,
    )

    args = parser.parse_args()

    start = perf_counter()

    print(
        "[1/4] Task planning...",
        flush=True,
    )

    test_generator()

    print(
        "[2/4] Environment validation...",
        flush=True,
    )

    test_environment(args.environment)

    markets = make_test_markets()

    print(
        "[3/4] Sequential execution...",
        flush=True,
    )

    test_sequential(markets)

    print(
        "[4/4] Multiprocessing execution...",
        flush=True,
    )

    for backend in (
        "python",
        "numpy",
        "numba",
    ):

        test_process_pool(
            markets,
            backend,
        )

    print(
        f"\nElapsed: {perf_counter() - start:.6f}s",
        flush=True,
    )

    print(
        "ALL TESTS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
