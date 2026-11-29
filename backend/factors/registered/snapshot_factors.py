
"""Prefix-safe factors preserving existing backtest formulas."""

from __future__ import annotations

import pandas as pd

from backend.factors.factor_interface import Factor
from backend.factors.factor_registry import FactorSpec


__version__ = "1.0.0"


class UnaryWindowFactor(Factor):

    required_columns = ("value",)

    minimum_period = 1

    def normalize_parameters(self, parameters):

        if set(parameters) - {"period"}:
            raise ValueError("Unknown parameters.")

        period = parameters.get("period", 20)

        if (
            type(period) is not int
            or period < self.minimum_period
        ):
            raise ValueError("Invalid period.")

        return {"period": period}

    def required_history(self, parameters):

        return parameters["period"]


class PandasSMAFactor(UnaryWindowFactor):

    name = "pandas_sma"

    version = "1.0.0"

    description = "Pandas simple moving average"

    def calculate(self, data, parameters):

        period = parameters["period"]

        return data["value"].rolling(
            period,
            min_periods=period,
        ).mean().rename(self.name)


class PandasEMAFactor(UnaryWindowFactor):

    name = "pandas_ema"

    version = "1.0.0"

    description = "Recursive Pandas EMA"

    def required_history(self, parameters):

        return None

    def calculate(self, data, parameters):

        period = parameters["period"]

        return data["value"].ewm(
            span=period,
            adjust=False,
            min_periods=period,
        ).mean().rename(self.name)


class RollingMaxFactor(UnaryWindowFactor):

    name = "rolling_max"

    version = "1.0.0"

    description = "Rolling maximum"

    def calculate(self, data, parameters):

        period = parameters["period"]

        return data["value"].rolling(
            period,
            min_periods=period,
        ).max().rename(self.name)


class RollingMinFactor(UnaryWindowFactor):

    name = "rolling_min"

    version = "1.0.0"

    description = "Rolling minimum"

    def calculate(self, data, parameters):

        period = parameters["period"]

        return data["value"].rolling(
            period,
            min_periods=period,
        ).min().rename(self.name)


class RSVFactor(Factor):

    name = "kd_rsv"

    version = "1.0.0"

    description = "Raw stochastic value"

    required_columns = (
        "close",
        "highest",
        "lowest",
    )

    def normalize_parameters(self, parameters):

        if parameters:
            raise ValueError("RSV accepts no parameters.")

        return {}

    def required_history(self, parameters):

        return 1

    def calculate(self, data, parameters):

        spread = (
            data["highest"] - data["lowest"]
        ).replace(0, float("nan"))

        result = (

            (data["close"] - data["lowest"])

            / spread

            * 100
        ).clip(0, 100)

        return result.rename(self.name)


class SubtractFactor(Factor):

    name = "subtract"

    version = "1.0.0"

    description = "Difference between two input series"

    required_columns = (
        "left",
        "right",
    )

    def normalize_parameters(self, parameters):

        if parameters:
            raise ValueError(
                "Subtract accepts no parameters."
            )

        return {}

    def required_history(self, parameters):

        return 1

    def calculate(self, data, parameters):

        return (
            data["left"] - data["right"]
        ).rename(self.name)


class WilderRSIFactor(UnaryWindowFactor):

    name = "wilder_rsi"

    version = "1.0.0"

    description = "Original strategy Wilder RSI"

    minimum_period = 2

    def required_history(self, parameters):

        return None

    def calculate(self, data, parameters):

        close = data["value"]

        period = parameters["period"]

        delta = close.diff()

        gains = delta.clip(lower=0)

        losses = -delta.clip(upper=0)

        avg_gain = pd.Series(
            float("nan"),
            index=close.index,
            dtype=float,
        )

        avg_loss = pd.Series(
            float("nan"),
            index=close.index,
            dtype=float,
        )

        if len(close) > period:

            g = gains.iloc[1:period + 1].mean()

            l = losses.iloc[1:period + 1].mean()

            for j in range(period, len(close)):

                if j > period:

                    g = (
                        g * (period - 1)
                        + gains.iloc[j]
                    ) / period

                    l = (
                        l * (period - 1)
                        + losses.iloc[j]
                    ) / period

                avg_gain.iloc[j] = g

                avg_loss.iloc[j] = l

        rs = avg_gain / avg_loss.replace(
            0,
            float("nan"),
        )

        rsi = 100 - (100 / (1 + rs))

        rsi = rsi.mask(
            (avg_loss == 0)
            & (avg_gain > 0),
            100,
        )

        rsi = rsi.mask(
            (avg_loss == 0)
            & (avg_gain == 0),
            50,
        )

        return rsi.rename(self.name)


SNAPSHOT_FACTORS = (
    PandasSMAFactor,
    PandasEMAFactor,
    RollingMaxFactor,
    RollingMinFactor,
    RSVFactor,
    SubtractFactor,
    WilderRSIFactor,
)


def register_snapshot_factors(registry):

    """Register built-ins through the existing FactorRegistry."""

    for factor_class in SNAPSHOT_FACTORS:

        registry.register(
            FactorSpec(

                name=factor_class.name,

                version=factor_class.version,

                module=__name__,

                class_name=factor_class.__name__,

                description=factor_class.description,
            )
        )
