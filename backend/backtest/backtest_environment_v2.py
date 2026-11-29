
"""Versioned multi-instrument backtest environments."""

from __future__ import annotations

import json

from copy import deepcopy
from pathlib import Path

from backend.backtest.backtest_environment import (
    APPLICATION,
    FILE_TYPE,
    REQUIRED_FIELDS,
    validate_environment,
)

from backend.backtest.backtest_task_plan import (
    BacktestTaskGenerator,
    normalize_settings,
    DEFAULT_MAX_TASKS,
)


__version__ = "1.0.0"

FORMAT_VERSION = "2.0.0"

MARKET_FIELDS = tuple(

    key
    for key in REQUIRED_FIELDS
    if key not in (
        "strategy_key",
        "parameter_specifications",
        "parameter_sets",
        "initial_cash",
        "commission_rate",
        "sell_tax_rate",
    )
)


def resolve_market_instrument(market):

    instrument = market["instrument"].strip()

    if market["source_mode"] == "yfinance":

        symbol = instrument.upper()

        if (
            not symbol.endswith(".TW")
            or not symbol[:-3].isdigit()
        ):
            raise ValueError(
                f"Invalid TWSE symbol: {instrument}"
            )

        return "TWSE:" + symbol[:-3]

    return instrument


def validate_market_source(market, settings):

    if not isinstance(market, dict):
        raise TypeError("Invalid market source.")

    unknown = set(market) - set(MARKET_FIELDS)

    if unknown:
        raise ValueError(
            f"Unknown market fields: {unknown}"
        )

    missing = set(MARKET_FIELDS) - set(market)

    if missing:
        raise ValueError(
            f"Missing market fields: {missing}"
        )

    # Reuse the original environment validation
    # instead of duplicating source/date rules.
    #
    # The placeholder strategy is only used for
    # structural validation and is never executed.

    legacy_parameters = {

        **deepcopy(market),

        "strategy_key": "buy_and_hold",

        "parameter_specifications": {
            "quantity": {
                "mode": "fixed",
                "fields": ["100"],
            }
        },

        "parameter_sets": [
            {"quantity": 100}
        ],

        "initial_cash": settings["initial_cash"],

        "commission_rate":
            settings["commission_rate"],

        "sell_tax_rate":
            settings["sell_tax_rate"],
    }

    validated = validate_environment({

        "application": APPLICATION,

        "file_type": FILE_TYPE,

        "format_version": "1.0.0",

        "parameters": legacy_parameters,
    })

    return {
        key: validated[key]
        for key in MARKET_FIELDS
    }


def create_batch_environment(
    markets,
    strategies,
    settings,
):

    """Construct an Environment V2 document."""

    return {

        "application": APPLICATION,

        "file_type": FILE_TYPE,

        "format_version": FORMAT_VERSION,

        "markets": deepcopy(markets),

        "strategies": deepcopy(strategies),

        "settings": normalize_settings(settings),
    }


def convert_legacy_environment(document):

    """Convert a V1 document without re-expanding parameters."""

    params = validate_environment(document)

    market = {

        key: deepcopy(params[key])

        for key in MARKET_FIELDS
    }

    settings = {

        "initial_cash": params["initial_cash"],

        "commission_rate": params["commission_rate"],

        "sell_tax_rate": params["sell_tax_rate"],

        # Preserve original backtest defaults.

        "backend": "python",

        "result_mode": "full",

        "allow_backend_fallback": False,

        "verify_signals": False,
    }

    return create_batch_environment(

        markets=[market],

        strategies=[{
            "strategy_key": params["strategy_key"],
            "parameter_sets":
                deepcopy(params["parameter_sets"]),
        }],

        settings=settings,
    )


def parse_batch_environment(
    document,
    *,
    settings_override=None,
    max_tasks=DEFAULT_MAX_TASKS,
    skip_invalid=False,
):

    if not isinstance(document, dict):
        raise ValueError("Invalid environment document.")

    if document.get("application") != APPLICATION:
        raise ValueError("Invalid application.")

    if document.get("file_type") != FILE_TYPE:
        raise ValueError("Invalid environment file type.")

    version = document.get("format_version")

    if version == "1.0.0":

        document = convert_legacy_environment(
            document
        )

    elif version != FORMAT_VERSION:

        raise ValueError("Unsupported environment version.")

    settings = normalize_settings(
        document["settings"]
    )

    if settings_override is not None:

        if not isinstance(settings_override, dict):
            raise TypeError("Invalid settings override.")

        settings = normalize_settings({
            **settings,
            **settings_override,
        })

    entries = document["markets"]

    if not isinstance(entries, list) or not entries:
        raise ValueError("No market sources supplied.")

    markets = {}

    for entry in entries:

        market = validate_market_source(
            entry,
            settings,
        )

        instrument = resolve_market_instrument(
            market
        )

        if instrument in markets:
            raise ValueError(
                f"Duplicate market source: {instrument}"
            )

        markets[instrument] = market

    generator = BacktestTaskGenerator(

        max_tasks=max_tasks,

        skip_invalid=skip_invalid,
    )

    plan = generator.generate(

        instruments=list(markets),

        strategies=document["strategies"],

        settings=settings,
    )

    return markets, plan


def load_batch_environment(
    path,
    **options,
):

    with Path(path).open(
        "r",
        encoding="utf-8-sig",
    ) as stream:

        document = json.load(stream)

    return parse_batch_environment(
        document,
        **options,
    )


def get_backtest_environment_v2_info():

    """Describe batch environment capabilities.

    @debug
    """

    return {
        "module": "backtest_environment_v2",
        "version": __version__,
        "format_version": FORMAT_VERSION,
        "legacy_v1_import": True,
        "multi_instrument": True,
        "multi_strategy": True,
        "market_loading": False,
        "task_planning": True,
        "settings_override": True,
    }
