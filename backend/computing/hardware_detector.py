"""
Hardware Detector

偵測系統硬體及運算環境。

不負責資源分配、運算排程、硬體加速及套件安裝。
"""

from __future__ import annotations

import os
import sys
import ctypes
import shutil
import platform
import subprocess

from importlib.util import find_spec
from functools import lru_cache
from typing import Any


VERSION = "1.1.0"


# ==================================================
# CPU
# ==================================================

@lru_cache(maxsize=1)
def _detect_cpu():

    return {
        "processor": platform.processor(),
        "architecture": platform.machine(),
        "logical_cores": os.cpu_count(),
        "available_cores": os.process_cpu_count(),
    }


# ==================================================
# Memory
# ==================================================

def _detect_memory():

    result = {
        "total_bytes": None,
        "available_bytes": None,
    }

    if platform.system() == "Windows":

        class MemoryStatus(ctypes.Structure):

            _fields_ = [
                ("length", ctypes.c_ulong),
                ("memory_load", ctypes.c_ulong),
                ("total_phys", ctypes.c_ulonglong),
                ("avail_phys", ctypes.c_ulonglong),
                ("total_page", ctypes.c_ulonglong),
                ("avail_page", ctypes.c_ulonglong),
                ("total_virtual", ctypes.c_ulonglong),
                ("avail_virtual", ctypes.c_ulonglong),
                ("avail_extended", ctypes.c_ulonglong),
            ]

        status = MemoryStatus()
        status.length = ctypes.sizeof(status)

        if ctypes.windll.kernel32.GlobalMemoryStatusEx(
            ctypes.byref(status)
        ):
            result["total_bytes"] = status.total_phys
            result["available_bytes"] = status.avail_phys

    elif hasattr(os, "sysconf"):

        try:
            page_size = os.sysconf("SC_PAGE_SIZE")

            result["total_bytes"] = (
                page_size * os.sysconf("SC_PHYS_PAGES")
            )

            result["available_bytes"] = (
                page_size * os.sysconf("SC_AVPHYS_PAGES")
            )

        except (ValueError, OSError):
            pass

    return result


# ==================================================
# GPU
# ==================================================

def _detect_gpu():

    executable = shutil.which("nvidia-smi")

    result = {
        "nvidia_smi_available": executable is not None,
        "devices": [],
        "status": "unknown",
    }

    if executable is None:
        return result

    try:

        process = subprocess.run(
            [
                executable,
                "--query-gpu=name,memory.total,memory.free",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=5,
        )

        if process.returncode != 0:
            result["status"] = "failed"
            return result

        for line in process.stdout.splitlines():

            values = line.rsplit(",", 2)

            if len(values) != 3:
                continue

            name, total, free = (
                value.strip() for value in values
            )

            result["devices"].append({
                "name": name,
                "total_memory_mib": (
                    int(total) if total.isdigit() else None
                ),
                "free_memory_mib": (
                    int(free) if free.isdigit() else None
                ),
            })

        result["status"] = "completed"

    except (OSError, subprocess.TimeoutExpired):

        result["status"] = "failed"

    return result


# ==================================================
# Optional packages
# ==================================================

def _detect_packages():

    packages = (
        "numpy",
        "pandas",
        "scipy",
        "talib",
        "numba",
        "cupy",
        "psutil",
    )

    return {
        name: find_spec(name) is not None
        for name in packages
    }


# ==================================================
# Public interface
# ==================================================

def detect_hardware(
    check_gpu: bool = False,
) -> dict[str, Any]:
    """
    偵測硬體及運算環境。

    @debug
    """

    return {
        "module": "hardware_detector",
        "version": VERSION,

        "system": {
            "os": platform.system(),
            "release": platform.release(),
            "python_version": platform.python_version(),
            "python_executable": sys.executable,
            "python_implementation": platform.python_implementation(),
            "gil_enabled": (
                sys._is_gil_enabled()
                if hasattr(sys, "_is_gil_enabled")
                else None
            ),
        },

        "cpu": _detect_cpu().copy(),
        "memory": _detect_memory(),

        "gpu": (
            _detect_gpu()
            if check_gpu else
            {"status": "not_checked"}
        ),

        "packages": _detect_packages(),
    }


def get_hardware_detector_info() -> dict[str, Any]:
    """
    取得硬體偵測模組資訊。

    @debug
    """

    return {
        "module": "hardware_detector",
        "version": VERSION,

        "limitations": [
            "不管理運算資源",
            "不驗證套件實際運算能力",
            "GPU 偵測目前僅支援 NVIDIA",
            "不支援硬體效能評分",
        ],
    }
