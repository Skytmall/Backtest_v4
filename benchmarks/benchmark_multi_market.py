
"""Persistent multi-instrument benchmark."""

from __future__ import annotations

import argparse
import json
import multiprocessing
import time

from pathlib import Path

from benchmarks.benchmark_workers import (
    load_market_data,
    resolve_instrument_id,
    compare_results,
)

from benchmarks.benchmark_persistent import (
    create_settings,
    create_tasks,
    validate_task_results,
    warmup_workers,
    run_warm_round,
)

from benchmarks.benchmark_batching import summarize

from tests.test_multi_market import (
    make_test_markets,
    create_reference,
)

from backend.backtest.backtest_environment import load_environment

from backend.backtest.backtest_profiler import aggregate_profiles

from backend.backtest.backtest_task import (
    initialize_persistent_backtest_worker,
    warmup_backtest_worker,
)

from backend.computing.computing_engine import ComputingEngine

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)


def prepare_workload(paths, backend, synthetic=False):

    markets = {}
    tasks = []

    if synthetic:

        if len(paths) != 1:

            raise ValueError(
                "Synthetic mode requires one environment."
            )

        params = load_environment(paths[0])

        params["backend"] = backend
        params["result_mode"] = "summary"

        markets = make_test_markets(params)

        settings = create_settings(params)

        for parameters in params["parameter_sets"]:

            for instrument in markets:

                tasks.append((
                    instrument,
                    params["strategy_key"],
                    dict(parameters),
                    dict(settings),
                ))

    else:

        for path in paths:

            params = load_environment(path)

            params["backend"] = backend
            params["result_mode"] = "summary"

            instrument = resolve_instrument_id(
                params
            )

            if instrument in markets:

                raise ValueError(
                    f"Duplicate instrument: {instrument}"
                )

            markets[instrument] = load_market_data(
                params
            )

            settings = create_settings(params)

            tasks.extend(
                create_tasks(params, settings)
            )

    if not markets or not tasks:

        raise ValueError("Empty workload.")

    return markets, tasks


def warmup_all_markets(
    engine,
    tasks,
    workers,
    reference,
):

    # First instrument: reuse the original JIT
    # and worker warmup verification.

    first_report = warmup_workers(

        engine=engine,

        tasks=tasks,

        workers=workers,

        reference=reference,
    )

    warmed_pids = set(
        first_report["worker_pids"]
    )

    reports = [first_report]

    prepared_instruments = {
        tasks[0][0]
    }

    # Warm each remaining instrument on every worker.
    # Barrier tasks must always use batch_size=1.

    for index, task in enumerate(tasks):

        instrument = task[0]

        if instrument in prepared_instruments:

            continue

        start = time.perf_counter()

        responses = engine.execute_tasks(

            warmup_backtest_worker,

            [task] * workers,

            batch_size=1,

        )["results"]

        pids = {
            item["pid"]
            for item in responses
        }

        if (
            len(responses) != workers
            or pids != warmed_pids
        ):

            raise AssertionError(
                "Incomplete instrument warmup."
            )

        for item in responses:

            compare_results(

                [reference[index]],

                [item["result"]],
            )

        report = aggregate_profiles([

            item["profiling_report"]

            for item in responses
        ])

        counters = report["counters"]

        if counters.get(
            "market_cache_miss", 0
        ) != workers:

            raise AssertionError(
                "Unexpected initial market cache state."
            )

        report.update({

            "instrument": instrument,

            "wall_seconds": (
                time.perf_counter() - start
            ),

            "consistent": True,

        })

        reports.append(report)

        prepared_instruments.add(instrument)

        print(
            f"[Warmup] {instrument}: "
            f"{workers} workers ready",
            flush=True,
        )

    return warmed_pids, reports


