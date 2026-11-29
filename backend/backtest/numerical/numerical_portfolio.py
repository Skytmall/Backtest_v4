
"""Numerical portfolio accounting for Backtest_v4.

Pure numerical functions designed for future JIT compilation.
"""

from __future__ import annotations

import numpy as np

from backend.backtest.numerical.numerical_precision import (
    MONEY_DECIMALS,
    QUANTITY_DECIMALS,
)


__version__ = "1.0.2"


# ==========================================
# Order actions
# ==========================================

ACTION_HOLD = 0
ACTION_BUY = 1
ACTION_SELL = -1


# ==========================================
# Execution status
# ==========================================

STATUS_SUCCESS = 0
STATUS_INVALID_ACTION = 1
STATUS_INVALID_QUANTITY = 2
STATUS_INVALID_PRICE = 3
STATUS_INVALID_COST = 4
STATUS_INSUFFICIENT_CASH = 5
STATUS_INSUFFICIENT_POSITION = 6
STATUS_NEGATIVE_PROCEEDS = 7
STATUS_INVALID_INSTRUMENT = 8
STATUS_INVALID_STATE = 9


# ==========================================
# Portfolio initialization
# ==========================================

def initialize_portfolio(
    initial_cash: float,
    instrument_count: int = 1,
):
    """Initialize numerical portfolio state."""

    initial_cash = float(initial_cash)

    if not np.isfinite(initial_cash):
        raise ValueError("Initial cash must be finite.")

    if initial_cash < 0:
        raise ValueError("Initial cash cannot be negative.")

    if type(instrument_count) is not int:
        raise TypeError("Instrument count must be an integer.")

    if instrument_count <= 0:
        raise ValueError("Instrument count must be positive.")

    positions = np.zeros(
        instrument_count,
        dtype=np.float64,
    )

    return initial_cash, positions


# ==========================================
# Transaction costs
# ==========================================

def calculate_transaction_costs(
    action,
    quantity,
    price,
    commission_rate,
    sell_tax_rate,
):
    """Calculate gross transaction value and costs."""

    gross = quantity * price

    fee = gross * commission_rate

    tax = 0.0

    if action == ACTION_SELL:
        tax = gross * sell_tax_rate

    return gross, fee, tax


# ==========================================
# Single-position accounting kernel
# ==========================================

def apply_position_fill(
    cash,
    position,
    action,
    quantity,
    price,
    fee,
    tax,
):
    """Apply one complete fill to cash and position.

    Return:
        status, next_cash, next_position

    Rejected transactions leave state unchanged.
    """

    if (
        not np.isfinite(cash)
        or not np.isfinite(position)
        or cash < 0.0
        or position < 0.0
    ):
        return STATUS_INVALID_STATE, cash, position

    if (
        action != ACTION_BUY
        and action != ACTION_SELL
    ):
        return STATUS_INVALID_ACTION, cash, position

    if not np.isfinite(quantity) or quantity <= 0.0:
        return STATUS_INVALID_QUANTITY, cash, position

    if quantity != round(quantity, QUANTITY_DECIMALS):
        return STATUS_INVALID_QUANTITY, cash, position

    if not np.isfinite(price) or price <= 0.0:
        return STATUS_INVALID_PRICE, cash, position

    if (
        not np.isfinite(fee)
        or not np.isfinite(tax)
        or fee < 0.0
        or tax < 0.0
    ):
        return STATUS_INVALID_COST, cash, position

    gross = quantity * price
    costs = fee + tax

    if (
        not np.isfinite(gross)
        or not np.isfinite(costs)
    ):
        return STATUS_INVALID_COST, cash, position

    if action == ACTION_BUY:

        total = gross + costs

        if not np.isfinite(total):
            return STATUS_INVALID_COST, cash, position

        cash_after = round(
            cash - total,
            MONEY_DECIMALS,
        )

        if cash_after < 0.0:
            return (
                STATUS_INSUFFICIENT_CASH,
                cash,
                position,
            )

        next_cash = cash_after
        next_position = round(
            position + quantity,
            QUANTITY_DECIMALS,
        )

    else:

        position_after = round(
            position - quantity,
            QUANTITY_DECIMALS,
        )

        if position_after < 0.0:
            return (
                STATUS_INSUFFICIENT_POSITION,
                cash,
                position,
            )

        proceeds = gross - costs

        proceeds = round(
            proceeds,
            MONEY_DECIMALS,
        )

        if proceeds < 0.0:
            return (
                STATUS_NEGATIVE_PROCEEDS,
                cash,
                position,
            )

        next_cash = round(
            cash + proceeds,
            MONEY_DECIMALS,
        )
        next_position = position_after

    if (
        not np.isfinite(next_cash)
        or not np.isfinite(next_position)
    ):
        return STATUS_INVALID_STATE, cash, position

    return (
        STATUS_SUCCESS,
        0.0 if next_cash == 0.0 else next_cash,
        0.0 if next_position == 0.0 else next_position,
    )


