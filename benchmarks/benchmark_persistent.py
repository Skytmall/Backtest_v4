
"""Persistent worker benchmark for Backtest_v4."""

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
    resolve_instrument_id,
    compare_results,
    run_single_benchmark,
    ResourceMonitor,
)

from backend.backtest.backtest_environment import (
    load_environment,
)

from backend.backtest.backtest_profiler import (
    aggregate_profiles,
)

from backend.backtest.backtest_task import (
    initialize_persistent_backtest_worker,
    warmup_backtest_worker,
    run_profiled_initialized_backtest_task,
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


# ==========================================
# Settings
# ==========================================

def create_settings(params):

    return {
        "initial_cash":
            params["initial_cash"],

        "commission_rate":
            params["commission_rate"],

        "sell_tax_rate":
            params["sell_tax_rate"],

        "backend": params.get("backend", "numpy"),

        "allow_backend_fallback": False,

        "verify_signals": False,

        "result_mode":
            params.get(
                "result_mode",
                "summary",
            ),
    }


def create_tasks(params, settings):

    instrument = resolve_instrument_id(
        params
    )

    return [

        (
            instrument,
            params["strategy_key"],
            parameters,
            settings,
        )

        for parameters
        in params["parameter_sets"]
    ]


# ==========================================
# Result validation
# ==========================================

def validate_task_results(results):

    for parameters, result, error in results:

        if error is not None or result is None:

            raise RuntimeError(
                f"Backtest failed: "
                f"{parameters!r}: {error}"
            )


# ==========================================
# Worker warmup
# ==========================================

def warmup_workers(
    engine,
    tasks,
    workers,
    reference,
):

    print(
        f"[Warmup] Preparing "
        f"{workers} workers...",
        flush=True,
    )

    start_ns = time.perf_counter_ns()

    warmup_tasks = [
        tasks[0]
        for _ in range(workers)
    ]

    results = engine.execute_tasks(
        warmup_backtest_worker,
        warmup_tasks,
        batch_size=1,
    )["results"]

    finished_ns = time.perf_counter_ns()

    if len(results) != workers:

        raise RuntimeError(
            "Warmup result count mismatch."
        )

    pids = sorted({
        item["pid"]
        for item in results
    })

    if len(pids) != workers:

        raise RuntimeError(
            f"Expected {workers} unique workers, "
            f"received {len(pids)}."
        )

    profiles = []

    for item in results:

        compare_results(
            [reference[0]],
            [item["result"]],
        )

        profiles.append(
            item["profiling_report"]
        )

    report = aggregate_profiles(
        profiles
    )

    if tasks[0][3]["backend"] == "numba":

        if report["counters"].get(
            "jit_first_calls", 0
        ) != workers:

            raise RuntimeError(
                "Not all workers completed "
                "their first JIT execution."
            )

        for profile in profiles:

            if profile["counters"].get(
                "jit_first_calls", 0
            ) != 1:

                raise RuntimeError(
                    "Invalid per-worker JIT warmup."
                )

    report.update({

        "worker_pids": pids,

        "wall_seconds": (
            finished_ns - start_ns
        ) / 1e9,

        "first_worker_ready_seconds": (
            min(
                item["ready_at_ns"]
                for item in results
            )
            - start_ns
        ) / 1e9,

        "last_worker_ready_seconds": (
            max(
                item["ready_at_ns"]
                for item in results
            )
            - start_ns
        ) / 1e9,

        "consistent": True,

    })

    print(
        f"[Warmup] All {workers} workers ready. "
        f"{report['wall_seconds']:.6f}s",
        flush=True,
    )

    return report


# ==========================================
# Warm benchmark round
# ==========================================

def run_warm_round(
    engine,
    tasks,
    workers,
    repeat,
    reference,
    warmed_pids,
    batch_size=1,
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

        finished_ns = time.perf_counter_ns()

        monitor.stop()

    elapsed = (
        finished_ns - start_ns
    ) / 1e9

    results = [
        row
        for row, _ in payload
    ]

    profiles = [
        profile
        for _, profile in payload
    ]

    validate_task_results(results)

    verification_start = (
        time.perf_counter()
    )

    compare_results(
        reference,
        results,
    )

    verification_seconds = (
        time.perf_counter()
        - verification_start
    )

    report = aggregate_profiles(
        profiles
    )

    pids = sorted({
        item["pid"]
        for item in profiles
    })

    if not set(pids).issubset(
        warmed_pids
    ):

        raise RuntimeError(
            "Unexpected worker PID detected."
        )

    counters = report["counters"]

    if counters.get(
        "jit_first_calls", 0
    ) != 0:

        raise RuntimeError(
            "Unexpected first JIT execution "
            "after warmup."
        )

    if counters.get(
        "market_cache_miss", 0
    ) != 0:

        raise RuntimeError(
            "Market cache miss after warmup."
        )

    if counters.get(
        "market_cache_hit", 0
    ) != len(tasks):

        raise RuntimeError(
            "Unexpected market cache hit count."
        )

    if counters.get(
        "initialized_workers", 0
    ) != 0:

        raise RuntimeError(
            "Worker initialized again "
            "after warmup."
        )

    first_task_ns = min(
        item["task_started_ns"]
        for item in profiles
    )

    last_task_ns = max(
        item["task_finished_ns"]
        for item in profiles
    )

    report.update({

        "wall_seconds": elapsed,

        "worker_pids": pids,

        "time_to_first_task_seconds": (
            first_task_ns - start_ns
        ) / 1e9,

        "worker_active_span_seconds": (
            last_task_ns - first_task_ns
        ) / 1e9,

        "last_task_to_results_seconds": (
            finished_ns - last_task_ns
        ) / 1e9,

        "worker_task_occupancy": (
            report["total_task_seconds"]
            / (workers * elapsed)
        ),

    })

    record = {

        "repeat": repeat,

        "batch_size": execution_result["batch_size"],

        "batch_count": execution_result["batch_count"],

        "backend": tasks[0][3]["backend"],

        "result_mode":
            tasks[0][3]["result_mode"],

        "workers": workers,

        "active_workers": len(pids),

        "task_count": len(tasks),

        "success_count": len(results),

        "failed_count": 0,

        "seconds": elapsed,

        "throughput_per_hour": (
            len(tasks) * 3600 / elapsed
        ),

        "consistent": True,

        "verification_seconds":
            verification_seconds,

        "profiling_report": report,

        **monitor.report(),

    }

    print(
        f"[Warm {repeat}] "
        f"Batch={batch_size} | "
        f"{len(results)} tasks | "
        f"{elapsed:.6f}s | "
        f"{record['throughput_per_hour']:,.0f}/hour | "
        f"{len(pids)} active workers",
        flush=True,
    )

    return record


# ==========================================
# Persistent benchmark
# ==========================================

def run_persistent_benchmark(
    params,
    workers=8,
    repeats=3,
):

    if not 1 <= workers <= 61:

        raise ValueError(
            "Invalid worker count."
        )

    if repeats < 1:

        raise ValueError(
            "Invalid repeat count."
        )

    if not params["parameter_sets"]:

        raise ValueError(
            "No parameter sets."
        )

    params = dict(params)

    params.setdefault("backend", "numpy")

    if params["backend"] not in (
        "numpy",
        "numba",
    ):
        raise ValueError(
            "Unsupported persistent backend."
        )

    params["profiling"] = True

    params["verify_signals"] = False

    params.setdefault(
        "result_mode",
        "summary",
    )

    settings = create_settings(
        params
    )

    tasks = create_tasks(
        params,
        settings,
    )

    suite_start = time.perf_counter()

    # ======================================
    # Load fixed market data
    # ======================================

    load_start = time.perf_counter()

    frame = load_market_data(
        params
    )

    load_seconds = (
        time.perf_counter()
        - load_start
    )

    print(
        f"[Market] {len(frame)} bars | "
        f"{load_seconds:.6f}s",
        flush=True,
    )

    # ======================================
    # Cold reference benchmark
    # ======================================

    print(
        "[Cold] Running reference batch...",
        flush=True,
    )

    cold_record, reference = (
        run_single_benchmark(
            params=params,
            frame=frame,
            mode="multiprocessing",
            workers=workers,
            monitor_resources=True,
        )
    )

    validate_task_results(
        reference
    )

    cold_record["benchmark_type"] = (
        "cold"
    )

    print(
        f"[Cold] "
        f"{cold_record['seconds']:.6f}s",
        flush=True,
    )

    # ======================================
    # Persistent engine
    # ======================================

    profile = ComputingProfile(
        backend=ComputingBackend(
            settings["backend"]
        ),
        execution=ExecutionMode.MULTIPROCESSING,
        max_workers=workers,
    )

    context = multiprocessing.get_context(
        "spawn"
    )

    barrier = context.Barrier(
        workers
    )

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

        engine_start_seconds = (
            time.perf_counter()
            - session_start
        )

        warmup_report = warmup_workers(
            engine=engine,
            tasks=tasks,
            workers=workers,
            reference=reference,
        )

        warmed_pids = set(
            warmup_report["worker_pids"]
        )

        sustained_start = (
            time.perf_counter()
        )

        for repeat in range(
            1, repeats + 1
        ):

            record = run_warm_round(
                engine=engine,
                tasks=tasks,
                workers=workers,
                repeat=repeat,
                reference=reference,
                warmed_pids=warmed_pids,
            )

            records.append(
                record
            )

        sustained_seconds = (
            time.perf_counter()
            - sustained_start
        )

        shutdown_start = (
            time.perf_counter()
        )

    shutdown_seconds = (
        time.perf_counter()
        - shutdown_start
    )

    session_seconds = (
        time.perf_counter()
        - session_start
    )

    suite_seconds = (
        time.perf_counter()
        - suite_start
    )

    # ======================================
    # Benchmark summary
    # ======================================

    times = [
        record["seconds"]
        for record in records
    ]

    total_tasks = (
        len(tasks) * repeats
    )

    total_execution_seconds = sum(
        times
    )

    median_seconds = (
        statistics.median(times)
    )

    jit_first_stage = next(
        (
            stage
            for stage in warmup_report["stages"]
            if stage["stage"] == "jit_first_call"
        ),
        None,
    )

    summary = {

        "backend": settings["backend"],

        "jit_first_call_count": (
            jit_first_stage["calls"]
            if jit_first_stage else 0
        ),

        "jit_first_call_total_seconds": (
            jit_first_stage["total_seconds"]
            if jit_first_stage else None
        ),

        "jit_first_call_mean_seconds": (
            jit_first_stage["mean_seconds"]
            if jit_first_stage else None
        ),

        "jit_first_call_max_seconds": (
            jit_first_stage["max_seconds"]
            if jit_first_stage else None
        ),

        "result_mode":
            settings["result_mode"],

        "workers": workers,

        "market_bars": len(frame),

        "tasks_per_round": len(tasks),

        "repeats": repeats,

        "total_tasks": total_tasks,

        "warmup_tasks": workers,

        "load_seconds": load_seconds,

        "cold_seconds":
            cold_record["seconds"],

        "engine_start_seconds":
            engine_start_seconds,

        "warmup_seconds":
            warmup_report["wall_seconds"],

        "warm_mean_seconds":
            statistics.mean(times),

        "warm_median_seconds":
            median_seconds,

        "warm_min_seconds":
            min(times),

        "warm_max_seconds":
            max(times),

        "warm_std_seconds": (
            statistics.stdev(times)
            if len(times) > 1
            else None
        ),

        "warm_total_execution_seconds":
            total_execution_seconds,

        "warm_throughput_per_hour": (
            total_tasks * 3600
            / total_execution_seconds
        ),

        "sustained_seconds":
            sustained_seconds,

        "sustained_throughput_per_hour": (
            total_tasks * 3600
            / sustained_seconds
        ),

        "shutdown_seconds":
            shutdown_seconds,

        "session_seconds":
            session_seconds,

        "session_throughput_per_hour": (
            total_tasks * 3600
            / session_seconds
        ),

        "suite_seconds":
            suite_seconds,

        "cold_to_warm_speedup": (
            cold_record["seconds"]
            / median_seconds
        ),

        "mean_worker_task_occupancy": (
            sum(
                row["profiling_report"][
                    "total_task_seconds"
                ]
                for row in records
            )
            / (
                workers
                * total_execution_seconds
            )
        ),

        "consistent": True,

    }

    return {

        "summary": summary,

        "cold": cold_record,

        "warmup": warmup_report,

        "warm_rounds": records,

    }


# ==========================================
# Report export
# ==========================================

def export_persistent_report(
    directory,
    report,
):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = (
        directory
        / "persistent_benchmark.json"
    )

    json_path.write_text(

        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        ),

        encoding="utf-8",

    )

    pd.DataFrame(
        [report["summary"]]
    ).to_csv(

        directory
        / "persistent_summary.csv",

        index=False,

        encoding="utf-8-sig",

    )

    round_rows = []

    stage_rows = []

    worker_rows = []

    for record in report["warm_rounds"]:

        profiling = record[
            "profiling_report"
        ]

        round_rows.append({

            **{
                key: value

                for key, value
                in record.items()

                if key != "profiling_report"
            },

            "worker_task_occupancy":
                profiling[
                    "worker_task_occupancy"
                ],

            **profiling["counters"],

        })

        for stage in profiling["stages"]:

            stage_rows.append({

                "repeat":
                    record["repeat"],

                **stage,

            })

        for worker in profiling["workers"]:

            worker_rows.append({

                "repeat":
                    record["repeat"],

                **worker,

            })

    for filename, rows in (

        (
            "persistent_rounds.csv",
            round_rows,
        ),

        (
            "persistent_stages.csv",
            stage_rows,
        ),

        (
            "persistent_workers.csv",
            worker_rows,
        ),

    ):

        pd.DataFrame(rows).to_csv(

            directory / filename,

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
        default=3,
    )

    parser.add_argument(
        "--result-mode",
        choices=("full", "summary"),
        default="summary",
    )

    parser.add_argument(
        "--output",
        default="benchmark_results",
    )

    parser.add_argument(
        "--backend",
        choices=("numpy", "numba"),
        default="numpy",
    )

    args = parser.parse_args()

    params = load_environment(
        args.environment
    )

    params["backend"] = args.backend

    params["result_mode"] = (
        args.result_mode
    )

    report = run_persistent_benchmark(

        params=params,

        workers=args.workers,

        repeats=args.repeats,

    )

    path = export_persistent_report(

        args.output,

        report,

    )

    print(
        "\n===== Persistent Benchmark ====="
    )

    for key, value in (
        report["summary"].items()
    ):

        if isinstance(value, float):

            print(
                f"{key}: {value:.6f}"
            )

        else:

            print(
                f"{key}: {value}"
            )

    print(
        f"\nReport: {path.resolve()}"
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