def run_benchmark(
    markets,
    tasks,
    backend,
    repeats,
    batch_sizes,
):

    workers = 8

    if repeats <= 0:

        raise ValueError("Invalid repeat count.")

    batch_sizes = tuple(
        sorted(set(batch_sizes))
    )

    if (
        1 not in batch_sizes
        or any(size <= 0 for size in batch_sizes)
    ):

        raise ValueError("Invalid batch sizes.")

    # Independent reference outside benchmark timing.

    reference_start = time.perf_counter()

    reference = create_reference(
        markets, tasks
    )

    validate_task_results(reference)

    reference_seconds = (
        time.perf_counter() - reference_start
    )

    profile = ComputingProfile(

        backend=ComputingBackend(backend),

        execution=ExecutionMode.MULTIPROCESSING,

        max_workers=workers,

        batch_size=1,
    )

    barrier = multiprocessing.get_context(
        "spawn"
    ).Barrier(workers)

    records = []

    session_start = time.perf_counter()

    with ComputingEngine(

        profile,

        initializer=initialize_persistent_backtest_worker,

        initargs=(markets, barrier),

    ) as engine:

        warmed_pids, warmup = (
            warmup_all_markets(
                engine,
                tasks,
                workers,
                reference,
            )
        )

        settling = run_warm_round(

            engine=engine,

            tasks=tasks,

            workers=workers,

            repeat=0,

            reference=reference,

            warmed_pids=warmed_pids,

            batch_size=1,
        )

        benchmark_start = time.perf_counter()

        for repeat in range(1, repeats + 1):

            offset = (
                (repeat - 1) % len(batch_sizes)
            )

            order = (

                batch_sizes[offset:]

                + batch_sizes[:offset]
            )

            for size in order:

                record = run_warm_round(

                    engine=engine,

                    tasks=tasks,

                    workers=workers,

                    repeat=repeat,

                    reference=reference,

                    warmed_pids=warmed_pids,

                    batch_size=size,
                )

                counters = record[
                    "profiling_report"
                ]["counters"]

                if counters.get(
                    "prepared_market_created", 0
                ) != 0:

                    raise AssertionError(
                        "Unexpected snapshot recreation."
                    )

                if counters.get(
                    "prepared_market_reuse", 0
                ) != len(tasks):

                    raise AssertionError(
                        "Prepared market reuse mismatch."
                    )

                records.append(record)

        benchmark_seconds = (
            time.perf_counter()
            - benchmark_start
        )

    return {

        "version": "1.0.0",

        "backend": backend,

        "result_mode": "summary",

        "workers": workers,

        "instrument_count": len(markets),

        "instruments": {

            instrument: len(frame)

            for instrument, frame in markets.items()
        },

        "strategy_keys": sorted({

            task[1] for task in tasks
        }),

        "tasks_per_round": len(tasks),

        "reference_seconds": reference_seconds,

        "benchmark_seconds": benchmark_seconds,

        "session_seconds": (
            time.perf_counter()
            - session_start
        ),

        "warmup": warmup,

        "settling": settling,

        "summary": summarize(
            records,
            batch_sizes,
        ),

        "records": records,
    }


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--environments",

        nargs="+",

        required=True,
    )

    parser.add_argument(

        "--synthetic",

        action="store_true",
    )

    parser.add_argument(

        "--backend",

        choices=("numpy", "numba"),

        default="numba",
    )

    parser.add_argument(

        "--repeats",

        type=int,

        default=10,
    )

    parser.add_argument(

        "--batch-sizes",

        nargs="+",

        type=int,

        default=[1, 2, 4, 8, 16, 32],
    )

    parser.add_argument(

        "--output",

        default="benchmark_results/multi_market",
    )

    args = parser.parse_args()

    load_start = time.perf_counter()

    markets, tasks = prepare_workload(

        args.environments,

        args.backend,

        args.synthetic,
    )

    load_seconds = (
        time.perf_counter() - load_start
    )

    report = run_benchmark(

        markets,

        tasks,

        args.backend,

        args.repeats,

        args.batch_sizes,
    )

    report["load_seconds"] = load_seconds

    report["synthetic"] = args.synthetic

    directory = Path(args.output)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    path = directory / "multi_market_benchmark.json"

    path.write_text(

        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),

        encoding="utf-8",
    )

    print("\n===== Multi-Market Benchmark =====")

    for row in report["summary"]:

        print(
            f"Batch={row['batch_size']:>2} | "
            f"{row['mean_seconds']:.6f}s | "
            f"{row['throughput_per_hour']:,.0f}/hour | "
            f"RSS={row['peak_rss_mb']} MB"
        )

    print(f"\nReport: {path.resolve()}")


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
