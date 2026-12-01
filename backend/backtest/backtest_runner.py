
"""Backtest_v4 - Event-driven single-instrument runner.

Version: 1.0.0

IOC scope:
- One instrument, daily OHLCV bars
- Explicit session opening, bar closing, publication timestamps
- Signals based only on visible bars
- Market orders filled at a later session opening
- Long-only portfolio accounting
- Configurable proportional commission and sell tax
"""

from __future__ import annotations

from dataclasses import dataclass, replace, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

import pandas as pd

from backend.backtest.indicator_snapshot import calculated_columns, snapshot as indicator_snapshot, timestamp_ns
from backend.backtest.performance_analysis import StreamingPerformance
from backend.backtest.execution_portfolio import (
    MarketOrder,
    Portfolio,
    TradeFill,
)
from backend.strategies.strategy_contract import (
    SignalAction,
    Strategy,
    StrategyContext,
    validate_strategy_signal,
)


__version__ = "1.1.0"


@dataclass(frozen=True, slots=True)
class RejectedOrder:
    order: MarketOrder
    reason: str


@dataclass(frozen=True, slots=True)
class BacktestResult:
    orders: tuple[MarketOrder, ...]
    fills: tuple[TradeFill, ...]
    rejections: tuple[RejectedOrder, ...]
    pending_orders: tuple[MarketOrder, ...]
    equity_curve: pd.DataFrame
    final_cash: Decimal
    final_positions: dict[str, Decimal]
    indicator_data: dict | None = field(default=None, compare=False, repr=False)


@dataclass(frozen=True, slots=True)
class BacktestSummary:
    performance: dict[str, Any]
    final_cash: Decimal
    final_positions: dict[str, Decimal]
    order_count: int
    fill_count: int
    rejection_count: int
    pending_order_count: int


def _number(value: Any, name: str) -> Decimal:
    if isinstance(value, bool):
        raise TypeError(f"{name} cannot be boolean.")

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid {name}.") from exc

    if not result.is_finite():
        raise ValueError(f"{name} must be finite.")

    return result


def _supports_history_cow(frame: pd.DataFrame) -> bool:
    """Check whether history can safely use pandas CoW."""

    try:
        major_version = int(pd.__version__.split(".")[0])

        if major_version >= 3:
            cow_enabled = True
        else:
            cow_enabled = (
                pd.get_option("mode.copy_on_write") is True
            )

        if not cow_enabled:
            return False

        if any(dtype == object for dtype in frame.dtypes):
            return False

        return True

    except (AttributeError, ValueError, TypeError, KeyError):
        return False


def _prepare_bars(
    bars: pd.DataFrame,
    instrument_id: str,
) -> pd.DataFrame:
    if not isinstance(bars, pd.DataFrame):
        raise TypeError("bars must be a DataFrame.")

    required = {
        "open_at",
        "timestamp",
        "available_at",
        "open",
        "close",
    }

    missing = required.difference(bars.columns)
    if missing:
        raise ValueError(
            f"Missing columns: {sorted(missing)}"
        )

    if bars.empty:
        raise ValueError("bars cannot be empty.")

    frame = bars.copy(deep=True)

    if "instrument_id" in frame.columns:
        if not frame["instrument_id"].eq(instrument_id).all():
            raise ValueError("Instrument mismatch in bars.")

    for column in ("open_at", "timestamp", "available_at"):
        if frame[column].isna().any():
            raise ValueError(f"{column} cannot be missing.")

        for value in frame[column]:
            ts = pd.Timestamp(value)
            if ts.tzinfo is None or ts.utcoffset() is None:
                raise ValueError(
                    f"{column} must be timezone-aware."
                )

        frame[column] = pd.to_datetime(
            frame[column],
            utc=True,
            errors="raise",
        )

    frame = frame.sort_values(
        "timestamp",
        kind="stable",
    ).reset_index(drop=True)

    if frame["timestamp"].duplicated().any():
        raise ValueError("Duplicate bar closing timestamps.")

    if frame["open_at"].duplicated().any():
        raise ValueError("Duplicate session openings.")

    for row in frame.itertuples(index=False):
        if not (
            row.open_at < row.timestamp <= row.available_at
        ):
            raise ValueError(
                "Expected open_at < timestamp <= available_at."
            )

        if (
            _number(row.open, "open") <= 0
            or _number(row.close, "close") <= 0
        ):
            raise ValueError("Prices must be positive.")

    return frame


