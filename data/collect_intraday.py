#!/usr/bin/env python3
"""Intraday 5-min tape for SPY (equity) + SPX (index), last ~60 days.

Small date windows per call (index bars pad nights/weekends toward the cap).
Merges with existing files. Discards every interpolated bar.
Writes data/spy_5min.parquet + data/spx_5min.parquet.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp_client import RobinhoodMCP  # noqa: E402

DATA = Path(__file__).resolve().parent


def fetch(c: RobinhoodMCP, tool: str, args: dict, attempts: int = 3):
    for i in range(attempts):
        try:
            return c.call(tool, args)["data"]["results"]
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(1 + i)


def collect_equity(c: RobinhoodMCP, sym: str, path: Path, days: int = 60) -> None:
    old = pd.read_parquet(path) if path.exists() else None
    have = set(old.ts_utc.unique()) if old is not None else set()
    end = dt.date.today()
    start = end - dt.timedelta(days=days + 10)
    rows = []
    d = start
    while d <= end:
        nxt = min(d + dt.timedelta(days=4), end)
        try:
            res = fetch(c, "get_equity_historicals", {
                "symbols": [sym], "start_time": d.isoformat(),
                "end_time": (nxt + dt.timedelta(days=1)).isoformat(),
                "interval": "5minute", "bounds": "regular", "adjustment_type": "split",
            })
            for b in res[0]["bars"]:
                if b.get("interpolated") or b["begins_at"] in have:
                    continue
                rows.append({"ts_utc": b["begins_at"], "symbol": sym,
                             "open": float(b["open_price"]), "high": float(b["high_price"]),
                             "low": float(b["low_price"]), "close": float(b["close_price"]),
                             "volume": b.get("volume")})
        except Exception as e:
            print(f"{sym} {d}: ERR {str(e)[:100]}")
        d = nxt + dt.timedelta(days=1)
    df = pd.DataFrame(rows)
    if old is not None and not old.empty:
        df = pd.concat([old, df], ignore_index=True)
    if not df.empty:
        df = df.drop_duplicates("ts_utc").sort_values("ts_utc")
        df.to_parquet(path, index=False)
        print(f"{path.name}: {len(df)} bars, {df.ts_utc.min()} -> {df.ts_utc.max()}")


def collect_index(c: RobinhoodMCP, sym: str, iid: str, path: Path, days: int = 60) -> None:
    old = pd.read_parquet(path) if path.exists() else None
    have = set(old.ts_utc.unique()) if old is not None else set()
    end = dt.date.today()
    start = end - dt.timedelta(days=days + 10)
    rows = []
    d = start
    while d <= end:
        nxt = min(d + dt.timedelta(days=1), end)
        try:
            res = fetch(c, "get_index_historicals", {
                "instrument_ids": [iid], "start_time": d.isoformat(),
                "end_time": (nxt + dt.timedelta(days=1)).isoformat(), "interval": "5minute",
            })
            for b in res[0]["bars"]:
                if b.get("interpolated") or b["begins_at"] in have:
                    continue
                rows.append({"ts_utc": b["begins_at"], "symbol": sym,
                             "open": float(b["open_value"]), "high": float(b["high_value"]),
                             "low": float(b["low_value"]), "close": float(b["close_value"])})
        except Exception as e:
            print(f"{sym} {d}: ERR {str(e)[:100]}")
        d = nxt + dt.timedelta(days=1)
    df = pd.DataFrame(rows)
    if old is not None and not old.empty:
        df = pd.concat([old, df], ignore_index=True)
    if not df.empty:
        df = df.drop_duplicates("ts_utc").sort_values("ts_utc")
        df.to_parquet(path, index=False)
        print(f"{path.name}: {len(df)} bars, {df.ts_utc.min()} -> {df.ts_utc.max()}")


STOCKS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA",
          "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
if __name__ == "__main__":
    c = RobinhoodMCP()
    idx = json.loads((DATA / "index_ids.json").read_text())
    for sym in STOCKS:
        collect_equity(c, sym, DATA / f"{sym.lower()}_5min.parquet")
    collect_index(c, "SPX", idx["SPX"], DATA / "spx_5min.parquet")
