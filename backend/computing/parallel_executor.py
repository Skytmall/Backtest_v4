"""
Parallel Executor

負責獨立任務的循序、多執行緒及多程序執行。

負責獨立任務切割、批次派送及平行執行。
不負責後端選擇、數學運算及記憶體分配。
"""

from __future__ import annotations

from concurrent.futures import (
    ThreadPoolExecutor,
    ProcessPoolExecutor,
    as_completed,
)
from itertools import repeat
from typing import Any, Callable

from backend.computing.computing_profile import (
    ComputingProfile,
    ExecutionMode,
)


VERSION = "1.3.0"


def _execute_task(function, arguments):

    return function(*arguments)


def _execute_task_batch(function, arguments_batch):

    return [
        function(*arguments)
        for arguments in arguments_batch
    ]


class ParallelExecutor:

    def __init__(
        self,
        profile: ComputingProfile,
        *,
        initializer: Callable | None = None,
        initargs: tuple = (),
    ):

        if not isinstance(profile, ComputingProfile):
            raise TypeError("Invalid computing profile.")

        self._profile = profile
        self._executor = None
        self._active = False

        if initializer is not None and not callable(initializer):
            raise TypeError("Invalid worker initializer.")

        if not isinstance(initargs, tuple):
            raise TypeError("initargs must be a tuple.")

        if initializer is None and initargs:
            raise ValueError("initargs require an initializer.")

        if (
            initializer is not None
            and profile.execution not in (
                ExecutionMode.MULTITHREADING,
                ExecutionMode.MULTIPROCESSING,
            )
        ):
            raise ValueError(
                "Worker initialization requires parallel execution."
            )

        self._initializer = initializer
        self._initargs = initargs
        print(
            f"[DEBUG][Computing] ParallelExecutor execution={profile.execution.value!r} "
            f"max_workers={profile.max_workers!r}", flush=True,
        )

    def _create_executor(self):

        mode = self._profile.execution
        workers = self._profile.max_workers

        if mode == ExecutionMode.SEQUENTIAL:
            return None

        if mode == ExecutionMode.MULTITHREADING:
            return ThreadPoolExecutor(
                max_workers=workers,
                initializer=self._initializer,
                initargs=self._initargs,
            )

        if mode == ExecutionMode.MULTIPROCESSING:
            print(f"[DEBUG][Computing] ProcessPoolExecutor max_workers={workers!r}", flush=True)
            return ProcessPoolExecutor(
                max_workers=workers,
                initializer=self._initializer,
                initargs=self._initargs,
            )

        raise ValueError("Unsupported execution mode.")

    def start(self):

        if not self._active:
            self._executor = self._create_executor()
            self._active = True

        return self

    def close(self):

        try:
            if self._executor is not None:
                self._executor.shutdown(wait=True)
        finally:
            self._executor = None
            self._active = False

    @property
    def is_active(self):

        return self._active

    def __enter__(self):

        return self.start()

    def __exit__(self, exc_type, exc_value, traceback):

        self.close()
        return False

    def execute(
        self,
        function: Callable,
        tasks: list[tuple],
        progress_callback: Callable[[int, int], None] | None = None,
        *,
        batch_size: int | None = None,
    ) -> dict[str, Any]:

        if not callable(function):
            raise TypeError("Invalid task function.")

        if not isinstance(tasks, list):
            raise TypeError("Tasks must be a list.")

        if not all(isinstance(task, tuple) for task in tasks):
            raise TypeError("Task arguments must be tuples.")

        if batch_size is None:
            batch_size = self._profile.batch_size

        if batch_size is None:
            batch_size = 1

        if type(batch_size) is not int or batch_size <= 0:
            raise ValueError("Invalid batch size.")

        mode = self._profile.execution
        workers = self._profile.max_workers

        effective_batch_size = (
            1
            if mode == ExecutionMode.SEQUENTIAL
            else batch_size
        )

        task_count = len(tasks)

        batch_count = (
            task_count + effective_batch_size - 1
        ) // effective_batch_size

        if not tasks:

            results = []

        elif mode == ExecutionMode.SEQUENTIAL:

            results = []

            for task in tasks:

                results.append(function(*task))

                if progress_callback is not None:

                    progress_callback(
                        len(results),
                        task_count,
                    )

        elif self._active:

            results = self._run_parallel(
                self._executor,
                function,
                tasks,
                progress_callback,
                effective_batch_size,
            )

        else:

            with self._create_executor() as executor:

                results = self._run_parallel(
                    executor,
                    function,
                    tasks,
                    progress_callback,
                    effective_batch_size,
                )

        return {
            "status": "completed",
            "execution": mode.value,
            "max_workers": workers,
            "task_count": task_count,
            "batch_size": effective_batch_size,
            "batch_count": batch_count,
            "results": results,
        }

    @staticmethod
    def _run_parallel(
        executor,
        function,
        tasks,
        progress_callback,
        batch_size=1,
    ):

        if batch_size == 1:

            if progress_callback is None:

                return list(
                    executor.map(
                        _execute_task,
                        repeat(function),
                        tasks,
                    )
                )

            futures = {
                executor.submit(
                    _execute_task,
                    function,
                    task,
                ): index

                for index, task in enumerate(tasks)
            }

            results = [None] * len(tasks)

            for completed, future in enumerate(
                as_completed(futures),
                1,
            ):

                results[futures[future]] = (
                    future.result()
                )

                progress_callback(
                    completed,
                    len(tasks),
                )

            return results

        batches = [
            tasks[start:start + batch_size]

            for start in range(
                0,
                len(tasks),
                batch_size,
            )
        ]

        if progress_callback is None:

            results = []

            for batch_results in executor.map(
                _execute_task_batch,
                repeat(function),
                batches,
            ):

                results.extend(batch_results)

            return results

        futures = {
            executor.submit(
                _execute_task_batch,
                function,
                batch,
            ): (
                index * batch_size,
                len(batch),
            )

            for index, batch in enumerate(batches)
        }

        results = [None] * len(tasks)

        completed = 0

        for future in as_completed(futures):

            start, expected_count = futures[future]

            batch_results = future.result()

            if len(batch_results) != expected_count:

                raise RuntimeError(
                    "Batch result count mismatch."
                )

            end = start + expected_count

            results[start:end] = batch_results

            completed += expected_count

            progress_callback(
                completed,
                len(tasks),
            )

        return results


def get_parallel_executor_info() -> dict[str, Any]:
    """
    取得平行運算執行器資訊。

    @debug
    """

    return {
        "module": "parallel_executor",
        "version": VERSION,
        "supported_execution": [
            "sequential",
            "multithreading",
            "multiprocessing",
        ],
        "preserve_result_order": True,
        "automatic_fallback": False,
        "persistent_executor": True,
        "context_manager": True,
        "task_batching": True,
        "batch_size_override": True,
        "default_batch_size": 1,
        "batch_progress_reporting": True,
        "batch_result_order_preserved": True,
        "thread_initializer": True,
        "process_initializer": True,
    }
