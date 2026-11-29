"""Backend contracts and dispatch regression tests."""

from __future__ import annotations

import io
import json
import unittest

from contextlib import redirect_stdout
from dataclasses import asdict, replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from backend.computing.backend_interface import (
    Backend,
    get_backend_interface_info,
)

from backend.computing.backend_registry import (
    BackendRegistry,
    BackendSpec,
)

from backend.computing.backends.python_backend import (
    PythonBackend,
)

from backend.computing.backends.numpy_backend import (
    NumPyBackend,
)

from backend.computing.backends.numba_backend import (
    NumbaBackend,
)

from backend.computing.adaptive_scheduler import (
    AdaptiveScheduler,
)

from backend.computing.computing_profile import (
    create_computing_profile,
)

from backend.computing.computing_engine import (
    ComputingEngine,
    get_computing_engine_info,
)

from backend.backtest import backtest_task as task


def make_registry():

    registry = BackendRegistry()

    registry.discover()

    return registry


def python_spec():

    return BackendSpec(
        name=PythonBackend.name,
        version=PythonBackend.version,
        module=PythonBackend.__module__,
        class_name=PythonBackend.__name__,
        device=PythonBackend.device,
        description=PythonBackend.description,
    )


# ==========================================
# Backend interface: 2 tests
# ==========================================

class TestBackendInterface(unittest.TestCase):

    def test_abstract_interface(self):

        with self.assertRaises(TypeError):
            Backend()

    def test_information_contract(self):

        methods = get_backend_interface_info()["methods"]

        self.assertEqual(
            set(methods),
            {
                "is_available",
                "get_capabilities",
                "supports",
                "execute",
                "get_info",
            },
        )

        backend = PythonBackend()

        info = backend.get_info()

        self.assertEqual(info["name"], backend.name)
        self.assertEqual(info["version"], backend.version)
        self.assertEqual(info["device"], "cpu")
        self.assertIs(info["available"], True)

        self.assertEqual(
            info["capabilities"],
            backend.get_capabilities(),
        )


# ==========================================
# Backend registry: 12 tests
# ==========================================

