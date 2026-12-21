#!/usr/bin/env python3
"""Daily OHLC for the S&P 100 universe via yfinance -> data/sp100_daily.parquet (symbol,date,open,close)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
uni = json.loads((HERE / "edgar" / "sp100_universe.json").read_text())
tickers = list(uni)
frames = []
for i in range(0, len(tickers), 20):
    batch = tickers[i:i + 20]
    d = yf.download(batch, period="max", interval="1d", group_by="ticker", auto_adjust=False,
                    progress=False, threads=True)
    for t in batch:
        try:
            x = d[t].dropna().reset_index()
            x["symbol"] = t
            x = x.rename(columns={"Date": "date", "Open": "open", "Close": "close"})
            x["date"] = pd.to_datetime(x["date"]).dt.strftime("%Y-%m-%d")
            frames.append(x[["symbol", "date", "open", "close"]])
        except Exception as e:  # noqa: BLE001
            print("miss", t, repr(e)[:120], flush=True)
    print("batch", i, "done", flush=True)
df = pd.concat(frames, ignore_index=True)
df.to_parquet(ROOT / "data" / "sp100_daily.parquet", index=False)
print(df.shape, df.symbol.nunique(), df.date.min(), df.date.max(), flush=True)
