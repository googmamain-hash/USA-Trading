#!/usr/bin/env python3
"""Fetch earnings dates + EPS estimate/actual for the S&P 500 universe via yfinance
-> data/earnings_sp500.parquet (symbol, datetime ISO, eps_est, eps_rep, surprise_pct).
Resumable: skips symbols already present. ~0.3s spacing to be polite to Yahoo."""
from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "earnings_sp500.parquet"


def main():
    syms = sorted(pd.read_parquet(ROOT / "data" / "sp500_daily.parquet").symbol.unique())
    done = set()
    if OUT.exists():
        old = pd.read_parquet(OUT)
        done = set(old.symbol.unique())
    rows = []
    todo = [s for s in syms if s not in done]
    print("todo", len(todo), "done", len(done), flush=True)
    for i, s in enumerate(todo):
        try:
            t = yf.Ticker(s)
            e = t.get_earnings_dates(limit=60)
            if e is None or e.empty:
                continue
            e = e.reset_index()
            col_dt = e.columns[0]
            for _, r in e.iterrows():
                rows.append({"symbol": s,
                             "datetime": pd.to_datetime(r[col_dt], utc=True).isoformat(),
                             "eps_est": r.get("EPS Estimate"),
                             "eps_rep": r.get("Reported EPS"),
                             "surprise_pct": r.get("Surprise(%)")})
        except Exception as err:  # noqa: BLE001
            print("ERR", s, repr(err)[:120], flush=True)
        if (i + 1) % 50 == 0:
            print("progress", i + 1, "/", len(todo), "rows", len(rows), flush=True)
        time.sleep(0.3)
    if rows:
        new = pd.DataFrame(rows)
        allr = pd.concat([pd.read_parquet(OUT), new], ignore_index=True) if OUT.exists() else new
        allr.to_parquet(OUT, index=False)
        print("rows", len(allr), "->", OUT, flush=True)


if __name__ == "__main__":
    main()
