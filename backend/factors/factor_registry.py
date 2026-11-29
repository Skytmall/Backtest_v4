"""
Factor Registry

負責分析因子的註冊、自動探索及延遲載入。

不負責：
    1. 因子數學運算。
    2. 市場資料管理。
    3. 歷史資訊隔離。
    4. 運算結果快取。
    5. 硬體加速。
    6. 策略管理。
"""

from __future__ import annotations

import json
import importlib
from functools import wraps
from threading import RLock

from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Any

from backend.factors.factor_interface import Factor


REGISTRY_VERSION = "1.1.0"

DEFAULT_FACTOR_DIRECTORY = (
    Path(__file__).resolve().parent / "registered"
)


# ==================================================
# 因子註冊資訊
# ==================================================

@dataclass(frozen=True, slots=True)
class FactorSpec:

    name: str
    version: str
    module: str
    class_name: str
    description: str = ""


# ==================================================
# Factor Registry
# ==================================================

def _synchronized(method):

    @wraps(method)
    def wrapped(self, *args, **kwargs):

        with self._lock:
            return method(self, *args, **kwargs)

    return wrapped


class FactorRegistry:

    def __init__(self):

        self._lock = RLock()
        self._registry: dict[
            tuple[str, str], FactorSpec
        ] = {}

        self._loaded_classes: dict[
            tuple[str, str], type[Factor]
        ] = {}

    # ==============================================
    # 註冊資訊驗證
    # ==============================================

    @staticmethod
    def _validate_spec(spec: FactorSpec) -> None:

        if not isinstance(spec, FactorSpec):
            raise TypeError("Invalid factor specification.")

        for field in (
            "name",
            "version",
            "module",
            "class_name",
        ):

            value = getattr(spec, field)

            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
            ):
                raise ValueError(
                    f"Invalid factor field: {field}"
                )

        if not all(
            part.isidentifier()
            for part in spec.module.split(".")
        ):
            raise ValueError("Invalid module path.")

        if not spec.class_name.isidentifier():
            raise ValueError("Invalid class name.")

        if not isinstance(spec.description, str):
            raise TypeError("Invalid description.")

    # ==============================================
    # 手動註冊
    # ==============================================

    @_synchronized
    def register(self, spec: FactorSpec) -> None:

        self._validate_spec(spec)

        key = (spec.name, spec.version)

        existing = self._registry.get(key)

        if existing is not None:

            if existing == spec:
                return

            raise ValueError(
                f"Duplicate factor: {key}"
            )

        self._registry[key] = spec

    # ==============================================
    # 自動探索
    # ==============================================

    @_synchronized
    def discover(
        self,
        directory: str | Path | None = None,
    ) -> dict[str, Any]:

        root = (
            DEFAULT_FACTOR_DIRECTORY
            if directory is None
            else Path(directory)
        )

        if not root.is_dir():
            raise FileNotFoundError(
                f"Factor directory not found: {root}"
            )

        files = sorted(
            root.rglob("*.factor.json")
        )

        # 先驗證全部宣告檔。
        # 避免中途發生錯誤而只完成部分註冊。

        pending = self._registry.copy()

        registered = 0
        skipped = 0

        for path in files:

            with path.open(
                "r", encoding="utf-8"
            ) as file:

                metadata = json.load(file)

            if not isinstance(metadata, dict):
                raise TypeError(
                    f"Invalid manifest: {path}"
                )

            spec = FactorSpec(**metadata)

            self._validate_spec(spec)

            key = (spec.name, spec.version)

            existing = pending.get(key)

            if existing is not None:

                if existing == spec:
                    skipped += 1
                    continue

                raise ValueError(
                    f"Conflicting factor: {key}"
                )

            pending[key] = spec
            registered += 1

        self._registry = pending

        return {
            "status": "completed",
            "files_scanned": len(files),
            "registered": registered,
            "skipped": skipped,
            "total_factors": len(self._registry),
        }

    # ==============================================
    # 版本解析
    # ==============================================

    @_synchronized
    def _resolve_key(
        self,
        name: str,
        version: str | None = None,
    ) -> tuple[str, str]:

        if version is not None:

            key = (name, version)

            if key not in self._registry:
                raise KeyError(
                    f"Unknown factor: {key}"
                )

            return key

        matches = [
            key
            for key in self._registry
            if key[0] == name
        ]

        if not matches:
            raise KeyError(
                f"Unknown factor: {name}"
            )

        if len(matches) > 1:
            raise ValueError(
                f"Multiple versions of {name}. "
                "Specify a version."
            )

        return matches[0]

    # ==============================================
    # 延遲載入
    # ==============================================

    @_synchronized
    def load_factor(
        self,
        name: str,
        version: str | None = None,
    ) -> type[Factor]:

        key = self._resolve_key(name, version)

        if key in self._loaded_classes:
            return self._loaded_classes[key]

        spec = self._registry[key]

        module = importlib.import_module(
            spec.module
        )

        factor_class = getattr(
            module,
            spec.class_name,
        )

        if not isinstance(factor_class, type):
            raise TypeError("Invalid factor class.")

        if not issubclass(factor_class, Factor):
            raise TypeError(
                "Factor must inherit Factor Interface."
            )

        if factor_class.__abstractmethods__:
            raise TypeError(
                "Factor class is abstract."
            )

        if factor_class.name != spec.name:
            raise ValueError(
                "Factor name mismatch."
            )

        if factor_class.version != spec.version:
            raise ValueError(
                "Factor version mismatch."
            )

        self._loaded_classes[key] = factor_class

        return factor_class

    # ==============================================
    # 建立因子實例
    # ==============================================

    def create_factor(
        self,
        name: str,
        version: str | None = None,
    ) -> Factor:

        factor_class = self.load_factor(
            name,
            version,
        )

        return factor_class()

    # ==============================================
    # 查詢因子
    # ==============================================

    @_synchronized
    def get_factor_info(
        self,
        name: str,
        version: str | None = None,
    ) -> dict[str, Any]:

        key = self._resolve_key(name, version)

        return {
            **asdict(self._registry[key]),
            "loaded": key in self._loaded_classes,
        }

    @_synchronized
    def list_factors(self) -> list[dict[str, Any]]:

        return [
            {
                **asdict(self._registry[key]),
                "loaded": key in self._loaded_classes,
            }
            for key in sorted(self._registry)
        ]

    @_synchronized
    def is_registered(
        self,
        name: str,
        version: str | None = None,
    ) -> bool:

        if version is not None:
            return (
                name, version
            ) in self._registry

        return any(
            key[0] == name
            for key in self._registry
        )

    # ==============================================
    # 統計資訊
    # ==============================================

    @_synchronized
    def get_statistics(self) -> dict[str, Any]:

        registered = len(self._registry)
        loaded = len(self._loaded_classes)

        return {
            "registered": registered,
            "loaded": loaded,
            "unloaded": registered - loaded,
        }


# ==================================================
# 模組資訊
# ==================================================

def get_factor_registry_info() -> dict[str, Any]:
    """
    取得 Factor Registry 模組資訊。

    @debug
    """

    return {
        "module": "factor_registry",
        "version": REGISTRY_VERSION,
        "thread_safe_registry": True,

        "supported_features": [
            "manual_registration",
            "manifest_discovery",
            "lazy_loading",
            "class_cache",
            "factor_instantiation",
            "multiple_versions",
            "duplicate_protection",
            "interface_validation",
            "synchronized_registration",
            "synchronized_lazy_loading",
        ],

        "limitations": [
            "不執行因子運算",
            "不快取因子運算結果",
            "不自動選擇最新版本",
            "不管理外部套件安裝",
            "不提供執行安全沙箱",
        ],
    }
