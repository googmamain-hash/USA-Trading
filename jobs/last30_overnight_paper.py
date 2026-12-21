#!/usr/bin/env python3
"""LAST30 overnight dip-buy — forward paper log (PAPER ONLY, no orders).

Spec: strategies/last30_overnight_spec.md
Runs after the US close (cron 03:00 IST Tue-Sat). For each of the validated 11 symbols:
  1. fetch the last ~7 days of 1-minute RTH bars from LSE (us_stocks)
  2. settle pending paper trades at the next session's 09:30 open:
        pnl = open / entry_close - 1 - 0.0002 (2bp round-trip cost)
  3. compute R30 = close(15:59) / close(15:29) - 1 on the latest session;
     if R30 < 0 -> new pending paper trade: buy at the 15:59 close, sell next open
State: jobs/last30_state.json ; ledger: logs/last30_trades.jsonl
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


import io
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")          # when run from HERMES_HOME/scripts
sys.path.insert(0, str(HERE / "data"))
sys.path.insert(0, str(HERE / "jobs"))
sys.path.insert(0, str(HERE))

from lse_client import export  # noqa: E402

STATE = HERE / "jobs" / "last30_state.json"
LEDGER = HERE / "logs" / "last30_trades.jsonl"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO"]  # validated 11-name scope (backtests/last30_12names_report)
COST = 0.0002
ET = timezone(timedelta(hours=-5))
IST = timezone(timedelta(hours=5, minutes=30))
MIN0 = 570


def notify(text: str) -> None:
    try:
        from discord_send import post
        post(text)
    except Exception as err:
        print("discord ERR", repr(err)[:120])


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"pending": [], "done": []}


def save_state(st):
    STATE.write_text(json.dumps(st, indent=1))


def fetch(sym, dfrom, dto):
    body, _ = export("us_stocks", sym, "1m", dfrom, dto, fmt="parquet")
    d = pd.read_parquet(io.BytesIO(body))
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= MIN0) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d["idx"] = (d.et.dt.hour * 60 + d.et.dt.minute - MIN0).astype(int)
    return d.sort_values("et").reset_index(drop=True)


def main():
    st = load_state()
    new_signals = []
    now_et = datetime.now(ET)
    dfrom = (now_et - timedelta(days=8)).strftime("%Y-%m-%d")
    dto = now_et.strftime("%Y-%m-%d")
    for sym in SYMS:
        try:
            d = fetch(sym, dfrom, dto)
        except Exception as err:
            print("fetch ERR", sym, repr(err)[:150])
            continue
        if d.empty:
            print(sym, "empty"); continue
        P = d.pivot_table(index="date", columns="idx", values="close", aggfunc="last").reindex(columns=range(390)).ffill(axis=1)
        O = d.groupby("date")["open"].first()
        dates = list(P.index)
        last = dates[-1]

        # settle pending at the next session's 09:30 open
        still = []
        for p in st["pending"]:
            if p["symbol"] != sym:
                still.append(p); continue
            nxt = [x for x in dates if x > p["date"]]
            if not nxt:
                still.append(p); continue
            nd = nxt[0]
            px_open = float(O.loc[nd])
            pnl = px_open / p["entry_close"] - 1 - COST
            rec = {**p, "settle_date": nd, "exit_open": round(px_open, 4),
                   "pnl_pct": round(pnl * 100, 4), "status": "closed"}
            st["done"].append(rec)
            with LEDGER.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + chr(10))
            print(f"SETTLE {sym} {p['date']}->{nd} pnl {pnl*100:+.3f}%")
            notify("LAST30 PAPER CLOSE " + sym + " " + p["date"] + "->" + nd
                   + " | entry " + str(p["entry_close"]) + " -> open " + str(round(px_open, 2))
                   + " | P&L " + f"{pnl*100:+.3f}%" + " net (2bp)")
        st["pending"] = still

        # new signal on the latest session
        r30 = float(P.loc[last, 389] / P.loc[last, 359] - 1.0)
        have = any(p["symbol"] == sym and p["date"] == last for p in st["pending"])
        print(f"{sym} last {last} r30 {r30*100:+.3f}% close {P.loc[last,389]:.2f}")
        if r30 < 0 and not have:
            entry = float(P.loc[last, 389])
            rec = {"symbol": sym, "date": last, "r30": round(r30 * 100, 4),
                   "entry_close": round(entry, 4), "status": "pending",
                   "deep": bool(r30 <= -0.005), "abs_r30": round(abs(r30) * 100, 3)}
            st["pending"].append(rec)
            new_signals.append(rec)
            print(f"OPEN {sym} {last} r30 {r30*100:+.3f}% entry {entry:.2f}")
    # consolidated OPEN alert with sizing guard (portfolio-risk rules)
    if new_signals:
        n = len(new_signals)
        if n >= 8:
            guard, advice = "BROAD NIGHT", "size 0.5x (market-wide dip)"
        elif n == 1:
            guard, advice = "SINGLE NAME", "cap size (concentration)"
        else:
            guard, advice = "NORMAL", "unit size"
        for rec in new_signals:
            rec["n_signals"] = n
            rec["guard"] = guard
            with LEDGER.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + chr(10))
        lines = [f"LAST30 PAPER OPEN {new_signals[0]['date']} | {n} signal(s)"]
        for rec in new_signals:
            lines.append(f"- {rec['symbol']} R30 {rec['r30']:+.3f}% entry {rec['entry_close']}"
                         + (" DEEP" if rec["deep"] else ""))
        lines.append(f"guard: {guard} -> {advice} | exit next 09:30 open")
        lines.append("VERDICT: PAPER LONG (last30 overnight candidate)")
        notify(chr(10).join(lines))
    st["done"] = st["done"][-200:]
    save_state(st)


if __name__ == "__main__":
    main()
