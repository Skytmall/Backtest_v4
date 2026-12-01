"""Explicit registry and parameter contracts for backtest strategies."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Callable, Mapping

from backend.strategies.basic_strategies import BasicStrategy
from backend.strategies.buy_and_hold import BuyAndHold
from backend.strategies.strategy_contract import Strategy
from backend.strategies.indicator_strategy import IndicatorStrategy
from backend.strategies.ma_strategy import MAStrategy
from backend.strategies.kd_strategy import KDStrategy
from backend.strategies.kd_weekly_strategy import WeeklyKDStrategy
from backend.strategies.macd_strategy import MACDStrategy
from backend.strategies.rsi_strategy import RSIStrategy

@dataclass(frozen=True, slots=True)
class StrategyParameter:
    key: str
    label: str
    kind: str
    default: str
    minimum: str | None = None
    maximum: str | None = None

@dataclass(frozen=True, slots=True)
class StrategyDefinition:
    key: str
    label: str
    factory: Callable[..., Strategy]
    eligible_for_annotated_gaps: bool = False
    parameters: tuple[StrategyParameter, ...] = ()
    # None: existing external fixed-share contract. Empty tuple: autonomous.
    # Explicit sides require configure_capital_override(buy_ratio, sell_ratio).
    position_override_sides: tuple[str, ...] | None = None

_QUANTITY = StrategyParameter(
    key="quantity",
    label="交易股數",
    kind="integer",
    default="100",
    minimum="1",
)


def _parameter(key: str, label: str, default: str, minimum: str = "1", maximum: str | None = None, kind: str = "integer") -> StrategyParameter:
    return StrategyParameter(key, label, kind, default, minimum, maximum)


def _indicator_factory(strategy_class: type) -> Callable[..., Strategy]:
    def create(quantity: int, **parameters: object) -> Strategy:
        return IndicatorStrategy(strategy_class(**parameters), quantity)
    return create


_STRATEGIES: tuple[StrategyDefinition, ...] = (

    StrategyDefinition(
        key="buy_and_hold",
        label="Buy and Hold（基準／除錯）",
        factory=BuyAndHold,
        eligible_for_annotated_gaps=True,
        parameters=(_QUANTITY,),
    ),
    StrategyDefinition(
        key="buy_hold",
        label="首次訊號買進並持有（原 IOC 測試）",
        factory=lambda quantity: BasicStrategy(
            "buy_hold",
            quantity,
        ),
        parameters=(_QUANTITY,),
    ),
    StrategyDefinition(
        key="round_trip",
        label="首次買進、第二次訊號賣出",
        factory=lambda quantity: BasicStrategy(
            "round_trip",
            quantity,
        ),
        parameters=(_QUANTITY,),
    ),
    StrategyDefinition(key="ma", label="MA 均線交叉", factory=_indicator_factory(MAStrategy), parameters=(
        _QUANTITY, _parameter("short_window", "短均線期數", "5"),
        _parameter("long_window", "長均線期數", "20"),
    )),
    StrategyDefinition(key="kd", label="KD 隨機指標", factory=_indicator_factory(KDStrategy), parameters=(
        _QUANTITY, _parameter("window", "回看期數", "9"),
        _parameter("k_smooth", "K 平滑期數", "3"), _parameter("d_smooth", "D 平滑期數", "3"),
        _parameter("oversold", "超賣值", "20", "0", "100", "decimal"),
        _parameter("overbought", "超買值", "80", "0", "100", "decimal"),
    )),
    StrategyDefinition(key="kd_weekly", label="週 KD 隨機指標", factory=_indicator_factory(WeeklyKDStrategy), parameters=(
        _QUANTITY, _parameter("window", "RSV 回看週數", "9"),
        _parameter("k_smooth", "K 平滑週數", "3"), _parameter("d_smooth", "D 平滑週數", "3"),
        _parameter("oversold", "超賣值", "20", "0", "100", "decimal"),
        _parameter("overbought", "超買值", "80", "0", "100", "decimal"),
    )),
    StrategyDefinition(key="macd", label="MACD", factory=_indicator_factory(MACDStrategy), parameters=(
        _QUANTITY, _parameter("fast", "快線期數", "12"), _parameter("slow", "慢線期數", "26"),
        _parameter("signal", "訊號線期數", "9"),
    )),
    StrategyDefinition(key="rsi", label="RSI", factory=_indicator_factory(RSIStrategy), parameters=(
        _QUANTITY, _parameter("period", "計算期數", "14", "2"),
        _parameter("oversold", "超賣值", "30", "0", "100", "decimal"),
        _parameter("overbought", "超買值", "70", "0", "100", "decimal"),
    )),
)

_INDEX = {
    definition.key: definition
    for definition in _STRATEGIES
}

def list_strategies() -> tuple[StrategyDefinition, ...]:
    """Return built-in strategies in display order."""
    return _STRATEGIES

def get_strategy_definition(
    key: str,
) -> StrategyDefinition:
    """Reject unknown strategy identifiers."""
    try:
        return _INDEX[key]
    except (KeyError, TypeError) as exc:
        raise ValueError(
            f"不支援的交易策略：{key}"
        ) from exc

def validate_parameter(
    definition: StrategyParameter,
    value: object,
) -> int | Decimal:
    """Validate one typed strategy parameter."""

    if isinstance(value, bool):
        raise ValueError(
            f"{definition.label}不可使用布林值。"
        )

    if definition.kind == "integer":
        if type(value) is int:
            result = value
        elif isinstance(value, str):
            candidate = value.strip()
            if (
                not candidate
                or not candidate.isascii()
                or not candidate.isdecimal()
            ):
                raise ValueError(
                    f"{definition.label}必須為整數。"
                )
            result = int(candidate)
        else:
            raise ValueError(
                f"{definition.label}必須為整數。"
            )

    elif definition.kind == "decimal":
        try:
            result = Decimal(str(value).strip())
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(
                f"{definition.label}必須為有效數字。"
            ) from exc

        if not result.is_finite():
            raise ValueError(
                f"{definition.label}必須為有限數字。"
            )

    else:
        raise ValueError(
            f"不支援的策略參數型別：{definition.kind}"
        )

    if (
        definition.minimum is not None
        and result < Decimal(definition.minimum)
    ):
        raise ValueError(
            f"{definition.label}不得小於 "
            f"{definition.minimum}。"
        )

    if (
        definition.maximum is not None
        and result > Decimal(definition.maximum)
    ):
        raise ValueError(
            f"{definition.label}不得大於 "
            f"{definition.maximum}。"
        )

    return result

def validate_strategy_parameters(
    key: str,
    values: Mapping[str, object],
) -> dict[str, int | Decimal]:
    """Validate supplied parameters against the selected strategy."""

    definition = get_strategy_definition(key)

    if not isinstance(values, Mapping):
        raise TypeError(
            "策略參數必須為鍵值對應資料。"
        )

    allowed = {
        parameter.key
        for parameter in definition.parameters
    }

    unexpected = set(values) - allowed

    if unexpected:
        raise ValueError(
            f"策略包含未知參數：{sorted(unexpected)}"
        )

    validated: dict[str, int | Decimal] = {}

    for parameter in definition.parameters:
        raw_value = values.get(
            parameter.key,
            parameter.default,
        )

        validated[parameter.key] = validate_parameter(
            parameter,
            raw_value,
        )

    return validated

def create_strategy_with_parameters(
    key: str,
    parameters: Mapping[str, object],
) -> Strategy:
    """Create one fresh strategy from validated parameters."""

    definition = get_strategy_definition(key)

    validated = validate_strategy_parameters(
        key,
        parameters,
    )

    strategy = definition.factory(**validated)

    if not callable(getattr(strategy, "on_bar", None)):
        raise TypeError(
            "策略必須提供 on_bar 方法。"
        )

    return strategy

def create_strategy(
    key: str,
    quantity: int,
) -> Strategy:
    """Backward-compatible factory for existing callers."""

    if type(quantity) is not int or quantity <= 0:
        raise ValueError(
            "交易股數必須為正整數。"
        )

    return create_strategy_with_parameters(
        key,
        {"quantity": quantity},
    )

def allows_annotated_gaps(key: str) -> bool:
    """Check eligibility, not full execution safety."""

    return get_strategy_definition(
        key
    ).eligible_for_annotated_gaps
