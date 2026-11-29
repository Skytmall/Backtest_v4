"""
Yahoo Finance 資料供應商模組。

整合 Downloader 與 Adapter，提供標準化市場資料集合。
不負責資料儲存及資料品質驗證。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.market.downloader import download_stock
from backend.market.adapters.yfinance_adapter import adapt_yfinance_data


PROVIDER_NAME = "yfinance"
PROVIDER_VERSION = "1.0.0"


def fetch_market_bundle(
    source_symbol: str,
    symbol: str,
    market: str,
    currency: str,
    market_timezone: str,
    start: str,
    end: str,
    asset_type: str = "stock",
    interval: str = "1d",
    retries: int = 3,
    timeout: int = 30,
    volume_unit: str = "unknown",
    name: str | None = None,
) -> dict[str, Any]:
    """
    從 Yahoo Finance 取得標準化市場資料集合。

    Args:
        source_symbol: 供應商商品代號，例如 2330.TW。
        symbol: 市場交易代號，例如 2330。
        market: 交易市場，例如 TWSE。
        currency: 交易幣別，例如 TWD。
        market_timezone: 市場時區，例如 Asia/Taipei。
        start: 起始日期，YYYY-MM-DD。
        end: 結束日期，不含當日。
        asset_type: 金融商品類型。
        interval: 行情頻率。
        retries: 最大下載嘗試次數。
        timeout: 請求逾時秒數。
        volume_unit: 成交量單位，未確認時使用 unknown。
        name: 商品名稱。

    Returns:
        dict: 標準化市場資料集合。

    @debug
    """

    data = download_stock(
        symbol=source_symbol,
        start=start,
        end=end,
        interval=interval,
        retries=retries,
        timeout=timeout,
    )

    retrieved_at = datetime.now(
        timezone.utc
    ).isoformat()

    return adapt_yfinance_data(
        data=data,
        source_symbol=source_symbol,
        symbol=symbol,
        market=market,
        currency=currency,
        market_timezone=market_timezone,
        retrieved_at=retrieved_at,
        asset_type=asset_type,
        interval=interval,
        price_basis="provider_unadjusted",
        volume_unit=volume_unit,
        name=name,
    )


def get_provider_info() -> dict[str, Any]:
    """
    取得資料供應商資訊。

    Returns:
        dict: 供應商版本、功能及限制。

    @debug
    """

    return {
        "name": PROVIDER_NAME,
        "version": PROVIDER_VERSION,
        "requires_network": True,
        "requires_database": False,
        "returns_standardized_bundle": True,

        "supported_features": [
            "historical_market_data",
            "corporate_actions",
            "automatic_retrieval_timestamp",
            "download_retry",
            "data_adaptation",
        ],

        "limitations": [
            "尚未確認歷史資訊可取得時間",
            "不保證價格為歷史實際成交價格",
            "受資料供應商服務及資料品質限制",
        ],
    }