"""Capture actual calculated indicator values, not reconstructed signals."""
import numpy as np
import pandas as pd

# Names reserved for market row identity, not indicator outputs.
TIME_KEYS = ("timestamp_ns", "available_at_ns")


def timestamp_ns(values):
    return pd.DatetimeIndex(pd.to_datetime(values, utc=True)).as_unit("ns").asi8


def calculated_columns(indicators, market_columns=()):
    """Exclude input history columns; include numeric calculated columns only."""
    excluded = {str(c).casefold() for c in market_columns}
    result = {}
    for name in indicators.columns:
        name = str(name)
        if name.casefold() in excluded or name in TIME_KEYS:
            continue
        raw = indicators[name]
        if isinstance(raw, pd.Series):
            if not pd.api.types.is_numeric_dtype(raw.dtype):
                continue
            array = raw.to_numpy(dtype=np.float64, na_value=np.nan)
        else:
            array = np.asarray(raw)
            if array.dtype.kind not in "biuf":
                continue
            array = np.asarray(array, dtype=np.float64)
        if array.ndim != 1:
            raise ValueError("Indicator must have one value per bar: " + name)
        result[name] = array
    return result


def snapshot(columns, timestamp, available_at):
    if not columns:
        return None
    result = {"timestamp_ns": np.asarray(timestamp, dtype=np.int64),
              "available_at_ns": np.asarray(available_at, dtype=np.int64)}
    result.update(columns)
    return freeze_snapshot(result)


def freeze_snapshot(data):
    """Independent immutable arrays; do not retain worker factor cache objects."""
    if data is None:
        return None
    if any(k not in data for k in TIME_KEYS):
        raise ValueError("Indicator time keys missing")
    length = len(data[TIME_KEYS[0]])
    result = {}
    for name, values in data.items():
        array = np.asarray(values, dtype=np.int64 if name in TIME_KEYS else np.float64)
        if array.ndim != 1 or len(array) != length:
            raise ValueError("Indicator row alignment mismatch: " + name)
        # bytes backing prevents callers turning write access back on.
        result[name] = (array if isinstance(array.base, bytes) and not array.flags.writeable
                        else np.frombuffer(array.tobytes(order="C"), dtype=array.dtype))
    return result


def indicator_frame(data):
    if not data:
        return pd.DataFrame()
    return pd.DataFrame({name: pd.to_datetime(values, unit="ns", utc=True)
                         if name in TIME_KEYS else values
                         for name, values in data.items()})
