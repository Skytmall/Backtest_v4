
"""Generic task batching verification."""

from __future__ import annotations

import multiprocessing
import time

from backend.computing.computing_engine import ComputingEngine

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)


BATCH_SIZES = (1, 2, 4, 8, 16, 32)


def calculate(a, b):

    time.sleep((a % 3) * 0.001)

    return a * a + b


def failing_task(value):

    if value == 5:
        raise ValueError("Expected task failure.")

    return value


def nullable_task(value):

    if value % 2 == 0:
        return None

    return value


def main():

    tasks = [
        (i, i + 1)
        for i in range(121)
    ]

    expected = [
        a * a + b
        for a, b in tasks
    ]

    for mode in (
        ExecutionMode.SEQUENTIAL,
        ExecutionMode.MULTITHREADING,
        ExecutionMode.MULTIPROCESSING,
    ):

        workers = (
            1
            if mode == ExecutionMode.SEQUENTIAL
            else 8
        )

        profile = ComputingProfile(
            backend=ComputingBackend.NUMPY,
            execution=mode,
            max_workers=workers,
            batch_size=4,
        )

        print(f"\n[{mode.value}]", flush=True)

        with ComputingEngine(profile) as engine:

            default_result = engine.execute_tasks(
                calculate,
                tasks,
            )

            assert default_result["results"] == expected

            assert default_result["batch_size"] == (
                1
                if mode == ExecutionMode.SEQUENTIAL
                else 4
            )

            for batch_size in BATCH_SIZES:

                progress = []

                def callback(completed, total):

                    progress.append(
                        (completed, total)
                    )

                effective = (
                    1
                    if mode == ExecutionMode.SEQUENTIAL
                    else batch_size
                )

                expected_batches = (
                    len(tasks) + effective - 1
                ) // effective

                for use_callback in (False, True):

                    progress.clear()

                    result = engine.execute_tasks(
                        calculate,
                        tasks,
                        progress_callback=(
                            callback
                            if use_callback
                            else None
                        ),
                        batch_size=batch_size,
                    )

                    assert result["results"] == expected

                    assert result["task_count"] == 121

                    assert result["batch_size"] == effective

                    assert (
                        result["batch_count"]
                        == expected_batches
                    )

                    if use_callback:

                        assert progress[-1] == (121, 121)

                        assert len(progress) == expected_batches

                        assert all(
                            total == 121
                            for _, total in progress
                        )

                        assert all(
                            left[0] < right[0]

                            for left, right in zip(
                                progress,
                                progress[1:],
                            )
                        )

                print(
                    f"Batch={batch_size:2d} | "
                    f"Batches={expected_batches:3d} | "
                    "PASS",
                    flush=True,
                )

            for batch_size in (1, 8):

                empty = engine.execute_tasks(
                    calculate,
                    [],
                    batch_size=batch_size,
                )

                assert empty["results"] == []
                assert empty["batch_count"] == 0

                nullable = engine.execute_tasks(
                    nullable_task,
                    [(i,) for i in range(13)],
                    batch_size=batch_size,
                )

                assert nullable["results"] == [
                    None if i % 2 == 0 else i
                    for i in range(13)
                ]

                for callback_enabled in (False, True):

                    try:

                        engine.execute_tasks(
                            failing_task,
                            [(i,) for i in range(13)],
                            progress_callback=(
                                callback
                                if callback_enabled
                                else None
                            ),
                            batch_size=batch_size,
                        )

                    except ValueError as exc:

                        assert str(exc) == (
                            "Expected task failure."
                        )

                    else:

                        raise AssertionError(
                            "Task exception was suppressed."
                        )

                recovered = engine.execute_tasks(
                    calculate,
                    tasks,
                    batch_size=batch_size,
                )

                assert recovered["results"] == expected

            for invalid_size in (0, -1, True, 1.5):

                try:

                    engine.execute_tasks(
                        calculate,
                        tasks,
                        batch_size=invalid_size,
                    )

                except ValueError:

                    pass

                else:

                    raise AssertionError(
                        "Invalid batch size accepted."
                    )

            print(
                "Empty tasks: PASS\n"
                "Nullable results: PASS\n"
                "Exception propagation: PASS\n"
                "Executor recovery: PASS\n"
                "Invalid batch sizes: PASS",
                flush=True,
            )

    print("\nALL TESTS PASSED")


if __name__ == "__main__":

    multiprocessing.freeze_support()

    main()
