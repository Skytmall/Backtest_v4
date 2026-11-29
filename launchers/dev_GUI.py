
# Allow direct execution from any working directory.
import sys as _sys
from pathlib import Path as _Path
_project_root = str(_Path(__file__).resolve().parents[1])
if _project_root not in _sys.path:
    _sys.path.insert(0, _project_root)

import subprocess
import sys
import importlib


ensure_environment = importlib.import_module("development.management.environment").ensure_environment


if __name__ == "__main__":  
    ensure_environment(gui=True)
    subprocess.run([sys.executable, "-m", "development.gui"], cwd=_project_root)
