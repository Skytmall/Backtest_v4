
"""Optional Numba computing backend for Backtest_v4."""

from __future__ import annotations

from backend.computing.backends.numpy_backend import (
    NumPyBackend,
)

from backend.backtest.numerical.numerical_jit import (
    is_numba_available,
)


class NumbaBackend(NumPyBackend):

    name = "numba"

    version = "1.1.0"

    description = (
        "Numba JIT Computing Backend"
    )

    device = "cpu"

    KERNEL_BACKEND = "numba"

    def is_available(self):

        return (
            super().is_available()
            and is_numba_available()
        )

    def get_capabilities(self):

        capabilities = (
            super().get_capabilities()
        )

        capabilities.update({

            "jit": True,

            "jit_compiler": "numba",

            "jit_scope": "numerical_backtest_kernel",

            "nopython": True,

            "nogil": True,

            "fastmath": False,

            "parallel_kernel": False,

            "boundscheck": True,

            "disk_cache": True,

            "dependency_fingerprint": True,

            "persistent_compilation_cache": True,

            "lazy_compilation": True,

            "optional_dependency": True,

            "shared_kernel_source": True,

        })

        return capabilities

    def execute(
        self,
        operation,
        *args,
        **kwargs,
    ):

        if not self.is_available():

            raise RuntimeError(
                "Numba backend is unavailable."
            )

        return super().execute(
            operation,
            *args,
            **kwargs,
        )
