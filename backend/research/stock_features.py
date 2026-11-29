
from __future__ import annotations

import numpy as np
from numba import njit


@njit(cache=True, nogil=True, fastmath=False)
def _calculate_features(close):
    n = len(close)
    returns = np.empty(n - 1, dtype=np.float64)
    distance = 0.0

    for i in range(1, n):
        returns[i - 1] = close[i] / close[i - 1] - 1.0
        distance += abs(close[i] - close[i - 1])

    mean = np.mean(returns)
    variance = 0.0

    for value in returns:
        variance += (value - mean) ** 2

    volatility = np.sqrt(variance / (n - 2))

    efficiency = (
        abs(close[-1] - close[0]) / distance
        if distance > 0.0 else 0.0
    )

    return volatility, efficiency


def calculate_features(close):
    close = np.ascontiguousarray(close, dtype=np.float64)

    if close.ndim != 1 or len(close) < 3:
        raise ValueError("At least three prices required.")

    if not np.isfinite(close).all():
        raise ValueError("Non-finite price.")

    if np.any(close <= 0):
        raise ValueError("Non-positive price.")

    volatility, er = _calculate_features(close)

    if not np.isfinite([volatility, er]).all():
        raise ValueError("Non-finite feature result.")

    return {
        "volatility": float(volatility),
        "er": float(er),
        "observations": len(close),
    }
