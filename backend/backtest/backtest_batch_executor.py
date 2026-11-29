
"""Execute identified backtest plans through ComputingEngine."""

from __future__ import annotations

from collections.abc import Mapping
from time import perf_counter

from backend.backtest.backtest_task_plan import (
    BacktestTaskPlan,
    BacktestTaskResult,
)

from backend.backtest.backtest_task import (
    initialize_backtest_worker,
    initialize_shared_backtest_worker,
    run_backtest_task,
    run_initialized_backtest_task,
    run_profiled_backtest_task,
    run_profiled_initialized_backtest_task,
)

from backend.computing.computing_engine import ComputingEngine

from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)

from backend.backtest.worker_market_manager import (
    WorkerMarketManager,
)


__version__ = "1.1.0"


def execute_identified_worker_task(
    task,
    profiling=False,
):

    arguments = task.worker_arguments()

    if profiling:

        row, report = (
            run_profiled_initialized_backtest_task(
                *arguments
            )
        )

    else:

        row = run_initialized_backtest_task(
            *arguments
        )

        report = None

    return task.task_id, row, report


def execute_identified_independent_task(
    task,
    frame,
    profiling=False,
):

    arguments = (

        task.instrument,

        frame,

        task.strategy_key,

        task.parameters,

        task.settings,
    )

    if profiling:

        row, report = run_profiled_backtest_task(
            *arguments
        )

    else:

        row = run_backtest_task(
            *arguments
        )

        report = None

    return task.task_id, row, report


def collect_task_results(
    plan,
    responses,
):

    if len(responses) != plan.task_count:

        raise RuntimeError(
            "Backtest result count mismatch."
        )

    expected = {
        task.task_id: task
        for task in plan.tasks
    }

    if len(expected) != plan.task_count:
        raise ValueError("Duplicate task identifiers.")

    collected = {}

    for task_id, row, report in responses:

        if task_id not in expected:
            raise RuntimeError(
                f"Unknown result ID: {task_id}"
            )

        if task_id in collected:
            raise RuntimeError(
                f"Duplicate result ID: {task_id}"
            )

        task = expected[task_id]

        parameters, result, error = row

        if parameters != task.parameters:
            raise RuntimeError(
                f"Result parameter mismatch: {task_id}"
            )

        if result is None and error is None:
            raise RuntimeError(
                f"Missing task result: {task_id}"
            )

        if result is not None and error is not None:
            raise RuntimeError(
                f"Conflicting task result: {task_id}"
            )

        collected[task_id] = BacktestTaskResult(

            task=task,

            result=result,

            error=error,

            profiling_report=report,
        )

    return [

        collected[task.task_id]

        for task in plan.tasks
    ]


