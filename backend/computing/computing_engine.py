"""
Computing Engine

統一運算入口，整合運算後端、資源驗證及平行執行。

不自動選擇後端，不自動調整資源，不自動降級。
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Callable

from backend.computing.computing_profile import (
    ComputingProfile,
    ExecutionMode,
    create_computing_profile,
)
from backend.computing.backend_registry import BackendRegistry
from backend.computing.adaptive_scheduler import AdaptiveScheduler
from backend.computing.resource_manager import ResourceManager
from backend.computing.parallel_executor import ParallelExecutor


VERSION = "1.1.0"


class ComputingEngine:

    def __init__(
        self,
        profile: ComputingProfile | None = None,
        registry: BackendRegistry | None = None,
        *,
        initializer: Callable | None = None,
        initargs: tuple = (),
    ):

        self._profile = (
            profile if profile is not None
            else create_computing_profile()
        )

        if not isinstance(self._profile, ComputingProfile):
            raise TypeError("Invalid computing profile.")

        print(
            f"[DEBUG][Computing] ComputingEngine execution={self._profile.execution.value!r} "
            f"max_workers={self._profile.max_workers!r}", flush=True,
        )

        self._registry = registry

        if self._registry is None:
            self._registry = BackendRegistry()
            self._registry.discover()

        self._resources = ResourceManager()

        self._executor = ParallelExecutor(
            self._profile,
            initializer=initializer,
            initargs=initargs,
        )

        sequential_profile = replace(
            self._profile,
            execution=ExecutionMode.SEQUENTIAL,
            max_workers=1,
            batch_size=None,
        )

        self._scheduler = AdaptiveScheduler(
            self._registry,
            sequential_profile,
        )

        self._validation = None

    # ==============================================
    # Resource management
    # ==============================================

    def validate(self) -> dict[str, Any]:

        self._validation = self._resources.validate(
            self._profile
        )

        if not self._validation["valid"]:
            raise ValueError(
                "; ".join(self._validation["errors"])
            )

        return self._validation

    def _prepare(self):

        unsupported = (
            "max_memory_bytes",
            "max_gpu_memory_bytes",
            "gpu_device",
        )

        for field in unsupported:

            if getattr(self._profile, field) is not None:
                raise NotImplementedError(
                    f"Resource enforcement not implemented: {field}"
                )

        if self._validation is None:
            self.validate()

    # ==============================================
    # Lifecycle
    # ==============================================

    def start(self):

        self._prepare()
        self._executor.start()

        return self

    def close(self):

        self._executor.close()

    def __enter__(self):

        return self.start()

    def __exit__(self, exc_type, exc_value, traceback):

        self.close()
        return False

    # ==============================================
    # Single operation
    # ==============================================

    def execute(
        self,
        operation: str,
        *args,
        **kwargs,
    ) -> dict[str, Any]:

        self._prepare()

        if self._profile.execution != ExecutionMode.SEQUENTIAL:
            raise ValueError(
                "Use execute_batch for parallel operations."
            )

        return self._scheduler.execute(
            operation,
            *args,
            **kwargs,
        )

    # ==============================================
    # Batch operations
    # ==============================================

    def execute_batch(
        self,
        operation: str,
        tasks: list[tuple],
    ) -> dict[str, Any]:

        self._prepare()

        if not isinstance(operation, str) or not operation:
            raise ValueError("Invalid operation.")

        if not isinstance(tasks, list):
            raise TypeError("Tasks must be a list.")

        if not all(isinstance(task, tuple) for task in tasks):
            raise TypeError("Task arguments must be tuples.")

        backend_name = self._profile.backend.value

        backend = self._registry.create_backend(
            backend_name
        )

        if not backend.is_available():
            raise RuntimeError(
                f"Backend unavailable: {backend_name}"
            )

        if not backend.supports(operation):
            raise ValueError(
                f"Unsupported operation: {operation}"
            )

        prepared_tasks = [
            (operation, *task)
            for task in tasks
        ]

        result = self._executor.execute(
            backend.execute,
            prepared_tasks,
        )

        return {
            **result,
            "operation": operation,
            "requested_backend": backend_name,
            "actual_backend": backend.name,
            "backend_version": backend.version,
            "device": backend.device,
        }

    # ==============================================
    # Custom tasks
    # ==============================================

    def execute_tasks(
        self,
        function: Callable,
        tasks: list[tuple],
        progress_callback: Callable[[int, int], None] | None = None,
        *,
        batch_size: int | None = None,
    ) -> dict[str, Any]:

        self._prepare()

        return self._executor.execute(
            function,
            tasks,
            progress_callback=progress_callback,
            batch_size=batch_size,
        )

    # ==============================================
    # Information
    # ==============================================

    def get_profile(self) -> dict[str, Any]:

        return self._profile.to_dict()


# ==================================================
# Debug interface
# ==================================================

def get_computing_engine_info() -> dict[str, Any]:
    """
    取得 Computing Engine 資訊。

    @debug
    """

    return {
        "module": "computing_engine",
        "version": VERSION,
        "single_operation": True,
        "batch_operations": True,
        "custom_tasks": True,
        "persistent_executor": True,
        "resource_validation": True,
        "resource_enforcement": False,
        "automatic_backend_selection": False,
        "automatic_fallback": False,
        "task_batching": True,
        "batch_size_override": True,
    }


def execute_computing_operation(
    operation: str,
    inputs: list,
    settings: dict | None = None,
) -> dict[str, Any]:
    """
    執行單一數學運算。

    @debug
    """

    profile = create_computing_profile(
        **(settings or {})
    )

    engine = ComputingEngine(profile)

    return engine.execute(operation, *inputs)


def execute_computing_batch(
    operation: str,
    tasks: list,
    settings: dict | None = None,
) -> dict[str, Any]:
    """
    執行批次數學運算。

    @debug
    """

    profile = create_computing_profile(
        **(settings or {})
    )

    engine = ComputingEngine(profile)

    return engine.execute_batch(
        operation,
        [tuple(task) for task in tasks],
    )
