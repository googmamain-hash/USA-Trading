#!/usr/bin/env python3
"""SPY event-crush backtest: exact implementation of strategies/spy_event_spec.md.
EVENTS: CPI 2026-10-14/11-10/12-10, FOMC 2026-10-28/12-09 (decision day).
Entry prior close, exits k=1/k=2 closes. Placebo: T-5 sessions.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"

RISK = 500.0
SLIP_LEG = 0.10
FEE_STRADDLE = 2 * (1.72 + 0.72)
FEE_CONDOR = 4 * (1.72 + 0.72)
WING_STEPS = 2

EVENTS = [
    ("CPI", "2026-10-14", "2026-10-13"),
    ("CPI", "2026-11-10", "2026-11-09"),
    ("CPI", "2026-12-10", "2026-12-09"),
    ("FOMC", "2026-10-28", "2026-10-27"),
    ("FOMC", "2026-12-09", "2026-12-08"),
]

tape = pd.read_parquet(DATA / "spy_option_tape.parquet")
daily = pd.read_parquet(DATA / "underlying_daily.parquet")
spy = daily[daily.symbol == "SPY"].set_index("date")["close"]
SESSIONS = sorted(spy.index.tolist())


def dte_bucket(d: int) -> str:
    for lo, hi, label in [(0, 3, "0-3"), (4, 7, "4-7"), (8, 14, "8-14"),
                          (15, 30, "15-30"), (31, 10000, ">30")]:
        if lo <= d <= hi:
            return label
    return ">30"


def px_at(g, strike, typ, day):
    sub = g[(g.strike == strike) & (g.type == typ) & (g.date == day)].sort_values("ts_utc")
    return None if sub.empty else float(sub.iloc[-1]["close"])


def shift_session(day: str, n: int) -> str | None:
    try:
        i = SESSIONS.index(day)
    except ValueError:
        return None
    j = i + n
    return SESSIONS[j] if 0 <= j < len(SESSIONS) else None


def run_pair(exp, entry_day, exit_day, kind, arm_winged: bool, tag: str):
    g = tape[tape.expiry == exp]
    s0 = spy.get(entry_day, np.nan)
    if not np.isfinite(s0) or exit_day is None:
        return []
    strikes = sorted(set(g[g.type == "call"].strike) & set(g[g.type == "put"].strike))
    k = min(strikes, key=lambda x: abs(x - s0))
    i = strikes.index(k)
    out = []
    dte = (pd.Timestamp(exp) - pd.Timestamp(entry_day)).days
    bkt = dte_bucket(dte)
    legs, ok = {}, True
    for kk, tt in [(k, "call"), (k, "put")]:
        for day, t in [(entry_day, "in"), (exit_day, "out")]:
            v = px_at(g, kk, tt, day)
            if v is None:
                ok = False
            else:
                legs[(kk, tt, t)] = v
    if not ok:
        return [{"date": entry_day, "event": tag, "expiry": exp, "kind": kind,
                 "status": "NO_PX", "dte": dte, "bkt": bkt}]
    credit = legs[(k, "call", "in")] + legs[(k, "put", "in")] - 2 * SLIP_LEG
    debit_out = legs[(k, "call", "out")] + legs[(k, "put", "out")] + 2 * SLIP_LEG
    arm = "WINGED" if arm_winged else "NAKED"
    if arm_winged:
        if not (0 <= i - WING_STEPS and i + WING_STEPS < len(strikes)):
            return [{"date": entry_day, "event": tag, "expiry": exp, "kind": kind,
                     "status": "NO_GRID", "dte": dte, "bkt": bkt, "arm": arm}]
        w, okw = {}, True
        for kk, tt in [(strikes[i + WING_STEPS], "call"), (strikes[i - WING_STEPS], "put")]:
            for day, t in [(entry_day, "in"), (exit_day, "out")]:
                v = px_at(g, kk, tt, day)
                if v is None:
                    okw = False
                else:
                    w[(kk, tt, t)] = v
        if not okw:
            return [{"date": entry_day, "event": tag, "expiry": exp, "kind": kind,
                     "status": "NO_PX", "dte": dte, "bkt": bkt, "arm": arm}]
        width_ps = strikes[i + WING_STEPS] - k
        net_in = credit - (w[(strikes[i + WING_STEPS], "call", "in")] + w[(strikes[i - WING_STEPS], "put", "in")] + 2 * SLIP_LEG)
        net_out = debit_out - (w[(strikes[i + WING_STEPS], "call", "out")] + w[(strikes[i - WING_STEPS], "put", "out")] - 2 * SLIP_LEG)
        max_loss_ps = width_ps - net_in
        n = math.floor(RISK / (max_loss_ps * 100)) if max_loss_ps > 0 else 0
        if n < 1:
            return [{"date": entry_day, "event": tag, "expiry": exp, "kind": kind,
                     "status": "NO_SIZE", "dte": dte, "bkt": bkt, "arm": arm}]
        pnl = (net_in - net_out) * 100 * n - FEE_CONDOR * n
        return [{"date": entry_day, "event": tag, "expiry": exp, "kind": kind, "status": "TRADED",
                 "arm": arm, "strike": k, "dte": dte, "bkt": bkt, "n": n,
                 "credit": round(net_in, 2), "exit_px": round(net_out, 2),
                 "pnl": round(pnl, 2), "r": round(pnl / RISK, 3)}]
    pnl = (credit - debit_out) * 100 - FEE_STRADDLE
    return [{"date": entry_day, "event": tag, "expiry": exp, "kind": kind, "status": "TRADED",
             "arm": arm, "strike": k, "dte": dte, "bkt": bkt,
             "credit": round(credit, 2), "exit_px": round(debit_out, 2), "pnl": round(pnl, 2)}]


rows = []
for ev, day, entry in EVENTS:
    k1 = day
    k2 = shift_session(day, 1)
    pla_in = shift_session(entry, -5)
    pla_out = shift_session(entry, -4)
    for exp in sorted(tape.expiry.unique()):
        rows += run_pair(exp, entry, k1, "event", False, f"{ev} {day} K1")
        rows += run_pair(exp, entry, k1, "event", True, f"{ev} {day} K1")
        if k2:
            rows += run_pair(exp, entry, k2, "event", False, f"{ev} {day} K2")
        if pla_in and pla_out:
            rows += run_pair(exp, pla_in, pla_out, "placebo", False, f"{ev} {day} PLAC")
res = pd.DataFrame(rows)
res.to_csv(OUT / "spy_event_trades.csv", index=False)

for kind, arm in [("event", "NAKED"), ("event", "WINGED"), ("placebo", "NAKED")]:
    sub = res[(res.kind == kind) & (res.arm.fillna("") == arm) & (res.status == "TRADED")]
    tag = f"{kind}/{arm}"
    if sub.empty:
        print(f"{tag}: NO TRADES",
              res[(res.kind == kind)].status.value_counts().to_dict())
        continue
    print(f"{tag}: n={len(sub)} pnl=${sub.pnl.sum():+.0f} mean=${sub.pnl.mean():+.0f} "
          f"win%={100*(sub.pnl>0).mean():.0f}")
    if "r" in sub and sub.r.notna().any():
        r = sub.r.dropna().to_numpy(dtype=float)
        print(f"   totalR={r.sum():+.2f} PF={(r[r>0].sum()/abs(r[r<0].sum())) if (r<0).any() else float('inf'):.2f}")
    by = sub.groupby("bkt").agg(n=("pnl", "size"), pnl=("pnl", "sum"), win=("pnl", lambda x: (x > 0).mean()))
    print("   by DTE:", {k: f"n={int(v['n'])} ${v['pnl']:+.0f} {v['win']*100:.0f}%" for k, v in by.iterrows()})
    print("   by event:", sub.groupby("event").agg(n=("pnl", "size"), pnl=("pnl", "sum")).to_dict())
