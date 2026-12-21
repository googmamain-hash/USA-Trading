#!/usr/bin/env python3
"""Pull FINRA Reg SHO daily short-sale volume files (free, no key) for our universe
and store as data/finra_shortvol.parquet. Resumable via data/finra_state.json.
URL: https://cdn.finra.org/equity/regsho/daily/CNMSshvolYYYYMMDD.txt (pipe-delimited).
"""
from __future__ import annotations

import io
import json
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "USA-Trading-Research research@example.com"}
OUT = ROOT / "data" / "finra_shortvol.parquet"
STATE = ROOT / "data" / "finra_state.json"
START = date(2019, 1, 2)


def main():
    uni = json.loads((ROOT / "data" / "edgar" / "sp100_universe.json").read_text())
    syms = set(uni) | {"SPY", "QQQ"}
    done = json.loads(STATE.read_text()) if STATE.exists() else {"last": None}
    d = START
    today = date.today()
    rows = []
    files = 0
    while d <= today:
        if done.get("last") and d.isoformat() <= done["last"]:
            d += timedelta(days=1); continue
        url = f"https://cdn.finra.org/equity/regsho/daily/CNMSshvol{d.strftime('%Y%m%d')}.txt"
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=30) as r:
                txt = r.read().decode("utf-8", "ignore")
        except Exception:  # noqa: BLE001  (weekend/holiday = 404, skip)
            d += timedelta(days=1); continue
        files += 1
        df = pd.read_csv(io.StringIO(txt), sep="|")
        df = df[df.Symbol.isin(syms)].copy()
        df["svr"] = df.ShortVolume / df.TotalVolume.replace(0, pd.NA)
        rows.append(df[["Date", "Symbol", "ShortVolume", "TotalVolume", "Market", "svr"]])
        if files % 100 == 0:
            print("files", files, "date", d, "rows", sum(len(x) for x in rows), flush=True)
        d += timedelta(days=1)
        done["last"] = d.isoformat()
    if rows:
        new = pd.concat(rows, ignore_index=True)
        old = pd.read_parquet(OUT) if OUT.exists() else pd.DataFrame()
        allr = pd.concat([old, new], ignore_index=True).drop_duplicates(["Date", "Symbol"])
        allr.to_parquet(OUT, index=False)
        print("rows", len(allr), "->", OUT)
    STATE.write_text(json.dumps(done))
    print("done files", files)


if __name__ == "__main__":
    main()
