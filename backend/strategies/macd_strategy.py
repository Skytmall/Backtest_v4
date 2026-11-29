"""MACD DIF/signal crossover strategy."""
import pandas as pd


class MACDStrategy:
    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9):
        if not 1 <= fast < slow or signal < 1:
            raise ValueError("須符合 1 <= fast < slow 且 signal >= 1")
        self.fast, self.slow, self.signal = fast, slow, signal
        self.name = f"MACD({fast},{slow},{signal})"

    def generate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        close = pd.to_numeric(df["Close"], errors="coerce")
        fast_ema = close.ewm(span=self.fast, adjust=False, min_periods=self.fast).mean()
        slow_ema = close.ewm(span=self.slow, adjust=False, min_periods=self.slow).mean()
        df["DIF"] = fast_ema - slow_ema
        df["DEA"] = df["DIF"].ewm(span=self.signal, adjust=False, min_periods=self.signal).mean()
        df["MACD_HIST"] = df["DIF"] - df["DEA"]
        return df

    def generate_factor_requests(self, factors):

        close = factors.field("close")

        fast_ema = factors.factor(
            "pandas_ema",
            {"value": close},
            {"period": self.fast},
        )

        slow_ema = factors.factor(
            "pandas_ema",
            {"value": close},
            {"period": self.slow},
        )

        dif = factors.factor(
            "subtract",
            {
                "left": fast_ema,
                "right": slow_ema,
            },
        )

        dea = factors.factor(
            "pandas_ema",
            {"value": dif},
            {"period": self.signal},
        )

        hist = factors.factor(
            "subtract",
            {
                "left": dif,
                "right": dea,
            },
        )

        return {
            "DIF": dif,
            "DEA": dea,
            "MACD_HIST": hist,
        }

    def generate_cached_indicators(self, df, factors):

        df = df.copy()

        requests = self.generate_factor_requests(
            factors
        )

        for name, request in requests.items():

            df[name] = factors.evaluate(request)

        return df

    def check_entry_signal(self, df: pd.DataFrame, i: int) -> bool:
        if i < 1:
            return False
        a, b = df["DIF"].iloc[i-1:i+1], df["DEA"].iloc[i-1:i+1]
        return bool(a.notna().all() and b.notna().all() and a.iloc[-2] <= b.iloc[-2] and a.iloc[-1] > b.iloc[-1])

    def check_exit_signal(self, df: pd.DataFrame, i: int, current_trade: dict) -> tuple[bool, str]:
        if i < 1:
            return False, ""
        a, b = df["DIF"].iloc[i-1:i+1], df["DEA"].iloc[i-1:i+1]
        signal = bool(a.notna().all() and b.notna().all() and a.iloc[-2] >= b.iloc[-2] and a.iloc[-1] < b.iloc[-1])
        return signal, "MACD 死亡交叉" if signal else ""
