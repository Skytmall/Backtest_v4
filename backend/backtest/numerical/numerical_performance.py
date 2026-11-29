
"""Numerical performance statistics for Backtest_v4.

Single-pass statistics and numerical FIFO accounting.
Designed for future JIT compilation.
"""

from __future__ import annotations

import math
import numpy as np

from backend.backtest.numerical.numerical_precision import (
    MONEY_DECIMALS,
    QUANTITY_DECIMALS,
)

from backend.backtest.numerical.numerical_portfolio import (
    ACTION_BUY,
    ACTION_SELL,
)


__version__ = "1.0.1"


# ==========================================
# Floating-point state indexes
# ==========================================

F_INITIAL = 0
F_FINAL = 1
F_HIGHEST = 2
F_LOWEST = 3
F_PEAK = 4
F_MAX_DRAWDOWN = 5

F_FIRST_EQUITY = 6
F_DAILY_EQUITY = 7
F_PREVIOUS_DAILY_EQUITY = 8

F_RETURN_MEAN = 9
F_RETURN_M2 = 10
F_DOWNSIDE_SUM = 11

F_TOTAL_GAINS = 12
F_TOTAL_LOSSES = 13
F_TRADE_RETURN_SUM = 14

F_TOTAL_FEE = 15
F_TOTAL_TAX = 16

F_RISK_FREE_DAILY = 17
F_OPEN_QUANTITY = 18

FLOAT_STATE_SIZE = 19


# ==========================================
# Integer state indexes
# ==========================================

I_EQUITY_POINTS = 0
I_FIRST_TIME = 1
I_LAST_TIME = 2

I_CURRENT_DAY = 3
I_DAILY_COUNT = 4
I_RETURN_COUNT = 5
I_VALID_RETURNS = 6

I_FILL_COUNT = 7
I_COMPLETED_TRADES = 8
I_WINS = 9
I_LOSSES = 10
I_BREAKEVEN = 11

I_WIN_STREAK = 12
I_LOSS_STREAK = 13
I_MAX_WIN_STREAK = 14
I_MAX_LOSS_STREAK = 15

I_ANNUAL_SESSIONS = 16
I_FINALIZED = 17

I_FIFO_HEAD = 18
I_FIFO_TAIL = 19
I_FIFO_COUNT = 20

INT_STATE_SIZE = 21


NANOSECONDS_PER_YEAR = (
    365.25 * 86400.0 * 1_000_000_000.0
)


# ==========================================
# Initialization
# ==========================================

def initialize_performance(
    initial_cash,
    annual_sessions=252,
    risk_free_rate=0.0,
    fifo_capacity=16,
):
    """Allocate fixed-size statistics and FIFO arrays."""

    initial_cash = float(initial_cash)
    risk_free_rate = float(risk_free_rate)

    if (
        not math.isfinite(initial_cash)
        or initial_cash <= 0.0
    ):
        raise ValueError("Initial cash must be positive and finite.")

    if (
        type(annual_sessions) is not int
        or annual_sessions <= 0
    ):
        raise ValueError("Invalid annual sessions.")

    if (
        not math.isfinite(risk_free_rate)
        or risk_free_rate <= -1.0
    ):
        raise ValueError("Invalid risk-free rate.")

    if (
        type(fifo_capacity) is not int
        or fifo_capacity <= 0
    ):
        raise ValueError("Invalid FIFO capacity.")

    floats = np.zeros(
        FLOAT_STATE_SIZE,
        dtype=np.float64,
    )

    integers = np.zeros(
        INT_STATE_SIZE,
        dtype=np.int64,
    )

    floats[F_INITIAL] = initial_cash
    floats[F_FINAL] = initial_cash
    floats[F_HIGHEST] = initial_cash
    floats[F_LOWEST] = initial_cash
    floats[F_PEAK] = initial_cash

    floats[F_RISK_FREE_DAILY] = math.expm1(
        math.log1p(risk_free_rate) / annual_sessions
    )

    integers[I_VALID_RETURNS] = 1
    integers[I_ANNUAL_SESSIONS] = annual_sessions

    lot_quantities = np.zeros(
        fifo_capacity,
        dtype=np.float64,
    )

    lot_costs = np.zeros(
        fifo_capacity,
        dtype=np.float64,
    )

    return (
        floats,
        integers,
        lot_quantities,
        lot_costs,
    )


