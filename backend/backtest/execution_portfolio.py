
"""Execution and portfolio accounting contracts.

Backtest_v4
Version: 1.0.0

Scope:
- Market orders
- Full fills
- Cash and long-only position accounting
- Immutable snapshots

Price discovery, order scheduling, exchange rules, and strategy
execution are responsibilities of other modules.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN

from backend.backtest.numerical.numerical_precision import (
    MONEY_DECIMALS,
    QUANTITY_DECIMALS,
)


from backend.strategies.strategy_contract import SignalAction


__version__ = "1.0.1"

_MONEY_UNIT = Decimal(1).scaleb(-MONEY_DECIMALS)
_QUANTITY_UNIT = Decimal(1).scaleb(-QUANTITY_DECIMALS)




def _decimal(value: object, name: str) -> Decimal:
    if isinstance(value, bool):
        raise TypeError(f"{name} must be numeric.")

    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid {name}.") from exc

    if not result.is_finite():
        raise ValueError(f"{name} must be finite.")

    return result


def _aware(value: datetime, name: str) -> None:
    if not isinstance(value, datetime):
        raise TypeError(f"{name} must be datetime.")

    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{name} must be timezone-aware.")


@dataclass(frozen=True, slots=True)
class MarketOrder:
    order_id: str
    instrument_id: str
    action: SignalAction
    quantity: Decimal
    placed_at: datetime

    def __post_init__(self) -> None:
        if not self.order_id or not self.instrument_id:
            raise ValueError("Order identifiers cannot be empty.")

        if self.action not in (
            SignalAction.BUY,
            SignalAction.SELL,
        ):
            raise ValueError("Order must be BUY or SELL.")

        quantity = _decimal(self.quantity, "quantity")
        if quantity <= 0:
            raise ValueError("Order quantity must be positive.")

        _aware(self.placed_at, "placed_at")
        object.__setattr__(self, "quantity", quantity)


@dataclass(frozen=True, slots=True)
class TradeFill:
    order_id: str
    instrument_id: str
    action: SignalAction
    quantity: Decimal
    price: Decimal
    fee: Decimal
    tax: Decimal
    filled_at: datetime

    def __post_init__(self) -> None:
        if not self.order_id or not self.instrument_id:
            raise ValueError("Fill identifiers cannot be empty.")

        if self.action not in (
            SignalAction.BUY,
            SignalAction.SELL,
        ):
            raise ValueError("Fill must be BUY or SELL.")

        values = {
            "quantity": self.quantity,
            "price": self.price,
            "fee": self.fee,
            "tax": self.tax,
        }

        for name, value in values.items():
            number = _decimal(value, name)

            if name in ("quantity", "price"):
                if number <= 0:
                    raise ValueError(f"{name} must be positive.")
            elif number < 0:
                raise ValueError(f"{name} cannot be negative.")

            object.__setattr__(self, name, number)

        _aware(self.filled_at, "filled_at")


@dataclass(frozen=True, slots=True)
class PortfolioSnapshot:
    cash: Decimal
    positions: dict[str, Decimal]
    trade_count: int


class Portfolio:
    """Cash and long-only share accounting.

    apply_fill() is atomic: rejected fills do not change state.
    """

    def __init__(
        self,
        initial_cash: object,
        *,
        record_fills: bool = True,
    ) -> None:
        cash = _decimal(initial_cash, "initial_cash")

        if cash < 0:
            raise ValueError("Initial cash cannot be negative.")

        self._initial_cash = cash
        self._cash = cash
        self._positions: dict[str, Decimal] = {}
        self._fills: list[TradeFill] = []
        self._record_fills = record_fills
        self._fill_count = 0
        self._executed_orders: set[str] = set()

    @property
    def initial_cash(self) -> Decimal:
        return self._initial_cash

    @property
    def cash(self) -> Decimal:
        return self._cash

    def position(self, instrument_id: str) -> Decimal:
        return self._positions.get(
            instrument_id,
            Decimal("0"),
        )

    def snapshot(self) -> PortfolioSnapshot:
        return PortfolioSnapshot(
            cash=self._cash,
            positions=dict(self._positions),
            trade_count=self._fill_count,
        )

    def fills(self) -> tuple[TradeFill, ...]:
        return tuple(self._fills)

    def apply_fill(
        self,
        order: MarketOrder,
        fill: TradeFill,
    ) -> PortfolioSnapshot:
        """Apply one complete fill after all checks succeed."""

        if not isinstance(order, MarketOrder):
            raise TypeError("order must be MarketOrder.")

        if not isinstance(fill, TradeFill):
            raise TypeError("fill must be TradeFill.")

        if order.order_id in self._executed_orders:
            raise ValueError("Order has already been executed.")

        if (
            fill.order_id != order.order_id
            or fill.instrument_id != order.instrument_id
            or fill.action != order.action
            or fill.quantity != order.quantity
        ):
            raise ValueError("Fill does not match its order.")

        if fill.filled_at < order.placed_at:
            raise ValueError("Fill cannot precede order placement.")

        if fill.quantity != fill.quantity.quantize(
            _QUANTITY_UNIT,
            rounding=ROUND_HALF_EVEN,
        ):
            raise ValueError("Unsupported quantity precision.")

        previous = self.position(order.instrument_id)
        gross = fill.quantity * fill.price
        costs = fill.fee + fill.tax

        if order.action == SignalAction.BUY:
            total = gross + costs

            next_cash = (
                self._cash - total
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )

            if next_cash < 0:
                raise ValueError("Insufficient cash.")
            next_quantity = previous + fill.quantity

        else:
            if fill.quantity > previous:
                raise ValueError("Insufficient shares.")

            proceeds = (
                gross - costs
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )

            if proceeds < 0:
                raise ValueError(
                    "Costs exceed sale proceeds."
                )

            next_cash = (
                self._cash + proceeds
            ).quantize(
                _MONEY_UNIT,
                rounding=ROUND_HALF_EVEN,
            )
            next_quantity = previous - fill.quantity

        # Commit only after every validation succeeds.
        self._cash = (
            Decimal(0)
            if next_cash == 0
            else next_cash
        )

        if next_quantity == 0:
            self._positions.pop(order.instrument_id, None)
        else:
            self._positions[order.instrument_id] = next_quantity

        self._fill_count += 1

        if self._record_fills:
            self._fills.append(fill)
        self._executed_orders.add(order.order_id)

        return self.snapshot()

    def equity(
        self,
        prices: dict[str, object],
    ) -> Decimal:
        """Mark positions using explicitly supplied visible prices."""

        total = self._cash

        for instrument_id, quantity in self._positions.items():
            if instrument_id not in prices:
                raise ValueError(
                    f"Missing price for {instrument_id}."
                )

            price = _decimal(
                prices[instrument_id],
                "valuation_price",
            )

            if price <= 0:
                raise ValueError(
                    "Valuation price must be positive."
                )

            total += quantity * price

        return total
