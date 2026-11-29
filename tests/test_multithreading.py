
"""Multithreading correctness tests for Backtest_v4."""

from __future__ import annotations

import os
import time
import threading

from concurrent.futures import ThreadPoolExecutor

import numpy as np

from backend.computing.computing_engine import ComputingEngine

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)

from backend.backtest.backtest_task import (
    initialize_shared_backtest_worker,
    warmup_backtest_worker,
    get_initialized_worker_market_info,
)

from backend.backtest.backtest_batch_executor import (
    BacktestBatchExecutor,
)

from backend.backtest.worker_market_manager import (
    WorkerMarketManager,
)

from backend.factors.factor_cache import FactorCache

from backend.backtest.numerical.numerical_market_data import (
    PreparedMarketContext,
)

from backend.backtest.numerical.numerical_jit import (
    get_numba_backtest_kernel,
)

from backend.computing.backends.numpy_backend import (
    NumPyBackend,
)

from backend.backtest.backtest_profiler import (
    BacktestProfiler,
    activate_profiler,
    aggregate_profiles,
)

from tests.test_backtest_task_plan import (
    make_test_markets,
    create_plan,
    create_reference,
    verify_execution,
)

from benchmarks.benchmark_workers import compare_results


WORKERS = 8
TIMEOUT = 120
BATCH_SIZES = (1, 4, 16)


def passed(message):
    print(f"{message}: PASS", flush=True)


def run_parallel(function):
    with ThreadPoolExecutor(
        max_workers=WORKERS
    ) as executor:

        futures = [
            executor.submit(function, index)
            for index in range(WORKERS)
        ]

        return [
            future.result(timeout=TIMEOUT)
            for future in futures
        ]


# ==========================================
# 1. Worker initialization
# ==========================================

def test_worker_initialization(markets):

    manager = WorkerMarketManager(markets)
    barrier = threading.Barrier(WORKERS)

    profile = ComputingProfile(
        backend=ComputingBackend.NUMPY,
        execution=ExecutionMode.MULTITHREADING,
        max_workers=WORKERS,
    )

    def inspect_worker():

        info = get_initialized_worker_market_info()

        barrier.wait(timeout=TIMEOUT)

        return info

    with ComputingEngine(
        profile,
        initializer=initialize_shared_backtest_worker,
        initargs=(manager,),
    ) as engine:

        rows = engine.execute_tasks(
            inspect_worker,
            [()] * WORKERS,
            batch_size=1,
        )["results"]

    assert len(rows) == WORKERS
    assert all(row["initialized"] for row in rows)

    assert {
        row["pid"] for row in rows
    } == {os.getpid()}

    assert len({
        row["thread_id"] for row in rows
    }) == WORKERS

    assert len({
        row["worker_id"] for row in rows
    }) == WORKERS

    expected = manager.get_info()["snapshots"]

    assert all(
        row["snapshots"] == expected
        for row in rows
    )

    passed("Worker initialization and identity")


# ==========================================
# 2. Worker state isolation
# ==========================================

def test_worker_isolation(markets):

    managers = [
        WorkerMarketManager(markets)
        for _ in range(WORKERS)
    ]

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        manager = managers[index]

        initialize_shared_backtest_worker(
            manager
        )

        barrier.wait(timeout=TIMEOUT)

        info = get_initialized_worker_market_info()

        assert info["snapshots"] == (
            manager.get_info()["snapshots"]
        )

        return info

    rows = run_parallel(worker)

    assert len({
        tuple(sorted(row["snapshots"].items()))
        for row in rows
    }) == WORKERS

    passed("Thread-local worker state isolation")


# ==========================================
# 3. Profiler isolation
# ==========================================

def test_profiler():

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        profiler = BacktestProfiler()

        with activate_profiler(profiler):

            profiler.count(
                "worker_marker",
                index + 1,
            )

            barrier.wait(timeout=TIMEOUT)

        report = profiler.report()

        assert report["counters"] == {
            "worker_marker": index + 1,
        }

        return report

    profiles = run_parallel(worker)
    report = aggregate_profiles(profiles)

    assert report["worker_count"] == WORKERS
    assert report["task_count"] == WORKERS

    assert report["counters"]["worker_marker"] == (
        sum(range(1, WORKERS + 1))
    )

    passed("Profiler isolation and aggregation")


# ==========================================
# 4. Shared market preparation
# ==========================================

