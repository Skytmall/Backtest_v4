
"""Snapshot-scoped factor evaluation and dependency reuse."""

from __future__ import annotations

from dataclasses import dataclass
from concurrent.futures import Future
from decimal import Decimal
from math import isfinite
from threading import RLock
from uuid import uuid4

import numpy as np
import pandas as pd

from backend.factors.factor_registry import FactorRegistry
from backend.factors.factor_cache import FactorCache

from backend.factors.registered.snapshot_factors import (
    register_snapshot_factors,
)

from backend.backtest.backtest_profiler import (
    profile_stage,
    profile_count,
)


__version__ = "1.1.0"

DEFAULT_CACHE_ENTRIES = 1024

DEFAULT_CACHE_BYTES = 16 * 1024 * 1024


def _parameter_key(value):

    """Preserve parameter types in cache identities."""

    if value is None:

        return ("none", None)

    if type(value) in (bool, int, str):

        return (type(value).__name__, value)

    if type(value) is float:

        if not isfinite(value):
            raise ValueError("Non-finite factor parameter.")

        return ("float", value)

    if type(value) is Decimal:

        if not value.is_finite():
            raise ValueError("Non-finite factor parameter.")

        return ("decimal", value)

    raise TypeError(
        f"Unsupported cache parameter type: "
        f"{type(value).__name__}"
    )


@dataclass(frozen=True, slots=True)
class FieldReference:

    name: str

    @property
    def identity(self):

        return (
            "field",
            self.name,
        )


@dataclass(frozen=True, slots=True)
class FactorRequest:

    name: str

    version: str

    parameter_items: tuple

    input_items: tuple

    identity: tuple


def _immutable_array(values):

    array = np.asarray(values)

    if array.ndim != 1:

        raise ValueError(
            "Snapshot factor output must be one-dimensional."
        )

    if array.dtype.kind not in "biufc":

        raise TypeError(
            "Snapshot factor output must be numerical."
        )

    return np.frombuffer(

        array.tobytes(order="C"),

        dtype=array.dtype,
    )


