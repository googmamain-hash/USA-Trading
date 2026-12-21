#!/usr/bin/env python3
"""Long daily history (2015→today) for the 10 stocks + SPY + VIX/NDX.
One call per symbol; 5,000-bar cap is enough (~3,000 sessions 2015→2026).
Writes data/underlying_daily_long.parquet.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp_client import RobinhoodMCP  # noqa: E402

DATA = Path(__file__).resolve().parent
START = "2015-01-01"
END = "2026-12-16"
STOCKS = ["SPY", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]


def main() -> None:
    c = RobinhoodMCP()
    rows = []
    for sym in STOCKS:
        try:
            r = c.call("get_equity_historicals", {
                "symbols": [sym], "start_time": START, "end_time": END,
                "interval": "day", "bounds": "regular", "adjustment_type": "split",
            })["data"]["results"][0]["bars"]
            n = 0
            for b in r:
                if b.get("interpolated"):
                    continue
                rows.append({"date": b["begins_at"][:10], "symbol": sym,
                             "open": float(b["open_price"]), "high": float(b["high_price"]),
                             "low": float(b["low_price"]), "close": float(b["close_price"]),
                             "volume": b.get("volume")})
                n += 1
            print(f"{sym}: {n} daily bars ({r[0]['begins_at'][:10] if r else '-'})")
        except Exception as e:
            print(f"{sym}: ERR {str(e)[:150]}")
    for sym in ["VIX", "NDX"]:
        try:
            r = c.call("search", {"query": sym, "asset_type": "market_index", "limit": 5})["data"]["market_indexes"]
            hit = next((x for x in r if x["symbol"] == sym), None)
            if not hit:
                print(f"{sym}: no index id"); continue
            d = c.call("get_index_historicals", {
                "instrument_ids": [hit["id"]], "start_time": START, "end_time": END,
                "interval": "day",
            })["data"]["results"][0]["bars"]
            n = 0
            for b in d:
                if b.get("interpolated"):
                    continue
                rows.append({"date": b["begins_at"][:10], "symbol": sym,
                             "open": float(b["open_value"]), "high": float(b["high_value"]),
                             "low": float(b["low_value"]), "close": float(b["close_value"]),
                             "volume": None})
                n += 1
            print(f"{sym}: {n} daily bars")
        except Exception as e:
            print(f"{sym}: ERR {str(e)[:150]}")
    df = pd.DataFrame(rows).sort_values(["date", "symbol"])
    df.to_parquet(DATA / "underlying_daily_long.parquet", index=False)
    print(f"underlying_daily_long.parquet: {len(df)} rows, {df.date.min()} -> {df.date.max()}, "
          f"{df.symbol.nunique()} symbols")


if __name__ == "__main__":
    main()
