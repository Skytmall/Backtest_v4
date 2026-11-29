
"""Persistent generic task batching benchmark."""

from __future__ import annotations

import argparse
import json
import multiprocessing
import statistics
import time

from pathlib import Path

import pandas as pd

from benchmarks.benchmark_workers import (
    load_market_data,
    run_single_benchmark,
)

from benchmarks.benchmark_persistent import (
    create_settings,
    create_tasks,
    validate_task_results,
    warmup_workers,
    run_warm_round,
)

from backend.backtest.backtest_environment import (
    load_environment,
)

from backend.backtest.backtest_task import (
    initialize_persistent_backtest_worker,
)

from backend.computing.computing_engine import (
    ComputingEngine,
)

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)


__version__ = "1.0.0"


def summarize(records, batch_sizes):

    summaries = []

    for batch_size in batch_sizes:

        rows = [
            row
            for row in records
            if row["batch_size"] == batch_size
        ]

        times = [
            row["seconds"]
            for row in rows
        ]

        total_seconds = sum(times)

        total_tasks = sum(
            row["task_count"]
            for row in rows
        )

        task_seconds = sum(
            row["profiling_report"][
                "total_task_seconds"
            ]
            for row in rows
        )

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

        summaries.append({

            "backend": rows[0]["backend"],

            "result_mode": rows[0]["result_mode"],

            "workers": rows[0]["workers"],

            "batch_size": batch_size,

            "batch_count": rows[0]["batch_count"],

            "repeats": len(rows),

            "total_tasks": total_tasks,

            "total_seconds": total_seconds,

            "mean_seconds": statistics.mean(times),

            "median_seconds": statistics.median(times),

            "min_seconds": min(times),

            "max_seconds": max(times),

            "std_seconds": (
                statistics.stdev(times)
                if len(times) > 1
                else None
            ),

            "throughput_per_hour": (
                total_tasks * 3600 / total_seconds
            ),

            "worker_task_occupancy": (
                task_seconds
                / (
                    rows[0]["workers"]
                    * total_seconds
                )
            ),

            "mean_active_workers": statistics.mean(
                row["active_workers"]
                for row in rows
            ),

            "mean_cpu_percent": (
                statistics.mean(cpu_values)
                if cpu_values
                else None
            ),

            "peak_rss_mb": (
                max(memory_values)
                if memory_values
                else None
            ),

            "failed_count": sum(
                row["failed_count"]
                for row in rows
            ),

            "consistent": all(
                row["consistent"]
                for row in rows
            ),

        })

    baseline = next(
        row
        for row in summaries
        if row["batch_size"] == 1
    )

    for row in summaries:

        row["speedup"] = (
            baseline["median_seconds"]
            / row["median_seconds"]
        )

        row["throughput_speedup"] = (
            row["throughput_per_hour"]
            / baseline["throughput_per_hour"]
        )

    return summaries


