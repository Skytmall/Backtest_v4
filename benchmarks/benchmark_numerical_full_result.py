
"""B5-2 Numerical FULL performance benchmark."""

from __future__ import annotations

import argparse
import gc
import json
import multiprocessing
import os
import pickle
import statistics
import time

from pathlib import Path

import pandas as pd

import benchmarks.benchmark_multithreading as baseline
import benchmarks.benchmark_zero_copy as zero_copy
import benchmarks.benchmark_workers as common

from benchmarks.benchmark_persistent import (
    create_settings,
    create_tasks,
    validate_task_results,
)

from backend.backtest.backtest_environment import (
    load_environment,
)

from backend.backtest.backtest_runner import (
    BacktestResult,
    BacktestSummary,
)

from backend.backtest.numerical.numerical_full_result import (
    NumericalFullResult,
)


__version__ = "1.0.0"

TEST_NAME = "numerical_full_result"

EXPECTED_MARKET_BARS = 2429
EXPECTED_TASKS = 121

VARIANTS = (
    "summary",
    "legacy_full",
    "numerical_full",
)

DETAIL_PROPERTIES = (
    "orders",
    "fills",
    "rejections",
    "pending_orders",
    "equity_curve",
)

RESULT_TYPES = {
    "summary": BacktestSummary,
    "legacy_full": BacktestResult,
    "numerical_full": NumericalFullResult,
}

OUTPUT_FILES = {
    "json":
        "benchmark_multithreading_numerical_full_result.json",

    "summary":
        "benchmark_summary_multithreading_numerical_full_result.csv",

    "comparison":
        "benchmark_comparison_multithreading_numerical_full_result.csv",

    "rounds":
        "benchmark_rounds_multithreading_numerical_full_result.csv",

    "stages":
        "benchmark_stages_multithreading_numerical_full_result.csv",

    "details":
        "benchmark_details_multithreading_numerical_full_result.csv",
}


# ==========================================
# Original benchmark interfaces
# ==========================================

_original_warmup = baseline.warmup
_original_run_round = baseline.run_round
_original_compare_results = baseline.compare_results
_original_resource_monitor = baseline.ResourceMonitor


# ==========================================
# Task construction
# ==========================================

def build_tasks(params, variant):

    if variant not in VARIANTS:

        raise ValueError(
            f"Unsupported variant: {variant}"
        )

    settings = create_settings(params)

    settings.update({

        "backend": "numba",

        "verify_signals": False,

        "allow_backend_fallback": False,

        "result_mode": (
            "summary"
            if variant == "summary"
            else "full"
        ),

        "legacy_full_result": (
            variant == "legacy_full"
        ),
    })

    return create_tasks(
        params,
        settings,
    )


def get_variant(tasks):

    settings = tasks[0][3]

    if settings["result_mode"] == "summary":

        return "summary"

    if settings.get("legacy_full_result", False):

        return "legacy_full"

    return "numerical_full"


# ==========================================
# Extended resource monitor
# ==========================================

class ExtendedResourceMonitor(common.ResourceMonitor):

    def __init__(self, enabled=True, interval=0.05):

        super().__init__(
            enabled=enabled,
            interval=interval,
        )

        self.peak_parent_rss = 0
        self.peak_children_rss = 0
        self.peak_single_child_rss = 0

    def _sample(self):

        psutil = common.psutil

        root = psutil.Process(os.getpid())

        while not self._stop.is_set():

            try:

                processes = [
                    root,
                    *root.children(recursive=True),
                ]

                total_cpu = 0.0

                parent_rss = 0
                children_rss = 0
                single_child_rss = 0

                active = set()

                for process in processes:

                    try:

                        pid = process.pid

                        active.add(pid)

                        if pid not in self._processes:

                            self._processes[pid] = process

                            process.cpu_percent(None)

                        tracked = self._processes[pid]

                        total_cpu += tracked.cpu_percent(
                            None
                        )

                        rss = tracked.memory_info().rss

                        if pid == root.pid:

                            parent_rss = rss

                        else:

                            children_rss += rss

                            single_child_rss = max(
                                single_child_rss,
                                rss,
                            )

                    except (
                        psutil.NoSuchProcess,
                        psutil.AccessDenied,
                    ):

                        continue

                self._processes = {

                    pid: process

                    for pid, process
                    in self._processes.items()

                    if pid in active
                }

                logical_cores = os.cpu_count() or 1

                self.cpu_samples.append(
                    total_cpu / logical_cores
                )

                self.peak_rss = max(
                    self.peak_rss,
                    parent_rss + children_rss,
                )

                self.peak_parent_rss = max(
                    self.peak_parent_rss,
                    parent_rss,
                )

                self.peak_children_rss = max(
                    self.peak_children_rss,
                    children_rss,
                )

                self.peak_single_child_rss = max(
                    self.peak_single_child_rss,
                    single_child_rss,
                )

                self.peak_processes = max(
                    self.peak_processes,
                    len(processes),
                )

            except (
                psutil.NoSuchProcess,
                psutil.AccessDenied,
            ):

                pass

            self._stop.wait(self.interval)

    def report(self):

        report = super().report()

        sampled = (
            self.enabled
            and bool(self.cpu_samples)
        )

        divisor = 1024 ** 2

        report.update({

            "resource_sample_count":
                len(self.cpu_samples),

            "cpu_sample_count":
                max(0, len(self.cpu_samples) - 1),

            "peak_parent_rss_mb": (
                self.peak_parent_rss / divisor
                if sampled else None
            ),

            "peak_children_rss_mb": (
                self.peak_children_rss / divisor
                if sampled else None
            ),

            "peak_single_child_rss_mb": (
                self.peak_single_child_rss / divisor
                if sampled else None
            ),
        })

        if not sampled:

            report["peak_rss_mb"] = None

        return report


