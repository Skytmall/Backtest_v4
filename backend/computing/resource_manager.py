"""
Resource Manager

負責運算資源配置及有效性驗證。

不負責：
    1. 自動選擇運算後端。
    2. 自動調整使用者設定。
    3. 執行平行運算。
    4. 實際分配及限制記憶體。
"""

from __future__ import annotations

from typing import Any

from backend.computing.hardware_detector import detect_hardware
from backend.computing.computing_profile import (
    ComputingProfile,
    ComputingBackend,
    ExecutionMode,
)


VERSION = "1.0.0"


class ResourceManager:

    GPU_BACKENDS = frozenset({
        ComputingBackend.CUPY,
        ComputingBackend.NUMBA_CUDA,
    })

    def __init__(self):

        self._hardware = None

    # ==============================================
    # Hardware information
    # ==============================================

    def refresh(
        self,
        check_gpu: bool = False,
    ) -> dict[str, Any]:

        self._hardware = detect_hardware(
            check_gpu=check_gpu,
        )

        return self._hardware

    def get_hardware(
        self,
        check_gpu: bool = False,
    ) -> dict[str, Any]:

        if self._hardware is None:
            return self.refresh(check_gpu)

        if (
            check_gpu
            and self._hardware["gpu"]["status"]
            == "not_checked"
        ):
            return self.refresh(True)

        return self._hardware

    # ==============================================
    # Resource validation
    # ==============================================

    def validate(
        self,
        profile: ComputingProfile,
        refresh: bool = True,
    ) -> dict[str, Any]:

        if not isinstance(profile, ComputingProfile):
            raise TypeError("Invalid computing profile.")

        uses_gpu = profile.backend in self.GPU_BACKENDS

        hardware = (
            self.refresh(uses_gpu)
            if refresh
            else self.get_hardware(uses_gpu)
        )

        errors = []
        warnings = []

        cpu = hardware["cpu"]
        memory = hardware["memory"]
        gpu = hardware["gpu"]
        system = hardware["system"]

        # CPU workers

        cores = cpu.get("available_cores")

        if profile.max_workers is not None:

            if cores is not None:
                if profile.max_workers > cores:

                    warnings.append(
                        "Requested workers exceed "
                        "available logical CPU cores."
                    )

        # GIL

        if (
            profile.execution
            == ExecutionMode.MULTITHREADING
            and profile.backend
            == ComputingBackend.PYTHON
            and system.get("gil_enabled") is True
        ):

            warnings.append(
                "GIL may limit CPU-bound Python "
                "multithreading performance."
            )

        # System memory

        total_memory = memory.get("total_bytes")
        available_memory = memory.get("available_bytes")

        limit = profile.max_memory_bytes

        if limit is not None:

            if (
                total_memory is not None
                and limit > total_memory
            ):

                errors.append(
                    "Memory limit exceeds physical memory."
                )

            elif (
                available_memory is not None
                and limit > available_memory
            ):

                warnings.append(
                    "Memory limit exceeds currently "
                    "available memory."
                )

        # GPU resources

        if uses_gpu:

            devices = gpu.get("devices", [])

            if gpu.get("status") != "completed":

                warnings.append(
                    "GPU hardware could not be verified."
                )

            elif not devices:

                errors.append("No NVIDIA GPU detected.")

            else:

                index = (
                    0 if profile.gpu_device is None
                    else profile.gpu_device
                )

                if index >= len(devices):

                    errors.append(
                        "Invalid GPU device index."
                    )

                else:

                    device = devices[index]

                    total = device.get("total_memory_mib")
                    free = device.get("free_memory_mib")

                    gpu_limit = profile.max_gpu_memory_bytes

                    if gpu_limit is not None:

                        if (
                            total is not None
                            and gpu_limit > total * 1024 ** 2
                        ):

                            errors.append(
                                "GPU memory limit exceeds "
                                "device capacity."
                            )

                        elif (
                            free is not None
                            and gpu_limit > free * 1024 ** 2
                        ):

                            warnings.append(
                                "GPU memory limit exceeds "
                                "currently available VRAM."
                            )

        elif (
            profile.gpu_device is not None
            or profile.max_gpu_memory_bytes is not None
        ):

            errors.append(
                "GPU settings require a GPU backend."
            )

        return {
            "status": (
                "failed" if errors else
                "warning" if warnings else
                "passed"
            ),
            "valid": not errors,
            "profile": profile.to_dict(),
            "errors": errors,
            "warnings": warnings,
        }


# ==================================================
# Debug interface
# ==================================================

def validate_resource_profile(
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    驗證使用者指定的運算資源配置。

    @debug
    """

    from backend.computing.computing_profile import (
        create_computing_profile,
    )

    profile = create_computing_profile(
        **(settings or {})
    )

    manager = ResourceManager()

    return manager.validate(profile)


def get_resource_manager_info() -> dict[str, Any]:
    """
    取得 Resource Manager 資訊。

    @debug
    """

    return {
        "module": "resource_manager",
        "version": VERSION,
        "automatic_backend_selection": False,
        "automatic_resource_adjustment": False,
        "resource_enforcement": False,
    }