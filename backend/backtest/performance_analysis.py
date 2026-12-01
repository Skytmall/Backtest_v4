"""Performance summary for Backtest_v4 research results."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN

from backend.backtest.numerical.numerical_precision import (
    MONEY_DECIMALS,
    QUANTITY_DECIMALS,
)

from collections import defaultdict, deque
import math
from statistics import median

import pandas as pd

__version__ = "1.1.1"

_MONEY_UNIT = Decimal(1).scaleb(-MONEY_DECIMALS)
_QUANTITY_UNIT = Decimal(1).scaleb(-QUANTITY_DECIMALS)



def _decimal(value: object, name: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid {name}.") from exc

    if not result.is_finite():
        raise ValueError(f"Non-finite {name}.")

    return result

def analyze_equity(
    equity_curve: pd.DataFrame,
    initial_cash: object,
) -> dict[str, Decimal | int]:
    """Calculate point-in-time equity performance metrics.

    Does not infer daily frequency or annualize event-level returns.
    Includes initial cash in the starting high-water mark.
    """

    if not isinstance(equity_curve, pd.DataFrame):
        raise TypeError("equity_curve must be a DataFrame.")

    if "equity" not in equity_curve.columns:
        raise ValueError("Missing equity column.")

    if equity_curve.empty:
        raise ValueError("Equity curve is empty.")

    initial = _decimal(initial_cash, "initial_cash")

    if initial <= 0:
        raise ValueError("Initial cash must be positive.")

    values = [
        _decimal(value, "equity")
        for value in equity_curve["equity"]
    ]

    if any(value < 0 for value in values):
        raise ValueError("Equity cannot be negative.")

    final = values[-1]
    maximum = max([initial, *values])
    minimum = min([initial, *values])

    peak = initial
    max_drawdown = Decimal("0")

    for value in values:
        peak = max(peak, value)

        drawdown = (
            (value / peak - Decimal("1")) * Decimal("100")
            if peak > 0
            else Decimal("0")
        )

        if drawdown < max_drawdown:
            max_drawdown = drawdown

    absolute_return = final - initial
    total_return_pct = (
        absolute_return / initial * Decimal("100")
    )

    return {
        "initial_equity": initial,
        "final_equity": final,
        "absolute_return": absolute_return,
        "total_return_pct": total_return_pct,
        "max_drawdown_pct": max_drawdown,
        "highest_equity": maximum,
        "lowest_equity": minimum,
        "equity_points": len(values),
    }


def analyze_advanced(equity_curve: pd.DataFrame, fills, *,
                     annual_sessions: int = 252,
                     risk_free_rate: float = 0.0) -> dict:
    """Analyze FIFO closed sells and observed daily last valuations.

    Each sell fill is one completed trade, even when it consumes multiple
    FIFO lots. Buy fees and sell fees/taxes are apportioned by quantity;
    remaining buy lots stay open. Daily Sharpe uses the last valuation per
    Asia/Taipei date, sample standard deviation, and an annual effective
    risk-free rate converted to a per-observation rate.
    """
    if not isinstance(equity_curve, pd.DataFrame):
        raise TypeError("equity_curve must be a DataFrame.")
    if type(annual_sessions) is not int or annual_sessions <= 0:
        raise ValueError("annual_sessions must be a positive integer.")
    if not math.isfinite(float(risk_free_rate)) or risk_free_rate <= -1:
        raise ValueError("risk_free_rate must be finite and greater than -1.")

    lots = defaultdict(deque)
    closed = []
    annual_counts = defaultdict(int)
    observed_years = set()
    previous_time = None
    for fill in fills:
        timestamp = pd.Timestamp(fill.filled_at)
        if pd.isna(timestamp) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("Fill timestamps must be timezone-aware.")
        if previous_time is not None and timestamp < previous_time:
            raise ValueError("Fills must be in chronological order.")
        previous_time = timestamp
        quantity = _decimal(fill.quantity, "fill quantity")
        price = _decimal(fill.price, "fill price")
        fee = _decimal(fill.fee, "fill fee")
        tax = _decimal(fill.tax, "fill tax")
        if quantity <= 0 or price <= 0 or fee < 0 or tax < 0:
            raise ValueError("Invalid fill quantity, price, fee or tax.")
        instrument = fill.instrument_id
        action = str(fill.action.value).lower()
        if action == "buy":
            lots[instrument].append([quantity, quantity * price + fee + tax])
        elif action == "sell":
            if sum((lot[0] for lot in lots[instrument]), Decimal(0)) < quantity:
                raise ValueError("Sell quantity exceeds available FIFO inventory.")
            remaining, cost = quantity, Decimal(0)
            while remaining:
                lot = lots[instrument][0]
                used = min(remaining, lot[0])
                allocated = lot[1] if used == lot[0] else lot[1] * used / lot[0]
                cost += allocated
                lot[0] -= used
                lot[1] -= allocated
                remaining -= used
                if not lot[0]:
                    lots[instrument].popleft()
            proceeds = (
                quantity * price - fee - tax
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )

            profit = (
                proceeds - cost
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )
            annual_counts[timestamp.tz_convert("Asia/Taipei").year] += 1
            closed.append({"instrument_id": instrument, "quantity": quantity,
                           "cost": cost, "profit": profit,
                           "return_pct": profit / cost * 100})
        else:
            raise ValueError(f"Unsupported fill action: {action}")

    profits = [trade["profit"] for trade in closed]
    wins = sum(p > 0 for p in profits)
    gains = sum((p for p in profits if p > 0), Decimal(0))
    losses = -sum((p for p in profits if p < 0), Decimal(0))
    cagr = sharpe = None
    if not equity_curve.empty:
        if "as_of" not in equity_curve or "equity" not in equity_curve:
            raise ValueError("Equity curve requires as_of and equity columns.")
        timestamps = []
        values = []
        for timestamp, value in zip(equity_curve["as_of"], equity_curve["equity"]):
            ts = pd.Timestamp(timestamp)
            if pd.isna(ts) or ts.tzinfo is None or ts.utcoffset() is None:
                raise ValueError("Equity timestamps must be timezone-aware.")
            observed_years.add(ts.tz_convert("Asia/Taipei").year)
            timestamps.append(ts.tz_convert("UTC"))
            amount = _decimal(value, "equity")
            if amount < 0:
                raise ValueError("Equity cannot be negative.")
            values.append(float(amount))
        if any(b <= a for a, b in zip(timestamps, timestamps[1:])):
            raise ValueError("Equity timestamps must be strictly increasing.")
        seconds = (timestamps[-1] - timestamps[0]).total_seconds()
        if seconds > 0 and values[0] > 0:
            try:
                cagr = (values[-1] / values[0]) ** (365.25 * 86400 / seconds) - 1
            except OverflowError:
                cagr = None
            if cagr is not None and not math.isfinite(cagr):
                cagr = None
        daily = pd.Series(values, index=pd.DatetimeIndex(timestamps)).groupby(
            pd.DatetimeIndex(timestamps).tz_convert("Asia/Taipei").date
        ).last()
        if len(daily) >= 3 and (daily.iloc[:-1] > 0).all():
            returns = daily.pct_change().dropna()
            deviation = float(returns.std(ddof=1))
            if math.isfinite(deviation) and deviation > 0:
                rf_daily = (1 + risk_free_rate) ** (1 / annual_sessions) - 1
                sharpe = float((returns.mean() - rf_daily) / deviation * math.sqrt(annual_sessions))

    return {
        "cagr": cagr, "sharpe": sharpe,
        "completed_trades": len(closed),
        **annual_trade_metrics(annual_counts, observed_years),
        "win_rate": Decimal(wins) / len(closed) * 100 if closed else None,
        "average_trade_return_pct": sum((t["return_pct"] for t in closed), Decimal(0)) / len(closed) if closed else None,
        "profit_factor": gains / losses if losses else None,
        "closed_trades": closed,
        "open_positions": {key: sum((lot[0] for lot in value), Decimal(0)) for key, value in lots.items() if value},
        "rules": {"matching": "FIFO; each sell fill is one completed trade; buy fees allocated proportionally; sell fees and tax deducted",
                  "cagr": "first to last observed equity, actual elapsed seconds, 365.25 days/year",
                  "sharpe": "last equity per Asia/Taipei date; successive observed daily returns; sample standard deviation",
                  "annual_sessions": annual_sessions, "risk_free_rate": risk_free_rate},
    }


def annual_trade_metrics(counts, years):
    """Completed sell fills by Taipei calendar year; zero-trade observed years included."""
    values = [int(counts.get(year, 0)) for year in sorted(set(years) | set(counts))]
    return {
        "annual_trade_count_mean": sum(values) / len(values) if values else None,
        "annual_trade_count_median": float(median(values)) if values else None,
    }


class StreamingPerformance:
    """Single-pass performance statistics."""

    def __init__(
        self,
        initial_cash,
        annual_sessions: int = 252,
        risk_free_rate: float = 0.0,
    ):
        self.initial = _decimal(
            initial_cash, "initial_cash"
        )

        if self.initial <= 0:
            raise ValueError("Initial cash must be positive.")

        if type(annual_sessions) is not int or annual_sessions <= 0:
            raise ValueError("Invalid annual_sessions.")

        risk_free_rate = float(risk_free_rate)

        if not math.isfinite(risk_free_rate) or risk_free_rate <= -1:
            raise ValueError("Invalid risk_free_rate.")

        self.annual_sessions = annual_sessions
        self.rf_daily = (
            (1 + risk_free_rate)
            ** (1 / annual_sessions) - 1
        )

        self.final = self.initial
        self.highest = self.initial
        self.lowest = self.initial
        self.peak = self.initial
        self.max_drawdown = Decimal(0)
        self.equity_points = 0

        self.first_time = None
        self.last_time = None
        self.first_equity = None

        self.current_day = None
        self.current_daily_equity = None
        self.previous_daily_equity = None

        self.return_count = 0
        self.return_mean = 0.0
        self.return_m2 = 0.0
        self.downside_sum = 0.0
        self.valid_returns = True

        self.lots = defaultdict(deque)
        self.positions = defaultdict(Decimal)

        self.fill_count = 0
        self.completed_trades = 0
        self.annual_counts = defaultdict(int)
        self.observed_years = set()
        self.wins = 0
        self.loss_count = 0

        self.gains = Decimal(0)
        self.losses = Decimal(0)
        self.trade_return_sum = Decimal(0)
        self.total_fee = Decimal(0)
        self.total_tax = Decimal(0)

        self.last_fill_time = None
        self._finished = False

    def _commit_daily_equity(self, value):
        previous = self.previous_daily_equity

        if previous is not None:
            if previous <= 0:
                self.valid_returns = False
            else:
                r = value / previous - 1.0

                if not math.isfinite(r):
                    self.valid_returns = False
                else:
                    self.return_count += 1

                    delta = r - self.return_mean

                    self.return_mean += (
                        delta / self.return_count
                    )

                    self.return_m2 += (
                        delta * (r - self.return_mean)
                    )

                    downside = min(
                        r - self.rf_daily, 0.0
                    )

                    self.downside_sum += downside ** 2

        self.previous_daily_equity = value

    def update_equity(self, timestamp, equity):
        if self._finished:
            raise RuntimeError("Statistics already finalized.")

        timestamp = pd.Timestamp(timestamp)

        if pd.isna(timestamp) or timestamp.tzinfo is None:
            raise ValueError("Invalid equity timestamp.")

        timestamp = timestamp.tz_convert("UTC")
        equity = _decimal(equity, "equity")

        if equity < 0:
            raise ValueError("Equity cannot be negative.")

        if self.last_time is not None and timestamp <= self.last_time:
            raise ValueError("Equity timestamps must be increasing.")

        if self.first_time is None:
            self.first_time = timestamp
            self.first_equity = equity

        self.last_time = timestamp
        self.final = equity

        self.highest = max(self.highest, equity)
        self.lowest = min(self.lowest, equity)
        self.peak = max(self.peak, equity)

        drawdown = (
            equity / self.peak - Decimal(1)
        ) * Decimal(100)

        self.max_drawdown = min(
            self.max_drawdown, drawdown
        )

        self.equity_points += 1

        day = timestamp.tz_convert("Asia/Taipei").date()
        self.observed_years.add(day.year)

        if self.current_day is not None and day != self.current_day:
            self._commit_daily_equity(
                self.current_daily_equity
            )

        self.current_day = day
        self.current_daily_equity = float(equity)

    def update_fill(self, fill):
        if self._finished:
            raise RuntimeError("Statistics already finalized.")

        timestamp = pd.Timestamp(fill.filled_at)

        if pd.isna(timestamp) or timestamp.tzinfo is None:
            raise ValueError("Invalid fill timestamp.")

        if self.last_fill_time is not None and timestamp < self.last_fill_time:
            raise ValueError("Fills must be chronological.")

        instrument = fill.instrument_id
        action = fill.action.value.lower()

        quantity = _decimal(fill.quantity, "quantity")
        price = _decimal(fill.price, "price")
        fee = _decimal(fill.fee, "fee")
        tax = _decimal(fill.tax, "tax")

        if quantity <= 0 or price <= 0 or fee < 0 or tax < 0:
            raise ValueError("Invalid fill values.")

        if action == "buy":
            self.lots[instrument].append([
                quantity,
                quantity * price + fee + tax,
            ])

            self.positions[instrument] += quantity

        elif action == "sell":
            if quantity > self.positions[instrument]:
                raise ValueError("Insufficient FIFO inventory.")

            remaining = quantity
            cost = Decimal(0)

            while remaining:
                lot = self.lots[instrument][0]
                used = min(remaining, lot[0])

                allocated = (
                    lot[1]
                    if used == lot[0]
                    else lot[1] * used / lot[0]
                )

                cost += allocated
                lot[0] -= used
                lot[1] -= allocated
                remaining -= used

                if not lot[0]:
                    self.lots[instrument].popleft()

            proceeds = (
                quantity * price - fee - tax
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )

            profit = (
                proceeds - cost
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )

            self.positions[instrument] -= quantity
            self.completed_trades += 1
            self.annual_counts[timestamp.tz_convert("Asia/Taipei").year] += 1

            self.trade_return_sum += (
                profit / cost * Decimal(100)
            )

            if profit > 0:
                self.wins += 1
                self.gains += profit

            elif profit < 0:
                self.loss_count += 1
                self.losses -= profit

        else:
            raise ValueError("Unsupported fill action.")

        self.last_fill_time = timestamp
        self.fill_count += 1
        self.total_fee += fee
        self.total_tax += tax

    def finalize(self) -> dict:
        if not self.equity_points:
            raise ValueError("Equity curve is empty.")

        if not self._finished:
            self._commit_daily_equity(
                self.current_daily_equity
            )
            self._finished = True

        absolute_return = self.final - self.initial

        total_return_pct = (
            absolute_return / self.initial * Decimal(100)
        )

        cagr = None
        volatility = None
        sharpe = None
        sortino = None
        calmar = None

        seconds = (
            self.last_time - self.first_time
        ).total_seconds()

        if seconds > 0 and self.first_equity > 0:
            try:
                cagr = (
                    float(self.final) / float(self.first_equity)
                ) ** (365.25 * 86400 / seconds) - 1

                if not math.isfinite(cagr):
                    cagr = None

            except OverflowError:
                cagr = None

        if self.valid_returns and self.return_count >= 2:
            deviation = math.sqrt(
                max(self.return_m2, 0.0)
                / (self.return_count - 1)
            )

            annual_factor = math.sqrt(
                self.annual_sessions
            )

            volatility = deviation * annual_factor

            if deviation > 0:
                sharpe = (
                    (self.return_mean - self.rf_daily)
                    / deviation
                    * annual_factor
                )

            downside_deviation = math.sqrt(
                self.downside_sum / self.return_count
            )

            if downside_deviation > 0:
                sortino = (
                    (self.return_mean - self.rf_daily)
                    / downside_deviation
                    * annual_factor
                )

        if cagr is not None and self.max_drawdown < 0:
            calmar = cagr / (
                abs(float(self.max_drawdown)) / 100
            )

        return {
            "initial_equity": self.initial,
            "final_equity": self.final,
            "absolute_return": absolute_return,
            "total_return_pct": total_return_pct,
            "highest_equity": self.highest,
            "lowest_equity": self.lowest,
            "max_drawdown_pct": self.max_drawdown,
            "equity_points": self.equity_points,

            "cagr": cagr,
            "volatility": volatility,
            "sharpe": sharpe,
            "sortino": sortino,
            "calmar": calmar,

            "fill_count": self.fill_count,
            "completed_trades": self.completed_trades,
            **annual_trade_metrics(self.annual_counts, self.observed_years),

            "win_rate": (
                Decimal(self.wins)
                / self.completed_trades * 100
                if self.completed_trades else None
            ),

            "average_trade_return_pct": (
                self.trade_return_sum
                / self.completed_trades
                if self.completed_trades else None
            ),

            "profit_factor": (
                self.gains / self.losses
                if self.losses else None
            ),

            "average_win": (
                self.gains / self.wins
                if self.wins else None
            ),

            "average_loss": (
                -self.losses / self.loss_count
                if self.loss_count else None
            ),

            "total_fee": self.total_fee,
            "total_tax": self.total_tax,

            "open_positions": {
                key: value
                for key, value in self.positions.items()
                if value
            },
        }
