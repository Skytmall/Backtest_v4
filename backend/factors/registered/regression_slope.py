import numpy as np

from backend.factors.factor_interface import Factor
from backend.market.adapters.scipy_adapter import linear_regression


class RegressionSlopeFactor(Factor):

    name = "regression_slope"
    version = "1.0.0"
    description = "Rolling Linear Regression Slope"
    required_columns = ("close",)

    def normalize_parameters(self, parameters):

        if set(parameters) - {"period"}:
            raise ValueError("Unknown parameters.")

        period = parameters.get("period", 20)

        if type(period) is not int or period < 2:
            raise ValueError("Invalid period.")

        return {"period": period}

    def required_history(self, parameters):
        return parameters["period"]

    def calculate(self, data, parameters):

        period = parameters["period"]
        x = np.arange(period, dtype=np.float64)

        def calculate_slope(window):
            return linear_regression(x, window)["slope"]

        return data["close"].rolling(period).apply(
            calculate_slope,
            raw=True,
        ).rename("regression_slope")