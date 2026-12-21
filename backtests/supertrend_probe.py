#!/usr/bin/env python3
"""Exploratory probe (NOT a frozen strategy spec): Supertrend(10,3) on 5-min
bars, stop-and-reverse, plus FVG fill-rate statistic. Answers the question
'is there anything here' before we write a real spec.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"

NAMES = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA",
         "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
COST_PS = 0.03
ATR_N = 10
MULT = 3.0


def load(sym):
    f = pd.read_parquet(DATA / f"{sym.lower()}_5min.parquet").copy()
    f["et"] = pd.to_datetime(f["ts_utc"]).dt.tz_convert("US/Eastern")
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    f = f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("ts_utc").reset_index(drop=True)
    return f


def supertrend(g, n=ATR_N, mult=MULT):
    h, l, c = g.high.to_numpy(float), g.low.to_numpy(float), g.close.to_numpy(float)
    tr = np.maximum(h - l, np.maximum(np.abs(h - np.roll(c, 1)), np.abs(l - np.roll(c, 1))))
    tr[0] = h[0] - l[0]
    atr = pd.Series(tr).rolling(n, min_periods=n).mean().to_numpy()
    mid = (h + l) / 2.0
    bu, bl = mid + mult * atr, mid - mult * atr
    fu = np.full(len(g), np.nan); fl = np.full(len(g), np.nan)
    trend = np.ones(len(g), dtype=int)
    for i in range(1, len(g)):
        if np.isnan(atr[i]):
            fu[i], fl[i], trend[i] = np.nan, np.nan, trend[i - 1]
            continue
        fu[i] = bu[i] if (np.isnan(fu[i - 1]) or bu[i] < fu[i - 1] or c[i - 1] > fu[i - 1]) else fu[i - 1]
        fl[i] = bl[i] if (np.isnan(fl[i - 1]) or bl[i] > fl[i - 1] or c[i - 1] < fl[i - 1]) else fl[i - 1]
        if c[i] > fu[i]:
            trend[i] = 1
        elif c[i] < fl[i]:
            trend[i] = -1
        else:
            trend[i] = trend[i - 1]
    return pd.DataFrame({"supertrend": np.where(trend == 1, fl, fu), "trend": trend, "atr": atr},
                        index=g.index)


def probe_supertrend(sym):
    g = load(sym)
    st = supertrend(g)
    g["trend"] = st.trend; g["line"] = st.supertrend
    trades = []
    pos = 0; entry = None; r0 = None; ed = None
    for i in range(1, len(g)):
        last_bar = (i == len(g) - 1) or (g.date.iloc[i] != g.date.iloc[i + 1])
        t = int(g.trend.iloc[i])
        if pos != 0 and (t != pos or last_bar):
            ex = float(g.close.iloc[i])
            trades.append({"sym": sym, "date": ed, "dir": pos, "entry": entry, "exit": ex,
                           "r0": r0, "reason": "FLIP" if t != pos else "EOD"})
            pos = 0; entry = None
        if pos == 0 and not last_bar and t != int(g.trend.iloc[i - 1]) and not np.isnan(g.line.iloc[i]):
            pos = t; entry = float(g.close.iloc[i]); ed = g.date.iloc[i]
            r0 = abs(entry - float(g.line.iloc[i])) or float(g.atr.iloc[i])
    rows = []
    for tr in trades:
        r = tr["dir"] * (tr["exit"] - tr["entry"]) / tr["r0"]
        cost_r = COST_PS / tr["r0"]
        rows.append({"sym": sym, "date": tr["date"], "dir": tr["dir"],
                     "r_gross": r, "r": r - cost_r, "r0_bps": tr["r0"] / tr["entry"] * 1e4})
    return rows


def fvg_stats(sym):
    g = load(sym)
    hi, lo = g.high.to_numpy(float), g.low.to_numpy(float)
    filled_10 = filled_20 = tot = 0
    times = []
    n = len(g)
    for i in range(2, n - 1):
        # bullish FVG: low[i] > high[i-2]; bearish: high[i] < low[i-2]
        if lo[i] > hi[i - 2]:
            tot += 1
            zone = hi[i - 2]
            for j in range(i + 1, min(n, i + 21)):
                if lo[j] <= zone:
                    d = j - i
                    times.append(d)
                    if d <= 10: filled_10 += 1
                    filled_20 += 1
                    break
        elif hi[i] < lo[i - 2]:
            tot += 1
            zone = lo[i - 2]
            for j in range(i + 1, min(n, i + 21)):
                if hi[j] >= zone:
                    d = j - i
                    times.append(d)
                    if d <= 10: filled_10 += 1
                    filled_20 += 1
                    break
    return tot, filled_10, filled_20, (np.mean(times) if times else np.nan)


rows = []
fvg_all = []
for s in NAMES:
    rows += probe_supertrend(s)
    fvg_all.append((s, *fvg_stats(s)))

df = pd.DataFrame(rows)
df.to_csv(OUT / "supertrend_probe_trades.csv", index=False)
lines = ["# Exploratory probe — Supertrend(10,3) stop-and-reverse on 5-min (2026-12-16)", "",
         "NOT a frozen spec. Questions: does a standard Supertrend flip system survive costs, and",
         "how often do 3-bar FVGs fill? Costs 3c/share round trip; R = |entry − supertrend line|.", ""]
lines += ["## Supertrend flip trades (49 sessions, 12 symbols)", "",
          "| symbol | n | win% | total R | PF |", "|---|---:|---:|---:|---:|"]
for s in NAMES:
    x = df[df.sym == s]
    r = x.r.to_numpy()
    pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
    lines.append(f"| {s} | {len(x)} | {100*(r>0).mean():.0f}% | {r.sum():+.2f} | {pf:.2f} |")
r = df.r.to_numpy()
pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
mid = sorted(df.date.unique())[len(df.date.unique()) // 2]
lines += ["", f"**Pooled: n={len(df)} trades, win%={100*(r>0).mean():.0f}, totalR={r.sum():+.2f}, "
          f"PF={pf:.2f}, avgR={r.mean():+.3f}; halves {df[df.date<=mid].r.sum():+.1f} / "
          f"{df[df.date>mid].r.sum():+.1f}. Trades/day/symbol={len(df)/12/49:.1f}.**", ""]
lines += ["## FVG fill rate (3-bar fair-value gaps, 5-min, 49 sessions)", "",
          "| symbol | FVGs | filled ≤10 bars | filled ≤20 bars | mean bars to fill |",
          "|---|---:|---:|---:|---:|"]
for s, tot, f10, f20, mt in fvg_all:
    if tot:
        lines.append(f"| {s} | {tot} | {f10/tot*100:.0f}% | {f20/tot*100:.0f}% | {mt:.1f} |")
tot = sum(x[1] for x in fvg_all); f10 = sum(x[2] for x in fvg_all); f20 = sum(x[3] for x in fvg_all)
lines += ["", f"**Pooled FVG: {tot} gaps, filled ≤10 bars {f10/tot*100:.0f}%, ≤20 bars {f20/tot*100:.0f}%.**", ""]
lines += ["## Read",
          "Supertrend flips are frequent and cost-burdened; it is a trailing-stop/timing device (same family as the ORB30",
          "TRAIL exit we tested), not a stand-alone edge on 5-min. FVG fill rates say gaps are usually revisited; that is",
          "a magnet/stat, not a P&L edge on its own — the entry/exit still has to beat costs."]
(OUT / "supertrend_probe.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
print("\n".join(lines))