def test_shared_market(markets):

    manager = WorkerMarketManager(markets)
    instrument = next(iter(markets))

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        backend = NumPyBackend()

        barrier.wait(timeout=TIMEOUT)

        return manager.prepare(
            backend,
            instrument,
        )

    rows = run_parallel(worker)

    context, market_data = rows[0]

    assert all(
        row[0] is context
        and row[1] is market_data
        for row in rows
    )

    assert manager.get_info()[
        "prepared_count"
    ] == 1

    barrier = threading.Barrier(WORKERS)

    def copy_worker(index):

        barrier.wait(timeout=TIMEOUT)

        history = context.copy_history(
            market_data
        )

        history["close"] = index + 1

        return history

    histories = run_parallel(copy_worker)

    for index, history in enumerate(histories):

        assert (
            history["close"] == index + 1
        ).all()

    original = context.copy_history(
        market_data
    )

    np.testing.assert_array_equal(
        original["close"].astype(float).to_numpy(),
        market_data.close_prices,
    )

    passed("Shared market preparation and history isolation")


# ==========================================
# 5. Concurrent factor cache
# ==========================================

def test_factor_cache_concurrency():

    cache = FactorCache(
        max_entries=16,
        max_bytes=4096,
    )

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        barrier.wait(timeout=TIMEOUT)

        for iteration in range(200):

            key = (index, iteration % 8)

            values = np.full(
                32,
                index + iteration,
                dtype=np.float64,
            )

            assert cache.put(key, values)

            cached = cache.get(key)

            # Other threads may evict this key
            # between put() and get().

            if cached is not None:

                np.testing.assert_array_equal(
                    cached,
                    values,
                )

                assert not cached.flags.writeable

            stats = cache.get_statistics()

            assert 0 <= stats["entries"] <= 16

            assert (
                0 <= stats["used_bytes"] <= 4096
            )

    run_parallel(worker)

    stats = cache.get_statistics()

    assert stats["hits"] + stats["misses"] == (
        WORKERS * 200
    )

    assert stats["used_bytes"] == (
        stats["entries"] * 32 * 8
    )

    assert stats["evictions"] > 0

    cache.clear()

    assert cache.get_statistics()["entries"] == 0
    assert cache.get_statistics()["used_bytes"] == 0

    passed("Concurrent FactorCache access and limits")


# ==========================================
# 6. Single-flight reuse
# ==========================================

def test_single_flight(markets):

    instrument = next(iter(markets))

    context = PreparedMarketContext(
        instrument,
        markets[instrument],
    )

    barrier = threading.Barrier(WORKERS)

    def get_engine(index):

        barrier.wait(timeout=TIMEOUT)

        return context.get_factor_engine(
            context.market_data
        )

    engines = run_parallel(get_engine)

    factors = engines[0]

    assert all(
        engine is factors
        for engine in engines
    )

    request = factors.factor(
        "pandas_sma",
        {"value": factors.field("close")},
        {"period": 10},
    )

    original = factors._calculate_uncached

    calculation_count = 0
    count_lock = threading.Lock()

    owner_started = threading.Event()
    release_owner = threading.Event()

    def controlled_calculation(request):

        nonlocal calculation_count

        with count_lock:

            calculation_count += 1

        owner_started.set()

        if not release_owner.wait(TIMEOUT):

            raise TimeoutError(
                "Factor release timeout."
            )

        return original(request)

    factors._calculate_uncached = (
        controlled_calculation
    )

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        profiler = BacktestProfiler()

        barrier.wait(timeout=TIMEOUT)

        with activate_profiler(profiler):

            values = factors.evaluate(request)

        return values, profiler.report()

    try:

        with ThreadPoolExecutor(
            max_workers=WORKERS
        ) as executor:

            futures = [
                executor.submit(worker, index)
                for index in range(WORKERS)
            ]

            try:

                assert owner_started.wait(TIMEOUT)

                deadline = time.monotonic() + TIMEOUT

                while (
                    factors.get_cache_statistics()[
                        "misses"
                    ] < WORKERS
                ):

                    if time.monotonic() >= deadline:

                        raise TimeoutError(
                            "Single-flight waiters missing."
                        )

                    time.sleep(0.001)

            finally:

                release_owner.set()

            rows = [
                future.result(timeout=TIMEOUT)
                for future in futures
            ]

    finally:

        factors._calculate_uncached = original

    assert calculation_count == 1

    reference = rows[0][0]

    for values, _ in rows:

        np.testing.assert_array_equal(
            values,
            reference,
        )

        assert not values.flags.writeable

    report = aggregate_profiles([
        profile for _, profile in rows
    ])

    counters = report["counters"]

    assert counters["factor_calculated"] == 1

    assert counters["factor_inflight_wait"] == (
        WORKERS - 1
    )

    assert counters["factor_inflight_reuse"] == (
        WORKERS - 1
    )

    assert factors.get_cache_statistics()[
        "inflight"
    ] == 0

    passed("Shared factor engine and single-flight reuse")


# ==========================================
# 7. Single-flight exception propagation
# ==========================================