class BacktestRunner:
    """Event-driven runner, independent of GUI and data providers."""

    def __init__(
        self,
        initial_cash: object,
        commission_rate: object = "0",
        sell_tax_rate: object = "0",
        *, buy_cash_ratio=0, sell_position_ratio=0,
        sizing_mode=0, sizing_buy=False, sizing_sell=False, sizing_value=0, sizing_basis=0,
    ) -> None:
        self.initial_cash = _number(
            initial_cash,
            "initial_cash",
        )
        self.commission_rate = _number(
            commission_rate,
            "commission_rate",
        )
        self.sell_tax_rate = _number(
            sell_tax_rate,
            "sell_tax_rate",
        )

        self.sizing_mode = sizing_mode
        self.sizing_buy, self.sizing_sell = sizing_buy, sizing_sell
        self.sizing_value = _number(sizing_value, "sizing_value")
        self.sizing_basis = sizing_basis
        self.buy_cash_ratio = _number(buy_cash_ratio, "buy_cash_ratio")
        self.sell_position_ratio = _number(sell_position_ratio, "sell_position_ratio")
        if not (0 <= self.buy_cash_ratio <= 1 and 0 <= self.sell_position_ratio <= 1):
            raise ValueError("Position ratios must be in [0, 1]")

        if self.initial_cash < 0:
            raise ValueError("initial_cash cannot be negative.")

        if not (
            Decimal("0") <= self.commission_rate < 1
            and Decimal("0") <= self.sell_tax_rate < 1
        ):
            raise ValueError(
                "Cost rates must be between 0 and 1."
            )

    def run(
        self,
        instrument_id: str,
        bars: pd.DataFrame,
        strategy: Strategy,
        progress_callback: Callable[[int, int], None] | None = None,
        *,
        result_mode: str = "full",
    ) -> BacktestResult | BacktestSummary:
        if result_mode not in ("full", "summary"):
            raise ValueError("Invalid result_mode.")

        summary_only = result_mode == "summary"

        statistics = (
            StreamingPerformance(self.initial_cash)
            if summary_only
            else None
        )

        if not instrument_id:
            raise ValueError("instrument_id cannot be empty.")

        if not callable(getattr(strategy, "on_bar", None)):
            raise TypeError("strategy must implement on_bar.")

        frame = _prepare_bars(bars, instrument_id)
        use_history_cow = _supports_history_cow(frame)

        print(
            "[DEBUG][History] "
            f"copy_on_write={use_history_cow}, "
            f"object_columns="
            f"{frame.select_dtypes(include=['object']).columns.tolist()!r}",
            flush=True,
        )

        # Build time indexes once per backtest.
        timestamp_index = pd.DatetimeIndex(frame["timestamp"])
        available_at_index = pd.DatetimeIndex(frame["available_at"])

        # Fast slicing is valid only when both time indexes
        # are monotonically increasing.
        use_fast_history_slice = (
            timestamp_index.is_monotonic_increasing
            and available_at_index.is_monotonic_increasing
        )

        # Optional strategy preparation.
        # Strategies without this interface retain
        # their original execution path.

        prepare_history = getattr(
            strategy,
            "prepare_backtest_history",
            None,
        )

        if callable(prepare_history):
            prepare_history(
                frame if use_fast_history_slice else None
            )

        portfolio = Portfolio(
            self.initial_cash,
            record_fills=not summary_only,
        )

        # Only explicitly opted-in strategies receive terminal liquidation.
        liquidate_at_final_open = (
            getattr(strategy, "liquidate_at_final_open", False) is True
        )
        terminal_open_at = frame["open_at"].max()

        orders: list[MarketOrder] = []
        rejected: list[RejectedOrder] = []
        pending: list[MarketOrder] = []
        equity_rows: list[dict[str, Any]] = []

        # Open events run before publication events at equal times.
        # A signal can never fill at an opening occurring at its
        # own decision timestamp.
        events: list[tuple[pd.Timestamp, int, int]] = []

        for index, row in frame.iterrows():
            events.append((row["open_at"], 0, index))
            events.append((row["available_at"], 1, index))

        events.sort(key=lambda item: (item[0], item[1], item[2]))

        total_events = len(events)
        progress_step = max(1, total_events // 200)

        if progress_callback is not None:
            progress_callback(0, total_events)

        sequence = 0
        last_decision_time: pd.Timestamp | None = None

        for processed, (event_time, kind, index) in enumerate(events):
            if (
                progress_callback is not None
                and processed > 0
                and processed % progress_step == 0
            ):
                progress_callback(processed, total_events)

            event_datetime: datetime = event_time.to_pydatetime()

            if kind == 0:
                price = _number(
                    frame.at[index, "open"],
                    "execution_price",
                )

                is_terminal_open = (
                    liquidate_at_final_open
                    and event_time == terminal_open_at
                )

                remaining: list[MarketOrder] = []

                for order in pending:
                    if order.placed_at >= event_datetime:
                        remaining.append(order)
                        continue

                    # Do not establish a new position at the
                    # opening reserved for terminal liquidation.
                    if (
                        is_terminal_open
                        and order.action is SignalAction.BUY
                    ):
                        rejected.append(
                            RejectedOrder(
                                order,
                                "Terminal liquidation: "
                                "new BUY orders are not executed "
                                "at the final session opening.",
                            )
                        )
                        continue

                    override_quantity = None
                    if order.action is SignalAction.BUY:
                        unit = price * (1 + self.commission_rate)
                        if self.buy_cash_ratio:
                            basis = self.initial_cash if self.sizing_basis == 1 else (portfolio.cash + portfolio.position(instrument_id) * price if self.sizing_basis == 2 else portfolio.cash)
                            override_quantity = min(portfolio.cash, basis * self.buy_cash_ratio) // unit
                        elif self.sizing_buy and self.sizing_mode == 2:
                            override_quantity = self.sizing_value
                        elif self.sizing_buy and self.sizing_mode == 3:
                            override_quantity = min(portfolio.cash, self.sizing_value) // unit
                    elif order.action is SignalAction.SELL:
                        held = portfolio.position(instrument_id)
                        if self.sell_position_ratio:
                            override_quantity = (held * self.sell_position_ratio) // Decimal(1)
                        elif self.sizing_sell and self.sizing_mode == 2:
                            override_quantity = min(held, self.sizing_value)
                        elif self.sizing_sell and self.sizing_mode == 3:
                            override_quantity = min(held, self.sizing_value // price)
                    if override_quantity is not None:
                        if override_quantity <= 0:
                            rejected.append(RejectedOrder(order, "Position override: less than one share"))
                            continue
                        order = replace(order, quantity=override_quantity)
                        orders[int(order.order_id[3:]) - 1] = order
                    gross = order.quantity * price
                    fee = gross * self.commission_rate
                    tax = (
                        gross * self.sell_tax_rate
                        if order.action is SignalAction.SELL
                        else Decimal("0")
                    )

                    fill = TradeFill(
                        order_id=order.order_id,
                        instrument_id=order.instrument_id,
                        action=order.action,
                        quantity=order.quantity,
                        price=price,
                        fee=fee,
                        tax=tax,
                        filled_at=event_datetime,
                    )

                    try:
                        portfolio.apply_fill(order, fill)
                    except ValueError as exc:
                        rejected.append(
                            RejectedOrder(order, str(exc))
                        )
                    else:
                        if statistics is not None:
                            statistics.update_fill(fill)

                pending = remaining

                if is_terminal_open:
                    snapshot = portfolio.snapshot()
                    quantity = snapshot.positions.get(
                        instrument_id,
                        Decimal("0"),
                    )

                    if quantity > 0:
                        sequence += 1

                        liquidation_order = MarketOrder(
                            order_id=f"BT-{sequence:08d}",
                            instrument_id=instrument_id,
                            action=SignalAction.SELL,
                            quantity=quantity,
                            placed_at=event_datetime,
                        )

                        orders.append(liquidation_order)

                        gross = quantity * price
                        fee = gross * self.commission_rate
                        tax = gross * self.sell_tax_rate

                        liquidation_fill = TradeFill(
                            order_id=liquidation_order.order_id,
                            instrument_id=instrument_id,
                            action=SignalAction.SELL,
                            quantity=quantity,
                            price=price,
                            fee=fee,
                            tax=tax,
                            filled_at=event_datetime,
                        )

                        try:
                            portfolio.apply_fill(
                                liquidation_order,
                                liquidation_fill,
                            )
                        except ValueError as exc:
                            rejected.append(
                                RejectedOrder(
                                    liquidation_order,
                                    "Terminal liquidation failed: "
                                    + str(exc),
                                )
                            )
                        else:
                            if statistics is not None:
                                statistics.update_fill(liquidation_fill)

                continue

            # Multiple bars published at the same instant produce
            # one strategy decision, not duplicated decisions.
            if last_decision_time == event_time:
                continue

            last_decision_time = event_time

            if use_fast_history_slice:
                timestamp_end = int(
                    timestamp_index.searchsorted(
                        event_time,
                        side="right",
                    )
                )

                available_end = int(
                    available_at_index.searchsorted(
                        event_time,
                        side="right",
                    )
                )

                visible_end = min(
                    timestamp_end,
                    available_end,
                )

                visible = frame.iloc[:visible_end].copy(
                    deep=not use_history_cow,
                )
            else:
                # Preserve correctness for out-of-order publications.
                visible_mask = (
                    (frame["timestamp"] <= event_time)
                    & (frame["available_at"] <= event_time)
                )

                visible = frame.loc[visible_mask].copy(deep=True)

            if visible.empty:
                continue

            context = StrategyContext(
                instrument_id=instrument_id,
                as_of=event_datetime,
                history=visible,
                position=portfolio.position(instrument_id),
            )

            signal = validate_strategy_signal(
                context,
                strategy.on_bar(context),
            )

            if (
                signal is not None
                and signal.action is not SignalAction.HOLD
            ):
                sequence += 1
                order = MarketOrder(
                    order_id=f"BT-{sequence:08d}",
                    instrument_id=instrument_id,
                    action=signal.action,
                    quantity=signal.quantity,
                    placed_at=event_datetime,
                )
                orders.append(order)
                pending.append(order)

            latest_price = _number(
                visible.iloc[-1]["close"],
                "valuation_price",
            )

            equity_value = portfolio.equity(
                {instrument_id: latest_price}
            )

            if statistics is not None:
                statistics.update_equity(
                    event_datetime,
                    equity_value,
                )

            if not summary_only:
                equity_rows.append({
                    "as_of": event_datetime,
                    "cash": portfolio.cash,
                    "equity": equity_value,
                })

        if progress_callback is not None:
            progress_callback(total_events, total_events)

        snapshot = portfolio.snapshot()

        if summary_only:
            return BacktestSummary(
                performance=statistics.finalize(),
                final_cash=snapshot.cash,
                final_positions=dict(snapshot.positions),
                order_count=len(orders),
                fill_count=snapshot.trade_count,
                rejection_count=len(rejected),
                pending_order_count=len(pending),
            )

        indicator_data = None
        get_indicators = getattr(strategy, "get_prepared_indicators", None)
        if callable(get_indicators):
            prepared = get_indicators()
            if prepared is not None and prepared.index.equals(frame.index):
                indicator_data = indicator_snapshot(calculated_columns(prepared, frame.columns),
                                          timestamp_ns(frame["timestamp"]),
                                          timestamp_ns(frame["available_at"]))
        return BacktestResult(
            orders=tuple(orders),
            fills=portfolio.fills(),
            rejections=tuple(rejected),
            pending_orders=tuple(pending),
            equity_curve=pd.DataFrame(equity_rows),
            indicator_data=indicator_data,
            final_cash=snapshot.cash,
            final_positions=dict(snapshot.positions),
        )
