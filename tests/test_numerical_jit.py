
"""Independent NumPy / Numba kernel verification."""

import time

import numpy as np

from benchmarks.benchmark_workers import (
    load_market_data,
    resolve_instrument_id,
)

from backend.backtest.backtest_environment import (
    load_environment,
)

from backend.computing.backend_registry import (
    BackendRegistry,
)

from backend.strategies.strategy_registry import (
    create_strategy_with_parameters,
)

from backend.backtest.numerical.numerical_backtest import (
    run_numerical_backtest,
)

from backend.backtest.numerical.numerical_jit import (
    get_numerical_jit_info,
)


REL_TOL = 1e-9
ABS_TOL = 1e-8


# ==========================================
# Recursive comparison
# ==========================================

def compare_values(expected, actual, path):

    if expected is None or actual is None:

        if expected is not actual:

            raise AssertionError(
                f"{path}: None mismatch"
            )

        return

    if isinstance(expected, dict):

        if not isinstance(actual, dict):

            raise AssertionError(
                f"{path}: type mismatch"
            )

        if expected.keys() != actual.keys():

            raise AssertionError(
                f"{path}: key mismatch"
            )

        for key in expected:

            compare_values(

                expected[key],

                actual[key],

                f"{path}.{key}",

            )

        return

    if isinstance(expected, np.ndarray):

        if not isinstance(actual, np.ndarray):

            raise AssertionError(
                f"{path}: array type mismatch"
            )

        if expected.dtype != actual.dtype:

            raise AssertionError(
                f"{path}: dtype mismatch"
            )

        if expected.shape != actual.shape:

            raise AssertionError(
                f"{path}: shape mismatch"
            )

        if expected.dtype.kind in "biu":

            np.testing.assert_array_equal(

                expected,

                actual,

                err_msg=path,

            )

        else:

            np.testing.assert_allclose(

                actual,

                expected,

                rtol=REL_TOL,

                atol=ABS_TOL,

                equal_nan=True,

                err_msg=path,

            )

        return

    if isinstance(expected, (float, np.floating)):

        np.testing.assert_allclose(

            actual,

            expected,

            rtol=REL_TOL,

            atol=ABS_TOL,

            equal_nan=True,

            err_msg=path,

        )

        return

    if expected != actual:

        raise AssertionError(

            f"{path}: "

            f"NumPy={expected!r}, "

            f"Numba={actual!r}"

        )


def compare_results(expected, actual):

    fields = (

        "result_mode",

        "performance",

        "final_cash",

        "final_positions",

        "order_count",

        "fill_count",

        "rejection_count",

        "pending_order_count",

        "details",

    )

    for field in fields:

        compare_values(

            getattr(expected, field),

            getattr(actual, field),

            field,

        )


# ==========================================
# Core execution
# ==========================================

def execute(
    market_data,
    signals,
    params,
    result_mode,
    kernel_backend,
):

    return run_numerical_backtest(

        market_data,

        signals,

        params["initial_cash"],

        params["commission_rate"],

        params["sell_tax_rate"],

        result_mode=result_mode,

        kernel_backend=kernel_backend,

    )


# ==========================================
# Test entry
# ==========================================

def main():

    import argparse

    parser = argparse.ArgumentParser()

    parser.add_argument(

        "--environment",

        required=True,

    )

    args = parser.parse_args()

    params = load_environment(
        args.environment
    )

    frame = load_market_data(
        params
    )

    instrument = resolve_instrument_id(
        params
    )

    registry = BackendRegistry()

    registry.discover()

    backend = registry.create_backend(
        "numpy"
    )

    history, market_data = (

        backend.execute(

            "prepare_backtest_data",

            instrument,

            frame,

        )

    )

    parameter_sets = params[
        "parameter_sets"
    ]

    if not parameter_sets:

        raise ValueError(
            "No parameter sets."
        )

    print(
        f"Market bars: {len(frame)}"
    )

    print(
        f"Parameter sets: {len(parameter_sets)}"
    )

    # ======================================
    # First compilation
    # ======================================

    strategy = create_strategy_with_parameters(

        params["strategy_key"],

        parameter_sets[0],

    )

    signals = backend.execute(

        "prepare_strategy_signals",

        strategy,

        history,

        market_data,

        verify=False,

    )

    print(
        "Compiling numerical kernel...",
        flush=True,
    )

    start = time.perf_counter()

    compiled_result = execute(

        market_data,

        signals,

        params,

        "full",

        "numba",

    )

    compilation_seconds = (
        time.perf_counter() - start
    )

    reference_result = execute(

        market_data,

        signals,

        params,

        "full",

        "numpy",

    )

    compare_results(

        reference_result,

        compiled_result,

    )

    print(
        "Initial compilation: PASS"
    )

    print(
        f"First call seconds: "
        f"{compilation_seconds:.6f}"
    )

    # ======================================
    # Full parameter verification
    # ======================================

    for result_mode in ("full", "summary"):

        numpy_seconds = 0.0

        numba_seconds = 0.0

        passed = 0

        for parameters in parameter_sets:

            strategy = (
                create_strategy_with_parameters(

                    params["strategy_key"],

                    parameters,

                )
            )

            signals = backend.execute(

                "prepare_strategy_signals",

                strategy,

                history,

                market_data,

                verify=False,

            )

            start = time.perf_counter()

            expected = execute(

                market_data,

                signals,

                params,

                result_mode,

                "numpy",

            )

            numpy_seconds += (
                time.perf_counter() - start
            )

            start = time.perf_counter()

            actual = execute(

                market_data,

                signals,

                params,

                result_mode,

                "numba",

            )

            numba_seconds += (
                time.perf_counter() - start
            )

            try:

                compare_results(

                    expected,

                    actual,

                )

            except AssertionError as exc:

                raise AssertionError(

                    f"Mode={result_mode}, "

                    f"Parameters={parameters}: "

                    f"{exc}"

                ) from exc

            passed += 1

        print(
            f"\n[{result_mode.upper()}]"
        )

        print(
            f"Passed: {passed}/"
            f"{len(parameter_sets)}"
        )

        print(
            f"NumPy seconds: "
            f"{numpy_seconds:.6f}"
        )

        print(
            f"Numba seconds: "
            f"{numba_seconds:.6f}"
        )

        print(
            f"Speedup: "
            f"{numpy_seconds / numba_seconds:.3f}x"
        )

    print(
        "\n===== JIT Information ====="
    )

    info = get_numerical_jit_info()

    for key, value in info.items():

        print(
            f"{key}: {value}"
        )

    if not info["compiled_signatures"]:

        raise RuntimeError(
            "No compiled nopython signatures."
        )

    print(
        "\nALL TESTS PASSED"
    )


if __name__ == "__main__":

    main()
