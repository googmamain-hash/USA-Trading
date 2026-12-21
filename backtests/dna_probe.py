#!/usr/bin/env python3
"""First DNA pass on the collected tranche. Writes docs/DNA_FIRST_LOOK.md.

All numbers come from files in data/. No fills are assumed, no trades are simulated.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"
OUT = ROOT / "docs" / "DNA_FIRST_LOOK.md"

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
opt = pd.read_parquet(DATA / "spy_option_tape.parquet")

spy = daily[daily.symbol == "SPY"].sort_values("date").copy()
spy["ret"] = spy["close"].pct_change()
spy["gap"] = spy["open"] / spy["close"].shift(1) - 1
spy["intraday"] = spy["close"] / spy["open"] - 1
vix = daily[daily.symbol == "VIX"].set_index("date")["close"]
spy["vix"] = spy["date"].map(vix)
spy["bucket"] = pd.cut(spy["vix"], [-1, 15, 20, 25, 100],
                       labels=["<15", "15-20", "20-25", ">25"])

lines = ["# DNA first look — SPY + SPY options (exploratory)", ""]
lines.append(f"Underlying: {len(spy)} sessions {spy.date.min()} → {spy.date.max()}. "
             f"Option tape: {len(opt)} real bars, {opt.date.min()} → {opt.date.max()}, "
             f"{opt.instrument_id.nunique()} contracts, intervals {sorted(opt.interval.unique())}.")
lines.append("")
lines.append("## 1. Daily move and gap by VIX bucket")
g = spy.dropna(subset=["bucket", "ret"])
t = g.groupby("bucket", observed=True).agg(
    n=("ret", "size"), mean_abs_ret=("ret", lambda x: x.abs().mean()),
    mean_abs_gap=("gap", lambda x: x.abs().mean()),
    gap_share=("ret", lambda x: np.nan),
)
for b, r in t.iterrows():
    sub = g[g.bucket == b]
    t.loc[b, "gap_share"] = (sub.gap.abs().sum() /
                             (sub.gap.abs().sum() + sub.intraday.abs().sum()))
t = t.reset_index()
lines.append("| VIX | n | mean abs ret | mean abs gap | gap share of path |")
lines.append("|---|---:|---:|---:|---:|")
for _, r in t.iterrows():
    lines.append(f"| {r['bucket']} | {int(r['n'])} | {r.mean_abs_ret*100:.2f}% | "
                 f"{r.mean_abs_gap*100:.2f}% | {r.gap_share*100:.1f}% |")
lines.append("")

lines.append("## 2. Weekday effect (SPY daily returns)")
d = spy.dropna(subset=["ret"]).copy()
d["dow"] = pd.to_datetime(d["date"]).dt.day_name()
w = d.groupby("dow").agg(n=("ret", "size"), mean=("ret", "mean"),
                         mean_abs=("ret", lambda x: x.abs().mean()))
order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
lines.append("| day | n | mean ret | mean abs ret |")
lines.append("|---|---:|---:|---:|")
for day in order:
    if day in w.index:
        r = w.loc[day]
        lines.append(f"| {day} | {int(r.n)} | {r['mean']*100:+.3f}% | {r.mean_abs*100:.3f}% |")
lines.append("")

lines.append("## 3. Option tape composition")
comp = opt.groupby(["expiry", "interval"]).agg(
    bars=("close", "size"), sessions=("date", "nunique"),
    first=("date", "min"), last=("date", "max"))
lines.append("| expiry | interval | bars | sessions | first | last |")
lines.append("|---|---|---:|---:|---|---|")
for (e, i), r in comp.iterrows():
    lines.append(f"| {e} | {i} | {r.bars} | {r.sessions} | {r['first']} | {r['last']} |")
lines.append("")

lines.append("## 4. ATM straddle premium by DTE bucket")
opt_s = opt.sort_values("ts_utc")
spy_close = spy.set_index("date")["close"]
pair_rows = []
for (exp, day), grp in opt_s.groupby(["expiry", "date"]):
    calls = grp[grp.type == "call"].groupby("strike")["close"].first()
    puts = grp[grp.type == "put"].groupby("strike")["close"].first()
    common = sorted(set(calls.index) & set(puts.index))
    if not common:
        continue
    s = spy_close.get(day, np.nan)
    k = min(common, key=lambda x: abs(x - s)) if np.isfinite(s) else common[len(common)//2]
    dte = (pd.Timestamp(exp) - pd.Timestamp(day)).days
    pair_rows.append({"expiry": exp, "date": day, "dte": dte, "strike": k,
                      "premium": float(calls[k] + puts[k])})
p = pd.DataFrame(pair_rows)
if not p.empty:
    p["bucket"] = pd.cut(p.dte, [-1, 3, 7, 14, 30, 100], labels=["0-3", "4-7", "8-14", "15-30", ">30"])
    s = p.groupby("bucket", observed=True).agg(n=("premium", "size"), mean=("premium", "mean"),
                                                median=("premium", "median"))
    lines.append("| DTE | n | mean ATM straddle | median |")
    lines.append("|---|---:|---:|---:|")
    for b, r in s.iterrows():
        lines.append(f"| {b} | {int(r.n)} | ${r['mean']:.2f} | ${r['median']:.2f} |")
    lines.append("")
    lines.append(f"Straddle observations: {len(p)}; mean premium ${p.premium.mean():.2f}.")
else:
    lines.append("No paired call/put strikes found.")
lines.append("")
lines.append("## Verdict")
lines.append("Exploratory only. Tranche is 3 expiries × 5 strikes, mixed granularity "
             "(5/10-minute/hourly), no bid/ask, no OI, no Greeks. Do not promote any "
             "strategy from these numbers; use them to choose which DNA questions to test next.")

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
print(f"wrote {OUT} ({len(lines)} lines)")
print("\n".join(lines[:14]))
