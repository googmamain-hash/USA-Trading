#!/usr/bin/env python3
"""Pull LSE 10y 5m candles for the remaining US symbols, resuming where files
exist and respecting the daily row budget (12.5M/day, resets 00:00 UTC).
Run: python data/collect_lse_bulk.py [SYM ...]   (default: 7 remaining names)
Writes data/lse/{SYM}_5m.parquet. Prints usage before/after.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lse_client import export_to_file, usage  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "lse"
DEFAULT = ["TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
FROM, TO = "2016-12-19", "2026-12-16"
EST_ROWS = 2_150_000  # avg charged rows per symbol (5m folded from 1m bars, 10y)


def main(syms):
    for sym in syms:
        out = OUT / f"{sym}_5m.parquet"
        if out.exists():
            print(f"{sym}: exists, skip ({out.stat().st_size/1e6:.1f}MB)")
            continue
        u = usage()
        left = u["rows"]["per_day"] - u["rows"]["used_today"]
        if left < EST_ROWS:
            print(f"{sym}: budget left {left:,} < est {EST_ROWS:,}; resets in "
                  f"{u['rows']['resets_in_seconds']}s — stop for now")
            return 2
        try:
            export_to_file("us_stocks", sym, "5m", FROM, TO, out)
        except Exception as e:
            print(f"{sym}: ERR {type(e).__name__} {str(e)[:200]}")
            return 1
    u = usage()
    print(f"done. used_today {u['rows']['used_today']:,}/{u['rows']['per_day']:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or DEFAULT))
