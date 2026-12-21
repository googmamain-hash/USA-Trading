#!/usr/bin/env python3
"""Earnings dates + EPS surprises for the 10 US names (yfinance, free).
Writes data/earnings_dates.parquet with columns: symbol, datetime(ET), eps_est, eps_rep,
surprise_pct. Note: yfinance history is limited (~25 events/ticker ≈ 6 years).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

try:
    import yfinance as yf
except Exception as e:  # pragma: no cover
    print("yfinance missing:", e); sys.exit(1)

DATA = Path(__file__).resolve().parent
NAMES = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]

rows = []
for s in NAMES:
    try:
        d = yf.Ticker(s).get_earnings_dates(limit=30)
        if d is None or d.empty:
            print(f"{s}: no earnings dates"); continue
        d = d.reset_index()
        d.columns = [str(c) for c in d.columns]
        dtcol = d.columns[0]
        for _, r in d.iterrows():
            rows.append({"symbol": s, "datetime": pd.Timestamp(r[dtcol]).isoformat(),
                         "eps_est": r.get("EPS Estimate"), "eps_rep": r.get("Reported EPS"),
                         "surprise_pct": r.get("Surprise(%)")})
        print(f"{s}: {len(d)} events ({str(d[dtcol].min())[:10]} -> {str(d[dtcol].max())[:10]})")
    except Exception as e:
        print(f"{s}: ERR {type(e).__name__} {str(e)[:120]}")
df = pd.DataFrame(rows).dropna(subset=["datetime"])
df.to_parquet(DATA / "earnings_dates.parquet", index=False)
print(f"earnings_dates.parquet: {len(df)} rows, {df.symbol.nunique()} symbols")
