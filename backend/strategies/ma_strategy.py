"""Moving-average crossover strategy for BacktestEngine."""
import pandas as pd


class MAStrategy:
    def __init__(self, short_window: int = 5, long_window: int = 20):
        if not 1 <= short_window < long_window:
            raise ValueError("須符合 1 <= short_window < long_window")
        self.short_window = short_window
        self.long_window = long_window
        self.name = f"MA({short_window},{long_window})"

    def generate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        close = pd.to_numeric(df["Close"], errors="coerce")
        df["MA_SHORT"] = close.rolling(self.short_window, min_periods=self.short_window).mean()
        df["MA_LONG"] = close.rolling(self.long_window, min_periods=self.long_window).mean()
        return df

    def generate_factor_requests(self, factors):

        close = factors.field("close")

        return {
            "MA_SHORT": factors.factor(
                "pandas_sma",
                {"value": close},
                {"period": self.short_window},
            ),
            "MA_LONG": factors.factor(
                "pandas_sma",
                {"value": close},
                {"period": self.long_window},
            ),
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
        a, b = df["MA_SHORT"].iloc[i-1:i+1], df["MA_LONG"].iloc[i-1:i+1]
        return bool(a.notna().all() and b.notna().all() and a.iloc[-2] <= b.iloc[-2] and a.iloc[-1] > b.iloc[-1])

    def check_exit_signal(self, df: pd.DataFrame, i: int, current_trade: dict) -> tuple[bool, str]:
        if i < 1:
            return False, ""
        a, b = df["MA_SHORT"].iloc[i-1:i+1], df["MA_LONG"].iloc[i-1:i+1]
        signal = bool(a.notna().all() and b.notna().all() and a.iloc[-2] >= b.iloc[-2] and a.iloc[-1] < b.iloc[-1])
        return signal, "MA 死亡交叉" if signal else ""