# ==========================================
# Exact result verification
# ==========================================

def verify_types(
    results,
    variant,
    require_cold=True,
):

    validate_task_results(results)

    expected_type = RESULT_TYPES[variant]

    for parameters, result, error in results:

        if type(result) is not expected_type:

            raise AssertionError(
                f"{parameters}: "
                f"expected={expected_type.__name__}, "
                f"actual={type(result).__name__}"
            )

        if (
            variant == "numerical_full"
            and require_cold
        ):

            materialized = (
                result.get_materialized_details()
            )

            if materialized:

                raise AssertionError(
                    "Numerical FULL details "
                    "materialized before verification: "
                    f"{materialized}"
                )

    return True


def verify_summary_exact(
    reference,
    current,
):

    if len(reference) != len(current):

        raise AssertionError(
            "Summary result count mismatch."
        )

    for left, right in zip(
        reference,
        current,
    ):

        params_a, summary, error_a = left

        params_b, full, error_b = right

        assert error_a is None
        assert error_b is None
        assert params_a == params_b

        assert isinstance(
            summary,
            BacktestSummary,
        )

        assert isinstance(
            full,
            NumericalFullResult,
        )

        if full.to_summary() != summary:

            raise AssertionError(
                f"{params_a}: "
                "FULL/SUMMARY exact mismatch."
            )

    return True


def create_verifier(
    variant,
    summary_reference=None,
):

    def compare_results(reference, current):

        # This function is called outside
        # the timed execution interval.

        verify_types(
            current,
            variant,
            require_cold=True,
        )

        if variant == "numerical_full":

            if summary_reference is None:

                raise AssertionError(
                    "Missing summary reference."
                )

            expected_summaries = (
                summary_reference
                if len(current) == len(summary_reference)
                else summary_reference[:len(current)]
            )

            verify_summary_exact(
                expected_summaries,
                current,
            )

        # Preserve the original exact comparison.
        #
        # Numerical FULL is compared against
        # the legacy FULL reference.

        return _original_compare_results(
            reference,
            current,
        )

    return compare_results


# ==========================================
# Worker-side lazy validation
# ==========================================

def verify_worker_profiles(
    report,
    variant,
    expected_tasks,
):

    counters = report["counters"]

    stages = {

        item if isinstance(item, str)
        else item["stage"]

        for item in report["stages"]
    }

    forbidden_stages = {

        "full_result_orders_materialization",

        "full_result_fills_materialization",

        "full_result_rejections_materialization",

        "full_result_pending_orders_materialization",

        "full_result_equity_materialization",

        "full_result_legacy_materialization",
    }

    unexpected = (
        forbidden_stages & stages
    )

    if unexpected:

        raise AssertionError(
            "Unexpected materialization stages "
            f"inside Worker: {sorted(unexpected)}"
        )

    created = counters.get(
        "numerical_full_result_created",
        0,
    )

    expected_created = (
        expected_tasks
        if variant == "numerical_full"
        else 0
    )

    if created != expected_created:

        raise AssertionError(
            "Numerical FULL creation mismatch: "
            f"expected={expected_created}, "
            f"actual={created}"
        )

    for name in DETAIL_PROPERTIES:

        counter_name = (

            "full_result_equity_materialized"

            if name == "equity_curve"

            else f"full_result_{name}_materialized"
        )

        if counters.get(counter_name, 0):

            raise AssertionError(
                f"Unexpected counter: {counter_name}"
            )

    if variant == "numerical_full":

        required_stages = {

            "full_result_validation",

            "full_result_timestamp_conversion",

            "full_result_summary_conversion",

            "full_result_container_creation",
        }

        missing = required_stages - stages

        if missing:

            raise AssertionError(
                f"Missing FULL stages: {sorted(missing)}"
            )

        assert counters.get(
            "numerical_full_detail_bytes",
            0,
        ) > 0

    return True


# ==========================================
# Warmup extension
# ==========================================

def warmup(
    engine,
    tasks,
    reference,
    workers,
    execution,
):

    variant = get_variant(tasks)

    report = _original_warmup(
        engine,
        tasks,
        reference,
        workers,
        execution,
    )

    zero_copy.validate_zero_copy(
        report,
        expected_tasks=workers,
        require_warm=False,
    )

    verify_worker_profiles(
        report,
        variant,
        expected_tasks=workers,
    )

    report.update({

        "variant": variant,

        "zero_copy_verified": True,

        "worker_lazy_verified": True,
    })

    return report


# ==========================================
# Timed round extension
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

    variant = get_variant(tasks)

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

    zero_copy.validate_zero_copy(
        report,
        expected_tasks=len(tasks),
        require_warm=require_warm,
    )

    verify_worker_profiles(
        report,
        variant,
        expected_tasks=len(tasks),
    )

    counters = report["counters"]

    record.update({

        "variant": variant,

        "legacy_full_result": (
            variant == "legacy_full"
        ),

        "zero_copy_verified": True,

        "worker_lazy_verified": True,

        "cold_result_verified": (
            variant == "numerical_full"
        ),

        "zero_copy_tasks": counters.get(
            "history_zero_copy_used", 0
        ),

        "history_copy_fallback_tasks":
            counters.get(
                "history_copy_fallback", 0
            ),

        "warm_cache_complete": (
            counters.get(
                "factor_cache_miss", 0
            ) == 0

            and counters.get(
                "factor_calculated", 0
            ) == 0
        ),

        "numerical_detail_bytes":
            counters.get(
                "numerical_full_detail_bytes", 0
            ),

        "throughput_per_second": (
            len(tasks) / record["seconds"]
        ),
    })

    print(
        f"[Verified] {variant} | "
        f"{execution} | "
        f"Repeat={repeat} | "
        f"Batch={batch_size} | "
        f"Lazy=OK",
        flush=True,
    )

    return record


