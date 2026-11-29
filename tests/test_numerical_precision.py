import json
import traceback
from fractions import Fraction
from decimal import Decimal
from pathlib import Path

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_BUY,
    ACTION_SELL,
    STATUS_SUCCESS,
    STATUS_INSUFFICIENT_CASH,
    STATUS_INSUFFICIENT_POSITION,
    STATUS_NEGATIVE_PROCEEDS,
    apply_position_fill,
    calculate_position_equity,
)

from backend.backtest.numerical.numerical_performance import (
    initialize_performance,
    update_fill,
    update_equity,
    build_performance_summary,
)

B = ACTION_BUY
S = ACTION_SELL
Q = Fraction
D = Decimal

SYMBOL = "TEST:PRECISION"


def tx(action, quantity, price, fee="0", tax="0"):
    return action, str(quantity), str(price), str(fee), str(tax)


def oracle(initial_cash, trades):
    cash = Q(initial_cash)
    position = Q(0)

    lots = []
    profits = []
    states = []

    for action, quantity, price, fee, tax in trades:
        quantity = Q(quantity)
        price = Q(price)
        fee = Q(fee)
        tax = Q(tax)

        gross = quantity * price
        status = STATUS_SUCCESS

        if action == B:
            cost = gross + fee + tax

            if cost > cash:
                status = STATUS_INSUFFICIENT_CASH
            else:
                cash -= cost
                position += quantity
                lots.append([quantity, cost])

        else:
            proceeds = gross - fee - tax

            if quantity > position:
                status = STATUS_INSUFFICIENT_POSITION

            elif proceeds < 0:
                status = STATUS_NEGATIVE_PROCEEDS

            else:
                cash += proceeds
                position -= quantity

                remaining = quantity
                cost = Q(0)

                while remaining:
                    lot = lots[0]
                    used = min(remaining, lot[0])

                    allocated = lot[1] * used / lot[0]

                    cost += allocated
                    lot[0] -= used
                    lot[1] -= allocated
                    remaining -= used

                    if not lot[0]:
                        lots.pop(0)

                profits.append(proceeds - cost)

        states.append((status, cash, position))

    wins = sum(p > 0 for p in profits)
    losses = sum(p < 0 for p in profits)
    breakeven = sum(p == 0 for p in profits)

    gains = sum(
        (p for p in profits if p > 0),
        Q(0),
    )

    gross_loss = -sum(
        (p for p in profits if p < 0),
        Q(0),
    )

    metrics = {
        "completed_trades": len(profits),
        "winning_trades": wins,
        "losing_trades": losses,
        "breakeven_trades": breakeven,
        "gross_profit": gains,
        "gross_loss": gross_loss,
        "net_realized_profit": gains - gross_loss,
        "win_rate": (
            Q(wins * 100, len(profits))
            if profits else None
        ),
        "profit_factor": (
            gains / gross_loss
            if gross_loss else None
        ),
    }

    return states, metrics


def compare(row, field, expected, actual, discrete=False):

    if discrete or expected is None or actual is None:
        if expected != actual:
            row["logic_differences"].append({
                "field": field,
                "expected": str(expected),
                "actual": str(actual),
            })

        return

    expected_q = Q(expected)

    if isinstance(actual, float):
        actual_q = Q.from_float(actual)
    else:
        actual_q = Q(str(actual))

    difference = actual_q - expected_q

    if difference:
        row["numeric_differences"].append({
            "field": field,
            "expected": str(expected_q),
            "actual": str(actual),
            "absolute_error": float(abs(difference)),
            "signed_error": float(difference),
            "relative_error": (
                float(abs(difference / expected_q))
                if expected_q else None
            ),
        })


def run_case(
    name,
    initial_cash,
    trades,
    backend,
    apply,
    update,
    equity_function,
):
    row = {
        "case": name,
        "backend": backend,
        "logic_differences": [],
        "numeric_differences": [],
    }

    try:
        expected, metrics = oracle(
            initial_cash,
            trades,
        )

        cash = float(initial_cash)
        position = 0.0

        state = initialize_performance(
            initial_cash,
            fifo_capacity=max(16, len(trades) + 1),
        )

        for index, trade in enumerate(trades):
            action, quantity, price, fee, tax = trade

            arguments = tuple(
                map(float, (quantity, price, fee, tax))
            )

            status, cash, position = apply(
                cash,
                position,
                action,
                *arguments,
            )

            expected_status, expected_cash, expected_pos = (
                expected[index]
            )

            compare(
                row,
                f"{index}.status",
                expected_status,
                status,
                True,
            )

            compare(
                row,
                f"{index}.cash",
                expected_cash,
                cash,
            )

            compare(
                row,
                f"{index}.position",
                expected_pos,
                position,
            )

            expected_equity = (
                expected_cash + expected_pos * Q(price)
            )

            actual_equity = equity_function(
                cash,
                position,
                arguments[1],
            )

            compare(
                row,
                f"{index}.equity",
                expected_equity,
                actual_equity,
            )

            if status == STATUS_SUCCESS:
                update(
                    *state,
                    action,
                    *arguments,
                )

        update_equity(
            *state[:2],
            1704067200000000000,
            19723,
            cash + position * float(trades[-1][2]),
        )

        performance = build_performance_summary(
            *state[:2],
            SYMBOL,
        )

        discrete_fields = {
            "completed_trades",
            "winning_trades",
            "losing_trades",
            "breakeven_trades",
        }

        for key, value in metrics.items():
            compare(
                row,
                key,
                value,
                performance[key],
                key in discrete_fields,
            )

        if row["logic_differences"]:
            row["status"] = "FAIL"

        elif row["numeric_differences"]:
            row["status"] = "NUMERIC_DRIFT"

        else:
            row["status"] = "PASS"

    except Exception:
        row["status"] = "ERROR"
        row["traceback"] = traceback.format_exc()

    print(
        f"{name} [{backend}]: "
        f"{row['status']} | "
        f"logic={len(row['logic_differences'])} | "
        f"numeric={len(row['numeric_differences'])}",
        flush=True,
    )

    return row


