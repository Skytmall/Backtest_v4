"""Development-mode entry point for Backtest_v4."""

# Allow direct execution from any working directory.
import sys as _sys
from pathlib import Path as _Path
_project_root = str(_Path(__file__).resolve().parents[1])
if _project_root not in _sys.path:
    _sys.path.insert(0, _project_root)


import argparse
import importlib
# Environment validation is loaded dynamically before development modules.


parser = argparse.ArgumentParser(description="Backtest_v4 development tools")
parser.add_argument("--gui", action="store_true", help="launch the Tkinter DevTool")
options = parser.parse_args()
ensure_environment = importlib.import_module("development.management.environment").ensure_environment
ensure_environment(gui=options.gui)

from development.debug.console import run
from development.management.logger import initialize_logger, shutdown_logger


def main() -> int:
    """Start the terminal console or Tkinter GUI with function tracing."""

    logger = initialize_logger()
    try:
        if options.gui:
            from development.gui import launch

            launch(logger)
        else:
            run()
    except KeyboardInterrupt:
        logger.info("Development console interrupted")
    except Exception:
        logger.exception("Development console failed")
        return 1
    finally:
        shutdown_logger()
    return 0


if __name__ == "__main__":
    import os
    os.chdir(_project_root)
    raise SystemExit(main())
