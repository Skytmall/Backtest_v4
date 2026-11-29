"""
NumPy Backend

使用 NumPy 執行向量化數值運算。
"""

from __future__ import annotations

from backend.backtest.backtest_profiler import profile_stage

from importlib.util import find_spec

from backend.computing.backend_interface import Backend


class NumPyBackend(Backend):

    name = "numpy"
    version = "1.2.0"
    description = "NumPy Vectorized Computing Backend"
    device = "cpu"
    KERNEL_BACKEND = "numpy"

    OPERATIONS = (
        "sum",
        "mean",
        "dot",
        "add",
        "multiply",
        "prepare_backtest_data",
        "prepare_backtest_context",
        "prepare_strategy_signals",
        "supports_strategy",
        "backtest",
    )

    def is_available(self):

        return find_spec("numpy") is not None

    def get_capabilities(self):

        return {
            "operations": list(self.OPERATIONS),
            "vectorization": True,
            "jit": False,
            "gpu": False,
            "numerical_backtest": True,
            "event_driven_backtest": True,
            "prepared_market_data": True,
            "prepared_market_context": True,
            "market_alignment_reuse": True,
            "prepared_strategy_signals": True,
            "single_instrument": True,
            "long_only": True,
            "cash_dtype": "float64",
            "result_modes": [
                "full",
                "summary",
            ],
            "decimal_equivalence_verified": False,

            "full_result_type":
                "NumericalFullResult",

            "summary_result_type":
                "BacktestSummary",

            "raw_result_type":
                "NumericalBacktestResult",

            "legacy_full_result_type":
                "BacktestResult",

            "numerical_full_result": True,

            "numerical_full_default": True,

            "lazy_full_details": True,

            "full_detail_cache": True,

            "thread_safe_full_details": True,

            "full_result_serialization": True,

            "legacy_full_result_supported": True,
        }

    def supports(self, operation):

        return operation in self.OPERATIONS

    @staticmethod
    def _prepare(data):

        import numpy as np

        array = np.asarray(data, dtype=np.float64)

        if array.ndim != 1:
            raise ValueError("Input must be one-dimensional.")

        if array.size == 0:
            raise ValueError("Empty input.")

        if not np.isfinite(array).all():
            raise ValueError("Non-finite input.")

        return array

    @staticmethod
    def prepare_backtest_data(
        instrument_id,
        bars,
    ):

        from backend.backtest.backtest_runner import (
            _prepare_bars,
        )

        from backend.backtest.numerical.numerical_market_data import (
            prepare_numerical_market_data,
        )

        with profile_stage("market_validation"):

            frame = _prepare_bars(
                bars,
                instrument_id,
            )

        with profile_stage("market_numerical_conversion"):

            market_data = (
                prepare_numerical_market_data(
                    instrument_id,
                    frame,
                )
            )

        return frame, market_data

    @staticmethod
    def prepare_backtest_context(
        instrument_id,
        bars,
    ):

        from backend.backtest.numerical.numerical_market_data import (
            PreparedMarketContext,
        )

        return PreparedMarketContext(
            instrument_id,
            bars,
        )

    @staticmethod
    def supports_strategy(strategy):

        from backend.backtest.numerical.numerical_strategy import (
            supports_numerical_signals,
        )

        from backend.backtest.numerical.numerical_strategy_adapter import (
            supports_indicator_adapter,
        )

        return (
            supports_indicator_adapter(strategy)
            or supports_numerical_signals(strategy)
        )

    @staticmethod
    def prepare_strategy_signals(
        strategy,
        history,
        market_data,
        *,
        verify=False,
    ):

        from backend.backtest.numerical.numerical_strategy_adapter import (
            supports_indicator_adapter,
            adapt_indicator_strategy,
            UnsupportedNumericalStrategy,
        )

        from backend.backtest.numerical.numerical_strategy import (
            supports_numerical_signals,
            prepare_strategy_signals,
        )

        from backend.backtest.numerical.numerical_market_data import (
            PreparedMarketContext,
        )

        if supports_indicator_adapter(strategy):

            return adapt_indicator_strategy(
                strategy,
                history,
                market_data,
                mode="fast",
                verify=verify,
            )

        if supports_numerical_signals(strategy):

            if verify:
                raise NotImplementedError(
                    "Reference verification unavailable "
                    "for this numerical strategy."
                )

            if type(history) is PreparedMarketContext:

                history = history.copy_history(
                    market_data
                )

            return prepare_strategy_signals(
                strategy,
                history,
                market_data,
            )

        raise UnsupportedNumericalStrategy(
            "Strategy does not support numerical execution."
        )

    @classmethod
    def run_backtest(
        cls,
        market_data,
        signals,
        initial_cash,
        commission_rate=0.0,
        sell_tax_rate=0.0,
        result_mode="summary",
        *,
        annual_sessions=252,
        risk_free_rate=0.0,
        raw_result=False,
        legacy_full_result=False,
    ):

        from backend.backtest.numerical.numerical_backtest import (
            run_numerical_backtest,
        )

        with profile_stage("numerical_backtest_total"):

            result = run_numerical_backtest(
                market_data=market_data,
                signals=signals,
                initial_cash=initial_cash,
                commission_rate=commission_rate,
                sell_tax_rate=sell_tax_rate,
                result_mode=result_mode,
                annual_sessions=annual_sessions,
                risk_free_rate=risk_free_rate,
                kernel_backend=cls.KERNEL_BACKEND,
            )

        if raw_result:
            return result

        from backend.backtest.numerical.numerical_result_adapter import (
            adapt_numerical_result,
            convert_to_numerical_full_result,
        )

        with profile_stage("result_adaptation"):

            if (
                result.result_mode == "full"
                and not legacy_full_result
            ):

                return convert_to_numerical_full_result(
                    result,
                    market_data,
                )

            return adapt_numerical_result(
                result,
                market_data,
            )

    def execute(self, operation, *args, **kwargs):

        if not self.supports(operation):
            raise ValueError(
                f"Unsupported operation: {operation}"
            )

        if operation == "prepare_backtest_data":

            return self.prepare_backtest_data(
                *args,
                **kwargs,
            )

        if operation == "prepare_backtest_context":

            return self.prepare_backtest_context(
                *args,
                **kwargs,
            )

        if operation == "supports_strategy":

            return self.supports_strategy(
                *args,
                **kwargs,
            )

        if operation == "prepare_strategy_signals":

            return self.prepare_strategy_signals(
                *args,
                **kwargs,
            )

        if operation == "backtest":

            return self.run_backtest(
                *args,
                **kwargs,
            )

        expected = 1 if operation in ("sum", "mean") else 2

        if len(args) != expected or kwargs:
            raise ValueError("Invalid operation arguments.")

        import numpy as np

        a = self._prepare(args[0])

        if operation == "sum":
            return float(np.sum(a))

        if operation == "mean":
            return float(np.mean(a))

        b = self._prepare(args[1])

        if a.shape != b.shape:
            raise ValueError("Input length mismatch.")

        if operation == "dot":
            return float(np.dot(a, b))

        if operation == "add":
            return np.add(a, b)

        if operation == "multiply":
            return np.multiply(a, b)