# ==========================================
# Session summary
# ==========================================

def summarize_sessions(sessions):

    summaries = []

    for session in sessions:

        # Reuse the original statistics
        # and profiling aggregation.

        rows = baseline.summarize(
            [session]
        )

        for row in rows:

            batch_size = row["batch_size"]

            records = [

                item

                for item in session["records"]

                if item["batch_size"] == batch_size
            ]

            task_count = row["total_tasks"]

            stage_seconds = row["stage_seconds"]

            counters = row["counters"]

            row.update({

                "variant":
                    session["variant"],

                "legacy_full_result": (
                    session["variant"] == "legacy_full"
                ),

                "throughput_per_second":
                    row["throughput_per_hour"] / 3600,

                "mean_verification_seconds":
                    statistics.mean(
                        item["verification_seconds"]
                        for item in records
                    ),

                "peak_parent_rss_mb":
                    baseline.optional_max(
                        records,
                        "peak_parent_rss_mb",
                    ),

                "peak_children_rss_mb":
                    baseline.optional_max(
                        records,
                        "peak_children_rss_mb",
                    ),

                "peak_single_child_rss_mb":
                    baseline.optional_max(
                        records,
                        "peak_single_child_rss_mb",
                    ),

                "cpu_samples_available":
                    sum(
                        item["cpu_percent"] is not None
                        for item in records
                    ),

                "total_cpu_sample_count":
                    sum(
                        item["cpu_sample_count"]
                        for item in records
                    ),

                "mean_numerical_detail_bytes": (
                    counters.get(
                        "numerical_full_detail_bytes",
                        0,
                    ) / task_count
                ),

                "zero_copy_rate_percent": (
                    counters.get(
                        "history_zero_copy_used", 0
                    ) / task_count * 100
                ),

                "warm_cache_complete": (
                    counters.get(
                        "factor_cache_miss", 0
                    ) == 0

                    and counters.get(
                        "factor_calculated", 0
                    ) == 0
                ),

                "last_task_to_results_ms":
                    statistics.mean(
                        item["profiling_report"][
                            "last_task_to_results_seconds"
                        ] * 1000
                        for item in records
                    ),
            })

            for name in (

                "full_result_validation",

                "full_result_timestamp_conversion",

                "full_result_summary_conversion",

                "full_result_container_creation",

                "factor_field_access",

                "zero_copy_signal_generation",
            ):

                row[f"{name}_ms_per_task"] = (

                    stage_seconds.get(
                        name,
                        0.0,
                    ) * 1000 / task_count
                )

            summaries.append(row)

    return summaries


# ==========================================
# Variant comparison
# ==========================================

def reduction_percent(old, new):

    if (
        old is None
        or new is None
        or old <= 0
    ):

        return None

    return (
        (old - new) / old * 100
    )


def compare_variants(summary):

    lookup = {
        (
            row["execution"],
            row["variant"],
            row["batch_size"],
        ): row
        for row in summary
    }

    comparisons = []

    for execution in baseline.EXECUTION_MODES:

        batch_sizes = sorted({
            row["batch_size"]
            for row in summary
            if row["execution"] == execution
        })

        for batch_size in batch_sizes:

            legacy = lookup[
                (execution, "legacy_full", batch_size)
            ]

            numerical = lookup[
                (execution, "numerical_full", batch_size)
            ]

            compact = lookup[
                (execution, "summary", batch_size)
            ]

            comparisons.append({

                "execution": execution,

                "batch_size": batch_size,

                "workers": legacy["workers"],

                "legacy_mean_seconds":
                    legacy["mean_seconds"],

                "numerical_mean_seconds":
                    numerical["mean_seconds"],

                "summary_mean_seconds":
                    compact["mean_seconds"],

                "legacy_median_seconds":
                    legacy["median_seconds"],

                "numerical_median_seconds":
                    numerical["median_seconds"],

                "summary_median_seconds":
                    compact["median_seconds"],

                "numerical_full_speedup": (
                    legacy["mean_seconds"]
                    / numerical["mean_seconds"]
                ),

                "summary_speedup": (
                    legacy["mean_seconds"]
                    / compact["mean_seconds"]
                ),

                "summary_vs_numerical_speedup": (
                    numerical["mean_seconds"]
                    / compact["mean_seconds"]
                ),

                "execution_time_reduction_percent":
                    reduction_percent(
                        legacy["mean_seconds"],
                        numerical["mean_seconds"],
                    ),

                "legacy_throughput_per_hour":
                    legacy["throughput_per_hour"],

                "numerical_throughput_per_hour":
                    numerical["throughput_per_hour"],

                "summary_throughput_per_hour":
                    compact["throughput_per_hour"],

                "legacy_cv_percent":
                    legacy["cv_percent"],

                "numerical_cv_percent":
                    numerical["cv_percent"],

                "summary_cv_percent":
                    compact["cv_percent"],

                "legacy_peak_rss_mb":
                    legacy["peak_rss_mb"],

                "numerical_peak_rss_mb":
                    numerical["peak_rss_mb"],

                "summary_peak_rss_mb":
                    compact["peak_rss_mb"],

                "memory_reduction_percent":
                    reduction_percent(
                        legacy["peak_rss_mb"],
                        numerical["peak_rss_mb"],
                    ),

                "legacy_parent_rss_mb":
                    legacy["peak_parent_rss_mb"],

                "numerical_parent_rss_mb":
                    numerical["peak_parent_rss_mb"],

                "summary_parent_rss_mb":
                    compact["peak_parent_rss_mb"],

                "parent_memory_reduction_percent":
                    reduction_percent(
                        legacy["peak_parent_rss_mb"],
                        numerical["peak_parent_rss_mb"],
                    ),

                "legacy_children_rss_mb":
                    legacy["peak_children_rss_mb"],

                "numerical_children_rss_mb":
                    numerical["peak_children_rss_mb"],

                "summary_children_rss_mb":
                    compact["peak_children_rss_mb"],

                "children_memory_reduction_percent":
                    reduction_percent(
                        legacy["peak_children_rss_mb"],
                        numerical["peak_children_rss_mb"],
                    ),

                "legacy_adaptation_ms":
                    legacy["result_adaptation_ms_per_task"],

                "numerical_adaptation_ms":
                    numerical["result_adaptation_ms_per_task"],

                "summary_adaptation_ms":
                    compact["result_adaptation_ms_per_task"],

                "adaptation_time_reduction_percent":
                    reduction_percent(
                        legacy["result_adaptation_ms_per_task"],
                        numerical["result_adaptation_ms_per_task"],
                    ),

                "legacy_kernel_ms":
                    legacy["kernel_ms_per_task"],

                "numerical_kernel_ms":
                    numerical["kernel_ms_per_task"],

                "summary_kernel_ms":
                    compact["kernel_ms_per_task"],

                "legacy_transfer_tail_ms":
                    legacy["last_task_to_results_ms"],

                "numerical_transfer_tail_ms":
                    numerical["last_task_to_results_ms"],

                "summary_transfer_tail_ms":
                    compact["last_task_to_results_ms"],

                "legacy_verification_seconds":
                    legacy["mean_verification_seconds"],

                "numerical_verification_seconds":
                    numerical["mean_verification_seconds"],

                "summary_verification_seconds":
                    compact["mean_verification_seconds"],

                "mean_numerical_detail_bytes":
                    numerical["mean_numerical_detail_bytes"],

                "consistent": (
                    legacy["consistent"]
                    and numerical["consistent"]
                    and compact["consistent"]
                ),
            })

    return comparisons


