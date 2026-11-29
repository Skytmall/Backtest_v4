"""Wilder RSI threshold re-entry / exit strategy."""
import pandas as pd


class RSIStrategy:
    def __init__(self, period: int = 14, oversold: float = 30, overbought: float = 70):
        if period < 2 or not (0 <= oversold < overbought <= 100):
            raise ValueError("RSI 參數不合法")
        self.period, self.oversold, self.overbought = period, oversold, overbought
        self.name = f"RSI({period},{oversold},{overbought})"

    def generate_indicators(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        close = pd.to_numeric(df["Close"], errors="coerce")
        delta = close.diff()
        gains = delta.clip(lower=0)
        losses = -delta.clip(upper=0)
        # Wilder's RMA: seed with first period's simple mean, then recursive smoothing.
        avg_gain = pd.Series(float("nan"), index=close.index, dtype=float)
        avg_loss = pd.Series(float("nan"), index=close.index, dtype=float)
        if len(close) > self.period:
            g = gains.iloc[1:self.period+1].mean()
            l = losses.iloc[1:self.period+1].mean()
            for j in range(self.period, len(close)):
                if j > self.period:
                    g = (g * (self.period - 1) + gains.iloc[j]) / self.period
                    l = (l * (self.period - 1) + losses.iloc[j]) / self.period
                avg_gain.iloc[j], avg_loss.iloc[j] = g, l
        rs = avg_gain / avg_loss.replace(0, float("nan"))
        rsi = 100 - (100 / (1 + rs))
        rsi = rsi.mask((avg_loss == 0) & (avg_gain > 0), 100)
        rsi = rsi.mask((avg_loss == 0) & (avg_gain == 0), 50)
        df["RSI"] = rsi
        return df

    def generate_factor_requests(self, factors):

        close = factors.field("close")

        rsi = factors.factor(
            "wilder_rsi",
            {"value": close},
            {"period": self.period},
        )

        return {
            "RSI": rsi,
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
        x = df["RSI"].iloc[i-1:i+1]
        return bool(x.notna().all() and x.iloc[-2] <= self.oversold and x.iloc[-1] > self.oversold)

    def check_exit_signal(self, df: pd.DataFrame, i: int, current_trade: dict) -> tuple[bool, str]:
        if i < 1:
            return False, ""
        x = df["RSI"].iloc[i-1:i+1]
        signal = bool(x.notna().all() and x.iloc[-2] >= self.overbought and x.iloc[-1] < self.overbought)
        return signal, "RSI 跌回超買區下方" if signal else ""