class TestBackendRegistry(unittest.TestCase):

    def test_empty_registry(self):

        registry = BackendRegistry()

        self.assertEqual(
            registry.get_statistics(),
            {
                "registered": 0,
                "loaded": 0,
                "unloaded": 0,
            },
        )

    def test_registration(self):

        registry = BackendRegistry()

        registry.register(python_spec())

        self.assertTrue(
            registry.is_registered("python")
        )

        self.assertEqual(
            registry.get_backend_info("python")["loaded"],
            False,
        )

    def test_duplicate_registration(self):

        registry = BackendRegistry()

        spec = python_spec()

        registry.register(spec)
        registry.register(spec)

        self.assertEqual(
            registry.get_statistics()["registered"],
            1,
        )

    def test_conflicting_registration(self):

        registry = BackendRegistry()

        spec = python_spec()

        registry.register(spec)

        with self.assertRaises(ValueError):

            registry.register(
                replace(spec, version="999.0.0")
            )

        self.assertEqual(
            registry.get_backend_info("python")["version"],
            spec.version,
        )

    def test_invalid_specification(self):

        registry = BackendRegistry()

        with self.assertRaises(TypeError):
            registry.register({})

        for field, value in (
            ("name", ""),
            ("name", "auto"),
            ("name", " python"),
            ("module", "invalid-module"),
            ("class_name", "invalid-class"),
            ("device", "invalid"),
        ):

            with self.subTest(field=field, value=value):

                with self.assertRaises(ValueError):

                    registry.register(
                        replace(
                            python_spec(),
                            **{field: value},
                        )
                    )

        self.assertEqual(
            registry.get_statistics()["registered"],
            0,
        )

    def test_unknown_backend(self):

        registry = BackendRegistry()

        for function in (
            registry.load_backend,
            registry.create_backend,
            registry.get_backend_info,
            registry.check_availability,
        ):

            with self.subTest(function=function.__name__):

                with self.assertRaises(KeyError):
                    function("missing")

    def test_default_discovery(self):

        registry = make_registry()

        for name in ("python", "numpy", "numba"):

            self.assertTrue(
                registry.is_registered(name)
            )

            self.assertFalse(
                registry.get_backend_info(name)["loaded"]
            )

    def test_repeated_discovery(self):

        registry = make_registry()

        original = registry.get_statistics()

        result = registry.discover()

        self.assertEqual(result["registered"], 0)

        self.assertEqual(
            registry.get_statistics(),
            original,
        )

    def test_manifest_discovery(self):

        registry = BackendRegistry()

        with TemporaryDirectory() as directory:

            path = (
                Path(directory)
                / "python.backend.json"
            )

            path.write_text(
                json.dumps(asdict(python_spec())),
                encoding="utf-8",
            )

            result = registry.discover(directory)

            self.assertEqual(result["registered"], 1)

            self.assertTrue(
                registry.is_registered("python")
            )

    def test_discovery_atomicity(self):

        registry = BackendRegistry()

        with TemporaryDirectory() as directory:

            root = Path(directory)

            (root / "01.backend.json").write_text(
                json.dumps(asdict(python_spec())),
                encoding="utf-8",
            )

            (root / "02.backend.json").write_text(
                "[]",
                encoding="utf-8",
            )

            with self.assertRaises(TypeError):
                registry.discover(root)

            self.assertEqual(
                registry.get_statistics()["registered"],
                0,
            )

    def test_lazy_loading_and_instances(self):

        registry = make_registry()

        for cls in (
            PythonBackend,
            NumPyBackend,
            NumbaBackend,
        ):

            with self.subTest(backend=cls.name):

                loaded = registry.load_backend(cls.name)

                self.assertIs(loaded, cls)

                self.assertIs(
                    registry.load_backend(cls.name),
                    loaded,
                )

                first = registry.create_backend(cls.name)
                second = registry.create_backend(cls.name)

                self.assertIsInstance(first, cls)
                self.assertIsInstance(second, cls)

                self.assertIsNot(first, second)

                self.assertTrue(
                    registry.get_backend_info(
                        cls.name
                    )["loaded"]
                )

    def test_metadata_mismatch(self):

        registry = BackendRegistry()

        registry.register(
            replace(
                python_spec(),
                version="999.0.0",
            )
        )

        with self.assertRaisesRegex(
            ValueError,
            "metadata mismatch",
        ):

            registry.load_backend("python")

        self.assertEqual(
            registry.get_statistics()["loaded"],
            0,
        )


# ==========================================
# Basic mathematical operations: 8 tests
# ==========================================

class TestBackendOperations(unittest.TestCase):

    def setUp(self):

        self.backends = [
            PythonBackend(),
            NumPyBackend(),
        ]

        numba = NumbaBackend()

        if numba.is_available():
            self.backends.append(numba)

        self.a = [1.0, 2.0, 3.0]
        self.b = [4.0, 5.0, 6.0]

    def check_operation(
        self,
        operation,
        expected,
        *args,
    ):

        for backend in self.backends:

            with self.subTest(
                backend=backend.name,
                operation=operation,
            ):

                self.assertTrue(
                    backend.supports(operation)
                )

                result = backend.execute(
                    operation,
                    *args,
                )

                np.testing.assert_array_equal(
                    result,
                    expected,
                )

    def test_sum(self):

        self.check_operation("sum", 6.0, self.a)

    def test_mean(self):

        self.check_operation("mean", 2.0, self.a)

    def test_dot(self):

        self.check_operation(
            "dot", 32.0, self.a, self.b
        )

    def test_add(self):

        self.check_operation(
            "add",
            [5.0, 7.0, 9.0],
            self.a,
            self.b,
        )

    def test_multiply(self):

        self.check_operation(
            "multiply",
            [4.0, 10.0, 18.0],
            self.a,
            self.b,
        )

    def test_invalid_inputs(self):

        for backend in self.backends:

            for values in (
                [],
                [float("nan")],
                [float("inf")],
                [float("-inf")],
            ):

                with self.subTest(
                    backend=backend.name,
                    values=values,
                ):

                    with self.assertRaises(ValueError):

                        backend.execute("sum", values)

    def test_invalid_arguments(self):

        for backend in self.backends:

            with self.subTest(backend=backend.name):

                with self.assertRaises(ValueError):
                    backend.execute("sum")

                with self.assertRaises(ValueError):
                    backend.execute("sum", self.a, extra=1)

                with self.assertRaises(ValueError):
                    backend.execute("add", self.a, [1])

    def test_unsupported_operations(self):

        for backend in self.backends:

            self.assertFalse(
                backend.supports("unknown_operation")
            )

            with self.assertRaises(ValueError):

                backend.execute(
                    "unknown_operation",
                    self.a,
                )