# ==========================================
# Daily return statistics
# ==========================================

def commit_daily_equity(
    floats,
    integers,
    equity,
):
    """Update statistics using the last equity of one day."""

    if integers[I_DAILY_COUNT] > 0:

        previous = floats[
            F_PREVIOUS_DAILY_EQUITY
        ]

        if previous <= 0.0:

            integers[I_VALID_RETURNS] = 0

        else:

            daily_return = equity / previous - 1.0

            if not math.isfinite(daily_return):

                integers[I_VALID_RETURNS] = 0

            else:

                integers[I_RETURN_COUNT] += 1

                count = integers[I_RETURN_COUNT]

                delta = (
                    daily_return
                    - floats[F_RETURN_MEAN]
                )

                floats[F_RETURN_MEAN] += (
                    delta / count
                )

                floats[F_RETURN_M2] += (
                    delta
                    * (
                        daily_return
                        - floats[F_RETURN_MEAN]
                    )
                )

                downside = min(
                    daily_return
                    - floats[F_RISK_FREE_DAILY],
                    0.0,
                )

                floats[F_DOWNSIDE_SUM] += (
                    downside * downside
                )

    floats[F_PREVIOUS_DAILY_EQUITY] = equity

    integers[I_DAILY_COUNT] += 1


# ==========================================
# Equity statistics
# ==========================================

def update_equity(
    floats,
    integers,
    timestamp_ns,
    valuation_day,
    equity,
):
    """Update one numerical valuation event."""

    if integers[I_FINALIZED]:
        raise RuntimeError("Statistics already finalized.")

    if not math.isfinite(equity) or equity < 0.0:
        raise ValueError("Invalid equity.")

    if integers[I_EQUITY_POINTS] == 0:

        integers[I_FIRST_TIME] = timestamp_ns

        floats[F_FIRST_EQUITY] = equity

    else:

        if timestamp_ns <= integers[I_LAST_TIME]:
            raise ValueError(
                "Equity timestamps must be increasing."
            )

        if valuation_day < integers[I_CURRENT_DAY]:
            raise ValueError(
                "Valuation days must be increasing."
            )

        if valuation_day != integers[I_CURRENT_DAY]:

            commit_daily_equity(
                floats,
                integers,
                floats[F_DAILY_EQUITY],
            )

    integers[I_LAST_TIME] = timestamp_ns

    floats[F_FINAL] = equity

    floats[F_HIGHEST] = max(
        floats[F_HIGHEST],
        equity,
    )

    floats[F_LOWEST] = min(
        floats[F_LOWEST],
        equity,
    )

    floats[F_PEAK] = max(
        floats[F_PEAK],
        equity,
    )

    drawdown = (
        equity / floats[F_PEAK] - 1.0
    )

    floats[F_MAX_DRAWDOWN] = min(
        floats[F_MAX_DRAWDOWN],
        drawdown,
    )

    integers[I_CURRENT_DAY] = valuation_day

    floats[F_DAILY_EQUITY] = equity

    integers[I_EQUITY_POINTS] += 1


# ==========================================
# Closed trade statistics
# ==========================================

def update_closed_trade(
    floats,
    integers,
    profit,
    cost,
):
    """Accumulate statistics for one completed sell."""

    profit = round(profit, MONEY_DECIMALS)

    integers[I_COMPLETED_TRADES] += 1

    floats[F_TRADE_RETURN_SUM] += (
        profit / cost
    )

    if profit > 0.0:

        integers[I_WINS] += 1

        floats[F_TOTAL_GAINS] = round(
            floats[F_TOTAL_GAINS] + profit,
            MONEY_DECIMALS,
        )

        integers[I_WIN_STREAK] += 1
        integers[I_LOSS_STREAK] = 0

        integers[I_MAX_WIN_STREAK] = max(
            integers[I_MAX_WIN_STREAK],
            integers[I_WIN_STREAK],
        )

    elif profit < 0.0:

        integers[I_LOSSES] += 1

        floats[F_TOTAL_LOSSES] = round(
            floats[F_TOTAL_LOSSES] - profit,
            MONEY_DECIMALS,
        )

        integers[I_LOSS_STREAK] += 1
        integers[I_WIN_STREAK] = 0

        integers[I_MAX_LOSS_STREAK] = max(
            integers[I_MAX_LOSS_STREAK],
            integers[I_LOSS_STREAK],
        )

    else:

        integers[I_BREAKEVEN] += 1

        integers[I_WIN_STREAK] = 0
        integers[I_LOSS_STREAK] = 0


