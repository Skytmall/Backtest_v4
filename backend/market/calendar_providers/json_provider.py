"""
JSON Calendar Provider

從本機 JSON 檔案取得市場交易日曆。

不推定未知交易日期，
不直接修改或儲存市場行情。
"""

from __future__ import annotations

import json

from pathlib import Path
from typing import Any

from backend.market.market_calendar import create_market_calendar


PROVIDER_NAME = "json"
PROVIDER_VERSION = "1.0.0"


def fetch_market_calendar(
    filename: str,
) -> dict[str, Any]:
    """
    讀取本機交易日曆資料，
    並轉換為標準化市場交易日曆。

    @debug
    """

    path = Path(filename)

    if not path.is_file():
        raise FileNotFoundError(
            f"Calendar file not found: {path}"
        )

    with path.open(
        "r",
        encoding="utf-8-sig",
    ) as file:

        data = json.load(file)

    if not isinstance(data, dict):
        raise TypeError(
            "Calendar data must be a dictionary."
        )

    required_fields = (
        "market",
        "market_timezone",
        "trading_days",
        "source",
    )

    for field in required_fields:

        if field not in data:
            raise ValueError(
                f"Missing calendar field: {field}"
            )

    source = data["source"]

    if not isinstance(source, str) or not source.strip():
        raise ValueError("Invalid calendar source.")

    calendar = create_market_calendar(
        market=data["market"],
        market_timezone=data["market_timezone"],
        trading_days=data["trading_days"],
        closed_days=data.get("closed_days"),
    )

    calendar["provenance"] = {
        "provider": PROVIDER_NAME,
        "provider_version": PROVIDER_VERSION,
        "source": source,
        "source_file": str(path.resolve()),
        "retrieved_at": data.get("retrieved_at"),
    }

    return calendar


def get_provider_info() -> dict[str, Any]:
    """
    取得交易日曆供應商資訊。

    @debug
    """

    return {
        "name": PROVIDER_NAME,
        "version": PROVIDER_VERSION,

        "requires_network": False,

        "supported_features": [
            "local_calendar_loading",
            "calendar_standardization",
            "multiple_markets",
            "multiple_trading_sessions",
            "source_traceability",
        ],

        "limitations": [
            "不自動下載交易日曆",
            "不推定未知交易日期",
            "資料正確性取決於來源",
        ],
    }