"""B5-3.4 R01 normal-market regression."""

import json
import math
import time
import traceback

from pathlib import Path
from itertools import product
from collections import Counter
from decimal import Decimal

import numpy as np
import pandas as pd

from tests.test_numerical_jit import (
    load_environment,
    load_market_data,
    resolve_instrument_id,
    BackendRegistry,
    create_strategy_with_parameters,
    execute,
    compare_results,
    compare_values,
    get_numerical_jit_info,
)

from backend.backtest.backtest_runner import BacktestRunner

from backend.backtest.numerical.numerical_result_adapter import (
    convert_to_backtest_result,
)

from backend.backtest.performance_analysis import (
    analyze_equity,
    analyze_advanced,
)


ROOT = Path(__file__).resolve().parents[1]
ENV_DIR = ROOT / "workspace" / "environments"

STRATEGIES = ("KD", "MA", "MACD", "RSI")
CAPITALS = (1000000, 100000000, 1000000000)
QUANTITIES = (100, 1000)

COMMISSION = "0.001425"
SELL_TAX = "0.003"

MONEY_TOL = 0.01
METRIC_TOL = 1e-6

COUNTS = (
    "order_count",
    "fill_count",
    "rejection_count",
    "pending_order_count",
)

DETAILS = (
    "orders",
    "fills",
    "rejections",
    "pending_orders",
)

METRICS = (
    "total_return_pct",
    "max_drawdown_pct",
    "cagr",
    "sharpe",
    "win_rate",
    "profit_factor",
    "average_trade_return_pct",
    "completed_trades",
)


def close(a, b, label, tolerance=MONEY_TOL):

    if a is None or b is None:
        assert a is b, (label, a, b)
        return

    a = float(a)
    b = float(b)

    assert math.isfinite(a), (label, a)
    assert math.isfinite(b), (label, b)

    assert abs(a - b) <= tolerance, (
        label, a, b, abs(a - b)
    )


def counts(result):

    return (
        len(result.orders),
        len(result.fills),
        len(result.rejections),
        len(result.pending_orders),
    )


def order_signature(order):

    return (
        order.order_id,
        order.instrument_id,
        order.action,
        Decimal(str(order.quantity)),
        order.placed_at,
    )


def fill_signature(fill):

    return (
        fill.order_id,
        fill.instrument_id,
        fill.action,
        Decimal(str(fill.quantity)),
        fill.filled_at,
    )


def compare_full(expected, actual):

    assert counts(expected) == counts(actual), "Counts"

    for field in ("orders", "pending_orders"):

        a = getattr(expected, field)
        b = getattr(actual, field)

        assert [
            order_signature(x) for x in a
        ] == [
            order_signature(x) for x in b
        ], field

    assert [
        fill_signature(x) for x in expected.fills
    ] == [
        fill_signature(x) for x in actual.fills
    ], "Fill identity"

    for index, (a, b) in enumerate(
        zip(expected.fills, actual.fills)
    ):
        for field in ("price", "fee", "tax"):
            close(
                getattr(a, field),
                getattr(b, field),
                f"Fill {index}: {field}",
                1e-6,
            )

    assert expected.final_positions == actual.final_positions

    close(
        expected.final_cash,
        actual.final_cash,
        "Final cash",
    )

    a = expected.equity_curve
    b = actual.equity_curve

    assert len(a) == len(b)

    pd.testing.assert_index_equal(
        pd.DatetimeIndex(
            pd.to_datetime(a["as_of"], utc=True)
        ),
        pd.DatetimeIndex(
            pd.to_datetime(b["as_of"], utc=True)
        ),
        check_names=False,
    )

    errors = {}

    for field in ("cash", "equity"):

        left = a[field].astype(float).to_numpy()
        right = b[field].astype(float).to_numpy()

        assert np.isfinite(left).all()
        assert np.isfinite(right).all()

        error = float(
            np.max(np.abs(left - right))
        ) if len(left) else 0.0

        errors[field] = error

        assert error <= MONEY_TOL, (
            field, error
        )

    return errors


def legacy_metrics(result, capital):

    metrics = {
        **analyze_equity(
            result.equity_curve,
            capital,
        ),
        **analyze_advanced(
            result.equity_curve,
            result.fills,
        ),
    }

    profits = [
        x["profit"]
        for x in metrics["closed_trades"]
    ]

    metrics.update({
        "winning_trades": sum(
            p > 0 for p in profits
        ),
        "losing_trades": sum(
            p < 0 for p in profits
        ),
        "breakeven_trades": sum(
            p == 0 for p in profits
        ),
        "gross_profit": sum(
            p for p in profits if p > 0
        ),
        "gross_loss": -sum(
            p for p in profits if p < 0
        ),
        "net_realized_profit": sum(profits),
    })

    return metrics