# ==========================================
# Capability and availability: 5 tests
# ==========================================

class TestBackendCapabilities(unittest.TestCase):

    def test_python_capabilities(self):

        backend = PythonBackend()

        capabilities = backend.get_capabilities()

        self.assertIs(backend.is_available(), True)

        self.assertFalse(capabilities["vectorization"])
        self.assertFalse(capabilities["jit"])
        self.assertFalse(capabilities["gpu"])

        self.assertFalse(
            backend.supports("backtest")
        )

    def test_numpy_capabilities(self):

        backend = NumPyBackend()

        capabilities = backend.get_capabilities()

        self.assertTrue(backend.is_available())

        self.assertTrue(capabilities["vectorization"])
        self.assertFalse(capabilities["jit"])

        self.assertTrue(
            capabilities["numerical_backtest"]
        )

        self.assertTrue(
            capabilities["numerical_full_result"]
        )

        self.assertTrue(
            capabilities["lazy_full_details"]
        )

        self.assertEqual(
            set(capabilities["result_modes"]),
            {"full", "summary"},
        )

        self.assertEqual(
            backend.KERNEL_BACKEND,
            "numpy",
        )

    def test_numba_capabilities(self):

        backend = NumbaBackend()

        capabilities = backend.get_capabilities()

        self.assertTrue(capabilities["jit"])
        self.assertTrue(capabilities["nopython"])
        self.assertTrue(capabilities["nogil"])
        self.assertTrue(capabilities["boundscheck"])

        self.assertFalse(capabilities["fastmath"])
        self.assertFalse(capabilities["parallel_kernel"])

        self.assertEqual(
            capabilities["jit_scope"],
            "numerical_backtest_kernel",
        )

        self.assertEqual(
            backend.KERNEL_BACKEND,
            "numba",
        )

    def test_numba_unavailable(self):

        with patch(
            "backend.computing.backends.numba_backend.is_numba_available",
            return_value=False,
        ):

            backend = NumbaBackend()

            self.assertFalse(
                backend.is_available()
            )

            with self.assertRaisesRegex(
                RuntimeError,
                "unavailable",
            ):

                backend.execute("sum", [1, 2])

    def test_strategy_capability_dispatch(self):

        strategy = object()

        backend = NumPyBackend()

        for indicator, numerical in (
            (False, False),
            (True, False),
            (False, True),
            (True, True),
        ):

            with self.subTest(
                indicator=indicator,
                numerical=numerical,
            ):

                with patch(
                    "backend.backtest.numerical.numerical_strategy_adapter."
                    "supports_indicator_adapter",
                    return_value=indicator,
                ), patch(
                    "backend.backtest.numerical.numerical_strategy."
                    "supports_numerical_signals",
                    return_value=numerical,
                ):

                    self.assertEqual(
                        backend.execute(
                            "supports_strategy",
                            strategy,
                        ),
                        indicator or numerical,
                    )