# ==========================================
# Independent serialization measurement
# ==========================================

def measure_pickle(result):

    start = time.perf_counter_ns()

    payload = pickle.dumps(
        result,
        protocol=pickle.HIGHEST_PROTOCOL,
    )

    serialization_ns = (
        time.perf_counter_ns() - start
    )

    start = time.perf_counter_ns()

    restored = pickle.loads(payload)

    deserialization_ns = (
        time.perf_counter_ns() - start
    )

    return {

        "pickle_bytes": len(payload),

        "serialization_ms":
            serialization_ns / 1_000_000,

        "deserialization_ms":
            deserialization_ns / 1_000_000,

    }, restored


# ==========================================
# Lazy detail measurement
# ==========================================

def measure_detail_access(result):

    if not isinstance(
        result,
        NumericalFullResult,
    ):

        raise TypeError(
            "Expected NumericalFullResult."
        )

    result.clear_detail_cache()

    measurements = {}

    for name in DETAIL_PROPERTIES:

        # Independently measure the first access
        # without previous detail caches.

        result.clear_detail_cache()

        start = time.perf_counter_ns()

        first = getattr(result, name)

        cold_ns = (
            time.perf_counter_ns() - start
        )

        start = time.perf_counter_ns()

        second = getattr(result, name)

        warm_ns = (
            time.perf_counter_ns() - start
        )

        assert result.get_materialized_details() == (
            name,
        )

        if name == "equity_curve":

            assert first is not second

            pd.testing.assert_frame_equal(
                first,
                second,
                check_exact=True,
            )

        else:

            assert first is second

        measurements[
            f"{name}_cold_ms"
        ] = cold_ns / 1_000_000

        measurements[
            f"{name}_cached_ms"
        ] = warm_ns / 1_000_000

        del first, second

    result.clear_detail_cache()

    start = time.perf_counter_ns()

    legacy = result.to_backtest_result()

    measurements[
        "complete_materialization_ms"
    ] = (
        time.perf_counter_ns() - start
    ) / 1_000_000

    assert (
        result.get_materialized_details()
        == DETAIL_PROPERTIES
    )

    start = time.perf_counter_ns()

    repeated = result.to_backtest_result()

    measurements[
        "cached_complete_materialization_ms"
    ] = (
        time.perf_counter_ns() - start
    ) / 1_000_000

    assert isinstance(
        legacy,
        BacktestResult,
    )

    assert isinstance(
        repeated,
        BacktestResult,
    )

    del legacy, repeated

    return measurements


# ==========================================
# Independent result microbenchmark
# ==========================================

