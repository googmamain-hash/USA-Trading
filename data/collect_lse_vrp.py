#!/usr/bin/env python3
"""Collect SPX monthly option chains for the VRP spec (strategies/spx_vrp_spec.md).
For every SPX expiry 2017-01..2026-11: export all contracts of that expiry,
daily candles, window [E-47d, E-14d] -> data/lse/vrp/SPX_{E}.parquet.
Resume-safe; stops when the 12.5M/day row budget is nearly used.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lse_client import api_key, usage, BASE  # noqa: E402

ROOT = HERE.parent
OUT = ROOT / "data" / "lse" / "vrp"
OUT.mkdir(parents=True, exist_ok=True)
MAN = OUT / "manifest.json"
FLOOR = 150_000


def get_expiries():
    url = BASE + "/v3/pairs?" + urllib.parse.urlencode(
        {"market": "us_options", "underlying": "SPX", "limit": 1})
    req = urllib.request.Request(url, headers={"X-API-Key": api_key()})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read().decode())
    ex = sorted(d["expiries"])
    return ex


def export(e: str):
    params = {"market": "us_options", "underlying": "SPX", "expiry": e, "timeframe": "1d",
              "from": (dt.date.fromisoformat(e) - dt.timedelta(days=47)).isoformat(),
              "to": (dt.date.fromisoformat(e) - dt.timedelta(days=14)).isoformat(),
              "format": "parquet"}
    url = BASE + "/v3/export?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-API-Key": api_key()})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                body = r.read()
                rows = int(r.headers.get("x-export-rows", "0"))
            return body, rows
        except urllib.error.HTTPError as e2:
            if e2.code in (429, 503) and attempt < 4:
                ra = e2.headers.get("Retry-After")
                wait = int(ra) if ra and ra.isdigit() else 5 * (attempt + 1)
                print(f"  HTTP {e2.code} wait {wait}s"); time.sleep(wait); continue
            raise


def main():
    exps = get_expiries()
    lo = sys.argv[1] if len(sys.argv) > 2 else "2017-01-01"
    hi = sys.argv[2] if len(sys.argv) > 2 else "2026-12-16"
    exps = [e for e in exps if lo <= e <= hi]
    man = json.loads(MAN.read_text()) if MAN.exists() else {}
    todo = [e for e in exps if not (OUT / f"SPX_{e}.parquet").exists()]
    print(f"expiries total {len(exps)}, todo {len(todo)}")
    for i, e in enumerate(todo):
        try:
            body, rows = export(e)
        except Exception as err:
            print(f"{e}: ERR {type(err).__name__} {str(err)[:160]}"); time.sleep(2); continue
        (OUT / f"SPX_{e}.parquet").write_bytes(body)
        man[e] = rows
        print(f"{e}: rows {rows} ({len(body)/1e6:.2f}MB)")
        if i % 15 == 14:
            u = usage(); left = u["rows"]["per_day"] - u["rows"]["used_today"]
            print(f"  [budget] used {u['rows']['used_today']:,} left {left:,}")
            if left < FLOOR:
                print("  budget floor — stop"); break
        time.sleep(0.3)
    MAN.write_text(json.dumps(man, indent=1))
    u = usage(); print("done. used today", u["rows"]["used_today"], "/", u["rows"]["per_day"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
