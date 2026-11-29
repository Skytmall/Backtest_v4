"""
統一市場資料規格（Market Data Schema）。

定義市場資料的欄位、資料型態、識別方式及基本規範。

本模組不依賴任何資料供應商，
不負責下載、轉換、驗證及儲存資料。
"""

from __future__ import annotations

from enum import Enum
from typing import Any
from copy import deepcopy


SCHEMA_VERSION = "1.0.0"


# ==================================================
# 商品類型
# ==================================================

class AssetType(str, Enum):

    STOCK = "stock"
    ETF = "etf"
    INDEX = "index"
    FUTURES = "futures"
    OPTION = "option"
    BOND = "bond"
    FOREX = "forex"
    CRYPTO = "crypto"
    UNKNOWN = "unknown"


# ==================================================
# 資料頻率
# ==================================================

class Interval(str, Enum):

    MINUTE_1 = "1m"
    MINUTE_5 = "5m"
    MINUTE_15 = "15m"
    MINUTE_30 = "30m"

    HOUR_1 = "1h"

    DAY_1 = "1d"
    WEEK_1 = "1wk"
    MONTH_1 = "1mo"


# ==================================================
# 價格基準
# ==================================================

class PriceBasis(str, Enum):

    RAW = "raw"
    PROVIDER_UNADJUSTED = "provider_unadjusted"
    SPLIT_ADJUSTED = "split_adjusted"
    DIVIDEND_ADJUSTED = "dividend_adjusted"
    TOTAL_RETURN_ADJUSTED = "total_return_adjusted"
    UNKNOWN = "unknown"


# ==================================================
# 成交量單位
# ==================================================

class VolumeUnit(str, Enum):

    SHARE = "share"
    LOT = "lot"
    CONTRACT = "contract"
    TOKEN = "token"
    UNKNOWN = "unknown"


# ==================================================
# 公司行為類型
# ==================================================

class EventType(str, Enum):

    CASH_DIVIDEND = "cash_dividend"
    STOCK_DIVIDEND = "stock_dividend"
    STOCK_SPLIT = "stock_split"
    REVERSE_SPLIT = "reverse_split"
    CAPITAL_REDUCTION = "capital_reduction"
    RIGHTS_ISSUE = "rights_issue"
    MERGER = "merger"
    DELISTING = "delisting"


# ==================================================
# 資料品質狀態
# ==================================================

class ValidationStatus(str, Enum):

    PENDING = "pending"
    PASSED = "passed"
    PASSED_WITH_WARNINGS = "passed_with_warnings"
    FAILED = "failed"


# ==================================================
# 商品識別規格
# ==================================================

_INSTRUMENT_SCHEMA = {

    "instrument_id": {
        "type": "str",
        "required": True,
        "description": "系統內部唯一商品識別碼",
    },

    "symbol": {
        "type": "str",
        "required": True,
        "description": "商品交易代號",
    },

    "name": {
        "type": "str",
        "required": False,
        "description": "商品名稱",
    },

    "market": {
        "type": "str",
        "required": True,
        "description": "商品所屬交易市場",
    },

    "asset_type": {
        "type": "str",
        "required": True,
        "description": "金融商品類型",
        "allowed": [item.value for item in AssetType],
    },

    "currency": {
        "type": "str",
        "required": True,
        "description": "交易幣別",
    },

    "timezone": {
        "type": "str",
        "required": True,
        "description": "市場時區，使用 IANA 時區名稱",
    },
}


# ==================================================
# 市場行情規格
# ==================================================

_MARKET_DATA_SCHEMA = {

    "instrument_id": {
        "type": "str",
        "required": True,
        "description": "商品唯一識別碼",
    },

    "timestamp": {
        "type": "datetime",
        "required": True,
        "description": "行情區間起始時間",
    },

    "open": {
        "type": "float",
        "required": True,
        "description": "開盤價",
    },

    "high": {
        "type": "float",
        "required": True,
        "description": "最高價",
    },

    "low": {
        "type": "float",
        "required": True,
        "description": "最低價",
    },

    "close": {
        "type": "float",
        "required": True,
        "description": "收盤價",
    },

    "volume": {
        "type": "float",
        "required": True,
        "description": "成交量",
    },

    "interval": {
        "type": "str",
        "required": True,
        "description": "行情時間頻率",
        "allowed": [item.value for item in Interval],
    },
}


# ==================================================
# 公司行為規格
# ==================================================

_CORPORATE_ACTION_SCHEMA = {

    "instrument_id": {
        "type": "str",
        "required": True,
        "description": "商品唯一識別碼",
    },

    "event_type": {
        "type": "str",
        "required": True,
        "description": "公司行為類型",
        "allowed": [item.value for item in EventType],
    },

    "announced_at": {
        "type": "datetime",
        "required": False,
        "description": "事件公告時間",
    },

    "effective_date": {
        "type": "date",
        "required": True,
        "description": "事件生效日期",
    },

    "value": {
        "type": "float",
        "required": False,
        "description": "事件數值",
    },

    "value_unit": {
        "type": "str",
        "required": False,
        "description": "事件數值單位",
    },

    "currency": {
        "type": "str",
        "required": False,
        "description": "事件涉及的幣別",
    },
}


