"""Persistent cache of complete, validated provider daily snapshots.

Cache contents never substitute for the current calendar or quality policy.
SQLite transactions are short; network I/O is outside the write transaction.
"""
from contextlib import closing
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
import logging
import sqlite3

import pandas as pd

LOG = logging.getLogger(__name__)
REQUIRED = {"open", "high", "low", "close", "volume"}


def cache_options(settings, manager=None):
    from backend.settings.app_settings import AppSettings, validate_market_cache_options
    manager = manager or AppSettings()
    enabled, path, hours = validate_market_cache_options(settings["market"])
    return {"cache_path": manager.resolve_path(path) if enabled else None,
            "cache_max_age_hours": hours}


def _connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=30)
    try:
        con.execute("""CREATE TABLE IF NOT EXISTS daily_snapshots_v1 (
            cache_key TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL,
            retrieved_at TEXT NOT NULL, oldest_at TEXT NOT NULL, payload TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY(cache_key, start, end, retrieved_at))""")
        con.commit()
        return con
    except BaseException:
        con.close()
        raise


def _canonical(raw, symbol):
    if not isinstance(raw, pd.DataFrame) or raw.empty:
        raise ValueError("empty provider frame")
    raw = raw.copy()
    if isinstance(raw.columns, pd.MultiIndex):
        if symbol not in raw.columns.get_level_values(-1):
            raise ValueError("provider symbol mismatch")
        raw = raw.xs(symbol, axis=1, level=-1, drop_level=True)
    raw.columns = [str(c).lower() for c in raw.columns]
    idx = pd.DatetimeIndex(raw.index)
    if idx.tz is not None:
        idx = idx.tz_convert("Asia/Taipei").tz_localize(None)
    if idx.hasnans or not idx.equals(idx.normalize()) or idx.has_duplicates or not idx.is_monotonic_increasing:
        raise ValueError("invalid daily index")
    if raw.columns.has_duplicates or not REQUIRED.issubset(raw.columns):
        raise ValueError("invalid provider columns")
    raw.index = idx
    return raw


def _slice(frame, left, right):
    return frame.loc[(frame.index >= pd.Timestamp(left)) & (frame.index < pd.Timestamp(right))].copy()


def _pack(frame):
    # Column-wise encoding preserves numeric dtypes and Python float precision.
    return json.dumps({"index": frame.index.strftime("%Y-%m-%d").tolist(),
        "columns": list(frame.columns), "dtypes": [str(x) for x in frame.dtypes],
        "values": [frame[c].tolist() for c in frame.columns]}, allow_nan=False,
        separators=(",", ":"))


def _unpack(payload):
    obj = json.loads(payload)
    if not (len(obj["columns"]) == len(obj["values"]) == len(obj["dtypes"])):
        raise ValueError("invalid cache payload")
    index = pd.to_datetime(obj["index"], errors="raise")
    return pd.DataFrame({c: pd.Series(v, index=index, dtype=t)
        for c, v, t in zip(obj["columns"], obj["values"], obj["dtypes"])}, index=index)


