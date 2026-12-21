#!/usr/bin/env python3
"""PEAD forward paper log (PAPER ONLY) — frozen spec strategies/pead_us_spec.md.

Runs after the US close (cron 03:00 IST Tue–Sat), 10 stocks:
  1. daily bars via yfinance (60d)
  2. find recent earnings events (earnings_dates.parquet); D = first session after an
     after-close release (or on-or-after a before-open release)
  3. reaction R = close(D)/close(D−1) − 1; if R > 0 → paper long at open(D+1), exit at close(D+10)
  4. OPEN / CLOSE to Discord + ledger logs/pead_trades.jsonl; state jobs/pead_state.json
"""
from __future__ import annotations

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

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")
_sys.path.insert(0, str(HERE / "jobs"))
_sys.path.insert(0, str(HERE))

STATE = HERE / "jobs" / "pead_state.json"
LEDGER = HERE / "logs" / "pead_trades.jsonl"
SYMS = ["AAPL", "AMD", "AMZN", "AVGO", "GOOGL", "META", "MSFT", "MU", "NVDA", "TSLA"]
COST = 0.0002
HOLD = 10
LOOKBACK_SESSIONS = 15      # only trade events whose D is within the last 15 sessions


def notify(text: str) -> None:
    try:
        from discord_send import post
        post(text)
    except Exception as err:
        print("discord ERR", repr(err)[:120])


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"seen": [], "to_enter": [], "open": [], "done": []}


def save_state(st):
    st["seen"] = st["seen"][-2000:]
    st["done"] = st["done"][-200:]
    STATE.write_text(json.dumps(st, indent=1))


def append(rec):
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + chr(10))


def bars(sym):
    d = yf.download(sym, period="60d", interval="1d", progress=False, auto_adjust=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = [c[0] for c in d.columns]
    d = d.reset_index()
    d["date"] = pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")
    return d[["date", "Open", "High", "Low", "Close"]].rename(columns=str.lower).dropna()


def main():
    st = load_state()
    seen = set(st["seen"])
    ev = pd.read_parquet(HERE / "data" / "earnings_dates.parquet")
    ev["dt"] = pd.to_datetime(ev.datetime, utc=True).dt.tz_convert("America/New_York")
    ev["edate"] = ev.dt.dt.strftime("%Y-%m-%d")
    ev["hour"] = ev.dt.dt.hour

    for sym in SYMS:
        try:
            b = bars(sym)
        except Exception as err:
            print("bars ERR", sym, repr(err)[:120])
            continue
        if b.empty:
            continue
        dates = b.date.tolist()
        idx = {d: i for i, d in enumerate(dates)}
        last = dates[-1]
        close = b.close.to_numpy(float)
        op = b.open.to_numpy(float)

        # 1) process pending entries (waiting for D+1)
        still = []
        for p in st["to_enter"]:
            if p["symbol"] != sym:
                still.append(p); continue
            if p["D"] in idx and idx[p["D"]] + 1 < len(dates):
                iD = idx[p["D"]]
                entry_date = dates[iD + 1]
                exit_date = dates[iD + HOLD] if iD + HOLD < len(dates) else None
                rec = {**p, "entry_date": entry_date, "entry": round(float(op[iD + 1]), 4),
                       "exit_date": exit_date, "status": "open"}
                st["open"].append(rec)
                append(rec)
                notify("PEAD PAPER OPEN " + sym + " report " + p["edate"] + " D " + p["D"]
                       + " | react " + f"{p['react']*100:+.2f}%" + " | entry next open "
                       + entry_date + " " + str(rec["entry"]) + " | exit +10 sess "
                       + str(exit_date) + " | VERDICT: PAPER LONG (PEAD)")
                print("OPEN", sym, p["D"], "entry", rec["entry"], "exit", exit_date)
            else:
                still.append(p)
        st["to_enter"] = still

        # 2) manage open positions (exit at close of D+10)
        still = []
        for p in st["open"]:
            if p["symbol"] != sym:
                still.append(p); continue
            if p.get("exit_date") is None and p.get("D") in idx and idx[p["D"]] + HOLD < len(dates):
                p["exit_date"] = dates[idx[p["D"]] + HOLD]
            if p.get("exit_date") and p["exit_date"] in idx:
                ex = float(close[idx[p["exit_date"]]])
                pnl = ex / p["entry"] - 1 - COST
                rec = {**p, "exit": round(ex, 4), "pnl_pct": round(pnl * 100, 4), "status": "closed"}
                st["done"].append(rec); append(rec)
                notify("PEAD PAPER CLOSE " + sym + " report " + p["edate"] + " | entry "
                       + str(p["entry"]) + " (" + p["entry_date"] + ") -> exit " + str(rec["exit"])
                       + " (" + p["exit_date"] + ") | P&L " + f"{pnl*100:+.3f}%" + " net (2bp)"
                       + " | VERDICT: PAPER " + ("WIN" if pnl > 0 else "LOSS"))
                print("CLOSE", sym, p["exit_date"], f"{pnl*100:+.3f}%")
            else:
                still.append(p)
        st["open"] = still

        # 3) detect new earnings events (recent D only)
        last_n = len(dates)
        for _, e in ev[ev.symbol == sym].iterrows():
            key = f"{sym}|{e.edate}"
            if key in seen:
                continue
            if e.hour >= 16:
                cand = [x for x in dates if x > e.edate]
            else:
                cand = [x for x in dates if x >= e.edate]
            if not cand:
                continue                      # future event — wait
            D = cand[0]
            iD = idx[D]
            seen.add(key)
            if iD < max(1, last_n - 1 - LOOKBACK_SESSIONS):
                continue                      # old event: mark seen, never trade
            if iD < 1:
                continue
            react = close[iD] / close[iD - 1] - 1
            if react > 0:
                rec = {"symbol": sym, "edate": e.edate, "D": D, "react": round(react, 5),
                       "status": "to_enter"}
                st["to_enter"].append(rec); append(rec)
                print("SIGNAL", sym, e.edate, "D", D, f"react {react*100:+.2f}%")
    st["seen"] = sorted(seen)
    save_state(st)


if __name__ == "__main__":
    main()
