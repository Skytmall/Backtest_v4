"""Importable, GUI-independent task for one complete backtest."""

import os
from time import perf_counter_ns, thread_time_ns
from threading import local, get_native_id

from backend.backtest.backtest_profiler import (
    BacktestProfiler,
    activate_profiler,
    profile_stage,
    profile_count,
)

from backend.backtest.backtest_runner import BacktestRunner
from backend.strategies.strategy_registry import create_strategy_with_parameters, get_strategy_definition
from backend.backtest.position_management import effective_controls, normalize_position_management
from dataclasses import replace
from backend.computing.backend_registry import BackendRegistry
from backend.backtest.worker_market_manager import (
    WorkerMarketManager,
)


__version__ = "1.6.0"


# ==========================================
# Worker-local resources
# ==========================================

class _WorkerState(local):

    def __init__(self):
        self.market_manager = None
        self.backends = {}
        self.registry = None
        self.initialized_at_ns = None
        self.initialization_ns = None
        self.profile_reported = False
        self.warmup_barrier = None


_worker_state = _WorkerState()


# ==========================================
# Backend loading
# ==========================================

def _load_backend(name, worker_local=False):

    if worker_local:

        if name in _worker_state.backends:

            return _worker_state.backends[name]

        if _worker_state.registry is None:

            _worker_state.registry = BackendRegistry()
            _worker_state.registry.discover()

        registry = _worker_state.registry

    else:

        registry = BackendRegistry()
        registry.discover()

    backend = registry.create_backend(name)

    if not backend.is_available():

        raise RuntimeError(
            f"Backend unavailable: {name}"
        )

    if worker_local:

        _worker_state.backends[name] = backend

    return backend


# ==========================================
# Prepared market data
# ==========================================

def _prepare_market_data(
    backend,
    instrument,
    frame,
    worker_local=False,
):

    if not worker_local:

        profile_count("market_cache_bypass")

        return backend.execute(
            "prepare_backtest_data",
            instrument,
            frame,
        )

    if _worker_state.market_manager is None:

        raise RuntimeError(
            "Worker market manager unavailable."
        )

    return _worker_state.market_manager.prepare(
        backend,
        instrument,
    )


# ==========================================
# Python reference backend
# ==========================================

def _run_python(
    instrument,
    frame,
    strategy,
    settings,
):

    runner = BacktestRunner(
        initial_cash=settings["initial_cash"],
        commission_rate=settings["commission_rate"],
        sell_tax_rate=settings["sell_tax_rate"],
        **settings.get("_position_controls", {}),
    )

    return runner.run(
        instrument,
        frame,
        strategy,
        result_mode=settings.get(
            "result_mode",
            "full",
        ),
    )


# ==========================================
# Backend dispatch
# ==========================================

