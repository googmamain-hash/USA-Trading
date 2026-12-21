#!/usr/bin/env python3
"""S&P 500 daily OHLC via yfinance -> data/sp500_daily.parquet (symbol,date,open,close,high,low,volume).
Free; resumable-ish (rebuilds whole file)."""
from __future__ import annotations

import io
import urllib.request
from pathlib import Path

import os as _os
import sys as _sys
try:
    import pandas  # noqa: F401
except Exception:
    _py = r"C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
    if _os.path.exists(_py):
        import subprocess as _sp
        raise SystemExit(_sp.run([_py, _os.path.abspath(__file__)] + _sys.argv[1:]).returncode)
    raise
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "data").exists() and not (ROOT / "jobs").exists():
    ROOT = Path("C:/USA Trading")


def sp500_tickers():
    html = urllib.request.urlopen(urllib.request.Request(
        "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",
        headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
    t = pd.read_html(io.StringIO(html.decode("utf-8", "ignore")))[0]
    return [str(x).strip().replace(".", "-") for x in t["Symbol"]]


def main():
    tickers = sp500_tickers()
    print("tickers", len(tickers), flush=True)
    frames = []
    for i in range(0, len(tickers), 25):
        batch = tickers[i:i + 25]
        d = yf.download(batch, period="max", interval="1d", group_by="ticker",
                        auto_adjust=False, progress=False, threads=True)
        for t in batch:
            try:
                x = d[t].dropna().reset_index()
                x["symbol"] = t
                x = x.rename(columns={"Date": "date", "Open": "open", "High": "high",
                                      "Low": "low", "Close": "close", "Volume": "volume"})
                x["date"] = pd.to_datetime(x["date"]).dt.strftime("%Y-%m-%d")
                frames.append(x[["symbol", "date", "open", "high", "low", "close", "volume"]])
            except Exception as e:  # noqa: BLE001
                print("miss", t, repr(e)[:100], flush=True)
        print("batch", i, "done", flush=True)
    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(ROOT / "data" / "sp500_daily.parquet", index=False)
    print(df.shape, df.symbol.nunique(), df.date.min(), df.date.max(), flush=True)


if __name__ == "__main__":
    main()