# ==========================================
# Numerical FIFO accounting
# ==========================================

def update_fill(
    floats,
    integers,
    lot_quantities,
    lot_costs,
    action,
    quantity,
    price,
    fee,
    tax,
):
    """Update statistics for an accepted fill.

    FIFO state represents one instrument.

    Call only after successful portfolio execution.
    FIFO capacity must cover maximum simultaneous
    open buy lots.
    """

    if integers[I_FINALIZED]:
        raise RuntimeError("Statistics already finalized.")

    if (
        action != ACTION_BUY
        and action != ACTION_SELL
    ):
        raise ValueError("Invalid fill action.")

    if (
        not math.isfinite(quantity)
        or not math.isfinite(price)
        or not math.isfinite(fee)
        or not math.isfinite(tax)
        or quantity <= 0.0
        or price <= 0.0
        or fee < 0.0
        or tax < 0.0
    ):
        raise ValueError("Invalid fill values.")

    capacity = len(lot_quantities)

    if capacity == 0 or len(lot_costs) != capacity:
        raise ValueError("Invalid FIFO storage.")

    gross = quantity * price

    if not math.isfinite(gross):
        raise ValueError("Invalid gross value.")

    if action == ACTION_BUY:

        cost = gross + (fee + tax)

        if not math.isfinite(cost) or cost <= 0.0:
            raise ValueError("Invalid buy cost.")

        if integers[I_FIFO_COUNT] >= capacity:
            raise OverflowError("FIFO capacity exceeded.")

        tail = integers[I_FIFO_TAIL]

        lot_quantities[tail] = round(
            quantity,
            QUANTITY_DECIMALS,
        )

        lot_costs[tail] = cost

        integers[I_FIFO_TAIL] = (
            (tail + 1) % capacity
        )

        integers[I_FIFO_COUNT] += 1

        floats[F_OPEN_QUANTITY] = round(
            floats[F_OPEN_QUANTITY] + quantity,
            QUANTITY_DECIMALS,
        )

    else:

        if round(
            floats[F_OPEN_QUANTITY] - quantity,
            QUANTITY_DECIMALS,
        ) < 0.0:
            raise ValueError(
                "Insufficient FIFO inventory."
            )

        # First calculate the matched cost without
        # modifying the FIFO state.

        remaining = round(
            quantity,
            QUANTITY_DECIMALS,
        )
        cost = 0.0

        index = integers[I_FIFO_HEAD]
        count = integers[I_FIFO_COUNT]

        for _ in range(count):

            if remaining <= 0.0:
                break

            lot_quantity = lot_quantities[index]

            used = min(
                remaining,
                lot_quantity,
            )

            if used == lot_quantity:

                allocated_cost = lot_costs[index]

            else:

                allocated_cost = (
                    lot_costs[index]
                    * used / lot_quantity
                )

            cost += allocated_cost
            remaining = round(
                remaining - used,
                QUANTITY_DECIMALS,
            )

            index = (index + 1) % capacity

        if remaining > 0.0:
            raise ValueError(
                "Insufficient FIFO lot quantities."
            )

        if cost <= 0.0 or not math.isfinite(cost):
            raise ValueError("Invalid matched FIFO cost.")

        proceeds = round(
            gross - (fee + tax),
            MONEY_DECIMALS,
        )

        profit = proceeds - cost

        if not math.isfinite(profit):
            raise ValueError("Invalid realized profit.")

        # Commit FIFO changes after validation.

        remaining = round(
            quantity,
            QUANTITY_DECIMALS,
        )

        while remaining > 0.0:

            head = integers[I_FIFO_HEAD]

            lot_quantity = lot_quantities[head]

            used = min(
                remaining,
                lot_quantity,
            )

            if used == lot_quantity:

                lot_quantities[head] = 0.0
                lot_costs[head] = 0.0

                integers[I_FIFO_HEAD] = (
                    (head + 1) % capacity
                )

                integers[I_FIFO_COUNT] -= 1

            else:

                allocated_cost = (
                    lot_costs[head]
                    * used / lot_quantity
                )

                lot_quantities[head] = round(
                    lot_quantities[head] - used,
                    QUANTITY_DECIMALS,
                )

                lot_costs[head] -= allocated_cost

            remaining = round(
                remaining - used,
                QUANTITY_DECIMALS,
            )

        floats[F_OPEN_QUANTITY] = round(
            floats[F_OPEN_QUANTITY] - quantity,
            QUANTITY_DECIMALS,
        )

        if integers[I_FIFO_COUNT] == 0:
            floats[F_OPEN_QUANTITY] = 0.0

        update_closed_trade(
            floats,
            integers,
            profit,
            cost,
        )

    integers[I_FILL_COUNT] += 1

    floats[F_TOTAL_FEE] += fee
    floats[F_TOTAL_TAX] += tax