def _execute_backtest(
    instrument,
    frame,
    strategy_key,
    parameters,
    settings,
    *,
    worker_local=False,
):

    requested_backend = settings.get(
        "backend",
        "python",
    )

    allow_fallback = settings.get(
        "allow_backend_fallback",
        False,
    )

    verify_signals = settings.get(
        "verify_signals",
        False,
    )

    legacy_full_result = settings.get(
        "legacy_full_result",
        False,
    )

    if requested_backend not in (
        "python",
        "numpy",
        "numba",
    ):

        raise ValueError(
            f"Unsupported backtest backend: "
            f"{requested_backend}"
        )

    if type(allow_fallback) is not bool:

        raise TypeError(
            "allow_backend_fallback must be boolean."
        )

    if type(verify_signals) is not bool:

        raise TypeError(
            "verify_signals must be boolean."
        )

    if type(legacy_full_result) is not bool:

        raise TypeError(
            "legacy_full_result must be boolean."
        )

    with profile_stage("strategy_creation"):

        strategy = create_strategy_with_parameters(
            strategy_key,
            parameters,
        )

    definition = get_strategy_definition(strategy_key)
    config = normalize_position_management(settings.get("position_management"))
    controls = effective_controls(definition, config)
    if definition.position_override_sides is not None and controls["sizing_mode"]:
        configure = getattr(strategy, "configure_position_override", None)
        legacy = getattr(strategy, "configure_capital_override", None)
        if callable(configure):
            configure(config, definition.position_override_sides)
        elif callable(legacy) and config["mode"] == "ratio" and config["basis"] == "available":
            legacy(controls["buy_cash_ratio"], controls["sell_position_ratio"])
        else:
            # A strategy without the appropriate entry point stays autonomous.
            controls = effective_controls(definition, None)
    settings = dict(settings, _position_controls=controls)
    actual_backend = requested_backend

    fallback_reason = None

    if requested_backend in (
        "numpy",
        "numba",
    ):

        with profile_stage("backend_loading"):

            backend = _load_backend(
                requested_backend,
                worker_local=worker_local,
            )

        with profile_stage("strategy_compatibility"):

            compatible = backend.execute(
                "supports_strategy",
                strategy,
            )

        if not compatible:

            fallback_reason = (
                "Incompatible numerical strategy."
            )

        else:

            with profile_stage("market_data_access"):

                history, market_data = (
                    _prepare_market_data(
                        backend,
                        instrument,
                        frame,
                        worker_local=worker_local,
                    )
                )

            if not market_data.supports_prefix_history:

                fallback_reason = (
                    "Non-prefix publication history."
                )

        if fallback_reason is not None:

            if (
                not allow_fallback
                or requested_backend == "numba"
            ):

                raise NotImplementedError(
                    fallback_reason
                )

            actual_backend = "python"

        else:

            with profile_stage("strategy_preparation"):

                signals = backend.execute(
                    "prepare_strategy_signals",
                    strategy,
                    history,
                    market_data,
                    verify=verify_signals,
                )

            if controls["sizing_mode"]:
                signals = replace(signals, **controls)

            with profile_stage("backend_backtest"):

                result = backend.execute(
                    "backtest",
                    market_data,
                    signals,
                    settings["initial_cash"],
                    settings["commission_rate"],
                    settings["sell_tax_rate"],
                    settings.get(
                        "result_mode",
                        "full",
                    ),
                    legacy_full_result=legacy_full_result,
                )

    if actual_backend == "python":

        python_frame = frame

        if worker_local:

            if _worker_state.market_manager is None:

                raise RuntimeError(
                    "Worker market manager unavailable."
                )

            with profile_stage(
                "python_market_data_access"
            ):

                python_frame = (
                    _worker_state.market_manager.copy_frame(
                        instrument
                    )
                )

            profile_count(
                "python_history_isolation_used"
            )

        with profile_stage("python_backtest"):

            result = _run_python(
                instrument,
                python_frame,
                strategy,
                settings,
            )

    print(
        "[DEBUG][Computing] "
        f"pid={os.getpid()} "
        f"thread_id={get_native_id()} "
        f"requested_backend={requested_backend} "
        f"actual_backend={actual_backend} "
        f"fallback_reason={fallback_reason!r}",
        flush=True,
    )

    return result


# ==========================================
# Independent task
# ==========================================

def run_backtest_task(
    instrument,
    frame,
    strategy_key,
    parameters,
    settings,
):

    """Return original parameters, result and task error.

    @debug
    """

    try:

        result = _execute_backtest(
            instrument,
            frame,
            strategy_key,
            parameters,
            settings,
            worker_local=False,
        )

        return parameters, result, None

    except Exception as exc:

        return (
            parameters,
            None,
            f"{type(exc).__name__}: {exc}",
        )


# ==========================================
# Worker initialization
# ==========================================

def initialize_backtest_worker(frame):

    """Initialize market data once per worker process.

    Supports a single DataFrame or an
    instrument-to-DataFrame mapping.

    @debug
    """

    initialization_start = perf_counter_ns()

    _worker_state.market_manager = WorkerMarketManager(
        frame
    )

    _worker_state.registry = None
    _worker_state.warmup_barrier = None

    _worker_state.backends.clear()

    print(
        "[DEBUG][Computing] "
        f"worker initialized pid={os.getpid()} "
        f"thread_id={get_native_id()}",
        flush=True,
    )

    _worker_state.initialized_at_ns = perf_counter_ns()

    _worker_state.initialization_ns = (
        _worker_state.initialized_at_ns
        - initialization_start
    )

    _worker_state.profile_reported = False


def initialize_shared_backtest_worker(
    market_manager,
    barrier=None,
):
    """Initialize thread-local state with session-owned market data."""

    initialization_start = perf_counter_ns()

    if not isinstance(
        market_manager,
        WorkerMarketManager,
    ):
        raise TypeError(
            "Invalid shared market manager."
        )

    _worker_state.market_manager = market_manager
    _worker_state.registry = None
    _worker_state.backends = {}
    _worker_state.warmup_barrier = barrier

    _worker_state.initialized_at_ns = (
        perf_counter_ns()
    )

    _worker_state.initialization_ns = (
        _worker_state.initialized_at_ns
        - initialization_start
    )

    _worker_state.profile_reported = False

    print(
        "[DEBUG][Computing] "
        f"thread worker initialized "
        f"pid={os.getpid()} "
        f"thread_id={get_native_id()}",
        flush=True,
    )


