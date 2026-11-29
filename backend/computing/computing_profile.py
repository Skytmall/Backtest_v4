"""
Computing Profile

定義運算後端、執行方式及資源配置。

不負責硬體偵測、後端載入、運算排程及資源分配。
"""

from __future__ import annotations

from enum import Enum
from dataclasses import dataclass, asdict
from typing import Any


VERSION = "1.1.0"


class ComputingBackend(str, Enum):

    PYTHON = "python"
    NUMPY = "numpy"
    SCIPY = "scipy"
    TALIB = "talib"
    NUMBA = "numba"
    CUPY = "cupy"
    NUMBA_CUDA = "numba_cuda"


class ExecutionMode(str, Enum):

    SEQUENTIAL = "sequential"
    MULTITHREADING = "multithreading"
    MULTIPROCESSING = "multiprocessing"


@dataclass(frozen=True, slots=True)
class ComputingProfile:

    backend: ComputingBackend = ComputingBackend.NUMPY
    execution: ExecutionMode = ExecutionMode.SEQUENTIAL

    max_workers: int | None = None
    max_memory_bytes: int | None = None
    max_gpu_memory_bytes: int | None = None

    gpu_device: int | None = None
    batch_size: int | None = None

    def __post_init__(self):

        print(
            f"[DEBUG][Computing] ComputingProfile execution={self.execution!r} "
            f"max_workers={self.max_workers!r}", flush=True,
        )

        if not isinstance(self.backend, ComputingBackend):
            raise TypeError("Invalid computing backend.")

        if not isinstance(self.execution, ExecutionMode):
            raise TypeError("Invalid execution mode.")

        for field in (
            "max_workers",
            "max_memory_bytes",
            "max_gpu_memory_bytes",
            "batch_size",
        ):

            value = getattr(self, field)

            if value is not None:

                if type(value) is not int or value <= 0:
                    raise ValueError(
                        f"Invalid resource setting: {field}"
                    )

        if self.gpu_device is not None:

            if (
                type(self.gpu_device) is not int
                or self.gpu_device < 0
            ):
                raise ValueError("Invalid GPU device.")

        if self.execution == ExecutionMode.SEQUENTIAL:

            if self.max_workers not in (None, 1):
                raise ValueError(
                    "Sequential execution supports one worker."
                )

    def to_dict(self) -> dict[str, Any]:

        result = asdict(self)

        result["backend"] = self.backend.value
        result["execution"] = self.execution.value

        return result


# ==================================================
# Profile factory
# ==================================================

def create_computing_profile(
    backend: str = "numpy",
    execution: str = "sequential",
    max_workers: int | None = None,
    max_memory_bytes: int | None = None,
    max_gpu_memory_bytes: int | None = None,
    gpu_device: int | None = None,
    batch_size: int | None = None,
) -> ComputingProfile:

    return ComputingProfile(
        backend=ComputingBackend(backend),
        execution=ExecutionMode(execution),
        max_workers=max_workers,
        max_memory_bytes=max_memory_bytes,
        max_gpu_memory_bytes=max_gpu_memory_bytes,
        gpu_device=gpu_device,
        batch_size=batch_size,
    )


# ==================================================
# Debug interface
# ==================================================

def describe_computing_profile(
    settings: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    建立並顯示運算配置。

    @debug
    """

    if settings is None:
        settings = {}

    if not isinstance(settings, dict):
        raise TypeError("Settings must be a dictionary.")

    profile = create_computing_profile(**settings)

    return profile.to_dict()


def get_computing_profile_info() -> dict[str, Any]:
    """
    取得運算配置模組資訊。

    @debug
    """

    return {
        "module": "computing_profile",
        "version": VERSION,
        "backend_options": [
            item.value for item in ComputingBackend
        ],
        "execution_options": [
            item.value for item in ExecutionMode
        ],
        "default_profile": ComputingProfile().to_dict(),
    }
