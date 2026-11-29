
"""Zero-copy performance benchmark for Backtest_v4."""

from __future__ import annotations

import argparse
import json
import multiprocessing

from pathlib import Path

import pandas as pd

import benchmarks.benchmark_multithreading as baseline

from backend.backtest.backtest_environment import (
    load_environment,
)


__version__ = "1.0.0"

TEST_NAME = "zero_copy"

EXPECTED_MARKET_BARS = 2429
EXPECTED_TASKS = 121


# ==========================================
# Original benchmark interfaces
# ==========================================

_original_warmup = baseline.warmup
_original_run_round = baseline.run_round


# ==========================================
# Zero-copy validation
# ==========================================

def validate_zero_copy(
    report,
    expected_tasks,
    require_warm=False,
):

    counters = report["counters"]

    required_counters = {
        "history_zero_copy_used": expected_tasks,
        "history_copy_fallback": 0,
        "prepared_market_reuse": expected_tasks,
        "factor_strategy_used": expected_tasks,
        "factor_field_view_created": expected_tasks,
    }

    for name, expected in required_counters.items():

        actual = counters.get(name, 0)

        if actual != expected:

            raise AssertionError(
                f"{name}: "
                f"expected={expected}, "
                f"actual={actual}"
            )

    stages = report["stages"]

    stage_names = {

        stage if isinstance(stage, str)
        else stage["stage"]

        for stage in stages
    }

    forbidden_stages = {
        "prepared_history_copy",
        "history_lock_wait",
    }

    unexpected = (
        forbidden_stages & stage_names
    )

    if unexpected:

        raise AssertionError(
            f"Unexpected history copy stages: "
            f"{sorted(unexpected)}"
        )

    required_stages = {
        "factor_field_access",
        "zero_copy_signal_generation",
    }

    missing = (
        required_stages - stage_names
    )

    if missing:

        raise AssertionError(
            f"Missing zero-copy stages: "
            f"{sorted(missing)}"
        )

    if require_warm:

        misses = counters.get(
            "factor_cache_miss", 0
        )

        calculated = counters.get(
            "factor_calculated", 0
        )

        if misses or calculated:

            print(
                "[Cache Notice] "
                f"Misses={misses} | "
                f"Calculated={calculated}",
                flush=True,
            )

    return True


# ==========================================
# Warmup validation
# ==========================================

def warmup(
    engine,
    tasks,
    reference,
    workers,
    execution,
):

    report = _original_warmup(
        engine,
        tasks,
        reference,
        workers,
        execution,
    )

    validate_zero_copy(
        report,
        expected_tasks=workers,
        require_warm=False,
    )

    report["zero_copy_verified"] = True

    return report


# ==========================================
# Timed round validation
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

    record = _original_run_round(
        engine=engine,
        tasks=tasks,
        reference=reference,
        execution=execution,
        workers=workers,
        warmed_workers=warmed_workers,
        batch_size=batch_size,
        repeat=repeat,
        require_warm=require_warm,
    )

    report = record["profiling_report"]

    validate_zero_copy(
        report,
        expected_tasks=len(tasks),
        require_warm=require_warm,
    )

    counters = report["counters"]

    record.update({

        "zero_copy_verified": True,

        "zero_copy_tasks": counters.get(
            "history_zero_copy_used", 0
        ),

        "history_copy_fallback_tasks": (
            counters.get(
                "history_copy_fallback", 0
            )
        ),

        "zero_copy_rate": (
            counters.get(
                "history_zero_copy_used", 0
            ) / len(tasks)
        ),

        "warm_cache_complete": (
            counters.get(
                "factor_cache_miss", 0
            ) == 0
            and counters.get(
                "factor_calculated", 0
            ) == 0
        ),
    })

    return record


# ==========================================
# Summary extension
# ==========================================

def extend_summary(report):

    for row in report["summary"]:

        counters = row["counters"]

        stages = row["stage_seconds"]

        tasks = row["total_tasks"]

        zero_copy = counters.get(
            "history_zero_copy_used", 0
        )

        fallback = counters.get(
            "history_copy_fallback", 0
        )

        row.update({

            "zero_copy_tasks": zero_copy,

            "history_copy_fallback_tasks": fallback,

            "zero_copy_rate_percent": (
                zero_copy / tasks * 100
            ),

            "warm_cache_complete": (
                counters.get(
                    "factor_cache_miss", 0
                ) == 0
                and counters.get(
                    "factor_calculated", 0
                ) == 0
            ),

            "factor_field_access_ms_per_task": (
                stages.get(
                    "factor_field_access", 0.0
                ) * 1000 / tasks
            ),

            "zero_copy_signal_ms_per_task": (
                stages.get(
                    "zero_copy_signal_generation",
                    0.0,
                ) * 1000 / tasks
            ),

            "history_copy_ms_per_task": (
                stages.get(
                    "prepared_history_copy", 0.0
                ) * 1000 / tasks
            ),

            "zero_copy_verified": (
                zero_copy == tasks
                and fallback == 0
            ),
        })


