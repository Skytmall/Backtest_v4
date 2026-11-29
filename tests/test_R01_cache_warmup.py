"""R01-6.2 multiprocessing factor cache diagnostics."""

import json
import multiprocessing
import time
import traceback
import statistics

from pathlib import Path
from datetime import datetime

import benchmarks.benchmark_numerical_full_result as bench


ROOT = Path(__file__).resolve().parents[1]

ENVIRONMENT = (
    ROOT / "workspace" / "environments"
    / "MA_test_env.json"
)

WORKERS = (8, 12, 16)

BATCH_SIZE = 8
EXPECTED_TASKS = 121

MAX_WARMUP = 10
REQUIRED_CLEAN_ROUNDS = 2
FORMAL_REPEATS = 3

OUTPUT = ROOT / "B5-3_R01_6_2_cache.json"

CHECKPOINT = ROOT / "B5-3_R01_6_2_rounds.jsonl"


def main():

    for path in (OUTPUT, CHECKPOINT):

        if path.exists():
            raise FileExistsError(path)

    started = time.perf_counter()

    baseline = bench.baseline

    params = dict(
        bench.load_environment(
            ENVIRONMENT
        )
    )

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

    assert len(frame) == 2429

    summary_tasks = bench.build_tasks(
        params,
        "summary",
    )

    legacy_tasks = bench.build_tasks(
        params,
        "legacy_full",
    )

    tasks = bench.build_tasks(
        params,
        "numerical_full",
    )

    summary_reference = (
        baseline.create_reference(
            frame,
            summary_tasks,
        )
    )

    legacy_reference = (
        baseline.create_reference(
            frame,
            legacy_tasks,
        )
    )

    bench.verify_types(
        summary_reference,
        "summary",
    )

    bench.verify_types(
        legacy_reference,
        "legacy_full",
    )

    original_round = baseline.run_round
    original_warmup = baseline.warmup
    original_compare = baseline.compare_results
    original_monitor = baseline.ResourceMonitor

    reports = []

    current = None

    def save_record(phase, record):

        counters = record[
            "profiling_report"
        ]["counters"]

        row = {
            "phase": phase,

            "workers":
                record["workers"],

            "repeat":
                record["repeat"],

            "active_workers":
                record["active_workers"],

            "task_count":
                record["task_count"],

            "seconds":
                record["seconds"],

            "factor_cache_hit":
                counters.get(
                    "factor_cache_hit", 0
                ),

            "factor_cache_miss":
                counters.get(
                    "factor_cache_miss", 0
                ),

            "factor_calculated":
                counters.get(
                    "factor_calculated", 0
                ),

            "warm_cache_complete":
                record["warm_cache_complete"],

            "record": record,
        }

        with CHECKPOINT.open(
            "a",
            encoding="utf-8",
        ) as handle:

            handle.write(
                json.dumps(
                    row,
                    ensure_ascii=False,
                    default=str,
                ) + "\n"
            )

        return row


    def verify_record(record):

        assert record["task_count"] == EXPECTED_TASKS
        assert record["failed_count"] == 0

        assert record["consistent"]
        assert record["zero_copy_verified"]
        assert record["worker_lazy_verified"]
        assert record["cold_result_verified"]

        assert record["zero_copy_tasks"] == EXPECTED_TASKS
        assert record["history_copy_fallback_tasks"] == 0

        return True


    def adaptive_round(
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

        arguments = {
            "engine": engine,
            "tasks": tasks,
            "reference": reference,
            "execution": execution,
            "workers": workers,
            "warmed_workers": warmed_workers,
            "batch_size": batch_size,
            "repeat": repeat,
            "require_warm": require_warm,
        }

        # Preserve original settling rounds.

        if repeat < 0:

            record = bench.run_round(
                **arguments
            )

            row = save_record(
                "original_settling",
                record,
            )

            current[
                "original_settling"
            ].append(row)

            verify_record(record)

            return record

        # Extend warmup on the SAME worker pool,
        # before the first formal round.

        if (
            repeat == 1
            and not current["warmup_attempted"]
        ):

            current["warmup_attempted"] = True

            clean_streak = 0

            warm_start = time.perf_counter()

            for index in range(
                1, MAX_WARMUP + 1
            ):

                warm_args = dict(arguments)

                warm_args["repeat"] = -100 - index

                warm_args["batch_size"] = BATCH_SIZE

                warm_record = bench.run_round(
                    **warm_args
                )

                row = save_record(
                    "additional_warmup",
                    warm_record,
                )

                current[
                    "additional_warmup"
                ].append(row)

                verify_record(warm_record)

                if warm_record[
                    "warm_cache_complete"
                ]:

                    clean_streak += 1

                else:

                    clean_streak = 0

                print(
                    f"[CACHE WARMUP] "
                    f"Workers={workers} | "
                    f"Round={index} | "
                    f"Misses={row['factor_cache_miss']} | "
                    f"Calculated={row['factor_calculated']} | "
                    f"Clean streak={clean_streak}",
                    flush=True,
                )

                if (
                    clean_streak
                    >= REQUIRED_CLEAN_ROUNDS
                ):

                    current[
                        "warmup_converged"
                    ] = True

                    break

            current["additional_warmup_seconds"] = (
                time.perf_counter() - warm_start
            )

        record = bench.run_round(
            **arguments
        )

        row = save_record(
            "formal",
            record,
        )

        current["formal"].append(row)

        verify_record(record)

        return record


    baseline.warmup = bench.warmup

    baseline.run_round = adaptive_round

    baseline.compare_results = (
        bench.create_verifier(
            "numerical_full",
            summary_reference,
        )
    )

    baseline.ResourceMonitor = (
        bench.ExtendedResourceMonitor
    )

    try:

        for workers in WORKERS:

            current = {
                "workers": workers,

                "warmup_attempted": False,
                "warmup_converged": False,

                "original_settling": [],
                "additional_warmup": [],
                "formal": [],

                "status": "RUNNING",
            }

            reports.append(current)

            print(
                f"\n===== WORKERS {workers} =====",
                flush=True,
            )

            try:

                session = baseline.run_session(
                    frame=frame,
                    tasks=tasks,
                    reference=legacy_reference,
                    execution="multiprocessing",
                    workers=workers,
                    repeats=FORMAL_REPEATS,
                    batch_sizes=(BATCH_SIZE,),
                )

                formal = current["formal"]

                assert len(formal) == FORMAL_REPEATS

                misses = sum(
                    row["factor_cache_miss"]
                    for row in formal
                )

                calculated = sum(
                    row["factor_calculated"]
                    for row in formal
                )

                current["formal_cache_misses"] = misses

                current[
                    "formal_factor_calculated"
                ] = calculated

                current[
                    "formal_task_count"
                ] = sum(
                    row["task_count"]
                    for row in formal
                )

                current[
                    "additional_warmup_count"
                ] = len(
                    current["additional_warmup"]
                )

                current[
                    "mean_formal_seconds"
                ] = statistics.mean(
                    row["seconds"]
                    for row in formal
                )

                current[
                    "throughput_per_hour"
                ] = (
                    EXPECTED_TASKS * 3600
                    / current["mean_formal_seconds"]
                )

                current[
                    "session_seconds"
                ] = session["session_seconds"]

                current[
                    "correctness_verified"
                ] = True

                current["status"] = (
                    "PASS"
                    if (
                        current["warmup_converged"]
                        and misses == 0
                        and calculated == 0
                    )
                    else "CACHE_REVIEW_REQUIRED"
                )

            except Exception:

                current["status"] = "ERROR"

                current["traceback"] = (
                    traceback.format_exc()
                )

                print(
                    current["traceback"],
                    flush=True,
                )

            print(
                f"WORKERS={workers} | "
                f"STATUS={current['status']} | "
                f"WARMUP ROUNDS="
                f"{len(current['additional_warmup'])} | "
                f"FORMAL MISSES="
                f"{current.get('formal_cache_misses')}",
                flush=True,
            )

    finally:

        baseline.run_round = original_round

        baseline.warmup = original_warmup

        baseline.compare_results = original_compare

        baseline.ResourceMonitor = original_monitor

        all_passed = (
            len(reports) == len(WORKERS)
            and all(
                row["status"] == "PASS"
                for row in reports
            )
        )

        report = {
            "stage": "B5-3.4",
            "issue": "R01",
            "phase": "cache_warmup_diagnostics",

            "instrument": instrument,
            "market_bars": len(frame),

            "workers": list(WORKERS),

            "batch_size": BATCH_SIZE,

            "max_additional_warmup_rounds":
                MAX_WARMUP,

            "required_clean_rounds":
                REQUIRED_CLEAN_ROUNDS,

            "formal_repeats":
                FORMAL_REPEATS,

            "sessions": reports,

            "elapsed_seconds":
                time.perf_counter() - started,

            "all_passed": all_passed,
        }

        with OUTPUT.open(
            "x", encoding="utf-8"
        ) as handle:

            json.dump(
                report,
                handle,
                ensure_ascii=False,
                indent=2,
                default=str,
            )

    print("\n===== CACHE DIAGNOSTIC SUMMARY =====")

    for row in reports:

        print(
            f"Workers={row['workers']} | "
            f"Status={row['status']} | "
            f"Converged={row['warmup_converged']} | "
            f"Formal misses="
            f"{row.get('formal_cache_misses')} | "
            f"Throughput/hour="
            f"{row.get('throughput_per_hour', 0):,.0f}"
        )

    print(f"REPORT: {OUTPUT}")

    if any(
        row["status"] == "ERROR"
        for row in reports
    ):
        return 1

    return 0 if all_passed else 2


if __name__ == "__main__":

    multiprocessing.freeze_support()

    raise SystemExit(main())

