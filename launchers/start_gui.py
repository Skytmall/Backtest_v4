
"""Backtest_v4 - Official GUI entry point.

Version: 1.0.0
    
Run this file directly from VS Code using Ctrl+F5 or F5.
""" 

# Allow direct execution from any working directory.
import sys as _sys
from pathlib import Path as _Path
_project_root = str(
    _Path(_sys.executable).resolve().parent
    if getattr(_sys, "frozen", False)
    else _Path(__file__).resolve().parents[1]
)
if _project_root not in _sys.path:
    _sys.path.insert(0, _project_root)


from frontend.app import main


if __name__ == "__main__":
    import os
    from multiprocessing import freeze_support
    os.chdir(_project_root)
    freeze_support()
    raise SystemExit(main())
