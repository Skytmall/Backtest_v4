"""
Backend Interface

定義統一運算後端介面。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


VERSION = "1.0.0"


class Backend(ABC):

    name: str = ""
    version: str = "1.0.0"
    description: str = ""
    device: str = "cpu"

    @abstractmethod
    def is_available(self) -> bool:
        raise NotImplementedError

    @abstractmethod
    def get_capabilities(self) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def supports(self, operation: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    def execute(
        self,
        operation: str,
        *args: Any,
        **kwargs: Any,
    ) -> Any:
        raise NotImplementedError

    def get_info(self) -> dict[str, Any]:

        return {
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "device": self.device,
            "available": self.is_available(),
            "capabilities": self.get_capabilities(),
        }


def get_backend_interface_info() -> dict[str, Any]:
    """
    取得 Backend Interface 資訊。

    @debug
    """

    return {
        "module": "backend_interface",
        "version": VERSION,
        "methods": [
            "is_available",
            "get_capabilities",
            "supports",
            "execute",
            "get_info",
        ],
    }