# ==========================================
# Multi-instrument accounting
# ==========================================

def apply_portfolio_fill(
    cash,
    positions,
    instrument_index,
    action,
    quantity,
    price,
    fee,
    tax,
):
    """Apply a fill to one instrument.

    Position array is modified only on success.
    """

    if (
        instrument_index < 0
        or instrument_index >= len(positions)
    ):
        return STATUS_INVALID_INSTRUMENT, cash

    status, next_cash, next_position = (
        apply_position_fill(
            cash,
            positions[instrument_index],
            action,
            quantity,
            price,
            fee,
            tax,
        )
    )

    if status == STATUS_SUCCESS:

        positions[instrument_index] = next_position

    return status, next_cash


# ==========================================
# Asset valuation
# ==========================================

def calculate_position_equity(
    cash,
    position,
    price,
):
    """Single-instrument mark-to-market valuation."""

    return cash + position * price


def calculate_portfolio_equity(
    cash,
    positions,
    prices,
):
    """Multi-instrument mark-to-market valuation.

    Prices must be validated before entering this kernel.
    """

    if len(positions) != len(prices):
        raise ValueError("Position and price size mismatch.")

    equity = cash

    for index in range(len(positions)):

        equity += (
            positions[index]
            * prices[index]
        )

    return equity


# ==========================================
# Status description
# ==========================================

STATUS_MESSAGES = {

    STATUS_SUCCESS:
        "Execution successful.",

    STATUS_INVALID_ACTION:
        "Invalid order action.",

    STATUS_INVALID_QUANTITY:
        "Invalid order quantity.",

    STATUS_INVALID_PRICE:
        "Invalid execution price.",

    STATUS_INVALID_COST:
        "Invalid transaction costs.",

    STATUS_INSUFFICIENT_CASH:
        "Insufficient cash.",

    STATUS_INSUFFICIENT_POSITION:
        "Insufficient shares.",

    STATUS_NEGATIVE_PROCEEDS:
        "Costs exceed sale proceeds.",

    STATUS_INVALID_INSTRUMENT:
        "Invalid instrument index.",

    STATUS_INVALID_STATE:
        "Invalid portfolio state.",
}


def get_execution_status_message(status):

    return STATUS_MESSAGES.get(
        status,
        "Unknown execution status.",
    )


# ==========================================
# Debug interface
# ==========================================

def get_numerical_portfolio_info():
    """Describe numerical portfolio capabilities.

    @debug
    """

    return {
        "module": "numerical_portfolio",
        "version": __version__,
        "cash_dtype": "float64",
        "position_dtype": "float64",
        "price_dtype": "float64",
        "long_only": True,
        "full_fill_only": True,
        "supports_multiple_instruments": True,
        "atomic_rejection": True,
        "records_fills": False,
        "jit_ready_design": True,
        "jit_compiled": False,
        "actions": {
            "hold": ACTION_HOLD,
            "buy": ACTION_BUY,
            "sell": ACTION_SELL,
        },
        "execution_status": STATUS_MESSAGES.copy(),
    }
