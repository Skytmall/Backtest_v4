"""B5-3.4 R01 local performance regression."""

from __future__ import annotations

import gc
import json
import multiprocessing
import statistics
import time

from pathlib import Path

import pandas as pd

import benchmarks.benchmark_numerical_full_result as bench


ROOT = Path(__file__).resolve().parents[1]

ENVIRONMENT = (
    ROOT
    / "workspace"
    / "environments"
    / "MA_test_env.json"
)

WORKERS = (8, 12, 16)

VARIANTS = (
    "summary",
    "numerical_full",
)

BATCH_SIZES = (8,)

REPEATS = 3

EXPECTED_BARS = 2429
EXPECTED_TASKS = 121

OUTPUT = ROOT / "B5-3_R01_6_1_performance.json"

SUMMARY_OUTPUT = (
    ROOT / "B5-3_R01_6_1_summary.csv"
)


def validate(sessions, execution_modes):

    records = [
        row
        for session in sessions
        for row in session["records"]
    ]

    expected_configurations = {
        (workers, variant, execution, batch_size)
        for workers in WORKERS
        for variant in VARIANTS
        for execution in execution_modes
        for batch_size in BATCH_SIZES
    }

    configurations = {}

    for row in records:

        key = (
            row["workers"],
            row["variant"],
            row["execution"],
            row["batch_size"],
        )

        configurations.setdefault(
            key, []
        ).append(row["repeat"])

    assert (
        set(configurations)
        == expected_configurations
    ), "Configuration mismatch"

    for repeats in configurations.values():

        assert sorted(repeats) == list(
            range(1, REPEATS + 1)
        ), "Repeat mismatch"

    expected_rounds = (
        len(expected_configurations)
        * REPEATS
    )

    expected_tasks = (
        expected_rounds * EXPECTED_TASKS
    )

    actual_tasks = sum(
        row["task_count"]
        for row in records
    )

    zero_copy_tasks = sum(
        row["zero_copy_tasks"]
        for row in records
    )

    history_fallbacks = sum(
        row["history_copy_fallback_tasks"]
        for row in records
    )

    numerical_records = [
        row
        for row in records
        if row["variant"] == "numerical_full"
    ]

    numerical_tasks = sum(
        row["task_count"]
        for row in numerical_records
    )

    numerical_created = sum(
        row["profiling_report"]["counters"].get(
            "numerical_full_result_created",
            0,
        )
        for row in records
    )

    materializations = 0
    cache_misses = 0
    factor_calculated = 0

    for row in records:

        counters = row[
            "profiling_report"
        ]["counters"]

        cache_misses += counters.get(
            "factor_cache_miss", 0
        )

        factor_calculated += counters.get(
            "factor_calculated", 0
        )

        for name in bench.DETAIL_PROPERTIES:

            key = (
                "full_result_equity_materialized"
                if name == "equity_curve"
                else f"full_result_{name}_materialized"
            )

            materializations += counters.get(
                key, 0
            )

    failed_count = sum(
        row["failed_count"]
        for row in records
    )

    assert len(records) == expected_rounds
    assert actual_tasks == expected_tasks

    assert all(
        row["task_count"] == EXPECTED_TASKS
        for row in records
    )

    assert zero_copy_tasks == expected_tasks
    assert history_fallbacks == 0

    assert numerical_created == numerical_tasks
    assert materializations == 0
    assert failed_count == 0

    warm_cache_complete = (
        cache_misses == 0
        and factor_calculated == 0
    )
    if not warm_cache_complete:
        print(
            f"CACHE NOTICE: "
            f"misses={cache_misses}, "
            f"calculated={factor_calculated}",
            flush=True,
        )

    assert all(
        row["consistent"]
        and row["zero_copy_verified"]
        and row["worker_lazy_verified"]

        for row in records
    )

    assert all(
        row["cold_result_verified"]
        for row in numerical_records
    )

    return {
        "configuration_count":
            len(configurations),

        "expected_rounds":
            expected_rounds,

        "actual_rounds":
            len(records),

        "expected_tasks":
            expected_tasks,

        "actual_tasks":
            actual_tasks,

        "failed_count":
            failed_count,

        "zero_copy_tasks":
            zero_copy_tasks,

        "zero_copy_rate_percent":
            zero_copy_tasks / actual_tasks * 100,

        "history_copy_fallback_tasks":
            history_fallbacks,

        "numerical_full_tasks":
            numerical_tasks,

        "numerical_full_results_created":
            numerical_created,

        "cold_numerical_results_verified":
            numerical_tasks,

        "formal_worker_materializations":
            materializations,

        "factor_cache_misses":
            cache_misses,

        "factor_calculated":
            factor_calculated,

        "warm_cache_complete":
            warm_cache_complete,

        "cache_review_required":
            not warm_cache_complete,

        "correctness_verified": True,

        "all_verified":
            warm_cache_complete,
    }