def benchmark_details(
    frame,
    params,
    legacy_reference,
    summary_reference,
):

    tasks = build_tasks(
        params,
        "numerical_full",
    )

    records = []

    print(
        "\n[Details] Measuring serialization "
        "and materialization...",
        flush=True,
    )

    # Warm all microbenchmark paths before
    # collecting formal measurements.

    warmup_result = baseline.create_reference(
        frame,
        tasks[:1],
    )[0][1]

    measure_pickle(warmup_result)

    measure_detail_access(warmup_result)

    measure_pickle(
        legacy_reference[0][1]
    )

    measure_pickle(
        summary_reference[0][1]
    )

    del warmup_result

    gc.collect()

    for index, task in enumerate(tasks):

        current = baseline.create_reference(
            frame,
            [task],
        )

        verify_types(
            current,
            "numerical_full",
        )

        reference = legacy_reference[
            index:index + 1
        ]

        summary = summary_reference[
            index:index + 1
        ]

        verify_summary_exact(
            summary,
            current,
        )

        parameters, result, error = current[0]

        legacy = reference[0][1]

        compact = summary[0][1]

        # ----------------------------------
        # Cold Numerical FULL serialization
        # ----------------------------------

        assert result.get_materialized_details() == ()

        cold_pickle, cold_restored = (
            measure_pickle(result)
        )

        assert isinstance(
            cold_restored,
            NumericalFullResult,
        )

        assert (
            cold_restored.get_materialized_details()
            == ()
        )

        assert result.get_materialized_details() == ()

        assert (
            cold_restored.to_summary()
            == result.to_summary()
        )

        # ----------------------------------
        # Legacy and SUMMARY serialization
        # ----------------------------------

        legacy_pickle, legacy_restored = (
            measure_pickle(legacy)
        )

        summary_pickle, summary_restored = (
            measure_pickle(compact)
        )

        assert isinstance(
            legacy_restored,
            BacktestResult,
        )

        assert isinstance(
            summary_restored,
            BacktestSummary,
        )

        assert summary_restored == compact

        # ----------------------------------
        # Lazy materialization
        # ----------------------------------

        detail_timings = measure_detail_access(
            result
        )

        # ----------------------------------
        # Warm Numerical FULL serialization
        # ----------------------------------

        warm_pickle, warm_restored = (
            measure_pickle(result)
        )

        assert (
            warm_pickle["pickle_bytes"]
            == cold_pickle["pickle_bytes"]
        )

        assert (
            warm_restored.get_materialized_details()
            == ()
        )

        # ----------------------------------
        # Full verification outside timing
        # ----------------------------------

        _original_compare_results(
            reference,
            current,
        )

        for restored in (
            cold_restored,
            warm_restored,
            legacy_restored,
        ):

            _original_compare_results(
                reference,
                [
                    (
                        parameters,
                        restored,
                        None,
                    )
                ],
            )

        record = {

            "task_index": index,

            "parameters": parameters,

            "order_count":
                result.order_count,

            "fill_count":
                result.fill_count,

            "rejection_count":
                result.rejection_count,

            "pending_order_count":
                result.pending_order_count,

            "equity_count":
                result.equity_count,

            "numerical_detail_bytes":
                result.detail_memory_bytes,

            **detail_timings,

        }

        for prefix, measurement in (

            ("legacy", legacy_pickle),

            ("numerical_cold", cold_pickle),

            ("numerical_warm", warm_pickle),

            ("summary", summary_pickle),

        ):

            for key, value in measurement.items():

                record[
                    f"{prefix}_{key}"
                ] = value

        record.update({

            "pickle_size_reduction_percent":
                reduction_percent(
                    legacy_pickle["pickle_bytes"],
                    cold_pickle["pickle_bytes"],
                ),

            "serialization_speedup": (
                legacy_pickle["serialization_ms"]
                / cold_pickle["serialization_ms"]
            ),

            "deserialization_speedup": (
                legacy_pickle["deserialization_ms"]
                / cold_pickle["deserialization_ms"]
            ),

            "warm_cache_excluded_from_pickle":
                True,

            "consistent": True,
        })

        records.append(record)

        del (
            current,
            result,
            cold_restored,
            warm_restored,
            legacy_restored,
            summary_restored,
        )

        if (
            (index + 1) % 20 == 0
            or index + 1 == len(tasks)
        ):

            print(
                f"[Details] "
                f"{index + 1}/{len(tasks)}",
                flush=True,
            )

    return records


# ==========================================
# Microbenchmark summary
# ==========================================

def summarize_details(records):

    if not records:

        raise ValueError(
            "No detail measurements."
        )

    numeric_keys = [

        key

        for key, value in records[0].items()

        if (
            type(value) in (int, float)
            and key != "task_index"
        )
    ]

    summary = {}

    for key in numeric_keys:

        values = [

            row[key]

            for row in records

            if row.get(key) is not None
        ]

        if not values:

            continue

        summary[key] = {

            "mean": statistics.mean(values),

            "median": statistics.median(values),

            "min": min(values),

            "max": max(values),

            "std": (
                statistics.stdev(values)
                if len(values) > 1
                else 0.0
            ),
        }

    legacy_total_bytes = sum(
        row["legacy_pickle_bytes"]
        for row in records
    )

    numerical_total_bytes = sum(
        row["numerical_cold_pickle_bytes"]
        for row in records
    )

    summary_total_bytes = sum(
        row["summary_pickle_bytes"]
        for row in records
    )

    return {

        "task_count": len(records),

        "metrics": summary,

        "legacy_total_pickle_bytes":
            legacy_total_bytes,

        "numerical_total_pickle_bytes":
            numerical_total_bytes,

        "summary_total_pickle_bytes":
            summary_total_bytes,

        "total_pickle_size_reduction_percent":
            reduction_percent(
                legacy_total_bytes,
                numerical_total_bytes,
            ),

        "aggregate_serialization_speedup": (
            sum(
                row["legacy_serialization_ms"]
                for row in records
            )
            / sum(
                row["numerical_cold_serialization_ms"]
                for row in records
            )
        ),

        "aggregate_deserialization_speedup": (
            sum(
                row["legacy_deserialization_ms"]
                for row in records
            )
            / sum(
                row["numerical_cold_deserialization_ms"]
                for row in records
            )
        ),

        "all_consistent": all(
            row["consistent"]
            for row in records
        ),

        "all_warm_caches_excluded": all(
            row["warm_cache_excluded_from_pickle"]
            for row in records
        ),
    }


# ==========================================
# Complete benchmark validation
# ==========================================