def run_batching_benchmark(
    params,
    workers=8,
    repeats=10,
    batch_sizes=(1, 2, 4, 8, 16, 32),
):

    batch_sizes = tuple(
        sorted(set(batch_sizes))
    )

    if type(workers) is not int or not 1 <= workers <= 61:
        raise ValueError("Invalid worker count.")

    if type(repeats) is not int or repeats <= 0:
        raise ValueError("Invalid repeat count.")

    if 1 not in batch_sizes:
        raise ValueError("Batch Size 1 is required.")

    if any(
        type(size) is not int or size <= 0
        for size in batch_sizes
    ):
        raise ValueError("Invalid batch sizes.")

    params = dict(params)

    params.setdefault("backend", "numba")
    params.setdefault("result_mode", "summary")

    if params["backend"] not in ("numpy", "numba"):
        raise ValueError("Invalid backend.")

    params["profiling"] = True
    params["verify_signals"] = False

    settings = create_settings(params)

    tasks = create_tasks(
        params,
        settings,
    )

    if not tasks:
        raise ValueError("No tasks.")

    suite_start = time.perf_counter()

    load_start = time.perf_counter()

    frame = load_market_data(params)

    load_seconds = (
        time.perf_counter() - load_start
    )

    print(
        f"[Market] {len(frame)} bars | "
        f"{len(tasks)} tasks | "
        f"{load_seconds:.6f}s",
        flush=True,
    )

    print(
        "[Cold] Creating independent reference...",
        flush=True,
    )

    cold_record, reference = run_single_benchmark(
        params=params,
        frame=frame,
        mode="multiprocessing",
        workers=workers,
        monitor_resources=True,
    )

    validate_task_results(reference)

    profile = ComputingProfile(
        backend=ComputingBackend(
            settings["backend"]
        ),
        execution=ExecutionMode.MULTIPROCESSING,
        max_workers=workers,
        batch_size=1,
    )

    context = multiprocessing.get_context("spawn")

    barrier = context.Barrier(workers)

    records = []

    session_start = time.perf_counter()

    with ComputingEngine(
        profile,
        initializer=(
            initialize_persistent_backtest_worker
        ),
        initargs=(
            frame,
            barrier,
        ),
    ) as engine:

        warmup = warmup_workers(
            engine=engine,
            tasks=tasks,
            workers=workers,
            reference=reference,
        )

        warmed_pids = set(
            warmup["worker_pids"]
        )

        print(
            "[Benchmark] Initial settling round...",
            flush=True,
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

            # Rotate order to reduce systematic bias.

            offset = (
                (repeat - 1) % len(batch_sizes)
            )

            order = (
                batch_sizes[offset:]
                + batch_sizes[:offset]
            )

            for batch_size in order:

                record = run_warm_round(
                    engine=engine,
                    tasks=tasks,
                    workers=workers,
                    repeat=repeat,
                    reference=reference,
                    warmed_pids=warmed_pids,
                    batch_size=batch_size,
                )

                expected_batches = (
                    len(tasks) + batch_size - 1
                ) // batch_size

                if (
                    record["batch_count"]
                    != expected_batches
                ):

                    raise AssertionError(
                        "Incorrect batch count."
                    )

                records.append(record)

        benchmark_seconds = (
            time.perf_counter()
            - benchmark_start
        )

    session_seconds = (
        time.perf_counter()
        - session_start
    )

    summary = summarize(
        records,
        batch_sizes,
    )

    return {

        "version": __version__,

        "backend": settings["backend"],

        "result_mode": settings["result_mode"],

        "workers": workers,

        "market_bars": len(frame),

        "tasks_per_round": len(tasks),

        "repeats": repeats,

        "batch_sizes": list(batch_sizes),

        "load_seconds": load_seconds,

        "benchmark_seconds": benchmark_seconds,

        "session_seconds": session_seconds,

        "suite_seconds": (
            time.perf_counter()
            - suite_start
        ),

        "cold": cold_record,

        "warmup": warmup,

        "settling": settling,

        "summary": summary,

        "records": records,

    }


def export_report(directory, report):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = directory / "batching_benchmark.json"

    json_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    pd.DataFrame(
        report["summary"]
    ).to_csv(
        directory / "batching_summary.csv",
        index=False,
        encoding="utf-8-sig",
    )

    round_rows = []

    stage_rows = []

    for record in report["records"]:

        profiling = record["profiling_report"]

        round_rows.append({

            **{
                key: value

                for key, value in record.items()

                if key != "profiling_report"
            },

            "worker_task_occupancy":
                profiling["worker_task_occupancy"],

            **profiling["counters"],

        })

        for stage in profiling["stages"]:

            stage_rows.append({

                "repeat": record["repeat"],

                "batch_size": record["batch_size"],

                **stage,

            })

    pd.DataFrame(round_rows).to_csv(
        directory / "batching_rounds.csv",
        index=False,
        encoding="utf-8-sig",
    )

    pd.DataFrame(stage_rows).to_csv(
        directory / "batching_stages.csv",
        index=False,
        encoding="utf-8-sig",
    )

    return json_path


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--environment",
        required=True,
    )

    parser.add_argument(
        "--backend",
        choices=("numpy", "numba"),
        default="numba",
    )

    parser.add_argument(
        "--result-mode",
        choices=("full", "summary"),
        default="summary",
    )

    parser.add_argument(
        "--workers",
        type=int,
        default=8,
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
        default="benchmark_results/batching",
    )

    args = parser.parse_args()

    params = load_environment(
        args.environment
    )

    params["backend"] = args.backend

    params["result_mode"] = args.result_mode

    report = run_batching_benchmark(
        params=params,
        workers=args.workers,
        repeats=args.repeats,
        batch_sizes=args.batch_sizes,
    )

    path = export_report(
        args.output,
        report,
    )

    columns = [

        "batch_size",

        "batch_count",

        "median_seconds",

        "throughput_per_hour",

        "speedup",

        "worker_task_occupancy",

        "mean_active_workers",

        "consistent",

    ]

    print("\n===== Batch Benchmark =====")

    print(
        pd.DataFrame(
            report["summary"]
        )[columns].to_string(index=False)
    )

    print(f"\nReport: {path.resolve()}")


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
