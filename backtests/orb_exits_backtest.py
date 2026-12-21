#!/usr/bin/env python3
"""ORB-EXITS backtest: exact implementation of strategies/orb_exits_spec.md.
Arms: ORB30_TP1R (1R target), ORB30_TRAIL (breakeven-plus 1R trail, no target).
Usage: python backtests/orb_exits_backtest.py [SPY|QQQ]
"""
from __future__ import annotations

import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"

SYM = sys.argv[1] if len(sys.argv) > 1 else "SPY"
RISK = 500.0
COMM_SLIP = 0.015
TIME_EXIT = "15:55"

f5 = pd.read_parquet(DATA / f"{SYM.lower()}_5min.parquet").copy()
f5["et"] = pd.to_datetime(f5["ts_utc"]).dt.tz_convert("US/Eastern")
f5["date"] = f5["et"].dt.strftime("%Y-%m-%d")
f5["hm"] = f5["et"].dt.strftime("%H:%M")
f5 = f5[(f5.hm >= "09:30") & (f5.hm < "16:00")].sort_values("ts_utc")

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
d = daily[daily.symbol == SYM].set_index("date").sort_index()
d["atr20_pct"] = ((d.high - d.low) / d.close).rolling(20).mean()


def run_arm(g, ei, direction, stop0, risk, day, arm):
    entry = float(g.close.iloc[ei]) + direction * COMM_SLIP
    R = abs(entry - stop0)
    if R <= 0:
        return None
    shares = math.floor(risk / R)
    if shares < 1:
        return None
    stop = stop0
    extreme = entry
    for i in range(ei + 1, len(g)):
        hi, lo = float(g.high.iloc[i]), float(g.low.iloc[i])
        if arm == "TRAIL":
            if direction == 1:
                extreme = max(extreme, hi)
                if (extreme - entry) / R >= 1.0:
                    stop = max(stop, entry, extreme - R)
            else:
                extreme = min(extreme, lo)
                if (entry - extreme) / R >= 1.0:
                    stop = min(stop, entry, extreme + R)
        if direction == 1:
            if lo <= stop:
                ex, reason = stop - COMM_SLIP, "STOP"
            elif arm == "TP1R" and hi >= entry + R:
                ex, reason = entry + R - COMM_SLIP, "TARGET"
            elif i == len(g) - 1:
                ex, reason = float(g.close.iloc[i]) - COMM_SLIP, "TIME"
            else:
                continue
        else:
            if hi >= stop:
                ex, reason = stop + COMM_SLIP, "STOP"
            elif arm == "TP1R" and lo <= entry - R:
                ex, reason = entry - R + COMM_SLIP, "TARGET"
            elif i == len(g) - 1:
                ex, reason = float(g.close.iloc[i]) + COMM_SLIP, "TIME"
            else:
                continue
        pnl = direction * (ex - entry) * shares
        return {"date": day, "arm": f"ORB30_{arm}", "dir": "L" if direction == 1 else "S",
                "entry": round(entry, 2), "stop0": round(stop0, 2),
                "exit": round(ex, 2), "reason": reason, "shares": shares,
                "r": round(pnl / RISK, 3), "pnl": round(pnl, 2),
                "exit_ts": g.hm.iloc[i]}
    return None


def run():
    rows, skips = [], []
    for day, g in f5.groupby("date"):
        g = g.sort_values("ts_utc").reset_index(drop=True)
        if day not in d.index or not np.isfinite(d.loc[day, "atr20_pct"]):
            skips.append((day, "NO_ATR"))
            continue
        atr_dollar = float(d.loc[day, "atr20_pct"] * d.loc[day, "close"])
        rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
        if len(rb) < 2:
            skips.append((day, "NO_RANGE"))
            continue
        hi, lo = float(rb.high.max()), float(rb.low.min())
        if hi - lo < 0.25 * atr_dollar:
            skips.append((day, "SKIP_TIGHT"))
            continue
        cands = g[g.ts_utc > rb.ts_utc.max()].reset_index(drop=True)
        for i, r in cands.iterrows():
            if r.close > hi or r.close < lo:
                dd = 1 if r.close > hi else -1
                gg = pd.concat([rb, cands]).reset_index(drop=True)
                stop0 = lo if dd == 1 else hi
                for arm in ["TP1R", "TRAIL"]:
                    t = run_arm(gg, len(rb) + i, dd, stop0, RISK, day, arm)
                    if t:
                        rows.append(t)
                break
        else:
            skips.append((day, "NO_BREAK"))
    res = pd.DataFrame(rows)
    res.to_csv(OUT / f"orb_exits_trades_{SYM.lower()}.csv", index=False)
    print(f"[{SYM}] sessions: {f5.date.nunique()}, trades: {len(res)}")
    print("skips:", dict(Counter(s for _, s in skips)))
    for arm in ["ORB30_TP1R", "ORB30_TRAIL"]:
        sub = res[res.arm == arm]
        if sub.empty:
            print(f"{arm}: NO TRADES")
            continue
        r = sub.r.to_numpy(dtype=float)
        curve = np.cumsum(r)
        dd = float(np.min(curve - np.maximum.accumulate(curve)))
        wins, losses = r[r > 0], r[r < 0]
        pf = float(wins.sum() / abs(losses.sum())) if len(losses) else float("inf")
        ddss = sorted(sub.date.unique())
        mid = ddss[len(ddss) // 2]
        print(f"{arm}: n={len(sub)} win%={100*(r>0).mean():.1f} avgR={r.mean():+.3f} "
              f"totalR={r.sum():+.2f} PF={pf:.2f} maxDD={dd:.2f}R pnl=${sub.pnl.sum():+.0f}")
        print(f"   reasons: {sub.reason.value_counts().to_dict()}")
        print(f"   H1: {sub[sub.date<=mid].r.sum():+.2f}R  H2: {sub[sub.date>mid].r.sum():+.2f}R")


if __name__ == "__main__":
    run()