def validate_benchmark(report):

    records = [

        row

        for session in report["sessions"]

        for row in session["records"]
    ]

    expected_rounds = (

        len(VARIANTS)

        * len(baseline.EXECUTION_MODES)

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
        row["consistent"]
        for row in records
    )

    assert all(
        row["failed_count"] == 0
        for row in records
    )

    assert all(
        row["zero_copy_verified"]
        for row in records
    )

    assert all(
        row["worker_lazy_verified"]
        for row in records
    )

    numerical_records = [

        row

        for row in records

        if row["variant"] == "numerical_full"
    ]

    expected_numerical_tasks = (

        len(baseline.EXECUTION_MODES)

        * len(report["batch_sizes"])

        * report["repeats"]

        * report["tasks_per_round"]
    )

    numerical_tasks = sum(
        row["task_count"]
        for row in numerical_records
    )

    assert (
        numerical_tasks
        == expected_numerical_tasks
    )

    assert all(
        row["cold_result_verified"]
        for row in numerical_records
    )

    created_numerical_results = sum(

        row["profiling_report"]["counters"].get(
            "numerical_full_result_created",
            0,
        )

        for row in records
    )

    assert (
        created_numerical_results
        == expected_numerical_tasks
    )

    formal_materializations = 0

    for row in records:

        counters = row[
            "profiling_report"
        ]["counters"]

        for name in DETAIL_PROPERTIES:

            key = (

                "full_result_equity_materialized"

                if name == "equity_curve"

                else f"full_result_{name}_materialized"
            )

            formal_materializations += (
                counters.get(key, 0)
            )

    assert formal_materializations == 0

    expected_configurations = {

        (
            variant,
            execution,
            batch_size,
        )

        for variant in VARIANTS

        for execution in baseline.EXECUTION_MODES

        for batch_size in report["batch_sizes"]
    }

    configurations = {}

    for row in records:

        key = (

            row["variant"],

            row["execution"],

            row["batch_size"],
        )

        configurations.setdefault(
            key,
            [],
        ).append(row["repeat"])

    assert (
        set(configurations)
        == expected_configurations
    )

    for repeats in configurations.values():

        assert sorted(repeats) == list(
            range(
                1,
                report["repeats"] + 1,
            )
        )

    cache_misses = sum(

        row["profiling_report"]["counters"].get(
            "factor_cache_miss",
            0,
        )

        for row in records
    )

    calculated_factors = sum(

        row["profiling_report"]["counters"].get(
            "factor_calculated",
            0,
        )

        for row in records
    )

    assert (
        report["detail_summary"]["task_count"]
        == EXPECTED_TASKS
    )

    assert report[
        "detail_summary"
    ]["all_consistent"]

    assert report[
        "detail_summary"
    ]["all_warm_caches_excluded"]

    report["validation"] = {

        "expected_rounds": expected_rounds,

        "actual_rounds": len(records),

        "expected_tasks": expected_tasks,

        "actual_tasks": actual_tasks,

        "configuration_count":
            len(configurations),

        "zero_copy_tasks": zero_copy_tasks,

        "history_copy_fallback_tasks":
            fallback_tasks,

        "zero_copy_rate_percent": (
            zero_copy_tasks
            / actual_tasks * 100
        ),

        "numerical_full_tasks":
            numerical_tasks,

        "numerical_full_results_created":
            created_numerical_results,

        "cold_numerical_results_verified":
            numerical_tasks,

        "formal_worker_materializations":
            formal_materializations,

        "factor_cache_misses":
            cache_misses,

        "factor_calculated":
            calculated_factors,

        "warm_cache_complete": (
            cache_misses == 0
            and calculated_factors == 0
        ),

        "all_consistent": True,

        "all_verified": True,
    }

    return True


# ==========================================
# Full benchmark orchestration
# ==========================================