class SnapshotFactorEngine:

    """Evaluate deterministic factors over one market snapshot.

    The supplied history belongs to PreparedMarketContext.
    Its contents must remain unchanged during this engine's
    lifetime.

    Factor functions receive isolated input DataFrames.
    """

    def __init__(
        self,
        history,
        *,
        registry=None,
        max_entries=DEFAULT_CACHE_ENTRIES,
        max_bytes=DEFAULT_CACHE_BYTES,
        history_lock=None,
    ):

        if not isinstance(history, pd.DataFrame):

            raise TypeError("Expected history DataFrame.")

        if history.empty:

            raise ValueError("Empty factor history.")

        if not history.columns.is_unique:

            raise ValueError("Duplicate history columns.")

        if not history.index.is_unique:

            raise ValueError("Duplicate history index.")

        if registry is None:

            registry = FactorRegistry()

            registry.discover()

        if not isinstance(registry, FactorRegistry):

            raise TypeError("Invalid factor registry.")

        register_snapshot_factors(registry)

        self._registry = registry

        self._history = history

        self._history_lock = (
            history_lock
            if history_lock is not None
            else RLock()
        )

        self._flight_lock = RLock()

        self._inflight = {}

        with self._history_lock:
            self._history_columns = frozenset(
                history.columns
            )

            self._history_index = (
                history.index.copy(deep=True)
            )

        self._snapshot_id = uuid4().hex

        self._cache = FactorCache(

            max_entries=max_entries,

            max_bytes=max_bytes,
        )

    @property
    def snapshot_id(self):

        return self._snapshot_id

    def field(self, name):

        """Declare a numerical input column."""

        if not isinstance(name, str) or not name:

            raise ValueError("Invalid field name.")

        if name not in self._history_columns:

            raise ValueError(
                f"Unknown history field: {name}"
            )

        return FieldReference(name)

    def factor(
        self,
        name,
        inputs,
        parameters=None,
        *,
        version="1.0.0",
    ):

        """Build a reusable factor expression.

        Inputs may be original history fields or the
        outputs of previously declared factor expressions.
        """

        if parameters is None:

            parameters = {}

        if not isinstance(parameters, dict):

            raise TypeError("Invalid factor parameters.")

        if not isinstance(inputs, dict) or not inputs:

            raise TypeError("Invalid factor inputs.")

        if not all(

            isinstance(key, str)
            and bool(key)
            and isinstance(
                value,
                (FieldReference, FactorRequest),
            )

            for key, value in inputs.items()
        ):

            raise TypeError("Invalid factor input reference.")

        factor = self._registry.create_factor(

            name,

            version,
        )

        normalized = factor.normalize_parameters(

            parameters.copy()
        )

        if not isinstance(normalized, dict):

            raise TypeError(
                "Invalid normalized factor parameters."
            )

        if not all(

            isinstance(key, str)

            for key in normalized
        ):

            raise TypeError("Invalid parameter key.")

        missing = set(
            factor.required_columns
        ) - set(inputs)

        if missing:

            raise ValueError(
                f"Missing factor inputs: {missing}"
            )

        parameter_items = tuple(
            sorted(normalized.items())
        )

        input_items = tuple(
            sorted(inputs.items())
        )

        identity = (

            "factor",

            factor.name,

            factor.version,

            tuple(

                (
                    key,
                    _parameter_key(value),
                )

                for key, value in parameter_items
            ),

            tuple(

                (
                    key,
                    value.identity,
                )

                for key, value in input_items
            ),
        )

        return FactorRequest(

            name=factor.name,

            version=factor.version,

            parameter_items=parameter_items,

            input_items=input_items,

            identity=identity,
        )

    def _resolve_input(self, reference):

        if isinstance(reference, FieldReference):

            with profile_stage("factor_history_access"):

                with self._history_lock:

                    values = pd.to_numeric(
                        self._history[reference.name],
                        errors="coerce",
                    )

                    return values.copy(deep=True)

        if isinstance(reference, FactorRequest):

            values = self.evaluate(reference)

            with self._history_lock:

                index = self._history_index.copy(
                    deep=True
                )

            return pd.Series(

                values.copy(),

                index=index,
            )

        raise TypeError("Invalid factor reference.")

    def _calculate_uncached(self, request):

        with profile_stage(
            "factor_dependency_resolution"
        ):

            inputs = {
                name: self._resolve_input(reference)

                for name, reference
                in request.input_items
            }

            with self._history_lock:

                index = self._history_index.copy(
                    deep=True
                )

            data = pd.DataFrame(
                inputs,
                index=index,
            )

        factor = self._registry.create_factor(
            request.name,
            request.version,
        )

        with profile_stage("factor_calculation"):

            result = factor.execute(
                data,
                dict(request.parameter_items),
            )

        profile_count("factor_calculated")

        if not isinstance(result, pd.Series):

            raise TypeError(
                "Snapshot factor must return a Series."
            )

        if not result.index.equals(index):

            raise ValueError(
                "Factor index mismatch."
            )

        return _immutable_array(
            result.to_numpy()
        )

    def evaluate(self, request):

        """Evaluate a factor with synchronized reuse."""

        if not isinstance(request, FactorRequest):

            raise TypeError("Expected FactorRequest.")

        cache_key = (

            "snapshot_factor",

            __version__,

            self._snapshot_id,

            request.identity,
        )

        with self._flight_lock:

            with profile_stage("factor_cache_lookup"):

                cached = self._cache.get(
                    cache_key
                )

            if cached is not None:

                profile_count(
                    "factor_cache_hit"
                )

                return cached

            profile_count("factor_cache_miss")

            future = self._inflight.get(
                cache_key
            )

            owner = future is None

            if owner:

                future = Future()

                self._inflight[
                    cache_key
                ] = future

        if not owner:

            profile_count(
                "factor_inflight_wait"
            )

            with profile_stage(
                "factor_inflight_wait"
            ):

                values = future.result()

            profile_count(
                "factor_inflight_reuse"
            )

            return values.view()

        try:

            values = self._calculate_uncached(
                request
            )

            with self._flight_lock:

                with profile_stage(
                    "factor_cache_insert"
                ):

                    before = (
                        self._cache.get_statistics()
                    )

                    stored = self._cache.put(
                        cache_key,
                        values,
                    )

                    after = (
                        self._cache.get_statistics()
                    )

                evictions = (
                    after["evictions"]
                    - before["evictions"]
                )

                if evictions:

                    profile_count(
                        "factor_cache_eviction",
                        evictions,
                    )

                if not stored:

                    profile_count(
                        "factor_cache_rejected"
                    )

                future.set_result(values)

                self._inflight.pop(
                    cache_key,
                    None,
                )

            return values.view()

        except BaseException as exc:

            with self._flight_lock:

                if not future.done():

                    future.set_exception(exc)

                self._inflight.pop(
                    cache_key,
                    None,
                )

            raise

    def calculate(
        self,
        name,
        inputs,
        parameters=None,
        *,
        version="1.0.0",
    ):

        """Declare and immediately evaluate a factor."""

        request = self.factor(

            name,

            inputs,

            parameters,

            version=version,
        )

        return self.evaluate(request)

    def clear_cache(self):

        with self._flight_lock:

            if self._inflight:

                raise RuntimeError(
                    "Cannot clear factor cache "
                    "during active calculation."
                )

            self._cache.clear()

    def get_cache_statistics(self):

        with self._flight_lock:

            return {

                "snapshot_id":
                    self._snapshot_id,

                "inflight":
                    len(self._inflight),

                **self._cache.get_statistics(),
            }


def get_snapshot_factor_engine_info():

    """Describe snapshot factor capabilities.

    @debug
    """

    return {

        "module": "snapshot_factor_engine",

        "version": __version__,

        "registry_reuse": True,

        "factor_interface_reuse": True,

        "factor_cache_reuse": True,

        "arbitrary_input_columns": True,

        "factor_dependencies": True,

        "immutable_numeric_results": True,

        "snapshot_scoped_cache": True,

        "default_max_entries":
            DEFAULT_CACHE_ENTRIES,

        "default_max_bytes":
            DEFAULT_CACHE_BYTES,

        "cross_process_cache": False,

        "thread_safe": True,

        "single_flight": True,

        "shared_history_lock": True,

        "inflight_exception_propagation": True,

        "parallel_distinct_factors": True,

        "inflight_wait_profiling": True,

        "multiple_output_arrays": False,
    }