# ==========================================
# Scheduler and computing engine: 5 tests
# ==========================================

class TestBackendScheduling(unittest.TestCase):

    def make_profile(self, backend="python"):

        return create_computing_profile(
            backend=backend,
            execution="sequential",
            max_workers=1,
        )

    def test_scheduler_backend_selection(self):

        registry = make_registry()

        for name in ("python", "numpy"):

            with self.subTest(backend=name):

                scheduler = AdaptiveScheduler(
                    registry,
                    self.make_profile(name),
                )

                result = scheduler.execute(
                    "sum",
                    [1, 2, 3],
                )

                self.assertEqual(
                    result["status"],
                    "completed",
                )

                self.assertEqual(
                    result["requested_backend"],
                    name,
                )

                self.assertEqual(
                    result["actual_backend"],
                    name,
                )

                self.assertEqual(
                    result["result"],
                    6.0,
                )

    def test_scheduler_unavailable_backend(self):

        registry = make_registry()

        scheduler = AdaptiveScheduler(
            registry,
            self.make_profile("numpy"),
        )

        with patch.object(
            NumPyBackend,
            "is_available",
            return_value=False,
        ):

            with self.assertRaisesRegex(
                RuntimeError,
                "unavailable",
            ):

                scheduler.execute("sum", [1, 2])

    def test_scheduler_unsupported_operation(self):

        scheduler = AdaptiveScheduler(
            make_registry(),
            self.make_profile(),
        )

        with self.assertRaises(ValueError):

            scheduler.execute(
                "unknown_operation",
                [1, 2],
            )

    def test_engine_explicit_backend(self):

        with ComputingEngine(
            profile=self.make_profile("numpy"),
            registry=make_registry(),
        ) as engine:

            result = engine.execute(
                "sum",
                [1, 2, 3],
            )

        self.assertEqual(
            result["actual_backend"],
            "numpy",
        )

        self.assertEqual(
            result["result"],
            6.0,
        )

    def test_engine_no_automatic_fallback(self):

        info = get_computing_engine_info()

        self.assertIs(
            info["automatic_fallback"],
            False,
        )

        with ComputingEngine(
            profile=self.make_profile("numpy"),
            registry=make_registry(),
        ) as engine:

            with patch.object(
                NumPyBackend,
                "is_available",
                return_value=False,
            ):

                with self.assertRaisesRegex(
                    RuntimeError,
                    "unavailable",
                ):

                    engine.execute(
                        "sum",
                        [1, 2],
                    )


# ==========================================
# Backtest dispatch and fallback: 8 tests
# ==========================================