# ==================================================
# 資料來源規格
# ==================================================

_PROVENANCE_SCHEMA = {

    "source": {
        "type": "str",
        "required": True,
        "description": "資料供應商",
    },

    "source_symbol": {
        "type": "str",
        "required": True,
        "description": "供應商使用的商品代號",
    },

    "retrieved_at": {
        "type": "datetime",
        "required": True,
        "description": "資料取得時間",
    },

    "available_at": {
        "type": "datetime",
        "required": False,
        "description": "市場參與者最早可取得資訊的時間",
    },

    "price_basis": {
        "type": "str",
        "required": True,
        "description": "價格調整基準",
        "allowed": [item.value for item in PriceBasis],
    },

    "volume_unit": {
        "type": "str",
        "required": True,
        "description": "成交量單位",
        "allowed": [item.value for item in VolumeUnit],
    },

    "schema_version": {
        "type": "str",
        "required": True,
        "description": "資料規格版本",
    },
}


# ==================================================
# 資料品質規格
# ==================================================

_QUALITY_SCHEMA = {

    "validation_status": {
        "type": "str",
        "required": True,
        "description": "資料驗證狀態",
        "allowed": [
            item.value for item in ValidationStatus
        ],
    },

    "validator_version": {
        "type": "str",
        "required": False,
        "description": "資料驗證器版本",
    },

    "validated_at": {
        "type": "datetime",
        "required": False,
        "description": "資料驗證時間",
    },

    "quality_flags": {
        "type": "list",
        "required": False,
        "description": "資料品質異常標記",
    },
}


# ==================================================
# 規格註冊表
# ==================================================

_SCHEMAS = {

    "instrument": _INSTRUMENT_SCHEMA,
    "market_data": _MARKET_DATA_SCHEMA,
    "corporate_action": _CORPORATE_ACTION_SCHEMA,
    "provenance": _PROVENANCE_SCHEMA,
    "quality": _QUALITY_SCHEMA,

}


# ==================================================
# 公開函式
# ==================================================

def list_schemas() -> list[str]:
    """
    列出目前支援的市場資料規格。

    Returns:
        list[str]: 資料規格名稱。

    @debug
    """

    return list(_SCHEMAS.keys())


def get_schema(name: str) -> dict[str, Any]:
    """
    取得指定的市場資料規格。

    Args:
        name (str):
            資料規格名稱。
            可選值：
            instrument、market_data、
            corporate_action、provenance、quality。

    Returns:
        dict: 指定資料規格的欄位定義。

    Raises:
        ValueError: 規格不存在。

    @debug
    """

    if name not in _SCHEMAS:

        raise ValueError(
            f"Unknown schema: {name}"
        )

    return deepcopy(_SCHEMAS[name])


def get_required_fields(name: str) -> list[str]:
    """
    取得指定資料規格的必要欄位。

    Args:
        name (str): 資料規格名稱。

    Returns:
        list[str]: 必要欄位名稱。

    @debug
    """

    schema = get_schema(name)

    return [
        field
        for field, definition in schema.items()
        if definition["required"]
    ]


def get_optional_fields(name: str) -> list[str]:
    """
    取得指定資料規格的選填欄位。

    Args:
        name (str): 資料規格名稱。

    Returns:
        list[str]: 選填欄位名稱。

    @debug
    """

    schema = get_schema(name)

    return [
        field
        for field, definition in schema.items()
        if not definition["required"]
    ]


def get_allowed_values(
    name: str,
    field: str
) -> list | None:
    """
    取得指定欄位允許使用的值。

    Args:
        name (str): 資料規格名稱。
        field (str): 欄位名稱。

    Returns:
        list | None:
            允許的值，None 代表未定義列舉限制。

    Raises:
        ValueError: 欄位不存在。

    @debug
    """

    schema = get_schema(name)

    if field not in schema:

        raise ValueError(
            f"Unknown field: {field}"
        )

    return schema[field].get("allowed")


def get_schema_info() -> dict[str, Any]:
    """
    取得市場資料規格模組資訊。

    Returns:
        dict: 規格版本及支援資訊。

    @debug
    """

    return {
        "module": "market_data_schema",
        "version": SCHEMA_VERSION,
        "provider_independent": True,
        "schemas": list_schemas(),
        "schema_count": len(_SCHEMAS),
        "asset_types": [
            item.value for item in AssetType
        ],
        "intervals": [
            item.value for item in Interval
        ],
        "price_bases": [
            item.value for item in PriceBasis
        ],
        "volume_units": [
            item.value for item in VolumeUnit
        ],
        "event_types": [
            item.value for item in EventType
        ],
    }