# ==========================================
# Numerical result indexes
# ==========================================

R_TOTAL_RETURN = 0
R_CAGR = 1
R_MAX_DRAWDOWN = 2
R_VOLATILITY = 3
R_SHARPE = 4
R_SORTINO = 5
R_CALMAR = 6
R_WIN_RATE = 7
R_PROFIT_FACTOR = 8
R_AVERAGE_TRADE_RETURN = 9
R_AVERAGE_WIN = 10
R_AVERAGE_LOSS = 11

RESULT_SIZE = 12


# ==========================================
# Finalization kernel
# ==========================================

def finalize_performance(
    floats,
    integers,
):
    """Calculate final metrics.

    Undefined metrics are represented by NaN.
    """

    if integers[I_EQUITY_POINTS] == 0:
        raise ValueError("No equity observations.")

    if not integers[I_FINALIZED]:

        commit_daily_equity(
            floats,
            integers,
            floats[F_DAILY_EQUITY],
        )

        integers[I_FINALIZED] = 1

    result = np.full(
        RESULT_SIZE,
        np.nan,
        dtype=np.float64,
    )

    initial = floats[F_INITIAL]
    final = floats[F_FINAL]

    result[R_TOTAL_RETURN] = (
        (final - initial) / initial
    )

    result[R_MAX_DRAWDOWN] = (
        floats[F_MAX_DRAWDOWN]
    )

    # Convert separately before subtraction to avoid
    # int64 overflow for very long date ranges.

    elapsed_ns = (
        float(integers[I_LAST_TIME])
        - float(integers[I_FIRST_TIME])
    )

    first_equity = floats[F_FIRST_EQUITY]

    if elapsed_ns > 0.0 and first_equity > 0.0:

        if final == 0.0:

            result[R_CAGR] = -1.0

        else:

            exponent = (
                math.log(final)
                - math.log(first_equity)
            ) * (
                NANOSECONDS_PER_YEAR / elapsed_ns
            )

            if exponent <= 709.0:

                result[R_CAGR] = math.expm1(
                    exponent
                )

    count = integers[I_RETURN_COUNT]

    if (
        integers[I_VALID_RETURNS]
        and count >= 2
    ):

        variance = max(
            floats[F_RETURN_M2] / (count - 1),
            0.0,
        )

        deviation = math.sqrt(variance)

        annual_factor = math.sqrt(
            integers[I_ANNUAL_SESSIONS]
        )

        mean_excess = (
            floats[F_RETURN_MEAN]
            - floats[F_RISK_FREE_DAILY]
        )

        result[R_VOLATILITY] = (
            deviation * annual_factor
        )

        if deviation > 0.0:

            result[R_SHARPE] = (
                mean_excess
                / deviation
                * annual_factor
            )

        downside_deviation = math.sqrt(
            floats[F_DOWNSIDE_SUM] / count
        )

        if downside_deviation > 0.0:

            result[R_SORTINO] = (
                mean_excess
                / downside_deviation
                * annual_factor
            )

    if (
        math.isfinite(result[R_CAGR])
        and floats[F_MAX_DRAWDOWN] < 0.0
    ):

        result[R_CALMAR] = (
            result[R_CAGR]
            / abs(floats[F_MAX_DRAWDOWN])
        )

    completed = integers[I_COMPLETED_TRADES]

    if completed > 0:

        result[R_WIN_RATE] = (
            integers[I_WINS] / completed
        )

        result[R_AVERAGE_TRADE_RETURN] = (
            floats[F_TRADE_RETURN_SUM]
            / completed
        )

    if floats[F_TOTAL_LOSSES] > 0.0:

        result[R_PROFIT_FACTOR] = (
            floats[F_TOTAL_GAINS]
            / floats[F_TOTAL_LOSSES]
        )

    if integers[I_WINS] > 0:

        result[R_AVERAGE_WIN] = (
            floats[F_TOTAL_GAINS]
            / integers[I_WINS]
        )

    if integers[I_LOSSES] > 0:

        result[R_AVERAGE_LOSS] = (
            -floats[F_TOTAL_LOSSES]
            / integers[I_LOSSES]
        )

    return result