def run_benchmark(
    params,
    workers=8,
    repeats=10,
    batch_sizes=(1, 2, 4, 8, 16, 32),
):

    if type(workers) is not int or workers < 8:

        raise ValueError(
            "B5-2 requires at least 8 workers."
        )

    if type(repeats) is not int or repeats <= 0:

        raise ValueError(
            "Invalid repeat count."
        )

    batch_sizes = tuple(
        sorted(set(batch_sizes))
    )

    if not batch_sizes or any(

        type(size) is not int or size <= 0

        for size in batch_sizes
    ):

        raise ValueError(
            "Invalid batch sizes."
        )

    params = dict(params)

    params["backend"] = "numba"

    params["verify_signals"] = False

    if len(params["parameter_sets"]) != EXPECTED_TASKS:

        raise ValueError(
            "Parameter count differs from baseline."
        )

    instrument = common.resolve_instrument_id(
        params
    )

    if instrument != "TWSE:2330":

        raise ValueError(
            f"Unexpected instrument: {instrument}"
        )

    suite_start = time.perf_counter()

    load_start = time.perf_counter()

    frame = common.load_market_data(
        params
    )

    load_seconds = (
        time.perf_counter() - load_start
    )

    if len(frame) != EXPECTED_MARKET_BARS:

        raise ValueError(
            f"Expected {EXPECTED_MARKET_BARS} bars, "
            f"received {len(frame)}."
        )

    print(
        f"[Market] {instrument} | "
        f"{len(frame)} bars | "
        f"{load_seconds:.6f}s",
        flush=True,
    )

    references = {}

    reference_reports = []

    sessions = []

    # Establish common reference results before
    # starting any formal benchmark session.

    for variant in (
        "summary",
        "legacy_full",
    ):

        tasks = build_tasks(
            params,
            variant,
        )

        start = time.perf_counter()

        reference = baseline.create_reference(
            frame,
            tasks,
        )

        elapsed = (
            time.perf_counter() - start
        )

        verify_types(
            reference,
            variant,
        )

        references[variant] = reference

        reference_reports.append({

            "variant": variant,

            "task_count": len(reference),

            "seconds": elapsed,

        })

        print(
            f"[Reference] {variant} | "
            f"{len(reference)} tasks | "
            f"{elapsed:.6f}s",
            flush=True,
        )

    # Preserve all original comparison rules.
    # Legacy FULL remains the exact reference
    # for the new numerical FULL representation.

    baseline.warmup = warmup

    baseline.run_round = run_round

    baseline.ResourceMonitor = (
        ExtendedResourceMonitor
    )

    try:

        for mode_index, variant in enumerate(
            VARIANTS
        ):

            tasks = build_tasks(
                params,
                variant,
            )

            reference = references[

                "legacy_full"

                if variant == "numerical_full"

                else variant
            ]

            baseline.compare_results = (
                create_verifier(
                    variant,
                    references["summary"],
                )
            )

            execution_order = (

                baseline.EXECUTION_MODES

                if mode_index % 2 == 0

                else baseline.EXECUTION_MODES[::-1]
            )

            for execution in execution_order:

                gc.collect()

                print(
                    f"\n[Session] "
                    f"{variant} | "
                    f"{execution}",
                    flush=True,
                )

                session = baseline.run_session(

                    frame=frame,

                    tasks=tasks,

                    reference=reference,

                    execution=execution,

                    workers=workers,

                    repeats=repeats,

                    batch_sizes=batch_sizes,
                )

                session["variant"] = variant

                session["legacy_full_result"] = (
                    variant == "legacy_full"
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

    finally:

        baseline.warmup = (
            _original_warmup
        )

        baseline.run_round = (
            _original_run_round
        )

        baseline.compare_results = (
            _original_compare_results
        )

        baseline.ResourceMonitor = (
            _original_resource_monitor
        )

    formal_suite_seconds = (
        time.perf_counter() - suite_start
    )

    # ======================================
    # Independent post-processing benchmark
    # ======================================

    gc.collect()

    details_start = time.perf_counter()

    detail_records = benchmark_details(

        frame=frame,

        params=params,

        legacy_reference=references[
            "legacy_full"
        ],

        summary_reference=references[
            "summary"
        ],
    )

    detail_summary = summarize_details(
        detail_records
    )

    details_seconds = (
        time.perf_counter() - details_start
    )

    # ======================================
    # Statistical analysis
    # ======================================

    summary = summarize_sessions(
        sessions
    )

    comparison = compare_variants(
        summary
    )

    execution_comparison = []

    for variant in VARIANTS:

        rows = [

            row

            for row in summary

            if row["variant"] == variant
        ]

        compared = baseline.compare_execution_modes(
            rows
        )

        for row in compared:

            row["variant"] = variant

        execution_comparison.extend(
            compared
        )

    report = {

        "stage": "B5-2",

        "version": __version__,

        "test_name": TEST_NAME,

        "benchmark_base_version":
            baseline.__version__,

        "backend": "numba",

        "workers": workers,

        "logical_cpu_count":
            os.cpu_count(),

        "instrument": instrument,

        "market_bars": len(frame),

        "tasks_per_round": EXPECTED_TASKS,

        "repeats": repeats,

        "batch_sizes": list(batch_sizes),

        "variants": list(VARIANTS),

        "result_modes": [
            "summary",
            "full",
        ],

        "execution_modes": list(
            baseline.EXECUTION_MODES
        ),

        "resource_monitor_available": (
            common.psutil is not None
        ),

        "resource_sampling_interval_seconds":
            0.05,

        "reference_memory_policy":
            "summary_and_legacy_references_retained",

        "verification_policy":
            "complete_exact_comparison_outside_timing",

        "serialization_protocol":
            pickle.HIGHEST_PROTOCOL,

        "load_seconds": load_seconds,

        "reference_reports":
            reference_reports,

        "sessions": sessions,

        "summary": summary,

        "comparison": comparison,

        "execution_comparison":
            execution_comparison,

        "detail_records":
            detail_records,

        "detail_summary":
            detail_summary,

        "details_benchmark_seconds":
            details_seconds,

        "formal_suite_seconds":
            formal_suite_seconds,

        "suite_seconds": (
            time.perf_counter() - suite_start
        ),

        "known_performance_limitation": {

            "issue":
                "float64_breakeven_classification",

            "status":
                "deferred_to_stage_E",

            "modified_in_this_benchmark":
                False,
        },

        "consistent": True,
    }

    validate_benchmark(report)

    return report


# ==========================================
# Report output paths
# ==========================================

def get_output_paths(directory):

    directory = Path(directory)

    return {

        key: directory / filename

        for key, filename in OUTPUT_FILES.items()
    }


def verify_output_paths(directory):

    paths = get_output_paths(
        directory
    )

    for path in paths.values():

        if path.exists():

            raise FileExistsError(
                f"Refusing to overwrite: {path}"
            )

    return paths


# ==========================================
# Independent report export
# ==========================================

def export_report(directory, report):

    directory = Path(directory)

    paths = verify_output_paths(
        directory
    )

    directory.mkdir(
        parents=True,
        exist_ok=True,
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

                "worker_task_occupancy":
                    profiling[
                        "worker_task_occupancy"
                    ],

                "time_to_first_task_seconds":
                    profiling[
                        "time_to_first_task_seconds"
                    ],

                "last_task_to_results_seconds":
                    profiling[
                        "last_task_to_results_seconds"
                    ],
            })

            for stage in profiling["stages"]:

                stage_rows.append({

                    "execution":
                        row["execution"],

                    "variant":
                        row["variant"],

                    "result_mode":
                        row["result_mode"],

                    "legacy_full_result":
                        row["legacy_full_result"],

                    "workers":
                        row["workers"],

                    "batch_size":
                        row["batch_size"],

                    "repeat":
                        row["repeat"],

                    **stage,
                })

    with paths["json"].open(

        "x",

        encoding="utf-8",

    ) as output:

        json.dump(

            report,

            output,

            ensure_ascii=False,

            indent=2,

            default=str,
        )

    for key, rows in (

        (
            "summary",
            report["summary"],
        ),

        (
            "comparison",
            report["comparison"],
        ),

        (
            "rounds",
            round_rows,
        ),

        (
            "stages",
            stage_rows,
        ),

        (
            "details",
            report["detail_records"],
        ),

    ):

        pd.DataFrame(rows).to_csv(

            paths[key],

            index=False,

            encoding="utf-8-sig",

            mode="x",
        )

    return paths


