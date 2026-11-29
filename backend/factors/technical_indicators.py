"""Reusable technical indicators without trading decisions."""

from __future__ import annotations

import numpy as np
import pandas as pd

def _period(value: int, name: str) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer.")
    return value

def _column(frame: pd.DataFrame, name: str) -> pd.Series:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Market data must be a DataFrame.")

    if name not in frame.columns:
        raise ValueError(f"Missing market column: {name}")

    series = pd.to_numeric(
        frame[name], errors="raise"
    ).astype(float)

    if not np.isfinite(series.to_numpy()).all():
        raise ValueError(f"Invalid values in {name}.")

    return series

def ma(
    frame: pd.DataFrame,
    period: int = 20,
    method: str = "sma",
) -> pd.Series:
    """Simple or exponential moving average of closing prices."""

    period = _period(period, "period")
    close = _column(frame, "close")

    if method == "sma":
        result = close.rolling(
            window=period,
            min_periods=period,
        ).mean()
    elif method == "ema":
        result = close.ewm(
            span=period,
            adjust=False,
            min_periods=period,
        ).mean()
    else:
        raise ValueError(
            "method must be 'sma' or 'ema'."
        )

    return result.rename(
        f"{method.upper()}_{period}"
    )

def kd(
    frame: pd.DataFrame,
    period: int = 9,
    k_smooth: int = 3,
    d_smooth: int = 3,
) -> pd.DataFrame:
    """KD stochastic oscillator with smoothed K and D."""

    period = _period(period, "period")
    k_smooth = _period(k_smooth, "k_smooth")
    d_smooth = _period(d_smooth, "d_smooth")

    high = _column(frame, "high")
    low = _column(frame, "low")
    close = _column(frame, "close")

    if (high < low).any():
        raise ValueError("high cannot be below low.")

    if ((close > high) | (close < low)).any():
        raise ValueError(
            "close must be between low and high."
        )

    highest = high.rolling(
        period, min_periods=period
    ).max()

    lowest = low.rolling(
        period, min_periods=period
    ).min()

    price_range = highest - lowest

    rsv = (
        (close - lowest)
        / price_range.where(price_range != 0)
        * 100.0
    )

    # A zero price range has a neutral RSV of 50.
    rsv = rsv.mask(
        price_range.eq(0) & price_range.notna(),
        50.0,
    )

    k = rsv.ewm(
        alpha=1.0 / k_smooth,
        adjust=False,
        min_periods=1,
    ).mean()

    d = k.ewm(
        alpha=1.0 / d_smooth,
        adjust=False,
        min_periods=1,
    ).mean()

    return pd.DataFrame(
        {"RSV": rsv, "K": k, "D": d},
        index=frame.index,
    )

def macd(
    frame: pd.DataFrame,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    """MACD difference, signal line and histogram."""

    fast = _period(fast, "fast")
    slow = _period(slow, "slow")
    signal = _period(signal, "signal")

    if fast >= slow:
        raise ValueError(
            "fast must be smaller than slow."
        )

    close = _column(frame, "close")

    fast_ema = close.ewm(
        span=fast,
        adjust=False,
        min_periods=fast,
    ).mean()

    slow_ema = close.ewm(
        span=slow,
        adjust=False,
        min_periods=slow,
    ).mean()

    dif = fast_ema - slow_ema

    dea = dif.ewm(
        span=signal,
        adjust=False,
        min_periods=signal,
    ).mean()

    histogram = dif - dea

    return pd.DataFrame(
        {
            "DIF": dif,
            "DEA": dea,
            "HIST": histogram,
        },
        index=frame.index,
    )

def rsi(
    frame: pd.DataFrame,
    period: int = 14,
) -> pd.Series:
    """Wilder RSI, initially seeded with average gains/losses."""

    period = _period(period, "period")
    close = _column(frame, "close")

    result = pd.Series(
        np.nan,
        index=close.index,
        dtype=float,
        name=f"RSI_{period}",
    )

    if len(close) <= period:
        return result

    changes = close.diff()
    gains = changes.clip(lower=0)
    losses = (-changes).clip(lower=0)

    avg_gain = gains.iloc[
        1:period + 1
    ].mean()

    avg_loss = losses.iloc[
        1:period + 1
    ].mean()

    def calculate_value(
        gain: float,
        loss: float,
    ) -> float:
        if loss == 0:
            return 100.0 if gain > 0 else 50.0

        if gain == 0:
            return 0.0

        relative_strength = gain / loss

        return 100.0 - (
            100.0 / (1.0 + relative_strength)
        )

    result.iloc[period] = calculate_value(
        avg_gain, avg_loss
    )

    for index in range(period + 1, len(close)):
        avg_gain = (
            avg_gain * (period - 1)
            + gains.iloc[index]
        ) / period

        avg_loss = (
            avg_loss * (period - 1)
            + losses.iloc[index]
        ) / period

        result.iloc[index] = calculate_value(
            avg_gain, avg_loss
        )

    return result
