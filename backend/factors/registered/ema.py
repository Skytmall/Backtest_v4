from backend.factors.factor_interface import Factor
from backend.market.adapters.talib_adapter import calculate_indicator


class EMAFactor(Factor):

    name = "ema"
    version = "1.0.0"
    description = "Exponential Moving Average"
    required_columns = ("close",)

    def normalize_parameters(self, parameters):

        if set(parameters) - {"period"}:
            raise ValueError("Unknown parameters.")

        period = parameters.get("period", 20)

        if type(period) is not int or not 2 <= period <= 100000:
            raise ValueError("Invalid period.")

        return {"period": period}

    def required_history(self, parameters):
        return None

    def calculate(self, data, parameters):

        result = calculate_indicator(
            "EMA",
            data,
            {"timeperiod": parameters["period"]},
        )

        return result.iloc[:, 0].rename("ema")