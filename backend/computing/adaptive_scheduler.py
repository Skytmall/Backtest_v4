"""
Adaptive Scheduler

負責運算後端選擇、運算調度及後端降級。

不負責具體數學運算、硬體偵測、
平行運算及硬體資源分配。
"""

from __future__ import annotations

from typing import Any

from backend.computing.backend_interface import Backend
from backend.computing.backend_registry import BackendRegistry
from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)


VERSION = "2.0.0"


class AdaptiveScheduler:

    def __init__(
        self,
        registry: BackendRegistry,
        profile: ComputingProfile | None = None,
    ):

        if not isinstance(registry, BackendRegistry):
            raise TypeError("Invalid backend registry.")

        if profile is None:
            profile = ComputingProfile()

        if not isinstance(profile, ComputingProfile):
            raise TypeError("Invalid computing profile.")

        self._registry = registry
        self._profile = profile

    # ==============================================
    # Profile management
    # ==============================================

    def set_profile(
        self,
        profile: ComputingProfile,
    ) -> None:

        if not isinstance(profile, ComputingProfile):
            raise TypeError("Invalid computing profile.")

        self._profile = profile

    def get_profile(self) -> ComputingProfile:

        return self._profile

    # ==============================================
    # Execution validation
    # ==============================================

    def _validate_execution(self) -> None:

        profile = self._profile

        if profile.execution != ExecutionMode.SEQUENTIAL:
            raise NotImplementedError(
                "Parallel execution is not implemented."
            )

        if profile.max_workers not in (None, 1):
            raise NotImplementedError(
                "Multiple workers are not implemented."
            )

        for field in (
            "max_memory_bytes",
            "max_gpu_memory_bytes",
            "gpu_device",
            "batch_size",
        ):

            if getattr(profile, field) is not None:
                raise NotImplementedError(
                    f"Resource setting not implemented: {field}"
                )

    # ==============================================
    # Backend selection
    # ==============================================

    def _select_backend(
        self,
        operation: str,
    ) -> Backend:

        name = self._profile.backend.value

        if not self._registry.is_registered(name):
            raise ValueError(
                f"Backend not registered: {name}"
            )

        backend = self._registry.create_backend(name)

        if not backend.is_available():
            raise RuntimeError(
                f"Backend unavailable: {name}"
            )

        if not backend.supports(operation):
            raise ValueError(
                f"Backend {name} does not support {operation}"
            )

        return backend

    # ==============================================
    # Unified execution
    # ==============================================

    def execute(
        self,
        operation: str,
        *args: Any,
        **kwargs: Any,
    ) -> dict[str, Any]:

        if (
            not isinstance(operation, str)
            or not operation.strip()
        ):
            raise ValueError("Invalid operation.")

        self._validate_execution()

        backend = self._select_backend(
            operation
        )

        result = backend.execute(
            operation,
            *args,
            **kwargs,
        )

        requested = self._profile.backend.value

        return {
            "status": "completed",
            "operation": operation,
            "requested_backend": requested,
            "actual_backend": backend.name,
            "backend_version": backend.version,
            "device": backend.device,
            "execution": "sequential",
            "result": result,
        }


# ==================================================
# Debug interface
# ==================================================

def execute_operation(
    operation: str,
    inputs: list,
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    執行指定運算。

    @debug
    """

    from backend.computing.computing_profile import (
        create_computing_profile,
    )

    registry = BackendRegistry()
    registry.discover()

    profile = create_computing_profile(
        **(settings or {})
    )

    scheduler = AdaptiveScheduler(
        registry,
        profile,
    )

    return scheduler.execute(
        operation,
        *inputs,
    )


def get_adaptive_scheduler_info() -> dict[str, Any]:
    """
    取得自適應運算排程器資訊。

    @debug
    """

    return {
        "module": "adaptive_scheduler",
        "version": VERSION,
        "supported_features": [
            "manual_backend_selection",
            "operation_validation",
            "execution_metadata",
        ],
        "limitations": [
            "尚未支援動態效能評估",
            "尚未支援平行運算",
            "尚未支援硬體資源分配",
            "尚未整合 Factor Engine",
        ],
    }
