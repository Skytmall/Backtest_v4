
# Allow direct execution from any working directory.
import sys as _sys
from pathlib import Path as _Path
_project_root = str(_Path(__file__).resolve().parents[1])
if _project_root not in _sys.path:
    _sys.path.insert(0, _project_root)

import sys
import multiprocessing

from PySide6.QtWidgets import QApplication
from frontend.pages.benchmark_page import BenchmarkWindow


def main():

    app = QApplication(sys.argv)

    window = BenchmarkWindow()

    window.resize(1400, 900)
    window.show()

    return app.exec()


if __name__ == "__main__":

    import os
    os.chdir(_project_root)
    multiprocessing.freeze_support()

    sys.exit(main())
