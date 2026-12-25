
"""Optional Numba acceleration for Backtest_v4."""

from __future__ import annotations

from contextlib import nullcontext
from functools import lru_cache
import hashlib
import json
import os
import sys
from threading import RLock

from pathlib import Path


__version__ = "1.2.0"


JIT_CACHE_SCHEMA = "1"

JIT_SOURCE_FILES = (
    "numerical_jit.py",
    "numerical_backtest.py",
    "numerical_portfolio.py",
    "numerical_precision.py",
    "numerical_performance.py",
    "numerical_strategy.py",
    "numerical_market_data.py",
)


_JIT_DISPATCHER_LOCK = RLock()

_JIT_FIRST_CALL_LOCK = RLock()


# ==========================================
# Availability
# ==========================================

def is_numba_available():

    try:

        import numba
        import llvmlite

    except ImportError:

        return False

    return True


@lru_cache(maxsize=1)
def get_jit_cache_configuration():

    import numpy
    import numba
    import llvmlite

    library_path = Path(
        __file__
    ).resolve().parent

    project_path = (
        Path(sys.executable).resolve().parent
        if getattr(sys, "frozen", False)
        else library_path.parents[2]
    )

    source_hashes = {}

    for filename in JIT_SOURCE_FILES:

        source_path = (
            library_path / filename
        )

        source_hashes[filename] = (
            hashlib.sha256(
                source_path.read_bytes()
            ).hexdigest()
        )

    configuration = {

        "schema": JIT_CACHE_SCHEMA,

        "python_version": sys.version,

        "numpy_version": numpy.__version__,

        "numba_version": numba.__version__,

        "llvmlite_version": (
            llvmlite.__version__
        ),

        "compiler_options": {
            "nogil": True,
            "fastmath": False,
            "parallel": False,
            "boundscheck": True,
            "error_model": "numpy",
        },

        "source_hashes": source_hashes,
    }

    encoded = json.dumps(
        configuration,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")

    fingerprint = (
        hashlib.sha256(
            encoded
        ).hexdigest()
    )

    cache_root = (
        project_path
        / "workspace"
        / "jit_cache"
    )

    cache_directory = (
        cache_root / fingerprint
    )

    return {

        "fingerprint": fingerprint,

        "cache_root": str(cache_root),

        "cache_directory": str(
            cache_directory
        ),

        "configuration": configuration,
    }


def configure_jit_disk_cache():

    from numba import config

    configuration = (
        get_jit_cache_configuration()
    )

    cache_directory = Path(
        configuration["cache_directory"]
    )

    cache_directory.mkdir(
        parents=True,
        exist_ok=True,
    )

    config.CACHE_DIR = str(
        cache_directory
    )

    return configuration


# ==========================================
# Kernel compilation
# ==========================================

@lru_cache(maxsize=1)
def _get_numba_backtest_kernel():

    """
    Return the process-local compiled numerical kernel.

    Original Python functions remain unchanged.
    Compilation is deferred until first execution.
    """

    from numba import njit

    from numba.extending import (
        register_jitable,
    )

    configure_jit_disk_cache()

    from backend.backtest.numerical.numerical_portfolio import (
        calculate_transaction_costs,
        apply_position_fill,
        calculate_position_equity,
    )

    from backend.backtest.numerical.numerical_performance import (
        commit_daily_equity,
        update_closed_trade,
        update_fill,
        update_equity,
    )

    from backend.backtest.numerical.numerical_strategy import (
        resolve_indicator_signal,
    )

    from backend.backtest.numerical.numerical_backtest import (
        execute_order,
        numerical_backtest_kernel,
    )

    # Register leaf functions first.

    dependencies = (

        calculate_transaction_costs,

        apply_position_fill,

        calculate_position_equity,

        commit_daily_equity,

        update_closed_trade,

        resolve_indicator_signal,

        update_fill,

        update_equity,

        execute_order,

    )

    for function in dependencies:

        register_jitable(function)

    # Compile the existing numerical event loop.
    # No replacement or mutation of original functions.

    return njit(

        cache=True,

        nogil=True,

        fastmath=False,

        parallel=False,

        boundscheck=True,

        error_model="numpy",

    )(numerical_backtest_kernel)


def get_numba_backtest_kernel():

    """Return the shared process-local JIT dispatcher."""

    with _JIT_DISPATCHER_LOCK:

        return _get_numba_backtest_kernel()


get_numba_backtest_kernel.cache_info = (
    _get_numba_backtest_kernel.cache_info
)


def jit_initialization_guard(kernel):

    """Synchronize the initial JIT execution only."""

    if kernel.nopython_signatures:

        return nullcontext()

    return _JIT_FIRST_CALL_LOCK


def get_jit_cache_counters(kernel):

    stats = kernel.stats

    return {

        "hits": sum(
            stats.cache_hits.values()
        ),

        "misses": sum(
            stats.cache_misses.values()
        ),
    }


# ==========================================
# Debug interface
# ==========================================

def get_numerical_jit_info():

    """Describe the optional numerical JIT compiler.

    @debug
    """

    info = {

        "module": "numerical_jit",

        "version": __version__,

        "available": is_numba_available(),

        "optional": True,

        "compiler": "numba",

        "nopython": True,

        "nogil": True,

        "fastmath": False,

        "parallel": False,

        "boundscheck": True,

        "disk_cache": True,

        "dependency_fingerprint": True,

        "persistent_compilation_cache": True,

        "lazy_compilation": True,

        "process_local_dispatcher": True,

        "synchronized_dispatcher_initialization": True,

        "process_local_shared_dispatcher": True,

        "first_call_synchronization": True,

        "warm_kernel_execution_lock": False,

        "shared_kernel_source": True,

        "compiled_signatures": [],

    }

    if not info["available"]:

        return info

    import numba
    import llvmlite

    info["numba_version"] = (
        numba.__version__
    )

    info["llvmlite_version"] = (
        llvmlite.__version__
    )

    cache_configuration = (
        get_jit_cache_configuration()
    )

    cache_directory = Path(
        cache_configuration["cache_directory"]
    )

    info["cache_fingerprint"] = (
        cache_configuration["fingerprint"]
    )

    info["cache_directory"] = str(
        cache_directory
    )

    info["cache_directory_exists"] = (
        cache_directory.is_dir()
    )

    info["cache_index_files"] = (
        sum(
            1 for _ in
            cache_directory.rglob("*.nbi")
        )
        if cache_directory.is_dir()
        else 0
    )

    info["cache_object_files"] = (
        sum(
            1 for _ in
            cache_directory.rglob("*.nbc")
        )
        if cache_directory.is_dir()
        else 0
    )

    info["cache_hits"] = 0

    info["cache_misses"] = 0

    initialized = (
        get_numba_backtest_kernel
        .cache_info()
        .currsize > 0
    )

    info["dispatcher_initialized"] = (
        initialized
    )

    if initialized:

        kernel = (
            get_numba_backtest_kernel()
        )

        info["compiled_signatures"] = [

            str(signature)

            for signature in
            kernel.nopython_signatures

        ]

        counters = get_jit_cache_counters(
            kernel
        )

        info["cache_hits"] = (
            counters["hits"]
        )

        info["cache_misses"] = (
            counters["misses"]
        )

    return info
