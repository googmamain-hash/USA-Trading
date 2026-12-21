#!/usr/bin/env python3
"""Collect LSE US-option candles for earnings-crush events (spec: strategies/earnings_crush_spec.md).
For every earnings event in the window: export all contracts of the first expiry > report
date, window [D-5, D+4] daily candles -> data/lse/earn/{SYM}_{D}_{E}.parquet.
Resume-safe (skips existing files). Checks the 12.5M row/day budget.
Usage: python data/collect_lse_earnings.py [SYM ...]
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import time
import urllib.request
import urllib.parse
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lse_client import api_key, usage  # noqa: E402

ROOT = HERE.parent
EARN = ROOT / "data" / "lse" / "earn"
EARN.mkdir(parents=True, exist_ok=True)
MANIFEST = EARN / "manifest.json"

NAMES = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
START = {"AAPL": "2021-04-01", "MSFT": "2021-04-01", "META": "2021-04-01", "AMD": "2021-04-01",
         "MU": "2021-04-01", "TSLA": "2022-09-01", "AMZN": "2022-09-01", "GOOGL": "2022-09-01",
         "NVDA": "2024-08-01", "AVGO": "2024-09-01"}
BUDGET_FLOOR = 300_000


def get_expiries(sym: str) -> list[str]:
    f = ROOT / "data" / "lse" / f"expiries_{sym}.json"
    if f.exists():
        return json.loads(f.read_text())
    url = "https://download.londonstrategicedge.com/v3/pairs?" + urllib.parse.urlencode(
        {"market": "us_options", "underlying": sym, "limit": 1})
    req = urllib.request.Request(url, headers={"X-API-Key": api_key()})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.loads(r.read().decode())
    ex = sorted(d.get("expiries", []))
    f.write_text(json.dumps(ex))
    return ex


def sessions_for(sym: str) -> list[str]:
    d = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    return sorted(d[d.symbol == sym].date.unique())


def export_event(sym: str, d: str, e: str, frm: str, to: str, out: Path) -> int:
    params = {"market": "us_options", "underlying": sym, "expiry": e, "timeframe": "1d",
              "from": frm, "to": to, "format": "parquet"}
    url = "https://download.londonstrategicedge.com/v3/export?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"X-API-Key": api_key()})
    for attempt in range(5):
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                body = r.read()
                rows = int(r.headers.get("x-export-rows", "0"))
            out.write_bytes(body)
            return rows
        except urllib.error.HTTPError as e2:
            if e2.code in (429, 503) and attempt < 4:
                ra = e2.headers.get("Retry-After")
                wait = int(ra) if ra and ra.isdigit() else 5 * (attempt + 1)
                print(f"  HTTP {e2.code} — sleep {wait}s"); time.sleep(wait); continue
            raise
    return 0


def main(syms):
    ed = pd.read_parquet(ROOT / "data" / "earnings_dates.parquet")
    ed["dt_et"] = pd.to_datetime(ed["datetime"], utc=True).dt.tz_convert("America/New_York")
    man = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {}
    for sym in syms:
        ev = ed[ed.symbol == sym].sort_values("dt_et")
        ev = ev[(ev.dt_et.dt.strftime("%Y-%m-%d") >= START.get(sym, "2021-04-01")) &
                (ev.dt_et.dt.strftime("%Y-%m-%d") <= "2026-12-16")]
        ex = get_expiries(sym)
        sess = sessions_for(sym)
        n_new = 0
        for _, row in ev.iterrows():
            d = row["dt_et"].strftime("%Y-%m-%d")
            # entry session = report date D (AMC); exit session = next session
            later = [s for s in sess if s > d]
            if not later or d not in sess:
                print(f"{sym} {d}: not a session — skip"); continue
            exit1 = later[0]
            exit2 = later[1] if len(later) > 1 else None
            e_cands = [x for x in ex if x > d]
            if not e_cands:
                continue
            e = e_cands[0]
            dte = (dt.date.fromisoformat(e) - dt.date.fromisoformat(d)).days
            if dte < 1 or dte > 14:
                man.setdefault(f"{sym}|{d}", {"symbol": sym, "date": d, "expiry": e, "dte": dte,
                                              "status": "SKIP_DTE"}); continue
            out = EARN / f"{sym}_{d}_{e}.parquet"
            rec = {"symbol": sym, "date": d, "expiry": e, "dte": dte,
                   "exit1": exit1, "exit2": exit2 if (exit2 and exit2 <= e) else None,
                   "file": str(out.relative_to(ROOT))}
            if not out.exists():
                frm = (dt.date.fromisoformat(d) - dt.timedelta(days=5)).isoformat()
                to = (dt.date.fromisoformat(d) + dt.timedelta(days=4)).isoformat()
                try:
                    used = export_event(sym, d, e, frm, to, out)
                except Exception as err:
                    print(f"{sym} {d} {e}: ERR {type(err).__name__} {str(err)[:160]}")
                    time.sleep(2); continue
                n_new += 1
                rec["rows"] = used
                print(f"{sym} {d} exp {e} dte {dte} rows {used}")
                if n_new % 8 == 0:
                    u = usage(); left = u["rows"]["per_day"] - u["rows"]["used_today"]
                    print(f"   [budget] used {u['rows']['used_today']:,} left {left:,}")
                    if left < BUDGET_FLOOR:
                        print("   budget floor reached — stopping"); MANIFEST.write_text(json.dumps(man, indent=1)); return 3
                time.sleep(0.4)
            rec["status"] = "ok"
            man[f"{sym}|{d}"] = rec
        print(f"{sym}: done, new files {n_new}")
        MANIFEST.write_text(json.dumps(man, indent=1))
    u = usage(); print(f"budget used {u['rows']['used_today']:,} / {u['rows']['per_day']:,}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:] or NAMES))
