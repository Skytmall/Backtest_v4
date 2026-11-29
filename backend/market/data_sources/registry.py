
"""
Backtest_v4 - Data Source Registry

負責資料來源的註冊、自動探索與建立。
不包含特定資料來源的處理邏輯。
"""

from __future__ import annotations

import importlib
import inspect
import pkgutil

from typing import Any

from backend.market.data_sources.base import BaseDataSource


__version__ = "1.0.0"


class DataSourceRegistry:

    def __init__(self):

        self._sources: dict[
            str,
            type[BaseDataSource],
        ] = {}

        self._discovery_errors: dict[
            str,
            str,
        ] = {}

    # ======================================
    # 註冊
    # ======================================

    def register(
        self,
        source_class: type[BaseDataSource],
    ) -> None:

        if (
            not isinstance(source_class, type)
            or not issubclass(
                source_class,
                BaseDataSource,
            )
        ):
            raise TypeError(
                "資料來源必須繼承 BaseDataSource。"
            )

        if inspect.isabstract(source_class):
            raise TypeError("不能註冊抽象資料來源。")

        key = source_class.key
        label = source_class.label

        if (
            not isinstance(key, str)
            or not key
            or key != key.strip().lower()
        ):
            raise ValueError(
                "資料來源 key 必須為非空小寫字串。"
            )

        if (
            not isinstance(label, str)
            or not label.strip()
        ):
            raise ValueError("資料來源缺少名稱。")

        existing = self._sources.get(key)

        if existing is source_class:
            return

        if existing is not None:
            raise ValueError(
                f"重複的資料來源識別碼：{key}"
            )

        self._sources[key] = source_class

    # ======================================
    # 自動探索
    # ======================================

    def discover(
        self,
        package_name: str = "backend.market.data_sources",
    ) -> dict[str, Any]:

        package = importlib.import_module(
            package_name
        )

        self._discovery_errors.clear()

        for module_info in pkgutil.iter_modules(
            package.__path__
        ):

            module_name = module_info.name

            if module_info.ispkg:
                continue

            if not module_name.endswith("_source"):
                continue

            full_name = (
                f"{package_name}.{module_name}"
            )

            try:

                module = importlib.import_module(
                    full_name
                )

                for _, obj in inspect.getmembers(
                    module,
                    inspect.isclass,
                ):

                    if obj.__module__ != module.__name__:
                        continue

                    if obj is BaseDataSource:
                        continue

                    if not issubclass(
                        obj,
                        BaseDataSource,
                    ):
                        continue

                    if inspect.isabstract(obj):
                        continue

                    self.register(obj)

            except Exception as exc:

                self._discovery_errors[full_name] = (
                    f"{type(exc).__name__}: {exc}"
                )

        return {
            "registered": self.keys(),
            "errors": dict(
                self._discovery_errors
            ),
        }

    # ======================================
    # 查詢及建立
    # ======================================

    def contains(self, key: str) -> bool:

        return key in self._sources

    def keys(self) -> list[str]:

        return sorted(self._sources)

    def get_class(
        self,
        key: str,
    ) -> type[BaseDataSource]:

        if key not in self._sources:

            raise KeyError(
                f"未註冊的資料來源：{key}"
            )

        return self._sources[key]

    def create(
        self,
        key: str,
    ) -> BaseDataSource:

        source_class = self.get_class(key)

        source = source_class()

        if not source.is_available():

            raise RuntimeError(
                f"資料來源目前無法使用：{key}"
            )

        return source

    def list_sources(
        self,
    ) -> list[dict[str, Any]]:

        output = []

        for key in self.keys():

            source_class = self._sources[key]

            try:

                source = source_class()
                info = source.get_info()

            except Exception as exc:

                info = {
                    "key": key,
                    "label": source_class.label,
                    "available": False,
                    "error": str(exc),
                }

            output.append(info)

        return output

    @property
    def discovery_errors(self) -> dict[str, str]:

        return dict(
            self._discovery_errors
        )

    def get_info(self) -> dict[str, Any]:

        return {
            "module": "data_source_registry",
            "version": __version__,
            "source_count": len(self._sources),
            "sources": self.list_sources(),
            "discovery_errors": self.discovery_errors,
        }
