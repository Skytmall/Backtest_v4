import operator

from backend.computing.computing_engine import ComputingEngine
from backend.computing.computing_profile import create_computing_profile

passed = 0
failed = 0

def check(name, condition):
    global passed, failed

    if condition:
        passed += 1
        print(f"[PASS] {name}")
    else:
        failed += 1
        print(f"[FAIL] {name}")


def expect_error(name, function, error_type):
    try:
        function()
    except error_type:
        check(name, True)
    except Exception as exc:
        check(f"{name}: {exc}", False)
    else:
        check(name, False)


def create_engine(**settings):
    return ComputingEngine(
        create_computing_profile(**settings)
    )


def main():

    tasks = [
        ([1, 2, 3], [4, 5, 6]),
        ([1, 2, 3], [1, 2, 3]),
        ([2, 4, 6], [1, 1, 1]),
    ]

    expected = [32.0, 14.0, 12.0]

    # 1-2: Single operations

    for backend in ("python", "numpy"):
        engine = create_engine(backend=backend)
        result = engine.execute("dot", *tasks[0])

        check(
            f"Single operation: {backend}",
            result["result"] == 32.0
            and result["actual_backend"] == backend
        )

    # 3-8: Batch operations

    for backend in ("python", "numpy"):
        for mode in (
            "sequential",
            "multithreading",
            "multiprocessing",
        ):

            engine = create_engine(
                backend=backend,
                execution=mode,
                max_workers=1 if mode == "sequential" else 4,
            )

            result = engine.execute_batch("dot", tasks)

            check(
                f"Batch: {backend}/{mode}",
                result["results"] == expected
                and result["actual_backend"] == backend
                and result["execution"] == mode
            )

    # 9-10: Persistent executor and custom tasks

    engine = create_engine(
        execution="multiprocessing",
        max_workers=4,
    )

    with engine:
        pool = engine._executor._executor

        first = engine.execute_tasks(
            operator.mul, [(2, 3), (4, 5)]
        )

        second = engine.execute_tasks(
            operator.add, [(2, 3), (4, 5)]
        )

        check(
            "Persistent executor",
            engine._executor._executor is pool
        )

        check(
            "Custom tasks",
            first["results"] == [6, 20]
            and second["results"] == [5, 9]
        )

    # 11: Resource release

    check(
        "Resource release",
        not engine._executor.is_active
        and engine._executor._executor is None
    )

    # 12: Unsupported resource enforcement

    expect_error(
        "Unsupported memory enforcement",
        lambda: create_engine(
            max_memory_bytes=1024
        ).execute("sum", [1, 2, 3]),
        NotImplementedError,
    )

    # 13: Unregistered backend

    expect_error(
        "Unregistered backend",
        lambda: create_engine(
            backend="cupy"
        ).execute("sum", [1, 2, 3]),
        (ValueError, RuntimeError, KeyError),
    )

    # 14: Unsupported operation

    expect_error(
        "Unsupported operation",
        lambda: create_engine().execute(
            "unknown_operation", [1, 2, 3]
        ),
        ValueError,
    )

    # 15: Invalid single-operation execution mode

    expect_error(
        "Parallel single operation rejected",
        lambda: create_engine(
            execution="multithreading",
            max_workers=4,
        ).execute("sum", [1, 2, 3]),
        ValueError,
    )

    print("\n========== SUMMARY ==========")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")
    print(f"Total:  {passed + failed}")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
