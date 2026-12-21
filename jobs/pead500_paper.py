#!/usr/bin/env python3
"""PEAD breadth paper log — 500 names (validated arm: reaction >= +2%, exit +10 sessions,
entry close(D); S&P500 test: +0.223%/10d t3.38, n=7,884, both halves positive).
PAPER ONLY. Runs daily at 05:30 IST (after the 05:05 S&P500 daily update).
  1. settle open paper trades at exit = close(D+10), report excess vs SPY
  2. detect new releases whose D session is complete; reaction = close(D)/close(D-1)-1
  3. reaction >= 2% -> paper LONG at close(D), alert (consolidated, max 10 names)
State: jobs/pead500_state.json ; ledger: logs/pead500_trades.jsonl
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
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

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")
sys.path.insert(0, str(HERE / "data"))
sys.path.insert(0, str(HERE / "jobs"))

STATE = HERE / "jobs" / "pead500_state.json"
LEDGER = HERE / "logs" / "pead500_trades.jsonl"
COST = 0.0002
THRESH = 0.02
HOLD = 10
MAX_ALERT = 10


def notify(text: str) -> None:
    try:
        from discord_send import post
        post(text)
    except Exception as err:  # noqa: BLE001
        print("discord ERR", repr(err)[:120])


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"processed": [], "open": [], "done": []}


def save_state(st):
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def main():
    dry = "--test" in sys.argv
    st = load_state()
    e = pd.read_parquet(HERE / "data" / "earnings_sp500.parquet")
    e["dt"] = pd.to_datetime(e.datetime, utc=True).dt.tz_convert("America/New_York")
    e["edate"] = e.dt.dt.strftime("%Y-%m-%d")
    e["hour"] = e.dt.dt.hour
    d = pd.read_parquet(HERE / "data" / "sp500_daily.parquet").sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = pd.read_parquet(HERE / "data" / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].set_index("date")["close"]

    by = {s: (g.date.tolist(), g.close.to_numpy(float)) for s, g in d.groupby("symbol")}
    proc = set(map(tuple, st["processed"]))

    # first run: forward-only — mark everything already known as processed (no backfill)
    if not STATE.exists():
        today0 = datetime.now().strftime("%Y-%m-%d")
        st["processed"] = [[s_, r] for s_, r in zip(e.symbol, e.edate) if r <= today0]
        proc = set(map(tuple, st["processed"]))
        save_state(st)
        print(f"initialized forward-only: {len(st['processed'])} past releases marked processed")
        if "--test" in sys.argv:
            return

    # 1) settle exits (close(D+HOLD) vs SPY over same window)
    still, closed = [], []
    for pos in st["open"]:
        s = pos["symbol"]
        if s not in by:
            still.append(pos); continue
        dates, cl = by[s]
        i = dates.index(pos["entry_date"]) if pos["entry_date"] in dates else None
        if i is None or i + HOLD >= len(dates):
            still.append(pos); continue
        exd = dates[i + HOLD]; px = float(cl[i + HOLD])
        s0, s1 = spy.get(pos["entry_date"]), spy.get(exd)
        ex = ((px / pos["entry"] - 1) - ((s1 / s0 - 1) if s0 and s1 else 0) - COST) * 100
        rec = {**pos, "exit_date": exd, "exit": round(px, 4), "excess_pct": round(ex, 3), "status": "closed"}
        closed.append(rec)
        with LEDGER.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + chr(10))
        if not dry:
            notify(f"PEAD500 PAPER CLOSE {s} {pos['entry_date']}->{exd} | entry {pos['entry']} -> {px}"
                   f" | excess vs SPY {ex:+.2f}% | VERDICT: {'GREEN' if ex > 0 else 'RED'}")
    st["open"] = still
    st["done"] = (st.get("done", []) + closed)[-300:]

    # 2) new detections
    today = datetime.now().strftime("%Y-%m-%d")
    new = []
    for s, ev in e.groupby("symbol"):
        if s not in by:
            continue
        dates, cl = by[s]
        idx = {x: k for k, x in enumerate(dates)}
        for _, r in ev.iterrows():
            key = (s, r.edate)
            if key in proc or r.edate < "2026-06-01":
                continue
            cand = [x for x in dates if x > r.edate] if r.hour >= 16 else [x for x in dates if x >= r.edate]
            if not cand:
                continue
            D = cand[0]; i = idx[D]
            if i < 1 or D > today:  # need a completed session
                continue
            react = cl[i] / cl[i - 1] - 1
            proc.add(key)
            if react >= THRESH and i + HOLD < len(dates):
                new.append({"symbol": s, "edate": r.edate, "D": D, "react": round(react * 100, 3),
                            "entry_date": D, "entry": round(float(cl[i]), 4),
                            "exit_date": dates[i + HOLD], "status": "open"})
    for pos in new:
        st["open"].append(pos)
        st["processed"] = list(proc)
        with LEDGER.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(pos) + chr(10))
    save_state(st)

    if new:
        new.sort(key=lambda x: -x["react"])
        show = new[:MAX_ALERT]
        lines = [f"PEAD500 PAPER OPEN | {len(new)} reaction>=2% (showing {len(show)})"]
        for pos in show:
            lines.append(f"- **{pos['symbol']}** react {pos['react']:+.2f}% D {pos['D']} -> exit {pos['exit_date']}")
        lines.append(f"VERDICT: PAPER LONG at D close, exit +{HOLD} sessions (validated arm t3.38)")
        if not dry:
            notify("\n".join(lines))
        else:
            print("DRY would post:\n" + "\n".join(lines))
    else:
        print("no new PEAD500 signals", today)


if __name__ == "__main__":
    main()