class BacktestBatchExecutor:

    """Execute plans through a persistent computing session.

    Supports sequential, multithreading and
    multiprocessing execution.

    Thread workers share session-owned market resources.
    Process workers retain independent market resources.

    Market data must remain unchanged during the session.
    """

    def __init__(
        self,
        markets,
        profile,
    ):

        if not isinstance(markets, Mapping) or not markets:
            raise TypeError("Invalid market mapping.")

        if not isinstance(profile, ComputingProfile):
            raise TypeError("Invalid computing profile.")

        if profile.backend not in (
            ComputingBackend.PYTHON,
            ComputingBackend.NUMPY,
            ComputingBackend.NUMBA,
        ):

            raise ValueError(
                "Unsupported backtest backend."
            )

        if profile.execution not in (
            ExecutionMode.SEQUENTIAL,
            ExecutionMode.MULTITHREADING,
            ExecutionMode.MULTIPROCESSING,
        ):

            raise NotImplementedError(
                "Unsupported batch execution mode."
            )

        self._markets = dict(markets)

        self._profile = profile

        self._engine = None

        self._shared_market_manager = None

    def start(self):

        if self._engine is not None:
            return self

        options = {}

        shared_market_manager = None

        if (
            self._profile.execution
            == ExecutionMode.MULTIPROCESSING
        ):

            options = {

                "initializer":
                    initialize_backtest_worker,

                "initargs":
                    (self._markets,),
            }

        elif (
            self._profile.execution
            == ExecutionMode.MULTITHREADING
        ):

            shared_market_manager = (
                WorkerMarketManager(
                    self._markets
                )
            )

            options = {
                "initializer":
                    initialize_shared_backtest_worker,

                "initargs":
                    (shared_market_manager,),
            }

        engine = ComputingEngine(

            self._profile,

            **options,
        )

        try:

            engine.start()

        except BaseException:

            engine.close()
            raise

        self._shared_market_manager = (
            shared_market_manager
        )

        self._engine = engine

        return self

    def close(self):

        try:

            if self._engine is not None:

                self._engine.close()

        finally:

            self._engine = None

            self._shared_market_manager = None

    def get_shared_market_info(self):

        manager = self._shared_market_manager

        if manager is None:

            return {
                "enabled": False,
            }

        return {
            "enabled": True,
            **manager.get_info(),
        }
    def __enter__(self):

        return self.start()

    def __exit__(
        self,
        exc_type,
        exc_value,
        traceback,
    ):

        self.close()

        return False

    def _validate_plan(self, plan):

        if not isinstance(plan, BacktestTaskPlan):
            raise TypeError("Invalid task plan.")

        if not plan.tasks:
            raise ValueError("Empty task plan.")

        missing = set(plan.instruments) - set(
            self._markets
        )

        if missing:
            raise ValueError(
                f"Missing market data: {missing}"
            )

        backend = self._profile.backend.value

        if plan.settings["backend"] != backend:

            raise ValueError(
                "Plan backend differs from executor backend."
            )

        identities = set()

        for task in plan.tasks:

            if task.task_id in identities:
                raise ValueError("Duplicate task ID.")

            identities.add(task.task_id)

            if task.instrument not in self._markets:

                raise ValueError(
                    f"Missing market: {task.instrument}"
                )

            if task.setting_items != plan.setting_items:

                raise ValueError(
                    "Inconsistent task settings."
                )

    def execute(
        self,
        plan,
        *,
        batch_size=None,
        profiling=False,
        progress_callback=None,
    ):

        if self._engine is None:

            raise RuntimeError(
                "Backtest batch executor has not started."
            )

        if type(profiling) is not bool:
            raise TypeError("Invalid profiling option.")

        start = perf_counter()

        self._validate_plan(plan)

        if self._profile.execution in (
            ExecutionMode.MULTITHREADING,
            ExecutionMode.MULTIPROCESSING,
        ):

            function = execute_identified_worker_task

            arguments = [

                (task, profiling)

                for task in plan.tasks
            ]

        else:

            function = execute_identified_independent_task

            arguments = [

                (
                    task,
                    self._markets[task.instrument],
                    profiling,
                )

                for task in plan.tasks
            ]

        preparation_seconds = (
            perf_counter() - start
        )

        execution_start = perf_counter()

        execution = self._engine.execute_tasks(

            function,

            arguments,

            batch_size=batch_size,

            progress_callback=progress_callback,
        )

        execution_seconds = (
            perf_counter() - execution_start
        )

        collection_start = perf_counter()

        results = collect_task_results(

            plan,

            execution["results"],
        )

        success_count = sum(

            item.success

            for item in results
        )

        collection_seconds = (
            perf_counter() - collection_start
        )

        return {

            "plan_id": plan.plan_id,

            "status": (
                "completed"
                if success_count == plan.task_count
                else "completed_with_errors"
            ),

            "task_count": plan.task_count,

            "success_count": success_count,

            "failed_count": (
                plan.task_count - success_count
            ),

            "execution": execution["execution"],

            "workers": execution["max_workers"],

            "batch_size": execution["batch_size"],

            "batch_count": execution["batch_count"],

            "preparation_seconds":
                preparation_seconds,

            "execution_seconds":
                execution_seconds,

            "collection_seconds":
                collection_seconds,

            "total_seconds":
                perf_counter() - start,

            "results": results,
        }


def get_backtest_batch_executor_info():

    """Describe identified batch execution.

    @debug
    """

    return {

        "module": "backtest_batch_executor",

        "version": __version__,

        "task_identity": True,

        "result_mapping": True,

        "legacy_result_conversion": True,

        "persistent_executor": True,

        "multi_instrument": True,

        "multi_strategy": True,

        "supported_execution": [
            "sequential",
            "multithreading",
            "multiprocessing",
        ],

        "thread_shared_market_manager": True,

        "thread_local_worker_state": True,

        "shared_market_information": True,

        "persistent_thread_pool": True,

        "persistent_process_pool": True,

        "supported_backends": [
            "python",
            "numpy",
            "numba",
        ],

        "optional_profiling": True,

        "automatic_backend_selection": False,

        "automatic_batch_selection": False,
    }
