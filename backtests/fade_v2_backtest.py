#!/usr/bin/env python3
"""FADE-V2 backtest: exact implementation of strategies/fade_v2_spec.md.
SPY/QQQ 5-min, ATR20 daily, $500 base risk, 1.5c/share/side, 15:55 time exit.
Usage: python backtests/fade_v2_backtest.py [SPY|QQQ]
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
BASE_RISK = 500.0
COMM_SLIP = 0.015
R_MULT = 2.0
TIME_EXIT = "15:55"

f5 = pd.read_parquet(DATA / f"{SYM.lower()}_5min.parquet").copy()
f5["et"] = pd.to_datetime(f5["ts_utc"]).dt.tz_convert("US/Eastern")
f5["date"] = f5["et"].dt.strftime("%Y-%m-%d")
f5["hm"] = f5["et"].dt.strftime("%H:%M")
f5 = f5[(f5.hm >= "09:30") & (f5.hm < "16:00")].sort_values("ts_utc")

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
d = daily[daily.symbol == SYM].set_index("date").sort_index()
d["atr20_pct"] = ((d.high - d.low) / d.close).rolling(20).mean()
d["prev_range_d"] = (d.high - d.low).shift(1)


def trade(g, entry_i, direction, stop, risk_dollars, label, day, target_mult=2.0):
    entry = float(g.close.iloc[entry_i]) + direction * COMM_SLIP
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    shares = math.floor(risk_dollars / risk)
    if shares < 1:
        return None
    target = entry + direction * R_MULT * risk
    for i in range(entry_i + 1, len(g)):
        hi, lo = float(g.high.iloc[i]), float(g.low.iloc[i])
        if direction == 1:
            if lo <= stop:
                ex, reason = stop - COMM_SLIP, "STOP"
            elif hi >= target:
                ex, reason = target - COMM_SLIP, "TARGET"
            elif i == len(g) - 1:
                ex, reason = float(g.close.iloc[i]) - COMM_SLIP, "TIME"
            else:
                continue
        else:
            if hi >= stop:
                ex, reason = stop + COMM_SLIP, "STOP"
            elif lo <= target:
                ex, reason = target + COMM_SLIP, "TARGET"
            elif i == len(g) - 1:
                ex, reason = float(g.close.iloc[i]) + COMM_SLIP, "TIME"
            else:
                continue
        pnl = direction * (ex - entry) * shares
        return {"date": day, "arm": label, "dir": "L" if direction == 1 else "S",
                "entry": round(entry, 2), "stop": round(stop, 2),
                "target": round(target, 2), "exit": round(ex, 2), "reason": reason,
                "shares": shares, "risk_usd": round(risk_dollars, 0),
                "r_base": round(pnl / BASE_RISK, 3), "pnl": round(pnl, 2)}
    return None


def run():
    rows, skips = [], []
    for day, g in f5.groupby("date"):
        g = g.sort_values("ts_utc").reset_index(drop=True)
        if day not in d.index or not np.isfinite(d.loc[day, "atr20_pct"]):
            skips.append((day, "NO_ATR"))
            continue
        atr_dollar = float(d.loc[day, "atr20_pct"] * d.loc[day, "close"])
        prev_r = d.loc[day, "prev_range_d"]
        mult = min(max(float(prev_r) / atr_dollar, 0.5), 1.5) if np.isfinite(prev_r) else 1.0
        rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
        if len(rb) < 2:
            skips.append((day, "NO_RANGE"))
            continue
        hi, lo = float(rb.high.max()), float(rb.low.min())
        rng = hi - lo
        if rng < 0.25 * atr_dollar:
            skips.append((day, "SKIP_TIGHT"))
            continue
        cands = g[g.ts_utc > rb.ts_utc.max()].reset_index(drop=True)
        sig = None
        for i, r in cands.iterrows():
            if r.close > hi or r.close < lo:
                sig = (len(rb) + i, 1 if r.close < lo else -1)
                break
        if sig is None:
            skips.append((day, "NO_BREAK"))
            continue
        ei, fdir = sig
        # FADE2 / FADE2_RS / FADE2_HOLD
        fstop = float(g.close.iloc[ei]) - fdir * rng
        for arm, risk in [("FADE2", BASE_RISK), ("FADE2_RS", BASE_RISK * mult)]:
            t = trade(pd.concat([rb, cands]).reset_index(drop=True), ei, fdir,
                      fstop, risk, arm, day)
            if t:
                t["risk_mult"] = round(risk / BASE_RISK, 2)
                rows.append(t)
        # FADE2_HOLD: time exit only
        gg = pd.concat([rb, cands]).reset_index(drop=True)
        entry = float(gg.close.iloc[ei]) + fdir * COMM_SLIP
        risk = abs(entry - fstop)
        shares = math.floor(BASE_RISK / risk) if risk > 0 else 0
        if shares >= 1:
            ex = float(gg.close.iloc[-1]) - fdir * COMM_SLIP
            pnl = fdir * (ex - entry) * shares
            rows.append({"date": day, "arm": "FADE2_HOLD", "dir": "L" if fdir == 1 else "S",
                         "entry": round(entry, 2), "exit": round(ex, 2), "reason": "TIME",
                         "shares": shares, "risk_usd": BASE_RISK, "risk_mult": 1.0,
                         "r_base": round(pnl / BASE_RISK, 3), "pnl": round(pnl, 2)})
        # ORB30_RS: breakout with scaled risk
        bdir = -fdir
        bstop = lo if bdir == 1 else hi
        t = trade(gg, ei, bdir, bstop, BASE_RISK * mult, "ORB30_RS", day)
        if t:
            t["risk_mult"] = round(mult, 2)
            rows.append(t)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / f"fade_v2_trades_{SYM.lower()}.csv", index=False)
    print(f"[{SYM}] sessions: {f5.date.nunique()}, trades: {len(res)}")
    print("skips:", dict(Counter(s for _, s in skips)))
    for arm in ["FADE2", "FADE2_HOLD", "FADE2_RS", "ORB30_RS"]:
        sub = res[res.arm == arm]
        if sub.empty:
            print(f"{arm}: NO TRADES")
            continue
        r = sub.r_base.to_numpy(dtype=float)
        curve = np.cumsum(r)
        dd = float(np.min(curve - np.maximum.accumulate(curve)))
        wins, losses = r[r > 0], r[r < 0]
        pf = float(wins.sum() / abs(losses.sum())) if len(losses) else float("inf")
        ddss = sorted(sub.date.unique())
        mid = ddss[len(ddss) // 2]
        print(f"{arm}: n={len(sub)} win%={100*(r>0).mean():.1f} avgR={r.mean():+.3f} "
              f"totalR={r.sum():+.2f} PF={pf:.2f} maxDD={dd:.2f}R pnl=${sub.pnl.sum():+.0f}")
        print(f"   reasons: {sub.reason.value_counts().to_dict()}")
        print(f"   H1: {sub[sub.date<=mid].r_base.sum():+.2f}R  H2: {sub[sub.date>mid].r_base.sum():+.2f}R")
    sess = sorted(set(f5.date.unique()) & set(d.index))
    bh = d.loc[sess]["close"]
    print(f"[{SYM}] buy-hold ({sess[0]}->{sess[-1]}): {(bh.iloc[-1]/bh.iloc[0]-1)*100:+.2f}%")


if __name__ == "__main__":
    run()
