"""Stochastic KD crossover strategy with SMA-smoothed K/D."""
import pandas as pd


class KDStrategy:
    def __init__(self, window: int = 9, k_smooth: int = 3, d_smooth: int = 3, oversold: float = 20, overbought: float = 80):
        if min(window, k_smooth, d_smooth) < 1 or not (0 <= oversold < overbought <= 100):
            raise ValueError("KD 參數不合法")
        self.window, self.k_smooth, self.d_smooth = window, k_smooth, d_smooth
        self.oversold, self.overbought = oversold, overbought
        self.name = f"KD({window},{k_smooth},{d_smooth})"

    def generate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        high = pd.to_numeric(df["High"], errors="coerce")
        low = pd.to_numeric(df["Low"], errors="coerce")
        close = pd.to_numeric(df["Close"], errors="coerce")
        highest = high.rolling(self.window, min_periods=self.window).max()
        lowest = low.rolling(self.window, min_periods=self.window).min()
        spread = (highest - lowest).replace(0, float("nan"))
        df["RSV"] = ((close - lowest) / spread * 100).clip(0, 100)
        df["K"] = df["RSV"].rolling(self.k_smooth, min_periods=self.k_smooth).mean()
        df["D"] = df["K"].rolling(self.d_smooth, min_periods=self.d_smooth).mean()
        return df

    def generate_factor_requests(self, factors):

        high = factors.field("high")
        low = factors.field("low")
        close = factors.field("close")

        highest = factors.factor(
            "rolling_max",
            {"value": high},
            {"period": self.window},
        )

        lowest = factors.factor(
            "rolling_min",
            {"value": low},
            {"period": self.window},
        )

        rsv = factors.factor(
            "kd_rsv",
            {
                "close": close,
                "highest": highest,
                "lowest": lowest,
            },
        )

        k = factors.factor(
            "pandas_sma",
            {"value": rsv},
            {"period": self.k_smooth},
        )

        d = factors.factor(
            "pandas_sma",
            {"value": k},
            {"period": self.d_smooth},
        )

        return {
            "RSV": rsv,
            "K": k,
            "D": d,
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
        k, d = df["K"].iloc[i-1:i+1], df["D"].iloc[i-1:i+1]
        return bool(k.notna().all() and d.notna().all() and k.iloc[-2] <= d.iloc[-2] and k.iloc[-1] > d.iloc[-1] and min(k.iloc[-2], d.iloc[-2]) < self.oversold)

    def check_exit_signal(self, df: pd.DataFrame, i: int, current_trade: dict) -> tuple[bool, str]:
        if i < 1:
            return False, ""
        k, d = df["K"].iloc[i-1:i+1], df["D"].iloc[i-1:i+1]
        signal = bool(k.notna().all() and d.notna().all() and k.iloc[-2] >= d.iloc[-2] and k.iloc[-1] < d.iloc[-1] and max(k.iloc[-2], d.iloc[-2]) > self.overbought)
        return signal, "KD 高檔死亡交叉" if signal else ""