# ==========================================
# Benchmark coverage validation
# ==========================================

def validate_benchmark(report):

    records = [

        row

        for session in report["sessions"]

        for row in session["records"]
    ]

    expected_rounds = (
        len(report["execution_modes"])
        * len(report["result_modes"])
        * len(report["batch_sizes"])
        * report["repeats"]
    )

    expected_tasks = (
        expected_rounds
        * report["tasks_per_round"]
    )

    actual_tasks = sum(
        row["task_count"]
        for row in records
    )

    zero_copy_tasks = sum(
        row["zero_copy_tasks"]
        for row in records
    )

    fallback_tasks = sum(
        row["history_copy_fallback_tasks"]
        for row in records
    )

    assert len(records) == expected_rounds

    assert actual_tasks == expected_tasks

    assert zero_copy_tasks == expected_tasks

    assert fallback_tasks == 0

    assert all(
        row["zero_copy_verified"]
        for row in records
    )

    assert all(
        row["consistent"]
        for row in records
    )

    assert all(
        row["failed_count"] == 0
        for row in records
    )

    report["zero_copy_validation"] = {

        "expected_rounds": expected_rounds,

        "actual_rounds": len(records),

        "expected_tasks": expected_tasks,

        "actual_tasks": actual_tasks,

        "zero_copy_tasks": zero_copy_tasks,

        "history_copy_fallback_tasks": (
            fallback_tasks
        ),

        "zero_copy_rate_percent": (
            zero_copy_tasks
            / actual_tasks * 100
        ),

        "all_verified": True,
    }


# ==========================================
# Main benchmark
# ==========================================

def run_benchmark(
    params,
    workers=8,
    repeats=10,
    batch_sizes=(1, 2, 4, 8, 16, 32),
    result_modes=("summary", "full"),
):

    if len(params["parameter_sets"]) != (
        EXPECTED_TASKS
    ):

        raise ValueError(
            "Parameter count differs from "
            f"the baseline: {EXPECTED_TASKS}"
        )

    # Temporarily extend the original benchmark
    # without changing its source code.

    baseline.warmup = warmup
    baseline.run_round = run_round

    try:

        report = baseline.run_benchmark(
            params=params,
            workers=workers,
            repeats=repeats,
            batch_sizes=batch_sizes,
            result_modes=result_modes,
        )

    finally:

        baseline.warmup = _original_warmup
        baseline.run_round = _original_run_round

    if report["market_bars"] != (
        EXPECTED_MARKET_BARS
    ):

        raise AssertionError(
            "Market bar count differs from "
            f"the baseline: {EXPECTED_MARKET_BARS}"
        )

    report["benchmark_base_version"] = (
        report["version"]
    )

    report["version"] = __version__

    report["test_name"] = TEST_NAME

    extend_summary(report)

    validate_benchmark(report)

    return report


# ==========================================
# Independent report export
# ==========================================

def export_report(directory, report):

    directory = Path(directory)

    directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    json_path = (
        directory
        / "benchmark_multithreading_zero_copy.json"
    )

    summary_path = (
        directory
        / "benchmark_summary_multithreading_zero_copy.csv"
    )

    comparison_path = (
        directory
        / "benchmark_comparison_multithreading_zero_copy.csv"
    )

    rounds_path = (
        directory
        / "benchmark_rounds_multithreading_zero_copy.csv"
    )

    stages_path = (
        directory
        / "benchmark_stages_multithreading_zero_copy.csv"
    )

    output_paths = (
        json_path,
        summary_path,
        comparison_path,
        rounds_path,
        stages_path,
    )

    for path in output_paths:

        if path.exists():

            raise FileExistsError(
                f"Refusing to overwrite: {path}"
            )

    round_rows = []
    stage_rows = []

    for session in report["sessions"]:

        for row in session["records"]:

            profiling = row["profiling_report"]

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

    json_path.write_text(

        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
            default=str,
        ),

        encoding="utf-8",
    )

    for path, rows in (

        (summary_path, report["summary"]),

        (comparison_path, report["comparison"]),

        (rounds_path, round_rows),

        (stages_path, stage_rows),
    ):

        pd.DataFrame(rows).to_csv(
            path,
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
        "\n===== Zero-Copy Validation =====",
        flush=True,
    )

    print(
        json.dumps(
            report["zero_copy_validation"],
            indent=2,
        ),
        flush=True,
    )

    print(
        "\n===== Performance Summary =====",
        flush=True,
    )

    columns = [
        "execution",
        "result_mode",
        "batch_size",
        "mean_seconds",
        "throughput_per_hour",
        "mean_cpu_percent",
        "peak_rss_mb",
        "zero_copy_rate_percent",
        "history_lock_wait_ms_per_task",
        "factor_field_access_ms_per_task",
        "zero_copy_signal_ms_per_task",
        "result_adaptation_ms_per_task",
    ]

    print(

        pd.DataFrame(
            report["summary"]
        )[columns].to_string(index=False),

        flush=True,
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
        "\nALL ZERO-COPY BENCHMARKS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