def test_single_flight_exception(markets):

    instrument = next(iter(markets))

    context = PreparedMarketContext(
        instrument,
        markets[instrument],
    )

    factors = context.get_factor_engine(
        context.market_data
    )

    request = factors.factor(
        "pandas_sma",
        {"value": factors.field("close")},
        {"period": 12},
    )

    original = factors._calculate_uncached

    owner_started = threading.Event()
    release_owner = threading.Event()

    def failing_calculation(request):

        owner_started.set()

        if not release_owner.wait(TIMEOUT):

            raise TimeoutError(
                "Factor release timeout."
            )

        raise ValueError(
            "Controlled factor failure."
        )

    factors._calculate_uncached = (
        failing_calculation
    )

    barrier = threading.Barrier(WORKERS)

    def worker(index):

        barrier.wait(timeout=TIMEOUT)

        try:

            factors.evaluate(request)

        except ValueError as exc:

            return str(exc)

        raise AssertionError(
            "Expected factor failure."
        )

    try:

        with ThreadPoolExecutor(
            max_workers=WORKERS
        ) as executor:

            futures = [
                executor.submit(worker, index)
                for index in range(WORKERS)
            ]

            try:

                assert owner_started.wait(TIMEOUT)

                deadline = time.monotonic() + TIMEOUT

                while (
                    factors.get_cache_statistics()[
                        "misses"
                    ] < WORKERS
                ):

                    if time.monotonic() >= deadline:

                        raise TimeoutError(
                            "Exception waiters missing."
                        )

                    time.sleep(0.001)

            finally:

                release_owner.set()

            errors = [
                future.result(timeout=TIMEOUT)
                for future in futures
            ]

    finally:

        factors._calculate_uncached = original

    assert errors == [
        "Controlled factor failure."
    ] * WORKERS

    stats = factors.get_cache_statistics()

    assert stats["inflight"] == 0
    assert stats["entries"] == 0

    values = factors.evaluate(request)

    assert len(values) == context.bar_count
    assert not values.flags.writeable

    assert factors.get_cache_statistics()[
        "entries"
    ] == 1

    passed("Single-flight exception propagation and retry")


# ==========================================
# 8. JIT shared initialization
# ==========================================

def test_jit_initialization(markets):

    barrier = threading.Barrier(WORKERS)

    def get_dispatcher(index):

        barrier.wait(timeout=TIMEOUT)

        return get_numba_backtest_kernel()

    dispatchers = run_parallel(
        get_dispatcher
    )

    kernel = dispatchers[0]

    assert all(
        dispatcher is kernel
        for dispatcher in dispatchers
    )

    assert not kernel.nopython_signatures, (
        "Run this test in a fresh Python process."
    )

    manager = WorkerMarketManager(markets)

    barrier = threading.Barrier(WORKERS)

    plan = create_plan(
        markets,
        "numba",
        "summary",
    )

    task = plan.tasks[0]
    arguments = task.worker_arguments()

    profile = ComputingProfile(
        backend=ComputingBackend.NUMBA,
        execution=ExecutionMode.MULTITHREADING,
        max_workers=WORKERS,
    )

    with ComputingEngine(
        profile,
        initializer=initialize_shared_backtest_worker,
        initargs=(manager, barrier),
    ) as engine:

        responses = engine.execute_tasks(
            warmup_backtest_worker,
            [arguments] * WORKERS,
            batch_size=1,
        )["results"]

    assert len({
        row["worker_id"]
        for row in responses
    }) == WORKERS

    reports = [
        row["profiling_report"]
        for row in responses
    ]

    report = aggregate_profiles(reports)
    counters = report["counters"]

    assert counters["jit_first_calls"] == 1

    assert (
        counters.get("jit_disk_cache_hit", 0)
        + counters.get("jit_disk_cache_miss", 0)
    ) == 1

    assert counters["prepared_market_created"] == 1

    assert counters["factor_engine_created"] == 1

    assert counters["initialized_workers"] == WORKERS

    assert len(kernel.nopython_signatures) == 1

    reference = responses[0]["result"]

    for response in responses:

        compare_results(
            [reference],
            [response["result"]],
        )

    for item in reports:

        assert item["cpu_clock"] == (
            "thread_time_ns"
        )

        assert item["cpu_seconds"] >= 0

    passed("Shared JIT dispatcher and first-call synchronization")


# ==========================================
# 9. Backtest equivalence
# ==========================================

