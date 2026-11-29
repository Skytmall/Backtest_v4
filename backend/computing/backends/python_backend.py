"""
Python Backend

使用 Python 原生功能執行基礎數值運算。
"""

from __future__ import annotations

import math

from backend.computing.backend_interface import Backend


class PythonBackend(Backend):

    name = "python"
    version = "1.0.0"
    description = "Native Python Computing Backend"
    device = "cpu"

    OPERATIONS = (
        "sum",
        "mean",
        "dot",
        "add",
        "multiply",
    )

    def is_available(self):
        return True

    def get_capabilities(self):

        return {
            "operations": list(self.OPERATIONS),
            "vectorization": False,
            "jit": False,
            "gpu": False,
        }

    def supports(self, operation):

        return operation in self.OPERATIONS

    @staticmethod
    def _prepare(data):

        values = [float(value) for value in data]

        if not values:
            raise ValueError("Empty input.")

        if not all(math.isfinite(v) for v in values):
            raise ValueError("Non-finite input.")

        return values

    def execute(self, operation, *args, **kwargs):

        if not self.supports(operation):
            raise ValueError(
                f"Unsupported operation: {operation}"
            )

        expected = 1 if operation in ("sum", "mean") else 2

        if len(args) != expected or kwargs:
            raise ValueError("Invalid operation arguments.")

        a = self._prepare(args[0])

        if operation == "sum":
            return sum(a)

        if operation == "mean":
            return sum(a) / len(a)

        b = self._prepare(args[1])

        if len(a) != len(b):
            raise ValueError("Input length mismatch.")

        if operation == "dot":
            return sum(x * y for x, y in zip(a, b))

        if operation == "add":
            return [x + y for x, y in zip(a, b)]

        if operation == "multiply":
            return [x * y for x, y in zip(a, b)]