# ==========================================
# Console output
# ==========================================

def print_report(report):

    print(
        "\n===== Benchmark Validation =====",
        flush=True,
    )

    print(
        json.dumps(
            report["validation"],
            indent=2,
        ),
        flush=True,
    )

    print(
        "\n===== Performance Summary =====",
        flush=True,
    )

    columns = [

        "variant",

        "execution",

        "batch_size",

        "mean_seconds",

        "cv_percent",

        "throughput_per_hour",

        "mean_cpu_percent",

        "peak_rss_mb",

        "result_adaptation_ms_per_task",

        "kernel_ms_per_task",
    ]

    print(

        pd.DataFrame(
            report["summary"]
        )[columns].to_string(index=False),

        flush=True,
    )

    print(
        "\n===== Numerical FULL Comparison =====",
        flush=True,
    )

    columns = [

        "execution",

        "batch_size",

        "numerical_full_speedup",

        "execution_time_reduction_percent",

        "memory_reduction_percent",

        "adaptation_time_reduction_percent",

        "legacy_throughput_per_hour",

        "numerical_throughput_per_hour",

        "summary_throughput_per_hour",
    ]

    print(

        pd.DataFrame(
            report["comparison"]
        )[columns].to_string(index=False),

        flush=True,
    )

    print(
        "\n===== Best Configuration =====",
        flush=True,
    )

    for variant in VARIANTS:

        for execution in baseline.EXECUTION_MODES:

            rows = [

                row

                for row in report["summary"]

                if (

                    row["variant"] == variant

                    and row["execution"] == execution
                )
            ]

            best = max(

                rows,

                key=lambda row:
                    row["throughput_per_hour"],
            )

            print(
                f"{variant} | "
                f"{execution} | "
                f"Batch={best['batch_size']} | "
                f"{best['throughput_per_hour']:,.0f}/hour | "
                f"CV={best['cv_percent']:.2f}%",
                flush=True,
            )

    print(
        "\n===== Serialization Summary =====",
        flush=True,
    )

    details = report["detail_summary"]

    for key in (

        "legacy_total_pickle_bytes",

        "numerical_total_pickle_bytes",

        "summary_total_pickle_bytes",

        "total_pickle_size_reduction_percent",

        "aggregate_serialization_speedup",

        "aggregate_deserialization_speedup",

        "all_warm_caches_excluded",

    ):

        value = details[key]

        if isinstance(value, float):

            print(
                f"{key}: {value:.6f}",
                flush=True,
            )

        else:

            print(
                f"{key}: {value}",
                flush=True,
            )

    print(
        "\n===== Lazy Detail Summary =====",
        flush=True,
    )

    metrics = details["metrics"]

    for name in DETAIL_PROPERTIES:

        cold = metrics[
            f"{name}_cold_ms"
        ]["mean"]

        warm = metrics[
            f"{name}_cached_ms"
        ]["mean"]

        print(
            f"{name} | "
            f"Cold={cold:.6f}ms | "
            f"Cached={warm:.6f}ms",
            flush=True,
        )

    print(

        "Complete materialization: "

        f"{metrics['complete_materialization_ms']['mean']:.6f}ms",

        flush=True,
    )

    print(

        "Cached complete materialization: "

        f"{metrics['cached_complete_materialization_ms']['mean']:.6f}ms",

        flush=True,
    )

    print(
        f"\nFormal suite: "
        f"{report['formal_suite_seconds']:.6f}s",
        flush=True,
    )

    print(
        f"Details benchmark: "
        f"{report['details_benchmark_seconds']:.6f}s",
        flush=True,
    )

    print(
        f"Total suite: "
        f"{report['suite_seconds']:.6f}s",
        flush=True,
    )


# ==========================================
# CLI
# ==========================================

def main():

    parser = argparse.ArgumentParser(

        description=(
            "B5-2 Numerical FULL performance benchmark"
        )
    )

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
        "--output",
        default="benchmark_results",
    )

    args = parser.parse_args()

    # Reject existing reports before performing
    # expensive benchmark execution.

    verify_output_paths(
        args.output
    )

    params = load_environment(
        args.environment
    )

    report = run_benchmark(

        params=params,

        workers=args.workers,

        repeats=args.repeats,

        batch_sizes=args.batch_sizes,
    )

    paths = export_report(

        args.output,

        report,
    )

    print_report(report)

    print(
        "\n===== Output Files =====",
        flush=True,
    )

    for name, path in paths.items():

        print(
            f"{name}: {path.resolve()}",
            flush=True,
        )

    print(
        "\nALL NUMERICAL FULL BENCHMARKS PASSED",
        flush=True,
    )

    return 0


if __name__ == "__main__":

    multiprocessing.freeze_support()

    raise SystemExit(main())
