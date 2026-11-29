
"""Immutable numerical field access for Backtest_v4."""

from __future__ import annotations

from types import MappingProxyType
from collections.abc import Mapping

import numpy as np


__version__ = "1.0.0"


def _has_immutable_storage(array):
    """Check whether an array is backed by immutable bytes."""

    current = array

    while isinstance(current, np.ndarray):

        if current.flags.writeable:
            return False

        current = current.base

    return isinstance(current, bytes)


def immutable_array(values, expected_length):

    array = np.asarray(values)

    if array.ndim != 1:
        raise ValueError(
            "Numerical field must be one-dimensional."
        )

    if len(array) != expected_length:
        raise ValueError(
            "Numerical field length mismatch."
        )

    if array.dtype.kind not in "biufc":
        raise TypeError(
            "Numerical field must contain numerical values."
        )

    # Reuse existing immutable factor arrays.

    if (
        array.flags.c_contiguous
        and _has_immutable_storage(array)
    ):
        return array.view()

    # Isolate mutable or externally owned arrays.

    return np.frombuffer(
        array.tobytes(order="C"),
        dtype=array.dtype,
    )


class NumericalFieldView:

    """Read-only collection of aligned numerical fields.

    Length represents the number of market bars,
    not the number of registered fields.
    """

    __slots__ = (
        "_fields",
        "_bar_count",
    )

    def __init__(self, fields, bar_count):

        if not isinstance(fields, Mapping):
            raise TypeError(
                "Expected numerical field mapping."
            )

        if type(bar_count) is not int or bar_count <= 0:
            raise ValueError(
                "Invalid market bar count."
            )

        prepared = {}

        for name, values in fields.items():

            if not isinstance(name, str) or not name:
                raise ValueError(
                    "Invalid numerical field name."
                )

            prepared[name] = immutable_array(
                values,
                bar_count,
            )

        object.__setattr__(
            self,
            "_fields",
            MappingProxyType(prepared),
        )

        object.__setattr__(
            self,
            "_bar_count",
            bar_count,
        )

    def __setattr__(self, name, value):

        raise AttributeError(
            "NumericalFieldView is immutable."
        )

    def __delattr__(self, name):

        raise AttributeError(
            "NumericalFieldView is immutable."
        )

    def __len__(self):

        return self._bar_count

    def __contains__(self, name):

        return name in self._fields

    def __getitem__(self, name):

        return self._fields[name].view()

    @property
    def bar_count(self):

        return self._bar_count

    @property
    def columns(self):

        return tuple(self._fields)

    @property
    def field_count(self):

        return len(self._fields)

    def keys(self):

        return self.columns

    def get(self, name, default=None):

        if name not in self._fields:
            return default

        return self[name]

    def to_numpy(self, name):

        return self[name]

    def get_info(self):

        return {
            "bar_count": self._bar_count,
            "field_count": self.field_count,
            "columns": list(self.columns),
            "logical_memory_bytes": sum(
                array.nbytes
                for array in self._fields.values()
            ),
            "immutable": True,
        }


def get_numerical_field_view_info():
    """Describe numerical field access capabilities.

    @debug
    """

    return {
        "module": "numerical_field_view",
        "version": __version__,
        "immutable_numeric_storage": True,
        "immutable_field_mapping": True,
        "zero_copy_immutable_arrays": True,
        "mutable_array_isolation": True,
        "field_length_validation": True,
        "arbitrary_numeric_fields": True,
        "pandas_dependency": False,
        "strategy_specific_optimization": False,
    }
