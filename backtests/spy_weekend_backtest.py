#!/usr/bin/env python3
"""SPY weekend-decay backtest: exact implementation of strategies/spy_weekend_spec.md.
Fri-last-bar -> Mon-last-bar ATM straddle (naked replica + 10-pt-winged book),
DTE-bucketed; Wed->Thu naked placebo. Close-mark proxy, $0.10/leg slip.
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
FEE_STRADDLE = 2 * (1.72 + 0.72)   # $4.88
FEE_CONDOR = 4 * (1.72 + 0.72)     # $9.76
WING_STEPS = 2

tape = pd.read_parquet(DATA / "spy_option_tape.parquet")
daily = pd.read_parquet(DATA / "underlying_daily.parquet")
spy = daily[daily.symbol == "SPY"].set_index("date")["close"]


def last_bar(g: pd.DataFrame, day: str):
    sub = g[g.date == day].sort_values("ts_utc")
    return sub.iloc[-1] if len(sub) else None


def px_at(g: pd.DataFrame, strike: float, typ: str, day: str, field: str = "close"):
    b = last_bar(g[(g.strike == strike) & (g.type == typ)], day)
    return None if b is None else float(b[field])


def dte_bucket(d: int) -> str:
    for lo, hi, label in [(0, 3, "0-3"), (4, 7, "4-7"), (8, 14, "8-14"),
                          (15, 30, "15-30"), (31, 10000, ">30")]:
        if lo <= d <= hi:
            return label
    return ">30"


def run_pair(exp: str, fri: str, mon: str, kind: str):
    """kind: 'weekend' (Fri->Mon) or 'midweek' (Wed->Thu). Returns row dicts."""
    g = tape[tape.expiry == exp]
    s_fri = spy.get(fri, np.nan)
    if not np.isfinite(s_fri):
        return []
    strikes = sorted(set(g[g.type == "call"].strike) & set(g[g.type == "put"].strike))
    if len(strikes) < 1 + 2 * WING_STEPS:
        return [{"date": fri, "expiry": exp, "kind": kind, "status": "NO_GRID",
                 "dte": (pd.Timestamp(exp) - pd.Timestamp(fri)).days,
                 "bkt": dte_bucket((pd.Timestamp(exp) - pd.Timestamp(fri)).days)}]
    k = min(strikes, key=lambda x: abs(x - s_fri))
    i = strikes.index(k)
    out = []
    dte = (pd.Timestamp(exp) - pd.Timestamp(fri)).days
    bkt = dte_bucket(dte)
    # naked straddle marks
    legs = {}
    ok = True
    for kk, tt in [(k, "call"), (k, "put")]:
        for day, tag in [(fri, "in"), (mon, "out")]:
            v = px_at(g, kk, tt, day)
            if v is None:
                ok = False
            else:
                legs[(kk, tt, tag)] = v
    if not ok:
        return [{"date": fri, "expiry": exp, "kind": kind, "status": "NO_PX", "dte": dte, "bkt": bkt}]
    credit = legs[(k, "call", "in")] + legs[(k, "put", "in")] - 2 * SLIP_LEG
    debit_out = legs[(k, "call", "out")] + legs[(k, "put", "out")] + 2 * SLIP_LEG
    pnl_naked = (credit - debit_out) * 100 - FEE_STRADDLE
    out.append({"date": fri, "expiry": exp, "kind": kind, "status": "TRADED", "arm": "NAKED",
                "strike": k, "dte": dte, "bkt": bkt,
                "credit": round(credit, 2), "exit_px": round(debit_out, 2),
                "pnl": round(pnl_naked, 2)})
    if kind == "weekend" and 0 <= i - WING_STEPS and i + WING_STEPS < len(strikes):
        w = {}
        okw = True
        for kk, tt, side in [(strikes[i - WING_STEPS], "put", "long"),
                             (strikes[i + WING_STEPS], "call", "long")]:
            for day, tag in [(fri, "in"), (mon, "out")]:
                v = px_at(g, kk, tt, day)
                if v is None:
                    okw = False
                else:
                    w[(kk, tt, tag)] = v
        if okw:
            # per-side width in $/share; net credit in $/share
            width_ps = (strikes[i + WING_STEPS] - k)
            net_in = credit - (w[(strikes[i + WING_STEPS], "call", "in")] + w[(strikes[i - WING_STEPS], "put", "in")] + 2 * SLIP_LEG)
            net_out = debit_out - (w[(strikes[i + WING_STEPS], "call", "out")] + w[(strikes[i - WING_STEPS], "put", "out")] - 2 * SLIP_LEG)
            max_loss_ps = width_ps - net_in
            n = math.floor(RISK / (max_loss_ps * 100)) if max_loss_ps > 0 else 0
            if n < 1:
                out.append({"date": fri, "expiry": exp, "kind": kind, "status": "NO_SIZE",
                            "arm": "WINGED", "strike": k, "dte": dte, "bkt": bkt})
            else:
                pnl_w = (net_in - net_out) * 100 * n - FEE_CONDOR * n
                out.append({"date": fri, "expiry": exp, "kind": kind, "status": "TRADED", "arm": "WINGED",
                            "strike": k, "dte": dte, "bkt": bkt, "n": n,
                            "credit": round(net_in, 2), "exit_px": round(net_out, 2),
                            "pnl": round(pnl_w, 2), "r": round(pnl_w / RISK, 3)})
    return out


def pairs_for(weekday_in: int, gap: int):
    """Fridays(4)->Mondays gap=3; Wednesdays(2)->Thursdays gap=1."""
    out = []
    for exp in sorted(tape.expiry.unique()):
        ds = sorted(tape[tape.expiry == exp].date.unique())
        for i in range(len(ds) - 1):
            a, b = pd.Timestamp(ds[i]), pd.Timestamp(ds[i + 1])
            if a.dayofweek == weekday_in and (b - a).days == gap:
                out.append((exp, ds[i], ds[i + 1]))
    return out


rows = []
for exp, fri, mon in pairs_for(4, 3):
    rows += run_pair(exp, fri, mon, "weekend")
for exp, wed, thu in pairs_for(2, 1):
    rows += run_pair(exp, wed, thu, "midweek")
res = pd.DataFrame(rows)
res.to_csv(OUT / "spy_weekend_trades.csv", index=False)

for kind, arm in [("weekend", "NAKED"), ("weekend", "WINGED"), ("midweek", "NAKED")]:
    sub = res[(res.kind == kind) & (res.arm == arm) & (res.status == "TRADED")]
    tag = f"{kind}/{arm}"
    if sub.empty:
        print(f"{tag}: NO TRADES " +
              str(res[(res.kind == kind) & (res.arm.fillna('') == arm)].status.value_counts().to_dict()))
        continue
    print(f"{tag}: n={len(sub)} pnl=${sub.pnl.sum():+.0f} mean=${sub.pnl.mean():+.0f} "
          f"win%={100*(sub.pnl>0).mean():.0f}")
    if "r" in sub and sub.r.notna().any():
        r = sub.r.dropna().to_numpy(dtype=float)
        print(f"   totalR={r.sum():+.2f} PF={(r[r>0].sum()/abs(r[r<0].sum())) if (r<0).any() else float('inf'):.2f}")
    else:
        print(f"   (naked $/straddle book — no R; risk undefined)")
    by = sub.groupby("bkt").agg(n=("pnl", "size"), pnl=("pnl", "sum"),
                                win=("pnl", lambda x: (x > 0).mean()))
    print("   by DTE:", {k: f"n={int(v['n'])} ${v['pnl']:+.0f} {v['win']*100:.0f}%" for k, v in by.iterrows()})
print(f"sessions Friday: {res[res.kind=='weekend'].date.nunique()}, Wed: {res[res.kind=='midweek'].date.nunique()}")