def test_backtest_equivalence(markets, backend):

    profile = ComputingProfile(
        backend=ComputingBackend(backend),
        execution=ExecutionMode.MULTITHREADING,
        max_workers=WORKERS,
        batch_size=1,
    )

    with BacktestBatchExecutor(
        markets,
        profile,
    ) as executor:

        for result_mode in ("summary", "full"):

            plan = create_plan(
                markets,
                backend,
                result_mode,
            )

            reference = create_reference(
                markets,
                plan,
            )

            for batch_size in BATCH_SIZES:

                progress = []

                report = executor.execute(
                    plan,
                    batch_size=batch_size,
                    profiling=True,
                    progress_callback=(
                        lambda done, total:
                        progress.append((done, total))
                    ),
                )

                verify_execution(
                    plan,
                    report,
                    reference,
                )

                assert report["execution"] == (
                    "multithreading"
                )

                assert report["workers"] == WORKERS

                assert report["batch_count"] == (
                    (
                        plan.task_count
                        + batch_size - 1
                    ) // batch_size
                )

                assert progress[-1] == (
                    plan.task_count,
                    plan.task_count,
                )

                profiles = [
                    item.profiling_report
                    for item in report["results"]
                ]

                assert all(
                    item["pid"] == os.getpid()
                    for item in profiles
                )

                assert all(
                    item["cpu_clock"] == "thread_time_ns"
                    for item in profiles
                )

                counters = aggregate_profiles(
                    profiles
                )["counters"]

                assert counters.get(
                    "factor_strategy_used", 0
                ) == plan.task_count

                if (
                    result_mode == "full"
                    or batch_size != BATCH_SIZES[0]
                ):

                    assert counters.get(
                        "factor_cache_miss", 0
                    ) == 0

                    assert counters.get(
                        "factor_calculated", 0
                    ) == 0

                    assert counters.get(
                        "prepared_market_created", 0
                    ) == 0

                print(
                    f"{backend.upper()} | "
                    f"{result_mode.upper()} | "
                    f"Batch={batch_size} | "
                    f"Tasks={plan.task_count} | "
                    f"Execute="
                    f"{report['execution_seconds']:.6f}s | "
                    f"PASS",
                    flush=True,
                )

        info = executor.get_shared_market_info()

        assert info["enabled"]

        assert info["prepared_count"] == len(markets)

    assert not executor.get_shared_market_info()[
        "enabled"
    ]

    passed(f"{backend.upper()} backtest equivalence")


# ==========================================
# 10. Session lifecycle
# ==========================================

def test_session_lifecycle(markets):

    profile = ComputingProfile(
        backend=ComputingBackend.NUMPY,
        execution=ExecutionMode.MULTITHREADING,
        max_workers=WORKERS,
    )

    plan = create_plan(
        markets,
        "numpy",
        "summary",
    )

    reference = create_reference(
        markets,
        plan,
    )

    executor = BacktestBatchExecutor(
        markets,
        profile,
    )

    snapshots = []

    for iteration in range(2):

        with executor:

            report = executor.execute(
                plan,
                profiling=True,
            )

            verify_execution(
                plan,
                report,
                reference,
            )

            snapshots.append(
                executor.get_shared_market_info()[
                    "snapshots"
                ]
            )

        assert not executor.get_shared_market_info()[
            "enabled"
        ]

    assert snapshots[0] != snapshots[1]

    executor.close()

    passed("Session close and restart")


# ==========================================
# Main
# ==========================================

def main():

    start = time.perf_counter()

    markets = make_test_markets()

    tests = [
        (
            "Worker initialization",
            lambda: test_worker_initialization(markets),
        ),
        (
            "Worker isolation",
            lambda: test_worker_isolation(markets),
        ),
        (
            "Profiler",
            test_profiler,
        ),
        (
            "Shared market",
            lambda: test_shared_market(markets),
        ),
        (
            "Concurrent cache",
            test_factor_cache_concurrency,
        ),
        (
            "Single-flight",
            lambda: test_single_flight(markets),
        ),
        (
            "Exception propagation",
            lambda: test_single_flight_exception(markets),
        ),
        (
            "JIT initialization",
            lambda: test_jit_initialization(markets),
        ),
        (
            "Backtest equivalence",
            lambda: [
                test_backtest_equivalence(
                    markets, backend
                )
                for backend in ("numpy", "numba")
            ],
        ),
        (
            "Session lifecycle",
            lambda: test_session_lifecycle(markets),
        ),
    ]

    print(
        f"Workers: {WORKERS}",
        flush=True,
    )

    for index, (name, function) in enumerate(
        tests, 1
    ):

        print(
            f"\n[{index}/{len(tests)}] {name}...",
            flush=True,
        )

        function()

    print(
        f"\nElapsed: "
        f"{time.perf_counter() - start:.6f}s",
        flush=True,
    )

    print(
        "ALL TESTS PASSED",
        flush=True,
    )


if __name__ == "__main__":

    main()