# ==========================================
# Initialized worker task
# ==========================================

def run_initialized_backtest_task(
    instrument,
    strategy_key,
    parameters,
    settings,
):

    """Execute a backtest using worker-local market data.

    @debug
    """

    if _worker_state.market_manager is None:

        return (
            parameters,
            None,
            "Worker market data has not been initialized.",
        )

    try:

        frame = _worker_state.market_manager.get_frame(
            instrument
        )

        result = _execute_backtest(
            instrument,
            frame,
            strategy_key,
            parameters,
            settings,
            worker_local=True,
        )

        return parameters, result, None

    except Exception as exc:

        return (
            parameters,
            None,
            f"{type(exc).__name__}: {exc}",
        )

def _run_profiled_task(
    function,
    arguments,
    *,
    worker_local=False,
):

    profiler = BacktestProfiler()

    start_ns = perf_counter_ns()

    cpu_start_ns = thread_time_ns()

    with activate_profiler(profiler):

        if (
            worker_local
            and not _worker_state.profile_reported
            and _worker_state.initialization_ns is not None
        ):

            profiler.record(
                "worker_initialization",
                _worker_state.initialization_ns,
            )

            profiler.count(
                "initialized_workers"
            )

            _worker_state.profile_reported = True

        row = function(
            *arguments
        )

    end_ns = perf_counter_ns()

    report = profiler.report()

    report["task_started_ns"] = start_ns

    report["task_finished_ns"] = end_ns

    report["worker_initialized_at_ns"] = (
        _worker_state.initialized_at_ns
        if worker_local else None
    )

    report["task_seconds"] = (
        (end_ns - start_ns) / 1e9
    )

    report["cpu_seconds"] = (
        (thread_time_ns() - cpu_start_ns)
        / 1e9
    )

    report["cpu_clock"] = "thread_time_ns"

    return row, report


def run_profiled_backtest_task(
    instrument,
    frame,
    strategy_key,
    parameters,
    settings,
):

    return _run_profiled_task(
        run_backtest_task,

        (
            instrument,
            frame,
            strategy_key,
            parameters,
            settings,
        ),
    )


def run_profiled_initialized_backtest_task(
    instrument,
    strategy_key,
    parameters,
    settings,
):

    return _run_profiled_task(
        run_initialized_backtest_task,

        (
            instrument,
            strategy_key,
            parameters,
            settings,
        ),

        worker_local=True,
    )


def initialize_persistent_backtest_worker(
    frame,
    barrier,
):
    """Initialize a persistent backtest worker."""

    initialize_backtest_worker(frame)

    _worker_state.warmup_barrier = barrier


def warmup_backtest_worker(
    instrument,
    strategy_key,
    parameters,
    settings,
):
    """Warm up one worker and synchronize the pool."""

    if _worker_state.warmup_barrier is None:

        raise RuntimeError(
            "Worker warmup barrier is unavailable."
        )

    try:

        row, report = (
            run_profiled_initialized_backtest_task(
                instrument,
                strategy_key,
                parameters,
                settings,
            )
        )

        _, result, error = row

        if error is not None or result is None:

            raise RuntimeError(
                error or "Worker warmup failed."
            )

        ready_at_ns = perf_counter_ns()

        _worker_state.warmup_barrier.wait(
            timeout=120
        )

        return {
            "pid": os.getpid(),

            "thread_id": get_native_id(),

            "worker_id": (
                f"{os.getpid()}:{get_native_id()}"
            ),

            "ready_at_ns": ready_at_ns,

            "result": row,

            "profiling_report": report,
        }

    except BaseException:

        _worker_state.warmup_barrier.abort()

        raise


def get_initialized_worker_market_info():

    """Return current worker-local market information.

    @debug
    """

    if _worker_state.market_manager is None:

        return {
            "initialized": False,
            "pid": os.getpid(),

            "thread_id": get_native_id(),

            "worker_id": (
                f"{os.getpid()}:{get_native_id()}"
            ),
        }

    return {
        "initialized": True,
        "pid": os.getpid(),
        "thread_id": get_native_id(),
        "worker_id": (
            f"{os.getpid()}:{get_native_id()}"
        ),
        **_worker_state.market_manager.get_info(),
    }