def main():

    for path in (OUTPUT, SUMMARY_OUTPUT):

        if path.exists():
            raise FileExistsError(
                f"Refusing to overwrite: {path}"
            )

    started = time.perf_counter()

    params = bench.load_environment(
        ENVIRONMENT
    )

    params = dict(params)

    params["backend"] = "numba"
    params["verify_signals"] = False

    assert params["strategy_key"] == "ma"

    assert (
        len(params["parameter_sets"])
        == EXPECTED_TASKS
    )

    instrument = (
        bench.common.resolve_instrument_id(
            params
        )
    )

    assert instrument == "TWSE:2330"

    frame = bench.common.load_market_data(
        params
    )

    assert len(frame) == EXPECTED_BARS

    print(f"Instrument: {instrument}")
    print(f"Market bars: {len(frame)}")
    print(f"Parameter sets: {EXPECTED_TASKS}")
    print(f"Workers: {WORKERS}")
    print(f"Batch sizes: {BATCH_SIZES}")
    print(f"Repeats: {REPEATS}")

    baseline = bench.baseline

    execution_modes = tuple(
        baseline.EXECUTION_MODES
    )

    assert len(execution_modes) == 2

    references = {}

    print("\n===== Reference results =====")

    for variant in (
        "summary",
        "legacy_full",
    ):

        tasks = bench.build_tasks(
            params,
            variant,
        )

        assert len(tasks) == EXPECTED_TASKS

        reference = baseline.create_reference(
            frame,
            tasks,
        )

        bench.verify_types(
            reference,
            variant,
        )

        references[variant] = reference

        print(
            f"Reference {variant}: "
            f"{len(reference)}/121 PASS",
            flush=True,
        )

    original_warmup = baseline.warmup
    original_run_round = baseline.run_round

    original_compare = (
        baseline.compare_results
    )

    original_monitor = (
        baseline.ResourceMonitor
    )

    sessions = []

    baseline.warmup = bench.warmup

    checkpoint = ROOT / (
        "B5-3_R01_6_1_rounds.jsonl"
    )

    if checkpoint.exists():
        raise FileExistsError(checkpoint)

    def checkpoint_run_round(*args, **kwargs):

        record = bench.run_round(
            *args, **kwargs
        )

        with checkpoint.open(
            "a", encoding="utf-8"
        ) as handle:

            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    default=str,
                ) + "\n"
            )

        return record

    baseline.run_round = checkpoint_run_round

    baseline.ResourceMonitor = (
        bench.ExtendedResourceMonitor
    )

    try:

        for workers in WORKERS:

            for variant in VARIANTS:

                tasks = bench.build_tasks(
                    params,
                    variant,
                )

                reference = references[
                    "legacy_full"
                    if variant == "numerical_full"
                    else "summary"
                ]

                baseline.compare_results = (
                    bench.create_verifier(
                        variant,
                        references["summary"],
                    )
                )

                for execution in execution_modes:

                    gc.collect()

                    print(
                        f"\n===== SESSION =====\n"
                        f"Workers={workers} | "
                        f"Variant={variant} | "
                        f"Execution={execution}",
                        flush=True,
                    )

                    session = baseline.run_session(
                        frame=frame,
                        tasks=tasks,
                        reference=reference,
                        execution=execution,
                        workers=workers,
                        repeats=REPEATS,
                        batch_sizes=BATCH_SIZES,
                    )

                    session["variant"] = variant

                    session["legacy_full_result"] = (
                        False
                    )

                    formal_tasks = sum(
                        row["task_count"]
                        for row in session["records"]
                    )

                    session[
                        "formal_task_count"
                    ] = formal_tasks

                    session[
                        "session_throughput_per_hour"
                    ] = (
                        formal_tasks * 3600
                        / session["session_seconds"]
                    )

                    session[
                        "benchmark_window_throughput_per_hour"
                    ] = (
                        formal_tasks * 3600
                        / session["benchmark_seconds"]
                    )

                    sessions.append(session)

                    print(
                        "SESSION PASS",
                        flush=True,
                    )

    finally:

        baseline.warmup = original_warmup

        baseline.run_round = (
            original_run_round
        )

        baseline.compare_results = (
            original_compare
        )

        baseline.ResourceMonitor = (
            original_monitor
        )

    summary = bench.summarize_sessions(
        sessions
    )

    validation_error = None

    try:

        validation = validate(
            sessions,
            execution_modes,
        )

    except AssertionError as exc:

        import traceback

        validation_error = (
            traceback.format_exc()
        )

        validation = {
            "all_verified": False,
            "correctness_verified": False,
            "validation_error":
                validation_error,
        }

        print(
            validation_error,
            flush=True,
        )

    report = {
        "stage": "B5-3.4",
        "issue": "R01",
        "phase": "local_performance_regression",

        "benchmark_source":
            "benchmark_numerical_full_result",

        "benchmark_version":
            bench.__version__,

        "instrument": instrument,

        "market_bars": len(frame),

        "workers": list(WORKERS),

        "execution_modes":
            list(execution_modes),

        "variants": list(VARIANTS),

        "batch_sizes":
            list(BATCH_SIZES),

        "repeats": REPEATS,

        "tasks_per_round":
            EXPECTED_TASKS,

        "initial_cash":
            params["initial_cash"],

        "commission_rate":
            params["commission_rate"],

        "sell_tax_rate":
            params["sell_tax_rate"],

        "validation": validation,

        "sessions": sessions,

        "summary": summary,

        "elapsed_seconds": (
            time.perf_counter() - started
        ),

        "all_verified":
            validation["all_verified"],

        "correctness_verified":
            validation.get(
                "correctness_verified",
                False,
            ),

        "validation_error":
            validation_error,
    }

    with OUTPUT.open(
        "x",
        encoding="utf-8",
    ) as handle:

        json.dump(
            report,
            handle,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    pd.DataFrame(summary).to_csv(
        SUMMARY_OUTPUT,
        index=False,
        encoding="utf-8-sig",
        mode="x",
    )

    print("\n===== VALIDATION =====")

    print(
        json.dumps(
            validation,
            indent=2,
        )
    )

    columns = [
        "workers",
        "variant",
        "execution",
        "batch_size",
        "mean_seconds",
        "cv_percent",
        "throughput_per_hour",
        "kernel_ms_per_task",
        "zero_copy_rate_percent",
    ]

    print("\n===== PERFORMANCE =====")

    print(
        pd.DataFrame(summary)[columns]
        .to_string(index=False)
    )

    print("\n===== BEST CONFIGURATION =====")

    for variant in VARIANTS:

        rows = [
            row for row in summary
            if row["variant"] == variant
        ]

        best = max(
            rows,
            key=lambda row:
                row["throughput_per_hour"],
        )

        print(
            f"{variant} | "
            f"Workers={best['workers']} | "
            f"Execution={best['execution']} | "
            f"Batch={best['batch_size']} | "
            f"{best['throughput_per_hour']:,.0f}/hour"
        )

    print(f"\nJSON: {OUTPUT}")
    print(f"CSV: {SUMMARY_OUTPUT}")

    if validation_error:

        print(
            "CORRECTNESS VALIDATION FAILED",
            flush=True,
        )

        return 1

    if validation.get(
        "cache_review_required", False
    ):

        print(
            "CORRECTNESS PASSED; "
            "CACHE REVIEW REQUIRED",
            flush=True,
        )

        return 2

    print(
        "ALL LOCAL PERFORMANCE TESTS PASSED",
        flush=True,
    )

    return 0


if __name__ == "__main__":

    multiprocessing.freeze_support()

    raise SystemExit(main())

