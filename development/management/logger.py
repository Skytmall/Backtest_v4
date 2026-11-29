
# management/logger.py

import sys
import time
import logging
import threading

from pathlib import Path
from functools import lru_cache
from logging.handlers import TimedRotatingFileHandler


# ========================================
# 基本設定
# ========================================

ROOT = Path(__file__).resolve().parents[2]
LOG_DIR = ROOT / "logs"

LOGGER = logging.getLogger("Backtest_v4")

EXCLUDED = {
    ".venv",
    "venv",
    "site-packages",
    "__pycache__",
    ".git"
}

STATE = threading.local()


# ========================================
# 判斷是否為專案內部程式
# ========================================

@lru_cache(maxsize=4096)
def _is_project_file(filename):

    if filename.startswith("<"):
        return False

    try:
        path = Path(filename).resolve()
        relative = path.relative_to(ROOT)

        if EXCLUDED.intersection(relative.parts):
            return False

        if path == Path(__file__).resolve():
            return False

        return True

    except (ValueError, OSError):
        return False


# ========================================
# 動態函式追蹤
# ========================================

def _profile(frame, event, arg):

    if event not in ("call", "return"):
        return

    code = frame.f_code

    if not _is_project_file(code.co_filename):
        return

    if code.co_name.startswith("<"):
        return

    if not hasattr(STATE, "calls"):
        STATE.calls = {}

    module = frame.f_globals.get("__name__", "unknown")
    name = f"{module}.{code.co_qualname}"
    frame_id = id(frame)

    if event == "call":

        STATE.calls[frame_id] = time.perf_counter()

        LOGGER.debug(
            "CALL | %s | line=%s",
            name,
            code.co_firstlineno
        )

    elif event == "return":

        start = STATE.calls.pop(frame_id, None)

        if start is not None:

            elapsed = time.perf_counter() - start

            LOGGER.debug(
                "EXIT | %s | %.6f s",
                name,
                elapsed
            )


# ========================================
# 初始化 Log 系統
# ========================================

def initialize_logger(
    trace_functions: bool = True,
    console_output: bool = True,
    retention_days: int = 30
):

    LOG_DIR.mkdir(parents=True, exist_ok=True)

    LOGGER.setLevel(logging.DEBUG)
    LOGGER.propagate = False

    if not LOGGER.handlers:

        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)s | "
            "%(threadName)s | %(message)s"
        )

        file_handler = TimedRotatingFileHandler(
            LOG_DIR / "runtime.log",
            when="midnight",
            interval=1,
            backupCount=retention_days,
            encoding="utf-8"
        )

        file_handler.setFormatter(formatter)
        LOGGER.addHandler(file_handler)

        if console_output:

            console_handler = logging.StreamHandler()
            console_handler.setLevel(logging.INFO)
            console_handler.setFormatter(formatter)

            LOGGER.addHandler(console_handler)

    LOGGER.info("Backtest_v4 啟動")

    if trace_functions:

        sys.setprofile(_profile)
        threading.setprofile(_profile)

        LOGGER.info("自動函式追蹤已啟用")

    return LOGGER


# ========================================
# 關閉 Log 系統
# ========================================

def shutdown_logger():

    sys.setprofile(None)
    threading.setprofile(None)

    LOGGER.info("Backtest_v4 結束")

    for handler in LOGGER.handlers[:]:

        handler.flush()
        handler.close()
        LOGGER.removeHandler(handler)
