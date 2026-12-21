#!/usr/bin/env python3
"""ORB-ATR backtest: exact implementation of strategies/orb_atr_spec.md.
SPY 5-min + daily ATR20. One trade/session max. 2R target, range-edge stop,
15:55 time exit. Costs 1.5c/share/side. $500 risk.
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
COMM_SLIP = 0.015
R_MULT = 2.0
TIME_EXIT = "15:55"

import sys

SYM = sys.argv[1] if len(sys.argv) > 1 else "SPY"

spy5 = pd.read_parquet(DATA / f"{SYM.lower()}_5min.parquet")
spy5 = spy5.copy()
spy5["et"] = pd.to_datetime(spy5["ts_utc"]).dt.tz_convert("US/Eastern")
spy5["date"] = spy5["et"].dt.strftime("%Y-%m-%d")
spy5["hm"] = spy5["et"].dt.strftime("%H:%M")
spy5 = spy5[(spy5.hm >= "09:30") & (spy5.hm < "16:00")].sort_values("ts_utc")

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
d = daily[daily.symbol == SYM].set_index("date").sort_index()
d["atr20_pct"] = ((d.high - d.low) / d.close).rolling(20).mean()


def session(g):
    g = g.sort_values("ts_utc").reset_index(drop=True)
    return g


def trade(g, entry_i, direction, stop, label, day, atr_dollar):
    entry = float(g.close.iloc[entry_i]) + direction * COMM_SLIP
    risk = abs(entry - stop)
    if risk <= 0:
        return None
    shares = math.floor(RISK / risk)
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
                "shares": shares, "stop_atr": round(risk / atr_dollar, 2),
                "r": round(pnl / RISK, 3), "pnl": round(pnl, 2)}
    return None


def run():
    rows, skips = [], []
    for day, g in spy5.groupby("date"):
        g = session(g)
        if day not in d.index or not np.isfinite(d.loc[day, "atr20_pct"]):
            skips.append((day, "NO_ATR"))
            continue
        atr_dollar = float(d.loc[day, "atr20_pct"] * d.loc[day, "close"])
        # range bars
        for arm, t0, t1 in [("ORB30", "09:30", "10:00"), ("ORB15", "09:30", "09:45")]:
            rb = g[(g.hm >= t0) & (g.hm < t1)]
            if len(rb) < 2:
                skips.append((day, f"{arm}_NO_RANGE"))
                continue
            hi, lo = float(rb.high.max()), float(rb.low.min())
            if hi - lo < 0.25 * atr_dollar:
                skips.append((day, f"{arm}_SKIP_TIGHT"))
                continue
            cands = g[g.ts_utc > rb.ts_utc.max()].reset_index(drop=True)
            t = None
            for i, r in cands.iterrows():
                if r.close > hi:
                    t = trade(pd.concat([rb, cands]).reset_index(drop=True),
                              len(rb) + i, 1, lo, f"{arm}_BREAK", day, atr_dollar)
                    break
                if r.close < lo:
                    t = trade(pd.concat([rb, cands]).reset_index(drop=True),
                              len(rb) + i, -1, hi, f"{arm}_BREAK", day, atr_dollar)
                    break
            if t:
                rows.append(t)
            else:
                skips.append((day, f"{arm}_BREAK_NO_ENTRY"))
            # HOLD: same entry, time exit
            t = None
            for i, r in cands.iterrows():
                if r.close > hi or r.close < lo:
                    dd = 1 if r.close > hi else -1
                    gg = pd.concat([rb, cands]).reset_index(drop=True)
                    entry = float(gg.close.iloc[len(rb) + i]) + dd * COMM_SLIP
                    risk = abs(entry - (lo if dd == 1 else hi))
                    shares = math.floor(RISK / risk) if risk > 0 else 0
                    if shares < 1:
                        break
                    ex = float(gg.close.iloc[-1]) - dd * COMM_SLIP
                    pnl = dd * (ex - entry) * shares
                    t = {"date": day, "arm": f"{arm}_HOLD",
                         "dir": "L" if dd == 1 else "S",
                         "entry": round(entry, 2), "exit": round(ex, 2), "reason": "TIME",
                         "shares": shares, "stop_atr": round(risk / atr_dollar, 2),
                         "r": round(pnl / RISK, 3), "pnl": round(pnl, 2)}
                    break
            if t:
                rows.append(t)
        # FADE on the 30-min range
        rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
        if len(rb) >= 2:
            hi, lo = float(rb.high.max()), float(rb.low.min())
            if hi - lo >= 0.25 * atr_dollar:
                cands = g[g.ts_utc > rb.ts_utc.max()].reset_index(drop=True)
                for i, r in cands.iterrows():
                    if r.close > hi:
                        stop = float(cands.high.iloc[: i + 1].max()) + 0.15 * atr_dollar
                        t = trade(pd.concat([rb, cands]).reset_index(drop=True),
                                  len(rb) + i, -1, stop, "ORB30_FADE", day, atr_dollar)
                        if t:
                            rows.append(t)
                        break
                    if r.close < lo:
                        stop = float(cands.low.iloc[: i + 1].min()) - 0.15 * atr_dollar
                        t = trade(pd.concat([rb, cands]).reset_index(drop=True),
                                  len(rb) + i, 1, stop, "ORB30_FADE", day, atr_dollar)
                        if t:
                            rows.append(t)
                        break
    res = pd.DataFrame(rows)
    res.to_csv(OUT / f"orb_atr_trades_{SYM.lower()}.csv", index=False)
    print(f"[{SYM}] sessions: {spy5.date.nunique()}, trades: {len(res)}")
    from collections import Counter
    print("skips:", dict(Counter(s for _, s in skips)))
    for arm in sorted(res.arm.unique()):
        sub = res[res.arm == arm]
        r = sub.r.to_numpy(dtype=float)
        curve = np.cumsum(r)
        dd = float(np.min(curve - np.maximum.accumulate(curve)))
        wins, losses = r[r > 0], r[r < 0]
        pf = float(wins.sum() / abs(losses.sum())) if len(losses) else float("inf")
        ddss = sorted(sub.date.unique())
        mid = ddss[len(ddss) // 2]
        print(f"{arm}: n={len(sub)} win%={100*(r>0).mean():.1f} avgR={r.mean():+.3f} "
              f"totalR={r.sum():+.2f} PF={pf:.2f} maxDD={dd:.2f}R pnl=${sub.pnl.sum():+.0f} "
              f"med_stop_ATR={sub.stop_atr.median():.2f}")
        print(f"   reasons: {sub.reason.value_counts().to_dict()}")
        print(f"   H1: {sub[sub.date<=mid].r.sum():+.2f}R  H2: {sub[sub.date>mid].r.sum():+.2f}R")
    sess = sorted(set(spy5.date.unique()) & set(d.index))
    bh = d.loc[sess]["close"]
    print(f"[{SYM}] buy-hold over window ({sess[0]}->{sess[-1]}): {(bh.iloc[-1]/bh.iloc[0]-1)*100:+.2f}%")


if __name__ == "__main__":
    run()