# ==========================================
# Python result conversion
# ==========================================

def _optional(value, scale=1.0):

    value = float(value) * scale

    if not math.isfinite(value):
        return None

    return value


def build_performance_summary(
    floats,
    integers,
    instrument_id,
):
    """Convert numerical results into public metrics.

    This function belongs outside the JIT kernel.
    """

    result = finalize_performance(
        floats,
        integers,
    )

    open_quantity = float(
        floats[F_OPEN_QUANTITY]
    )

    return {

        "initial_equity":
            float(floats[F_INITIAL]),

        "final_equity":
            float(floats[F_FINAL]),

        "absolute_return":
            float(
                floats[F_FINAL]
                - floats[F_INITIAL]
            ),

        "total_return_pct":
            _optional(result[R_TOTAL_RETURN], 100),

        "highest_equity":
            float(floats[F_HIGHEST]),

        "lowest_equity":
            float(floats[F_LOWEST]),

        "max_drawdown_pct":
            _optional(result[R_MAX_DRAWDOWN], 100),

        "equity_points":
            int(integers[I_EQUITY_POINTS]),

        "daily_points":
            int(integers[I_DAILY_COUNT]),

        "daily_return_count":
            int(integers[I_RETURN_COUNT]),

        "cagr":
            _optional(result[R_CAGR]),

        "volatility":
            _optional(result[R_VOLATILITY]),

        "sharpe":
            _optional(result[R_SHARPE]),

        "sortino":
            _optional(result[R_SORTINO]),

        "calmar":
            _optional(result[R_CALMAR]),

        "fill_count":
            int(integers[I_FILL_COUNT]),

        "completed_trades":
            int(integers[I_COMPLETED_TRADES]),

        "winning_trades":
            int(integers[I_WINS]),

        "losing_trades":
            int(integers[I_LOSSES]),

        "breakeven_trades":
            int(integers[I_BREAKEVEN]),

        "win_rate":
            _optional(result[R_WIN_RATE], 100),

        "profit_factor":
            _optional(result[R_PROFIT_FACTOR]),

        "average_trade_return_pct":
            _optional(
                result[R_AVERAGE_TRADE_RETURN],
                100,
            ),

        "average_win":
            _optional(result[R_AVERAGE_WIN]),

        "average_loss":
            _optional(result[R_AVERAGE_LOSS]),

        "gross_profit":
            float(floats[F_TOTAL_GAINS]),

        "gross_loss":
            float(floats[F_TOTAL_LOSSES]),

        "net_realized_profit":
            float(
                floats[F_TOTAL_GAINS]
                - floats[F_TOTAL_LOSSES]
            ),

        "max_consecutive_wins":
            int(integers[I_MAX_WIN_STREAK]),

        "max_consecutive_losses":
            int(integers[I_MAX_LOSS_STREAK]),

        "total_fee":
            float(floats[F_TOTAL_FEE]),

        "total_tax":
            float(floats[F_TOTAL_TAX]),

        "open_positions":
            (
                {instrument_id: open_quantity}
                if open_quantity > 0.0
                else {}
            ),
    }


# ==========================================
# Debug interface
# ==========================================

def get_numerical_performance_info():
    """Describe numerical performance capabilities.

    @debug
    """

    return {
        "module": "numerical_performance",
        "version": __version__,
        "float_state_size": FLOAT_STATE_SIZE,
        "int_state_size": INT_STATE_SIZE,
        "result_size": RESULT_SIZE,
        "base_state_bytes": (
            FLOAT_STATE_SIZE * 8
            + INT_STATE_SIZE * 8
        ),
        "float_dtype": "float64",
        "integer_dtype": "int64",
        "timestamp_unit": "nanoseconds",
        "daily_returns": True,
        "welford_statistics": True,
        "fifo_accounting": True,
        "fifo_scope": "single_instrument",
        "fifo_storage": "circular_queue",
        "records_equity_curve": False,
        "records_closed_trades": False,
        "jit_ready_design": True,
        "jit_compiled": False,
    }
