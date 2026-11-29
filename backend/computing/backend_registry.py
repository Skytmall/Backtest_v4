"""
Backend Registry

負責運算後端的註冊、自動探索及延遲載入。

不負責硬體偵測、運算排程、資源配置及效能評估。
"""

from __future__ import annotations

import json
import importlib
import inspect

from pathlib import Path
from dataclasses import dataclass, asdict
from typing import Any

from backend.computing.backend_interface import Backend


VERSION = "1.0.0"

DEFAULT_BACKEND_DIRECTORY = (
    Path(__file__).resolve().parent / "backends"
)


@dataclass(frozen=True, slots=True)
class BackendSpec:

    name: str
    version: str
    module: str
    class_name: str
    device: str = "cpu"
    description: str = ""


class BackendRegistry:

    def __init__(self):

        self._registry: dict[str, BackendSpec] = {}
        self._loaded: dict[str, type[Backend]] = {}

    # ==============================================
    # Validation
    # ==============================================

    @staticmethod
    def _validate_spec(spec: BackendSpec) -> None:

        if not isinstance(spec, BackendSpec):
            raise TypeError("Invalid backend specification.")

        for field in (
            "name",
            "version",
            "module",
            "class_name",
            "device",
        ):

            value = getattr(spec, field)

            if (
                not isinstance(value, str)
                or not value
                or value != value.strip()
            ):
                raise ValueError(f"Invalid field: {field}")

        if not all(
            part.isidentifier()
            for part in spec.module.split(".")
        ):
            raise ValueError("Invalid module path.")

        if not spec.class_name.isidentifier():
            raise ValueError("Invalid class name.")

        if spec.device not in ("cpu", "gpu"):
            raise ValueError("Invalid backend device.")

        if spec.name == "auto":
            raise ValueError("AUTO is a reserved backend name.")

        if not isinstance(spec.description, str):
            raise TypeError("Invalid description.")

    # ==============================================
    # Registration
    # ==============================================

    def register(self, spec: BackendSpec) -> None:

        self._validate_spec(spec)

        existing = self._registry.get(spec.name)

        if existing is not None:

            if existing == spec:
                return

            raise ValueError(
                f"Conflicting backend: {spec.name}"
            )

        self._registry[spec.name] = spec

    # ==============================================
    # Discovery
    # ==============================================

    def discover(
        self,
        directory: str | Path | None = None,
    ) -> dict[str, Any]:

        root = (
            DEFAULT_BACKEND_DIRECTORY
            if directory is None
            else Path(directory)
        )

        if not root.is_dir():
            raise FileNotFoundError(str(root))

        files = sorted(root.rglob("*.backend.json"))

        pending = self._registry.copy()

        registered = 0
        skipped = 0

        for path in files:

            with path.open("r", encoding="utf-8") as file:
                metadata = json.load(file)

            if not isinstance(metadata, dict):
                raise TypeError(f"Invalid manifest: {path}")

            spec = BackendSpec(**metadata)

            self._validate_spec(spec)

            existing = pending.get(spec.name)

            if existing is not None:

                if existing == spec:
                    skipped += 1
                    continue

                raise ValueError(
                    f"Conflicting backend: {spec.name}"
                )

            pending[spec.name] = spec
            registered += 1

        self._registry = pending

        return {
            "status": "completed",
            "files_scanned": len(files),
            "registered": registered,
            "skipped": skipped,
            "total_backends": len(self._registry),
        }

    # ==============================================
    # Lazy loading
    # ==============================================

    def load_backend(self, name: str) -> type[Backend]:

        if name in self._loaded:
            return self._loaded[name]

        if name not in self._registry:
            raise KeyError(f"Unknown backend: {name}")

        spec = self._registry[name]

        module = importlib.import_module(spec.module)

        backend_class = getattr(module, spec.class_name)

        if (
            not isinstance(backend_class, type)
            or not issubclass(backend_class, Backend)
        ):
            raise TypeError("Invalid backend class.")

        if inspect.isabstract(backend_class):
            raise TypeError("Backend class is abstract.")

        for field in ("name", "version", "device"):

            if getattr(backend_class, field) != getattr(spec, field):
                raise ValueError(
                    f"Backend metadata mismatch: {field}"
                )

        self._loaded[name] = backend_class

        return backend_class

    def create_backend(self, name: str) -> Backend:

        backend_class = self.load_backend(name)

        return backend_class()

    # ==============================================
    # Availability
    # ==============================================

    def check_availability(self, name: str) -> bool:

        backend = self.create_backend(name)

        return backend.is_available()

    # ==============================================
    # Information
    # ==============================================

    def is_registered(self, name: str) -> bool:

        return name in self._registry

    def get_backend_info(self, name: str) -> dict[str, Any]:

        if name not in self._registry:
            raise KeyError(f"Unknown backend: {name}")

        return {
            **asdict(self._registry[name]),
            "loaded": name in self._loaded,
        }

    def list_backends(self) -> list[dict[str, Any]]:

        return [
            self.get_backend_info(name)
            for name in sorted(self._registry)
        ]

    def get_statistics(self) -> dict[str, int]:

        registered = len(self._registry)
        loaded = len(self._loaded)

        return {
            "registered": registered,
            "loaded": loaded,
            "unloaded": registered - loaded,
        }


# ==================================================
# Debug interface
# ==================================================

def discover_backends() -> dict[str, Any]:
    """
    探索目前已宣告的運算後端。

    @debug
    """

    registry = BackendRegistry()

    discovery = registry.discover()

    return {
        **discovery,
        "backends": registry.list_backends(),
        "statistics": registry.get_statistics(),
    }