def build_cases():
    cases = [
        (
            "P01_exact_cash",
            "0.3",
            [tx(B, 3, "0.1")],
        ),
        (
            "P02_insufficient_cash",
            "0.29999999999999999",
            [tx(B, 3, "0.1")],
        ),
        (
            "P02_clear_shortfall",
            "0.29",
            [tx(B, 3, "0.1")],
        ),
        (
            "P03_exact_position",
            "10",
            [tx(B, 3, 1), tx(S, 3, 1)],
        ),
        (
            "P03_fractional_position",
            "10",
            [
                tx(B, "0.1", 1),
                tx(B, "0.2", 1),
                tx(S, "0.3", 1),
            ],
        ),
        (
            "P04_transaction_costs",
            "1000",
            [
                tx(B, 3, "0.1", "0.0004275"),
                tx(S, 3, "0.2", "0.000855", "0.0018"),
            ],
        ),
        (
            "P05_zero_proceeds",
            "10",
            [
                tx(B, 1, 1),
                tx(S, 1, "0.3", "0.1", "0.2"),
            ],
        ),
        (
            "P07_fifo",
            "100",
            [
                tx(B, 2, "0.1"),
                tx(B, 3, "0.2"),
                tx(S, 5, "0.16"),
            ],
        ),
        (
            "P08_partial_fifo",
            "100",
            [
                tx(B, 3, "0.1", "0.01"),
                tx(S, 1, "0.2"),
                tx(S, 2, "0.2"),
            ],
        ),
        (
            "P09_negative_residual",
            "10",
            [
                tx(B, 1, "0.1", "0.2"),
                tx(S, 1, "0.3"),
            ],
        ),
        (
            "P09_positive_residual",
            "10",
            [
                tx(B, 1, "0.3"),
                tx(S, 1, "0.4", "0.1"),
            ],
        ),
        (
            "P10_small_gain",
            "10",
            [
                tx(B, 1, "0.3"),
                tx(S, 1, "0.3000000000000001"),
            ],
        ),
        (
            "P10_small_loss",
            "10",
            [
                tx(B, 1, "0.3"),
                tx(S, 1, "0.2999999999999999"),
            ],
        ),
        (
            "P10_below_float_resolution",
            "10",
            [
                tx(B, 1, "0.3"),
                tx(S, 1, "0.30000000000000001"),
            ],
        ),
        (
            "P11_valuation",
            "10",
            [
                tx(B, 3, "0.1"),
                tx(S, 1, "0.2"),
            ],
        ),
        (
            "P12_mixed",
            "100",
            [
                tx(B, 1, "0.1"),
                tx(S, 1, "0.2"),
                tx(B, 1, "0.3"),
                tx(S, 1, "0.2"),
                tx(B, 1, "0.1", "0.2"),
                tx(S, 1, "0.3"),
            ],
        ),
    ]

    for count in (10, 100, 1000):
        cases.append((
            f"P06_cycles_{count}",
            "100",
            [
                tx(B, 1, "0.1"),
                tx(S, 1, "0.2"),
            ] * count,
        ))

    for scale in (
        "0.000001",
        "1",
        "1000000",
        "100000000",
    ):
        factor = D(scale)

        cases.append((
            f"P13_scale_{scale}",
            str(10 * factor),
            [
                tx(
                    B,
                    1,
                    str(D("0.1") * factor),
                    str(D("0.2") * factor),
                ),
                tx(
                    S,
                    1,
                    str(D("0.3") * factor),
                ),
            ],
        ))

    return cases


def main():
    cases = build_cases()
    results = []

    backends = {
        "numpy": (
            apply_position_fill,
            update_fill,
            calculate_position_equity,
        ),
    }

    try:
        from numba import njit
        from backend.backtest.numerical.numerical_jit import (
            get_numba_backtest_kernel,
        )

        get_numba_backtest_kernel()

        backends["numba"] = tuple(
            njit(
                function,
                fastmath=False,
                boundscheck=True,
            )
            for function in (
                apply_position_fill,
                update_fill,
                calculate_position_equity,
            )
        )

    except Exception:
        results.append({
            "case": "numba_initialization",
            "backend": "numba",
            "status": "ERROR",
            "traceback": traceback.format_exc(),
        })

    for backend, functions in backends.items():
        for name, initial_cash, trades in cases:
            results.append(
                run_case(
                    name,
                    initial_cash,
                    trades,
                    backend,
                    *functions,
                )
            )

    totals = {
        status: sum(
            row["status"] == status
            for row in results
        )
        for status in (
            "PASS",
            "NUMERIC_DRIFT",
            "FAIL",
            "ERROR",
        )
    }

    report = {
        "stage": "B5-3.4",
        "issue": "R01",
        "phase": "baseline",
        "scope": "P01-P13",
        "reference": "Exact Fraction arithmetic",
        "tolerance_applied": False,
        "totals": totals,
        "results": results,
    }

    output = Path("B5-3_R01_precision.json")

    with output.open("x", encoding="utf-8") as stream:
        json.dump(
            report,
            stream,
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )

    print("\n===== R01 PRECISION SUMMARY =====")

    for key, value in totals.items():
        print(f"{key}: {value}")

    print(f"TOTAL: {len(results)}")
    print(f"REPORT: {output.resolve()}")

    if totals["ERROR"]:
        return 2

    if totals["FAIL"]:
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