def compare_metrics(expected, actual):

    for field in METRICS:

        if field == "completed_trades":

            assert expected[field] == actual[field], field

        else:

            close(
                expected[field],
                actual[field],
                field,
                METRIC_TOL,
            )


def compare_trade_stats(expected, actual):

    for field in (
        "completed_trades",
        "winning_trades",
        "losing_trades",
        "breakeven_trades",
    ):
        assert expected[field] == actual[field], (
            field, expected[field], actual[field]
        )

    for field in (
        "gross_profit",
        "gross_loss",
        "net_realized_profit",
    ):
        close(
            expected[field],
            actual[field],
            field,
        )


def compare_numerical_modes(full, summary):

    for field in (
        "performance",
        "final_cash",
        "final_positions",
        *COUNTS,
    ):
        compare_values(
            getattr(full, field),
            getattr(summary, field),
            field,
        )


def run_legacy(params, strategy_params, frame, mode):

    runner = BacktestRunner(
        initial_cash=params["initial_cash"],
        commission_rate=params["commission_rate"],
        sell_tax_rate=params["sell_tax_rate"],
    )

    strategy = create_strategy_with_parameters(
        params["strategy_key"],
        strategy_params,
    )

    return runner.run(
        resolve_instrument_id(params),
        frame,
        strategy,
        result_mode=mode,
    )


def timed(function, *args, **kwargs):

    start = time.perf_counter()
    result = function(*args, **kwargs)
    seconds = time.perf_counter() - start

    return result, seconds


