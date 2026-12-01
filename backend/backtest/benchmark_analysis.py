"""Buy-and-hold benchmark per instrument; historical index API retained for old callers."""
import math
import numpy as np
import pandas as pd

BENCHMARK_KEY = "__benchmark__"
DEFAULT_BENCHMARK = {"enabled": True, "symbol": "^TWII", "market": "TWSE", "calendar_exchange": "XTAI"}

def normalize_benchmark(value=None):
    if value is None:
        return dict(DEFAULT_BENCHMARK)
    if not isinstance(value, dict) or set(value) - set(DEFAULT_BENCHMARK):
        raise ValueError("Invalid benchmark configuration")
    result = {**DEFAULT_BENCHMARK, **value}
    if type(result["enabled"]) is not bool or any(not isinstance(result[key], str) or not result[key].strip() for key in ("symbol", "market", "calendar_exchange")):
        raise ValueError("Invalid benchmark configuration")
    return result

def download_benchmark(config, start, end, policy, policy_source, confirm=None):
    import yfinance as yf
    from backend.backtest.backtest_market_adapter import expected_daily_sessions, classify_daily_rows, daily_coverage_audit, attach_daily_issues, apply_daily_missing_policy
    from backend.market.calendar_providers.exchange_provider import fetch_market_calendar
    config = normalize_benchmark(config)
    symbol = config["symbol"]
    first, last = pd.Timestamp(start), pd.Timestamp(end)
    end_exclusive = (last + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    calendar = fetch_market_calendar(config["market"], config["calendar_exchange"], first.strftime("%Y-%m-%d"), end_exclusive)
    expected = expected_daily_sessions(calendar, first.date(), last.date())
    for attempt in range(2 if policy == "retry_then_skip_annotated" else 1):
        raw = yf.Ticker(symbol).history(start=first.strftime("%Y-%m-%d"), end=end_exclusive, interval="1d", auto_adjust=True, actions=False)
        if raw.empty or "Close" not in raw:
            if policy == "retry_then_skip_annotated" and attempt == 0:
                continue
            raise ValueError(f"No benchmark data: {symbol}")
        # yfinance daily index is exchange-local date labels.
        frame = pd.DataFrame({"trading_date": pd.DatetimeIndex(raw.index).strftime("%Y-%m-%d"), "close": raw["Close"].to_numpy()})
        dates = frame["trading_date"].tolist()
        keep, issues = classify_daily_rows(frame, dates, expected, required_columns=["close"])
        frame = frame.iloc[keep].copy()
        if frame.empty:
            if policy == "retry_then_skip_annotated" and attempt == 0:
                continue
            raise ValueError("No valid benchmark observations")
        audit = daily_coverage_audit(frame["trading_date"].tolist(), calendar, first.date(), last.date(), policy=policy, policy_source=policy_source, source="yfinance", instrument=symbol)
        attach_daily_issues(audit, issues)
        audit.update(symbol=symbol, retry_count=attempt, price_basis="adjusted close")
        if policy == "retry_then_skip_annotated" and attempt == 0 and (audit.get("missing_dates") or issues):
            continue
        apply_daily_missing_policy(audit, confirm)
        return frame, audit
    raise ValueError("Benchmark unavailable")

def daily_equity(frame):
    times = pd.to_datetime(frame["as_of"], utc=True).dt.tz_convert("Asia/Taipei").dt.tz_localize(None).dt.normalize()
    return pd.Series(pd.to_numeric(frame["equity"]).to_numpy(dtype=float), index=pd.DatetimeIndex(times)).groupby(level=0).last().sort_index()

def daily_benchmark(frame):
    return pd.Series(pd.to_numeric(frame["close"]).to_numpy(dtype=float), index=pd.to_datetime(frame["trading_date"]).dt.normalize()).groupby(level=0).last().sort_index()

def benchmark_metrics(frame):
    if frame is None or frame.empty:
        return {}
    prices = daily_benchmark(frame)
    if len(prices) < 2 or prices.iloc[0] <= 0:
        return {}
    initial = float(frame["initial_cash"].iloc[0]) if "initial_cash" in frame else float(prices.iloc[0])
    returns = prices.pct_change(fill_method=None).dropna()
    elapsed = (prices.index[-1] - prices.index[0]).days
    sd = returns.std(ddof=1)
    try:
        cagr = float(((prices.iloc[-1] / initial) ** (365.25 / elapsed) - 1) * 100) if elapsed else None
        if cagr is not None and not math.isfinite(cagr):
            cagr = None
    except (OverflowError, ZeroDivisionError):
        cagr = None
    return {"total_return_pct": float((prices.iloc[-1] / initial - 1) * 100),
            "max_drawdown_pct": float((prices / prices.cummax().clip(lower=initial) - 1).min() * 100),
            "cagr_pct": cagr,
            "sharpe": float(returns.mean() / sd * math.sqrt(252)) if pd.notna(sd) and sd > 0 else None,
            "start": str(prices.index[0].date()), "end": str(prices.index[-1].date()), "observations": len(prices)}

def relative_metrics(equity, benchmark):
    if equity is None or benchmark is None or equity.empty or benchmark.empty:
        return {}
    aligned = pd.concat([daily_equity(equity).rename("strategy"), daily_benchmark(benchmark).rename("benchmark")], axis=1, join="inner").dropna()
    if len(aligned) < 2 or (aligned.iloc[0] <= 0).any():
        return {}
    if "initial_cash" in benchmark:
        initial = float(benchmark["initial_cash"].iloc[0])
        change = aligned.iloc[-1] / initial - 1
    else:
        change = aligned.iloc[-1] / aligned.iloc[0] - 1
    returns = aligned.pct_change(fill_method=None).dropna()
    returns = returns.replace([np.inf, -np.inf], np.nan).dropna()
    active = returns["strategy"] - returns["benchmark"]
    var, sd = returns["benchmark"].var(ddof=1), active.std(ddof=1)
    beta = float(returns.cov().loc["strategy", "benchmark"] / var) if pd.notna(var) and var > 0 else None
    return {"excess_return_pct": float((change["strategy"] - change["benchmark"]) * 100),
            "beta": beta, "alpha_pct": float((returns["strategy"].mean() - beta * returns["benchmark"].mean()) * 252 * 100) if beta is not None else None,
            "information_ratio": float(active.mean() / sd * math.sqrt(252)) if pd.notna(sd) and sd > 0 else None,
            "observations": len(aligned), "start": str(aligned.index[0].date()), "end": str(aligned.index[-1].date())}


def hold_key(instrument):
    return "__hold__:" + str(instrument)


def buy_and_hold(frame, initial_cash, commission_rate=0):
    """Buy maximum whole shares at first valid open, retain cash, mark at close.

    No final liquidation: this is a holding benchmark, not a closed trade.
    Uses the exact price basis of the strategy's prepared market frame.
    """
    from decimal import Decimal
    if frame is None or frame.empty:
        return None
    initial, fee = Decimal(str(initial_cash)), Decimal(str(commission_rate))
    if initial <= 0 or not 0 <= fee < 1:
        raise ValueError("Invalid benchmark account settings")
    bars = frame.sort_values("timestamp", kind="stable")
    opens = pd.to_numeric(bars["open"], errors="coerce")
    closes = pd.to_numeric(bars["close"], errors="coerce")
    valid = np.isfinite(opens) & np.isfinite(closes) & (opens > 0) & (closes > 0)
    bars = bars.loc[valid]
    if bars.empty:
        return None
    price = Decimal(str(bars.iloc[0]["open"]))
    shares = initial // (price * (1 + fee))
    cash = initial - shares * price * (1 + fee)
    dates = pd.to_datetime(bars["timestamp"], utc=True).dt.tz_convert("Asia/Taipei").dt.strftime("%Y-%m-%d")
    nav = float(cash) + float(shares) * pd.to_numeric(bars["close"]).to_numpy(dtype=float)
    return pd.DataFrame({"trading_date": dates.to_numpy(), "close": nav,
                         "initial_cash": float(initial), "shares": float(shares), "cash": float(cash)})
