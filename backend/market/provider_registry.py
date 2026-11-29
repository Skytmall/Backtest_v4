"""
資料供應商探索模組（Provider Registry）。

自動探索及識別符合介面規格的資料供應商。
不負責資料下載、儲存或執行流程。
"""

from __future__ import annotations

import importlib
import pkgutil

from typing import Callable, Any

import backend.market.providers as provider_package


REGISTRY_VERSION = "1.0.0"


# ==================================================
# 自動探索資料供應商
# ==================================================

def discover_providers() -> dict[str, Callable]:
    """
    自動探索 providers 套件內的資料供應商。

    供應商必須具備：
        PROVIDER_NAME
        fetch_market_bundle()
    """

    providers = {}

    for module_info in pkgutil.iter_modules(
        provider_package.__path__
    ):

        if module_info.ispkg:
            continue

        if not module_info.name.endswith("_provider"):
            continue

        module_name = (
            f"{provider_package.__name__}."
            f"{module_info.name}"
        )

        module = importlib.import_module(module_name)

        name = getattr(module, "PROVIDER_NAME", None)

        fetch = getattr(
            module,
            "fetch_market_bundle",
            None,
        )

        if not isinstance(name, str) or not name.strip():
            raise ValueError(
                f"Invalid provider name: {module_name}"
            )

        if not callable(fetch):
            raise TypeError(
                f"Invalid provider interface: {module_name}"
            )

        name = name.strip().lower()

        if name in providers:
            raise ValueError(
                f"Duplicate provider name: {name}"
            )

        providers[name] = fetch

    return providers


# ==================================================
# 查詢探索結果
# ==================================================

def get_discovered_providers() -> list[str]:
    """
    列出目前可探索的資料供應商。

    @debug
    """

    return sorted(discover_providers())


def get_registry_info() -> dict[str, Any]:
    """
    取得供應商探索模組資訊。

    @debug
    """

    return {
        "module": "provider_registry",
        "version": REGISTRY_VERSION,
        "automatic_discovery": True,
        "package": provider_package.__name__,
        "naming_rule": "*_provider.py",

        "required_interface": [
            "PROVIDER_NAME",
            "fetch_market_bundle",
        ],

        "discovered_providers": (
            get_discovered_providers()
        ),
    }