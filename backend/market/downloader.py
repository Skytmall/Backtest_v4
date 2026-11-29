# library/downloader.py

import yfinance as yf
import pandas as pd
import time


def download_stock(
    symbol: str,
    start: str,
    end: str,
    interval: str = "1d",
    retries: int = 3,
    timeout: int = 30
) -> pd.DataFrame:

    """下載單一股票的歷史行情及除權息資訊。
    
    @debug
    """
    
    for attempt in range(retries):

        try:
            data = yf.Ticker(symbol).history(
                start=start,
                end=end,
                interval=interval,
                auto_adjust=False,
                actions=True,
                timeout=timeout,
                raise_errors=True
            )

            if data.empty:
                raise ValueError("未取得資料")

            return data

        except Exception as error:

            if attempt == retries - 1:
                raise RuntimeError(
                    f"{symbol} 下載失敗：{error}"
                ) from error

            time.sleep(2 ** (attempt + 1))


def download_multiple(
    symbols: list[str],
    start: str,
    end: str,
    interval: str = "1d",
    delay: float = 1.0
) -> tuple[dict, dict]:

    """下載多檔股票，分別回傳成功資料及失敗紀錄。"""

    results = {}
    errors = {}

    for symbol in symbols:

        try:
            results[symbol] = download_stock(
                symbol, start, end, interval
            )

        except Exception as error:
            errors[symbol] = str(error)

        time.sleep(delay)

    return results, errors


def get_source_info() -> dict:

    """取得資料來源及版本資訊。"""

    return {
        "source": "Yahoo Finance",
        "provider": "yfinance",
        "provider_version": yf.__version__,
        "auto_adjust": False,
        "price_basis": "provider_unadjusted",
        "corporate_actions": True
    }