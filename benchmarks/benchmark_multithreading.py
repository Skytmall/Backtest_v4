
"""Compare persistent multiprocessing and multithreading."""

from __future__ import annotations

import argparse
import json
import multiprocessing
import os
import statistics
import threading
import time

from pathlib import Path

import pandas as pd

from benchmarks.benchmark_workers import (
    load_market_data,
    resolve_instrument_id,
    compare_results,
    ResourceMonitor,
)

from benchmarks.benchmark_persistent import (
    create_settings,
    create_tasks,
    validate_task_results,
)

from backend.backtest.backtest_environment import (
    load_environment,
)

from backend.backtest.backtest_profiler import (
    aggregate_profiles,
)

from backend.backtest.backtest_task import (
    run_backtest_task,
    initialize_persistent_backtest_worker,
    initialize_shared_backtest_worker,
    warmup_backtest_worker,
    run_profiled_initialized_backtest_task,
)

from backend.backtest.worker_market_manager import (
    WorkerMarketManager,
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


EXECUTION_MODES = (
    "multiprocessing",
    "multithreading",
)


# ==========================================
# Reference results
# ==========================================

def create_reference(frame, tasks):

    results = []

    for instrument, strategy, parameters, settings in tasks:

        row = run_backtest_task(
            instrument,
            frame,
            strategy,
            dict(parameters),
            dict(settings),
        )

        results.append(row)

    validate_task_results(results)

    return results


# ==========================================
# Worker identity
# ==========================================

def worker_identity(report):

    return report.get(
        "worker_id",
        str(report["pid"]),
    )


# ==========================================
# Engine construction
# ==========================================

def create_engine(
    frame,
    backend,
    execution,
    workers,
):

    profile = ComputingProfile(
        backend=ComputingBackend(backend),
        execution=ExecutionMode(execution),
        max_workers=workers,
        batch_size=1,
    )

    manager = None

    if execution == "multiprocessing":

        barrier = multiprocessing.get_context(
            "spawn"
        ).Barrier(workers)

        options = {
            "initializer":
                initialize_persistent_backtest_worker,

            "initargs":
                (frame, barrier),
        }

    elif execution == "multithreading":

        manager = WorkerMarketManager(frame)

        barrier = threading.Barrier(workers)

        options = {
            "initializer":
                initialize_shared_backtest_worker,

            "initargs":
                (manager, barrier),
        }

    else:

        raise ValueError(
            f"Unsupported execution: {execution}"
        )

    engine = ComputingEngine(
        profile,
        **options,
    )

    return engine, manager


# ==========================================
# Warmup
# ==========================================

def warmup(
    engine,
    tasks,
    reference,
    workers,
    execution,
):

    monitor = ResourceMonitor(
        enabled=True,
        interval=0.05,
    )

    monitor.start()

    start_ns = time.perf_counter_ns()

    try:

        responses = engine.execute_tasks(
            warmup_backtest_worker,
            [tasks[0]] * workers,
            batch_size=1,
        )["results"]

    finally:

        end_ns = time.perf_counter_ns()

        monitor.stop()

    assert len(responses) == workers

    identities = {
        worker_identity(item)
        for item in responses
    }

    assert len(identities) == workers

    profiles = []

    for item in responses:

        compare_results(
            [reference[0]],
            [item["result"]],
        )

        profiles.append(
            item["profiling_report"]
        )

    report = aggregate_profiles(profiles)

    counters = report["counters"]

    expected_contexts = (
        workers
        if execution == "multiprocessing"
        else 1
    )

    assert counters.get(
        "prepared_market_created", 0
    ) == expected_contexts

    assert counters.get(
        "initialized_workers", 0
    ) == workers

    if tasks[0][3]["backend"] == "numba":

        first_calls = counters.get(
            "jit_first_calls", 0
        )

        if execution == "multiprocessing":

            assert first_calls == workers

        else:

            # The parent reference execution may
            # already have initialized the dispatcher.

            assert first_calls in (0, 1)

    report.update({

        "worker_ids": sorted(identities),

        "worker_pids": sorted({
            item["pid"]
            for item in responses
        }),

        "wall_seconds": (
            end_ns - start_ns
        ) / 1e9,

        "first_worker_ready_seconds": (
            min(
                item["ready_at_ns"]
                for item in responses
            ) - start_ns
        ) / 1e9,

        "last_worker_ready_seconds": (
            max(
                item["ready_at_ns"]
                for item in responses
            ) - start_ns
        ) / 1e9,

        "consistent": True,

        **monitor.report(),
    })

    print(
        f"[Warmup] {execution} | "
        f"{workers} workers | "
        f"{report['wall_seconds']:.6f}s",
        flush=True,
    )

    return report


# ==========================================
# Timed execution
# ==========================================

def run_round(
    engine,
    tasks,
    reference,
    execution,
    workers,
    warmed_workers,
    batch_size,
    repeat,
    require_warm=True,
):

    monitor = ResourceMonitor(
        enabled=True,
        interval=0.05,
    )

    monitor.start()

    start_ns = time.perf_counter_ns()

    try:

        execution_result = engine.execute_tasks(
            run_profiled_initialized_backtest_task,
            tasks,
            batch_size=batch_size,
        )

        payload = execution_result["results"]

    finally:

        end_ns = time.perf_counter_ns()

        monitor.stop()

    elapsed = (
        end_ns - start_ns
    ) / 1e9

    results = [
        row for row, _ in payload
    ]

    profiles = [
        report for _, report in payload
    ]

    validate_task_results(results)

    verification_start = time.perf_counter()

    compare_results(
        reference,
        results,
    )

    verification_seconds = (
        time.perf_counter()
        - verification_start
    )

    aggregate = aggregate_profiles(
        profiles
    )

    identities = {
        worker_identity(item)
        for item in profiles
    }

    assert identities.issubset(
        warmed_workers
    )

    counters = aggregate["counters"]

    assert counters.get(
        "jit_first_calls", 0
    ) == 0

    assert counters.get(
        "initialized_workers", 0
    ) == 0

    assert counters.get(
        "prepared_market_created", 0
    ) == 0

    assert counters.get(
        "market_cache_miss", 0
    ) == 0

    assert counters.get(
        "market_cache_hit", 0
    ) == len(tasks)

    assert counters.get(
        "prepared_market_reuse", 0
    ) == len(tasks)

    if require_warm and execution == "multithreading":

        # Shared cache should have been populated
        # by the initial settling rounds.
        #
        # Eviction is permitted, so cache misses
        # are reported rather than rejected.

        pass

    expected_batches = (
        len(tasks) + batch_size - 1
    ) // batch_size

    assert execution_result[
        "batch_count"
    ] == expected_batches

    aggregate.update({

        "worker_ids": sorted(identities),

        "wall_seconds": elapsed,

        "worker_task_occupancy": (
            aggregate["total_task_seconds"]
            / (workers * elapsed)
        ),

        "time_to_first_task_seconds": (
            min(
                item["task_started_ns"]
                for item in profiles
            ) - start_ns
        ) / 1e9,

        "last_task_to_results_seconds": (
            end_ns
            - max(
                item["task_finished_ns"]
                for item in profiles
            )
        ) / 1e9,
    })

    record = {

        "execution": execution,

        "backend": tasks[0][3]["backend"],

        "result_mode": tasks[0][3][
            "result_mode"
        ],

        "workers": workers,

        "active_workers": len(identities),

        "repeat": repeat,

        "batch_size": batch_size,

        "batch_count": expected_batches,

        "task_count": len(tasks),

        "success_count": len(results),

        "failed_count": 0,

        "seconds": elapsed,

        "throughput_per_hour": (
            len(tasks) * 3600 / elapsed
        ),

        "verification_seconds":
            verification_seconds,

        "consistent": True,

        "profiling_report": aggregate,

        **monitor.report(),
    }

    print(
        f"[Round {repeat:>2}] "
        f"{execution} | "
        f"{record['result_mode'].upper()} | "
        f"Batch={batch_size:>2} | "
        f"{elapsed:.6f}s | "
        f"{record['throughput_per_hour']:,.0f}/hour | "
        f"Active={len(identities)}",
        flush=True,
    )

    return record


# ==========================================
# Persistent session
# ==========================================

def run_session(
    frame,
    tasks,
    reference,
    execution,
    workers,
    repeats,
    batch_sizes,
):

    session_start = time.perf_counter()

    creation_start = time.perf_counter()

    engine, manager = create_engine(
        frame,
        tasks[0][3]["backend"],
        execution,
        workers,
    )

    creation_seconds = (
        time.perf_counter()
        - creation_start
    )

    records = []

    with engine:

        engine_start_seconds = (
            time.perf_counter()
            - session_start
        )

        warmup_report = warmup(
            engine,
            tasks,
            reference,
            workers,
            execution,
        )

        warmed_workers = set(
            warmup_report["worker_ids"]
        )

        settling = []

        for index in range(2):

            settling.append(

                run_round(
                    engine=engine,
                    tasks=tasks,
                    reference=reference,
                    execution=execution,
                    workers=workers,
                    warmed_workers=warmed_workers,
                    batch_size=1,
                    repeat=-(index + 1),
                    require_warm=False,
                )
            )

        benchmark_start = time.perf_counter()

        for repeat in range(
            1, repeats + 1
        ):

            offset = (
                (repeat - 1)
                % len(batch_sizes)
            )

            order = (
                batch_sizes[offset:]
                + batch_sizes[:offset]
            )

            for batch_size in order:

                record = run_round(
                    engine=engine,
                    tasks=tasks,
                    reference=reference,
                    execution=execution,
                    workers=workers,
                    warmed_workers=warmed_workers,
                    batch_size=batch_size,
                    repeat=repeat,
                )

                records.append(record)

        benchmark_seconds = (
            time.perf_counter()
            - benchmark_start
        )

        shared_market_info = (
            manager.get_info()
            if manager is not None
            else None
        )

        shutdown_start = time.perf_counter()

    shutdown_seconds = (
        time.perf_counter()
        - shutdown_start
    )

    return {

        "execution": execution,

        "result_mode":
            tasks[0][3]["result_mode"],

        "creation_seconds":
            creation_seconds,

        "engine_start_seconds":
            engine_start_seconds,

        "warmup": warmup_report,

        "settling": settling,

        "benchmark_seconds":
            benchmark_seconds,

        "shutdown_seconds":
            shutdown_seconds,

        "session_seconds": (
            time.perf_counter()
            - session_start
        ),

        "shared_market_info":
            shared_market_info,

        "records": records,
    }


# ==========================================
# Summary helpers
# ==========================================

def optional_mean(rows, key):

    values = [
        row[key]
        for row in rows
        if row.get(key) is not None
    ]

    return (
        statistics.mean(values)
        if values else None
    )


def optional_max(rows, key):

    values = [
        row[key]
        for row in rows
        if row.get(key) is not None
    ]

    return max(values) if values else None


def summarize(sessions):

    summaries = []

    for session in sessions:

        records = session["records"]

        batch_sizes = sorted({
            row["batch_size"]
            for row in records
        })

        for batch_size in batch_sizes:

            rows = [
                row for row in records
                if row["batch_size"] == batch_size
            ]

            times = [
                row["seconds"]
                for row in rows
            ]

            total_tasks = sum(
                row["task_count"]
                for row in rows
            )

            total_seconds = sum(times)

            counters = {}
            stage_seconds = {}

            task_seconds = 0.0
            cpu_seconds = 0.0

            for row in rows:

                report = row["profiling_report"]

                task_seconds += report[
                    "total_task_seconds"
                ]

                cpu_seconds += report[
                    "total_cpu_seconds"
                ]

                for name, value in (
                    report["counters"].items()
                ):

                    counters[name] = (
                        counters.get(name, 0)
                        + value
                    )

                for stage in report["stages"]:

                    name = stage["stage"]

                    stage_seconds[name] = (
                        stage_seconds.get(name, 0.0)
                        + stage["total_seconds"]
                    )

            hits = counters.get(
                "factor_cache_hit", 0
            )

            misses = counters.get(
                "factor_cache_miss", 0
            )

            inflight_reuse = counters.get(
                "factor_inflight_reuse", 0
            )

            requests = hits + misses

            mean_seconds = statistics.mean(times)

            std_seconds = (
                statistics.stdev(times)
                if len(times) > 1
                else 0.0
            )

            summaries.append({

                "execution":
                    session["execution"],

                "backend":
                    rows[0]["backend"],

                "result_mode":
                    session["result_mode"],

                "workers":
                    rows[0]["workers"],

                "batch_size": batch_size,

                "repeats": len(rows),

                "total_tasks": total_tasks,

                "total_seconds": total_seconds,

                "mean_seconds": mean_seconds,

                "median_seconds":
                    statistics.median(times),

                "min_seconds": min(times),

                "max_seconds": max(times),

                "std_seconds": std_seconds,

                "cv_percent": (
                    std_seconds / mean_seconds * 100
                ),

                "throughput_per_hour": (
                    total_tasks * 3600
                    / total_seconds
                ),

                "mean_active_workers":
                    optional_mean(
                        rows,
                        "active_workers",
                    ),

                "mean_cpu_percent":
                    optional_mean(
                        rows,
                        "cpu_percent",
                    ),

                "peak_rss_mb":
                    optional_max(
                        rows,
                        "peak_rss_mb",
                    ),

                "worker_task_occupancy": (
                    task_seconds
                    / (
                        rows[0]["workers"]
                        * total_seconds
                    )
                ),

                "total_worker_cpu_seconds":
                    cpu_seconds,

                "factor_cache_hits": hits,

                "factor_cache_misses": misses,

                "factor_cache_hit_rate": (
                    hits / requests
                    if requests else None
                ),

                "factor_inflight_reuse":
                    inflight_reuse,

                "factor_effective_reuse_rate": (
                    (hits + inflight_reuse)
                    / requests
                    if requests else None
                ),

                "factor_calculated":
                    counters.get(
                        "factor_calculated", 0
                    ),

                "factor_cache_evictions":
                    counters.get(
                        "factor_cache_eviction", 0
                    ),

                "history_lock_wait_ms_per_task": (
                    stage_seconds.get(
                        "history_lock_wait", 0
                    ) * 1000 / total_tasks
                ),

                "factor_wait_ms_per_task": (
                    stage_seconds.get(
                        "factor_inflight_wait", 0
                    ) * 1000 / total_tasks
                ),

                "kernel_ms_per_task": (
                    stage_seconds.get(
                        "numerical_kernel", 0
                    ) * 1000 / total_tasks
                ),

                "indicator_ms_per_task": (
                    stage_seconds.get(
                        "indicator_calculation", 0
                    ) * 1000 / total_tasks
                ),

                "result_adaptation_ms_per_task": (
                    stage_seconds.get(
                        "result_adaptation", 0
                    ) * 1000 / total_tasks
                ),

                "counters": counters,

                "stage_seconds": stage_seconds,

                "failed_count": 0,

                "consistent": True,
            })

    return summaries


# ==========================================
# Cross-mode comparison
# ==========================================

def compare_execution_modes(summary):

    lookup = {

        (
            row["execution"],
            row["result_mode"],
            row["batch_size"],
        ): row

        for row in summary
    }

    comparisons = []

    for row in summary:

        if row["execution"] != "multithreading":

            continue

        reference = lookup[(

            "multiprocessing",

            row["result_mode"],

            row["batch_size"],
        )]

        process_rss = reference[
            "peak_rss_mb"
        ]

        thread_rss = row[
            "peak_rss_mb"
        ]

        comparisons.append({

            "result_mode":
                row["result_mode"],

            "batch_size":
                row["batch_size"],

            "process_mean_seconds":
                reference["mean_seconds"],

            "thread_mean_seconds":
                row["mean_seconds"],

            "process_throughput":
                reference[
                    "throughput_per_hour"
                ],

            "thread_throughput":
                row["throughput_per_hour"],

            "thread_speedup": (
                reference["mean_seconds"]
                / row["mean_seconds"]
            ),

            "process_peak_rss_mb":
                process_rss,

            "thread_peak_rss_mb":
                thread_rss,

            "memory_reduction_percent": (
                (
                    process_rss - thread_rss
                ) / process_rss * 100

                if process_rss
                and thread_rss is not None
                else None
            ),
        })

    return comparisons


# ==========================================
# Full benchmark
# ==========================================

def run_benchmark(
    params,
    workers=8,
    repeats=10,
    batch_sizes=(1, 2, 4, 8, 16, 32),
    result_modes=("summary", "full"),
):

    if workers <= 0:

        raise ValueError("Invalid workers.")

    if repeats <= 0:

        raise ValueError("Invalid repeats.")

    batch_sizes = tuple(
        sorted(set(batch_sizes))
    )

    if not batch_sizes or any(
        size <= 0 for size in batch_sizes
    ):

        raise ValueError("Invalid batch sizes.")

    params = dict(params)

    params["backend"] = "numba"
    params["verify_signals"] = False

    suite_start = time.perf_counter()

    load_start = time.perf_counter()

    frame = load_market_data(params)

    load_seconds = (
        time.perf_counter()
        - load_start
    )

    print(
        f"[Market] "
        f"{resolve_instrument_id(params)} | "
        f"{len(frame)} bars | "
        f"{load_seconds:.6f}s",
        flush=True,
    )

    sessions = []
    references = []

    for mode_index, result_mode in enumerate(
        result_modes
    ):

        round_params = dict(params)

        round_params["result_mode"] = (
            result_mode
        )

        settings = create_settings(
            round_params
        )

        tasks = create_tasks(
            round_params,
            settings,
        )

        if not tasks:

            raise ValueError("No tasks.")

        print(
            f"\n[Reference] "
            f"{result_mode.upper()} | "
            f"{len(tasks)} tasks",
            flush=True,
        )

        reference_start = time.perf_counter()

        reference = create_reference(
            frame,
            tasks,
        )

        references.append({

            "result_mode": result_mode,

            "task_count": len(reference),

            "seconds": (
                time.perf_counter()
                - reference_start
            ),
        })

        # Alternate execution order between
        # output modes.

        order = (

            EXECUTION_MODES

            if mode_index % 2 == 0

            else EXECUTION_MODES[::-1]
        )

        for execution in order:

            print(
                f"\n[Session] "
                f"{execution} | "
                f"{result_mode.upper()}",
                flush=True,
            )

            session = run_session(
                frame=frame,
                tasks=tasks,
                reference=reference,
                execution=execution,
                workers=workers,
                repeats=repeats,
                batch_sizes=batch_sizes,
            )

            sessions.append(session)

        del reference

    summary = summarize(sessions)

    comparison = compare_execution_modes(
        summary
    )

    return {

        "version": __version__,

        "test_name":
            "multithreading_comparison",

        "backend": "numba",

        "workers": workers,

        "logical_cpu_count":
            os.cpu_count(),

        "market_bars": len(frame),

        "instrument":
            resolve_instrument_id(params),

        "tasks_per_round":
            len(params["parameter_sets"]),

        "repeats": repeats,

        "batch_sizes": list(batch_sizes),

        "result_modes": list(result_modes),

        "execution_modes":
            list(EXECUTION_MODES),

        "load_seconds": load_seconds,

        "reference_reports": references,

        "sessions": sessions,

        "summary": summary,

        "comparison": comparison,

        "suite_seconds": (
            time.perf_counter()
            - suite_start
        ),

        "consistent": True,
    }


# ==========================================
# Export
# ==========================================

def export_report(directory, report):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = (
        directory
        / "benchmark_multithreading.json"
    )

    json_path.write_text(

        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            default=str,
        ),

        encoding="utf-8",
    )

    pd.DataFrame(
        report["summary"]
    ).to_csv(

        directory
        / "benchmark_summary_multithreading.csv",

        index=False,

        encoding="utf-8-sig",
    )

    pd.DataFrame(
        report["comparison"]
    ).to_csv(

        directory
        / "benchmark_comparison_multithreading.csv",

        index=False,

        encoding="utf-8-sig",
    )

    round_rows = []
    stage_rows = []

    for session in report["sessions"]:

        for row in session["records"]:

            profiling = row[
                "profiling_report"
            ]

            round_rows.append({

                **{
                    key: value
                    for key, value in row.items()
                    if key != "profiling_report"
                },

                **profiling["counters"],
            })

            for stage in profiling["stages"]:

                stage_rows.append({

                    "execution":
                        row["execution"],

                    "result_mode":
                        row["result_mode"],

                    "batch_size":
                        row["batch_size"],

                    "repeat":
                        row["repeat"],

                    **stage,
                })

    pd.DataFrame(round_rows).to_csv(

        directory
        / "benchmark_rounds_multithreading.csv",

        index=False,

        encoding="utf-8-sig",
    )

    pd.DataFrame(stage_rows).to_csv(

        directory
        / "benchmark_stages_multithreading.csv",

        index=False,

        encoding="utf-8-sig",
    )

    return json_path


# ==========================================
# CLI
# ==========================================

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--environment",
        required=True,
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
        "--result-mode",
        choices=("summary", "full", "both"),
        default="both",
    )

    parser.add_argument(
        "--output",
        default="benchmark_results",
    )

    args = parser.parse_args()

    params = load_environment(
        args.environment
    )

    result_modes = (

        ("summary", "full")

        if args.result_mode == "both"

        else (args.result_mode,)
    )

    report = run_benchmark(

        params=params,

        workers=args.workers,

        repeats=args.repeats,

        batch_sizes=args.batch_sizes,

        result_modes=result_modes,
    )

    path = export_report(
        args.output,
        report,
    )

    print(
        "\n===== Execution Mode Comparison =====",
        flush=True,
    )

    print(

        pd.DataFrame(
            report["comparison"]
        ).to_string(index=False),

        flush=True,
    )

    print(
        f"\nReport: {path.resolve()}",
        flush=True,
    )

    print(
        "\nALL BENCHMARKS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