class DailyCache:
    def __init__(self, path, symbol, provider_version, max_age_hours=0):
        self.path = Path(path)
        self.symbol = symbol
        self.key = json.dumps(["yfinance", symbol, "1d", "auto_adjust=False", str(provider_version), 1])
        self.max_age_hours = max_age_hours
        self.audit = {"enabled": True, "hit": False, "requests": [], "stored": False, "errors": []}
        self.retrieved_at = self.oldest_at = None
        self.invalidate = False

    def _note(self, exc):
        message = f"{type(exc).__name__}: {exc}"
        self.audit["errors"].append(message)
        LOG.warning("Market cache bypass: %s", message)

    def _fetch(self, download, left, right):
        self.audit["requests"].append([left, right])
        return download(left, right)

    def _full(self, download, left, right):
        raw = self._fetch(download, left, right)
        self.retrieved_at = self.oldest_at = datetime.now(timezone.utc).isoformat()
        return raw

    def obtain(self, left, right, download, clean, *, force=False):
        """Use at most one prior snapshot; extend with an overlap consistency check.

        clean(frame, left, right) must verify every expected session in that range.
        Provider failures or malformed partial responses fall back to the original
        whole-range request, where the existing retry/policy logic remains in charge.
        """
        if force:
            self.audit["forced_refresh"] = True
            return self._full(download, left, right)
        try:
            with closing(_connect(self.path)) as con:
                rows = con.execute("""SELECT start,end,retrieved_at,oldest_at,payload
                    FROM daily_snapshots_v1 WHERE cache_key=? AND active=1 AND start<? AND end>?
                    ORDER BY (start<=? AND end>=?) DESC,
                    julianday(min(end,?))-julianday(max(start,?)) DESC,retrieved_at DESC""",
                    (self.key, right, left, left, right, right, left)).fetchall()
            cutoff = datetime.now(timezone.utc)-timedelta(hours=min(self.max_age_hours, 24*365*1000))
            candidate = None
            for a,b,retrieved,oldest,payload in rows:
                if self.max_age_hours and datetime.fromisoformat(oldest) < cutoff:
                    continue
                try:
                    raw = _canonical(_unpack(payload), self.symbol)
                    shared_left, shared_right = max(left,a), min(right,b)
                    shared = _slice(raw, shared_left, shared_right)
                    if clean(shared, shared_left, shared_right):
                        candidate = (a,b,retrieved,oldest,shared)
                        break
                except (ValueError, TypeError, KeyError, OverflowError) as exc:
                    self._note(exc)
        except (sqlite3.Error, OSError, ValueError, TypeError) as exc:
            self._note(exc)
            candidate = None
        if candidate is None:
            return self._full(download, left, right)
        a,b,retrieved,oldest,shared = candidate
        if a <= left and b >= right:
            self.audit["hit"] = True
            self.retrieved_at, self.oldest_at = retrieved, oldest
            return shared
        # Recheck up to seven *observed sessions* at each extended boundary.
        if shared.empty:
            return self._full(download, left, right)
        ranges = []
        if left < a:
            ranges.append((left, min(right, (shared.index[min(6,len(shared)-1)] + pd.Timedelta(days=1)).strftime("%Y-%m-%d"))))
        if right > b:
            ranges.append((max(left,shared.index[max(0,len(shared)-7)].strftime("%Y-%m-%d")),right))
        combined = shared
        try:
            for lo,hi in ranges:
                incoming = _canonical(self._fetch(download,lo,hi), self.symbol)
                if not clean(incoming,lo,hi) or set(incoming.columns) != set(combined.columns):
                    raise ValueError("partial response incomplete or schema changed")
                previous = _slice(combined,lo,hi)
                # Compare every common day, including adjustment factors.
                overlap = incoming.loc[incoming.index.isin(previous.index), previous.columns]
                if previous.empty or not previous.index.equals(overlap.index) or not previous.equals(overlap):
                    self.invalidate = True
                    self.audit["revision_detected"] = True
                    raise ValueError("overlapping provider values changed")
                outside = combined.loc[(combined.index < pd.Timestamp(lo)) | (combined.index >= pd.Timestamp(hi))]
                combined = pd.concat([outside,incoming[combined.columns]]).sort_index()
            if not clean(combined,left,right):
                raise ValueError("merged response incomplete")
        except (ValueError, TypeError, KeyError, RuntimeError) as exc:
            self.audit["extension_fallback"] = str(exc)
            return self._full(download,left,right)
        self.audit["incremental"] = True
        self.retrieved_at = datetime.now(timezone.utc).isoformat()
        self.oldest_at = oldest
        return combined

    def remember(self, raw, left, right):
        if self.audit["hit"]:
            return
        try:
            payload = _pack(_canonical(raw,self.symbol))
            with closing(_connect(self.path)) as con, con:
                if self.invalidate:
                    con.execute("UPDATE daily_snapshots_v1 SET active=0 WHERE cache_key=? AND retrieved_at<=?", (self.key,self.retrieved_at))
                con.execute("UPDATE daily_snapshots_v1 SET active=0 WHERE cache_key=? AND start=? AND end=? AND retrieved_at<=?", (self.key,left,right,self.retrieved_at))
                newer = con.execute("SELECT 1 FROM daily_snapshots_v1 WHERE cache_key=? AND start=? AND end=? AND active=1 AND retrieved_at>?", (self.key,left,right,self.retrieved_at)).fetchone()
                con.execute("INSERT OR IGNORE INTO daily_snapshots_v1 VALUES (?,?,?,?,?,?,?)",
                    (self.key,left,right,self.retrieved_at,self.oldest_at,payload,int(newer is None)))
            self.audit["stored"] = True
        except (sqlite3.Error,OSError,ValueError,TypeError,OverflowError) as exc:
            self._note(exc)


def cache_inventory(path):
    if not Path(path).is_file():
        return []
    with closing(_connect(path)) as con:
        return [dict(zip(("key","snapshots","start","end_exclusive","updated_at","payload_bytes"),r))
            for r in con.execute("SELECT cache_key,count(*),min(start),max(end),max(retrieved_at),sum(length(payload)) FROM daily_snapshots_v1 GROUP BY cache_key")]


def clear_cache(path):
    """Delete only cache records, never market database or ENV files."""
    if Path(path).is_file():
        with closing(_connect(path)) as con, con:
            con.execute("DELETE FROM daily_snapshots_v1")