class TestBacktestBackendDispatch(unittest.TestCase):

    def setUp(self):

        self.parameters = {"quantity": 100}

        self.frame = object()
        self.strategy = object()

        self.python_result = object()
        self.numerical_result = object()

        self.settings = {
            "initial_cash": 1000000,
            "commission_rate": 0.0,
            "sell_tax_rate": 0.0,
            "result_mode": "summary",
        }

        self.backend = Mock()

        self.history = object()

        self.market = SimpleNamespace(
            supports_prefix_history=True
        )

        def numerical_execute(
            operation,
            *args,
            **kwargs,
        ):

            if operation == "supports_strategy":
                return self.compatible

            if operation == "prepare_strategy_signals":
                return self.signals

            if operation == "backtest":
                return self.numerical_result

            raise AssertionError(operation)

        self.compatible = True
        self.signals = object()

        self.backend.execute.side_effect = (
            numerical_execute
        )

        def start_patch(name, **kwargs):

            patcher = patch.object(
                task,
                name,
                **kwargs,
            )

            self.addCleanup(patcher.stop)

            return patcher.start()

        self.create_strategy = start_patch(
            "create_strategy_with_parameters",
            return_value=self.strategy,
        )

        self.load_backend = start_patch(
            "_load_backend",
            return_value=self.backend,
        )

        self.prepare_market = start_patch(
            "_prepare_market_data",
            return_value=(self.history, self.market),
        )

        self.run_python = start_patch(
            "_run_python",
            return_value=self.python_result,
        )

    def dispatch(
        self,
        backend,
        allow_fallback=False,
    ):

        settings = dict(self.settings)

        settings.update(
            backend=backend,
            allow_backend_fallback=allow_fallback,
        )

        return task.run_backtest_task(
            "TWSE:2330",
            self.frame,
            "ma",
            self.parameters,
            settings,
        )

    def check_error(self, row, expected):

        parameters, result, error = row

        self.assertIs(parameters, self.parameters)

        self.assertIsNone(result)
        self.assertIsNotNone(error)

        self.assertIn(expected, error)

        self.run_python.assert_not_called()

    def test_python_dispatch(self):

        parameters, result, error = (
            self.dispatch("python")
        )

        self.assertIs(parameters, self.parameters)
        self.assertIs(result, self.python_result)
        self.assertIsNone(error)

        self.run_python.assert_called_once()

        self.load_backend.assert_not_called()

    def test_numerical_dispatch(self):

        for name in ("numpy", "numba"):

            with self.subTest(backend=name):

                self.load_backend.reset_mock()
                self.backend.reset_mock()

                parameters, result, error = (
                    self.dispatch(name)
                )

                self.assertIs(parameters, self.parameters)

                self.assertIs(
                    result,
                    self.numerical_result,
                )

                self.assertIsNone(error)

                self.load_backend.assert_called_once_with(
                    name,
                    worker_local=False,
                )

                operations = [
                    call.args[0]
                    for call in self.backend.execute.call_args_list
                ]

                self.assertEqual(
                    operations,
                    [
                        "supports_strategy",
                        "prepare_strategy_signals",
                        "backtest",
                    ],
                )

        self.run_python.assert_not_called()

    def test_numpy_allowed_fallback(self):

        self.compatible = False

        output = io.StringIO()

        with redirect_stdout(output):

            _, result, error = self.dispatch(
                "numpy",
                True,
            )

        self.assertIs(result, self.python_result)
        self.assertIsNone(error)

        self.run_python.assert_called_once()

        self.prepare_market.assert_not_called()

        self.assertIn(
            "actual_backend=python",
            output.getvalue(),
        )

    def test_numpy_forbidden_fallback(self):

        self.compatible = False

        self.check_error(
            self.dispatch("numpy", False),
            "NotImplementedError",
        )

    def test_numpy_non_prefix_history(self):

        self.market.supports_prefix_history = False

        self.check_error(
            self.dispatch("numpy", False),
            "Non-prefix publication history",
        )

        _, result, error = self.dispatch(
            "numpy",
            True,
        )

        self.assertIs(result, self.python_result)
        self.assertIsNone(error)

        self.run_python.assert_called_once()

    def test_numba_never_falls_back(self):

        for compatible, prefix in (
            (False, True),
            (True, False),
        ):

            self.compatible = compatible

            self.market.supports_prefix_history = prefix

            for allow in (False, True):

                with self.subTest(
                    compatible=compatible,
                    prefix=prefix,
                    allow=allow,
                ):

                    self.check_error(
                        self.dispatch("numba", allow),
                        "NotImplementedError",
                    )

    def test_unavailable_backend_rejected(self):

        self.load_backend.side_effect = RuntimeError(
            "Backend unavailable"
        )

        for name in ("numpy", "numba"):

            with self.subTest(backend=name):

                self.check_error(
                    self.dispatch(name, True),
                    "RuntimeError: Backend unavailable",
                )

    def test_invalid_backend_settings(self):

        self.check_error(
            self.dispatch("unknown"),
            "Unsupported backtest backend",
        )

        self.check_error(
            self.dispatch("numpy", "true"),
            "allow_backend_fallback must be boolean",
        )

        self.create_strategy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