def main():

    environments = {}

    for name in STRATEGIES:

        path = ENV_DIR / f"{name}_test_env.json"

        params = load_environment(path)

        assert params["strategy_key"] == name.lower()
        assert params["instrument"] == "2330.TW"
        assert params["parameter_sets"]

        environments[name] = params

    market_params = dict(environments["MA"])

    market_params.update({
        "start_date": "2016-11-24",
        "end_date": "2026-11-24",
        "filter_dates": True,
    })

    frame = load_market_data(market_params)

    instrument = resolve_instrument_id(market_params)

    print(f"Instrument: {instrument}")
    print(f"Market bars: {len(frame)}")

    assert len(frame) > 0

    registry = BackendRegistry()
    registry.discover()

    backend = registry.create_backend("numpy")
    numba_backend = registry.create_backend("numba")

    assert backend.is_available()
    assert numba_backend.is_available()

    history, market = backend.execute(
        "prepare_backtest_data",
        instrument,
        frame,
    )

    report = {
        "stage": "B5-3.4",
        "issue": "R01",
        "phase": "normal_market_regression",
        "instrument": instrument,
        "market_bars": len(frame),
        "start_date": "2016-11-24",
        "end_date": "2026-11-24",
        "commission_rate": COMMISSION,
        "sell_tax_rate": SELL_TAX,
        "money_tolerance": MONEY_TOL,
        "metric_tolerance": METRIC_TOL,
        "expected_scenarios": 24,
        "expected_backtests": 144,
        "results": [],
    }

    total_runs = 0

    for name, capital, quantity in product(
        STRATEGIES, CAPITALS, QUANTITIES
    ):

        case_id = f"{name}_{capital}_{quantity}"

        row = {
            "case": case_id,
            "strategy": name,
            "capital": capital,
            "quantity": quantity,
            "seconds": {},
            "differences": [],
        }

        print(f"\n===== {case_id} =====", flush=True)

        try:

            params = dict(environments[name])

            params.update({
                "initial_cash": str(capital),
                "commission_rate": COMMISSION,
                "sell_tax_rate": SELL_TAX,
                "start_date": "2016-11-24",
                "end_date": "2026-11-24",
            })

            strategy_params = dict(
                params["parameter_sets"][0]
            )

            strategy_params["quantity"] = quantity

            row["parameters"] = strategy_params

            strategy = create_strategy_with_parameters(
                params["strategy_key"],
                strategy_params,
            )

            signals = backend.execute(
                "prepare_strategy_signals",
                strategy,
                history,
                market,
                verify=False,
            )

            results = {}

            for mode in ("full", "summary"):

                result, seconds = timed(
                    run_legacy,
                    params,
                    strategy_params,
                    frame,
                    mode,
                )

                results[("legacy", mode)] = result
                row["seconds"][f"legacy_{mode}"] = seconds
                total_runs += 1

                for kernel in ("numpy", "numba"):

                    result, seconds = timed(
                        execute,
                        market,
                        signals,
                        params,
                        mode,
                        kernel,
                    )

                    results[(kernel, mode)] = result
                    row["seconds"][f"{kernel}_{mode}"] = seconds
                    total_runs += 1

            legacy_full = results[("legacy", "full")]
            legacy_summary = results[("legacy", "summary")]

            reference = legacy_metrics(
                legacy_full,
                capital,
            )

            row["counts"] = counts(legacy_full)

            row["closed_trades"] = reference[
                "completed_trades"
            ]

            row["final_cash"] = str(
                legacy_full.final_cash
            )

            row["final_equity"] = str(
                legacy_full.equity_curve["equity"].iloc[-1]
            )

            def check(label, function, *args):

                try:

                    value = function(*args)
                    print(f"{label}: PASS")
                    return value

                except AssertionError as exc:

                    row["differences"].append({
                        "check": label,
                        "error": str(exc),
                    })

                    print(f"{label}: FAIL | {exc}")

                    return None

            for mode in ("full", "summary"):

                check(
                    f"NumPy/Numba {mode}",
                    compare_results,
                    results[("numpy", mode)],
                    results[("numba", mode)],
                )

            for kernel in ("numpy", "numba"):

                full = results[(kernel, "full")]
                summary = results[(kernel, "summary")]

                converted = convert_to_backtest_result(
                    full,
                    market,
                )

                error = check(
                    f"Legacy/{kernel} transaction and equity",
                    compare_full,
                    legacy_full,
                    converted,
                )

                row[f"{kernel}_max_errors"] = error

                check(
                    f"Legacy/{kernel} metrics",
                    compare_metrics,
                    reference,
                    full.performance,
                )

                check(
                    f"Legacy/{kernel} trade statistics",
                    compare_trade_stats,
                    reference,
                    full.performance,
                )

                check(
                    f"{kernel} FULL/SUMMARY",
                    compare_numerical_modes,
                    full,
                    summary,
                )

            def check_legacy_modes():

                assert counts(legacy_full) == tuple(
                    getattr(legacy_summary, field)
                    for field in COUNTS
                )

                assert (
                    legacy_full.final_positions
                    == legacy_summary.final_positions
                )

                close(
                    legacy_full.final_cash,
                    legacy_summary.final_cash,
                    "Legacy cash",
                )

                compare_metrics(
                    reference,
                    legacy_summary.performance,
                )

            check(
                "Legacy FULL/SUMMARY",
                check_legacy_modes,
            )

            if row["differences"]:

                row["status"] = "FAIL"

            elif row["closed_trades"] == 0:

                row["status"] = "NO_CLOSED_TRADES"

            else:

                row["status"] = "PASS"

        except Exception:

            row["status"] = "ERROR"
            row["traceback"] = traceback.format_exc()

            print(row["traceback"], flush=True)

        report["results"].append(row)

        print(
            f"RESULT: {row['status']}",
            flush=True,
        )

    totals = Counter(
        row["status"]
        for row in report["results"]
    )

    info = get_numerical_jit_info()

    report["totals"] = dict(totals)
    report["completed_backtests"] = total_runs

    report["jit_info"] = info

    report["jit_verified"] = bool(
        info.get("nopython")
        and info.get("compiled_signatures")
    )

    output = ROOT / "B5-3_R01_5_2_normal.json"

    with output.open("x", encoding="utf-8") as handle:

        json.dump(
            report,
            handle,
            ensure_ascii=False,
            indent=2,
            default=str,
        )

    print("\n===== NORMAL MARKET SUMMARY =====")

    for status in (
        "PASS",
        "FAIL",
        "ERROR",
        "NO_CLOSED_TRADES",
    ):
        print(f"{status}: {totals[status]}")

    print(f"SCENARIOS: {len(report['results'])}")
    print(f"BACKTESTS: {total_runs}/144")
    print(f"JIT VERIFIED: {report['jit_verified']}")
    print(f"REPORT: {output}")

    return int(
        totals["PASS"] != 24
        or total_runs != 144
        or not report["jit_verified"]
    )


if __name__ == "__main__":
    raise SystemExit(main())

