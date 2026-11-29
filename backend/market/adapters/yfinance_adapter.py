"""
Yahoo Finance 市場資料適配器。

負責將 yfinance 回傳的原始資料轉換為統一市場資料規格。

不負責資料下載、品質驗證、永久儲存及價格調整。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from backend.market.schema import (
    SCHEMA_VERSION,
    AssetType,
    Interval,
    PriceBasis,
    VolumeUnit,
    EventType,
    get_schema,
)


ADAPTER_VERSION = "1.0.0"
SOURCE = "yfinance"


# ==================================================
# 供應商欄位對應
# ==================================================

_COLUMN_MAPPING = {
    "Open": "open",
    "High": "high",
    "Low": "low",
    "Close": "close",
    "Volume": "volume",
}

_ACTION_MAPPING = {
    "Dividends": EventType.CASH_DIVIDEND.value,
    "Stock Splits": EventType.STOCK_SPLIT.value,
}


# ==================================================
# 商品資訊轉換
# ==================================================

def adapt_instrument(
    source_symbol: str,
    symbol: str,
    market: str,
    currency: str,
    market_timezone: str,
    asset_type: str = "stock",
    name: str | None = None,
) -> dict[str, Any]:
    """
    建立標準化商品識別資訊。

    Args:
        source_symbol: Yahoo Finance 商品代號，例如 2330.TW。
        symbol: 市場交易代號，例如 2330。
        market: 市場識別名稱，例如 TWSE。
        currency: 交易幣別，例如 TWD。
        market_timezone: IANA 時區，例如 Asia/Taipei。
        asset_type: 商品類型，預設為 stock。
        name: 商品名稱。

    Returns:
        dict: 商品識別資訊。

    @debug
    """

    values = {
        "source_symbol": source_symbol,
        "symbol": symbol,
        "market": market,
        "currency": currency,
        "market_timezone": market_timezone,
    }

    for field, value in values.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Invalid {field}: {value}")

    asset_type = AssetType(asset_type).value

    ZoneInfo(market_timezone)

    market = market.strip().upper()
    symbol = symbol.strip()
    currency = currency.strip().upper()

    return {
        "instrument_id": f"{market}:{symbol}",
        "symbol": symbol,
        "name": name,
        "market": market,
        "asset_type": asset_type,
        "currency": currency,
        "timezone": market_timezone,
    }


# ==================================================
# 來源資料檢查
# ==================================================

def _check_source_data(data: pd.DataFrame) -> None:
    """檢查來源資料是否具有可轉換的基本結構。"""

    if not isinstance(data, pd.DataFrame):
        raise TypeError("Source data must be a DataFrame.")

    if isinstance(data.columns, pd.MultiIndex):
        raise ValueError(
            "MultiIndex columns are not supported."
        )

    if data.columns.duplicated().any():
        raise ValueError("Duplicate source columns.")

    if not isinstance(data.index, pd.DatetimeIndex):
        raise ValueError(
            "Source data must use a DatetimeIndex."
        )


def _check_instrument(instrument: dict) -> None:
    """檢查商品識別資訊的必要欄位。"""

    if not isinstance(instrument, dict):
        raise TypeError("Instrument must be a dictionary.")

    schema = get_schema("instrument")

    for field, definition in schema.items():
        if definition["required"]:
            if not instrument.get(field):
                raise ValueError(
                    f"Missing instrument field: {field}"
                )


# ==================================================
# 時間轉換
# ==================================================

def _adapt_timestamps(
    index: pd.DatetimeIndex,
    market_timezone: str,
) -> pd.DatetimeIndex:
    """
    將來源時間轉換為市場當地時間。

    已具備時區的資料保留其實際時間點。
    缺少時區的資料不自行推測。
    """

    if index.tz is None:
        raise ValueError(
            "Source timestamps have no timezone."
        )

    return index.tz_convert(market_timezone)


# ==================================================
# 市場行情轉換
# ==================================================

def adapt_market_data(
    data: pd.DataFrame,
    instrument: dict,
    interval: str = "1d",
) -> pd.DataFrame:
    """
    將 yfinance 行情轉換為統一市場行情格式。

    Args:
        data: yfinance Ticker.history() 回傳的 DataFrame。
        instrument: 標準化商品識別資訊。
        interval: 行情頻率，例如 1d、1h、5m。

    Returns:
        pd.DataFrame: 標準化市場行情。

    @debug
    """

    _check_source_data(data)
    _check_instrument(instrument)

    interval = Interval(interval).value

    missing_columns = [
        column
        for column in _COLUMN_MAPPING
        if column not in data.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing source columns: {missing_columns}"
        )

    timestamps = _adapt_timestamps(
        data.index,
        instrument["timezone"],
    )

    result = data[
        list(_COLUMN_MAPPING)
    ].copy(deep=True)

    result = result.rename(columns=_COLUMN_MAPPING)

    result.insert(
        0,
        "timestamp",
        timestamps,
    )

    result.insert(
        0,
        "instrument_id",
        instrument["instrument_id"],
    )

    result["interval"] = interval

    columns = list(
        get_schema("market_data").keys()
    )

    return result[columns].reset_index(drop=True)


# ==================================================
# 公司行為轉換
# ==================================================

def adapt_corporate_actions(
    data: pd.DataFrame,
    instrument: dict,
) -> pd.DataFrame:
    """
    將 yfinance 股利及股票分割資料轉換為公司行為紀錄。

    Args:
        data: 包含 Dividends 與 Stock Splits 的 DataFrame。
        instrument: 標準化商品識別資訊。

    Returns:
        pd.DataFrame: 標準化公司行為事件。

    @debug
    """

    _check_source_data(data)
    _check_instrument(instrument)

    missing_columns = [
        column
        for column in _ACTION_MAPPING
        if column not in data.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Missing corporate action columns: "
            f"{missing_columns}"
        )

    timestamps = _adapt_timestamps(
        data.index,
        instrument["timezone"],
    )

    records = []

    for position, (_, row) in enumerate(data.iterrows()):

        for column, base_event_type in _ACTION_MAPPING.items():

            value = row[column]

            if pd.isna(value):
                raise ValueError(
                    f"Missing corporate action value "
                    f"at row {position}: {column}"
                )

            if value == 0:
                continue

            event_type = base_event_type
            currency = None
            value_unit = None

            if column == "Dividends":

                currency = instrument["currency"]
                value_unit = "currency_per_share"

            elif column == "Stock Splits":

                value_unit = "new_shares_per_old_share"

                if 0 < value < 1:
                    event_type = EventType.REVERSE_SPLIT.value

            records.append({
                "instrument_id": instrument["instrument_id"],
                "event_type": event_type,
                "announced_at": None,
                "effective_date": timestamps[position].date(),
                "value": value,
                "value_unit": value_unit,
                "currency": currency,
            })

    return pd.DataFrame(
        records,
        columns=list(
            get_schema("corporate_action").keys()
        ),
    )


# ==================================================
# 資料來源資訊
# ==================================================

def create_provenance(
    source_symbol: str,
    retrieved_at: str,
    price_basis: str = "unknown",
    volume_unit: str = "unknown",
) -> dict[str, Any]:
    """
    建立 Yahoo Finance 資料來源資訊。

    Args:
        source_symbol: 供應商商品代號，例如 2330.TW。
        retrieved_at: 實際下載時間，須包含時區。
        price_basis: 資料價格調整基準。
        volume_unit: 成交量單位。

    Returns:
        dict: 資料來源資訊。

    @debug
    """

    if not isinstance(source_symbol, str) or not source_symbol.strip():
        raise ValueError("Invalid source symbol.")

    retrieved = datetime.fromisoformat(retrieved_at)

    if retrieved.tzinfo is None:
        raise ValueError(
            "retrieved_at must include timezone information."
        )

    return {
        "source": SOURCE,
        "source_symbol": source_symbol,
        "retrieved_at": retrieved.astimezone(
            timezone.utc
        ).isoformat(),
        "available_at": None,
        "price_basis": PriceBasis(price_basis).value,
        "volume_unit": VolumeUnit(volume_unit).value,
        "schema_version": SCHEMA_VERSION,
    }


# ==================================================
# 完整資料轉換
# ==================================================

def adapt_yfinance_data(
    data: pd.DataFrame,
    source_symbol: str,
    symbol: str,
    market: str,
    currency: str,
    market_timezone: str,
    retrieved_at: str,
    asset_type: str = "stock",
    interval: str = "1d",
    price_basis: str = "unknown",
    volume_unit: str = "unknown",
    name: str | None = None,
) -> dict[str, Any]:
    """
    將 yfinance 原始資料轉換為標準化市場資料集合。

    Args:
        data: yfinance 原始 DataFrame。
        source_symbol: Yahoo Finance 商品代號。
        symbol: 市場交易代號。
        market: 市場所屬交易市場。
        currency: 交易幣別。
        market_timezone: 市場時區。
        retrieved_at: 實際下載時間，須包含時區。
        asset_type: 商品類型。
        interval: 行情頻率。
        price_basis: 價格調整基準。
        volume_unit: 成交量單位。
        name: 商品名稱。

    Returns:
        dict:
            instrument: 商品識別資訊。
            market_data: 標準化市場行情。
            corporate_actions: 標準化公司行為。
            provenance: 資料來源資訊。

    @debug
    """

    instrument = adapt_instrument(
        source_symbol=source_symbol,
        symbol=symbol,
        market=market,
        currency=currency,
        market_timezone=market_timezone,
        asset_type=asset_type,
        name=name,
    )

    return {
        "instrument": instrument,

        "market_data": adapt_market_data(
            data=data,
            instrument=instrument,
            interval=interval,
        ),

        "corporate_actions": adapt_corporate_actions(
            data=data,
            instrument=instrument,
        ),

        "provenance": create_provenance(
            source_symbol=source_symbol,
            retrieved_at=retrieved_at,
            price_basis=price_basis,
            volume_unit=volume_unit,
        ),
    }


# ==================================================
# 適配器資訊
# ==================================================

def get_adapter_info() -> dict[str, Any]:
    """
    取得 Yahoo Finance 適配器資訊。

    Returns:
        dict: 適配器版本、支援能力及限制。

    @debug
    """

    return {
        "adapter": "yfinance_adapter",
        "adapter_version": ADAPTER_VERSION,
        "schema_version": SCHEMA_VERSION,
        "source": SOURCE,
        "requires_network": False,
        "modifies_source_data": False,
        "adjusts_prices": False,
        "supported_input": [
            "yfinance.Ticker.history",
        ],
        "supported_corporate_actions": [
            "cash_dividend",
            "stock_split",
            "reverse_split",
        ],
        "limitations": [
            "不支援 MultiIndex 欄位",
            "不自動推測商品所屬市場",
            "不自動推測價格調整方式",
            "不自動推測成交量單位",
            "不提供公司行為公告時間",
            "不提供歷史資訊可取得時間",
            "商品識別碼尚未處理代號重複使用問題",
        ],
    }