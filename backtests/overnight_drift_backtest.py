#!/usr/bin/env python3
"""Overnight-drift test — exact implementation of strategies/overnight_drift_spec.md.
10 stocks equal-weight, buy close(t) sell open(t+1), $0.03/share round-trip cost.
Benchmarks: SPY overnight, SPY intraday, 10-name intraday. H1/H2 + per-name + VIX.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"

NAMES = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
COST_PS = 0.03  # round trip per share

raw = pd.read_parquet(DATA / "underlying_daily.parquet")
cl = raw.pivot_table(index="date", columns="symbol", values="close").sort_index()
op = raw.pivot_table(index="date", columns="symbol", values="open").sort_index()
vix = raw[raw.symbol == "VIX"].set_index("date")["close"]
dates = cl.index

ov = (op.shift(-1) / cl - 1)            # close(t) -> open(t+1)
intr = (cl / op - 1)                    # open -> close same session
cost_ov = COST_PS / cl
cost_intr = COST_PS / op

port_ov = (ov[NAMES] - cost_ov[NAMES]).mean(axis=1)
port_intr = (intr[NAMES] - cost_intr[NAMES]).mean(axis=1)
spy_ov = ov["SPY"] - cost_ov["SPY"]
spy_intr = intr["SPY"] - cost_intr["SPY"]

valid = port_ov.dropna().index
port_ov = port_ov.loc[valid]
port_intr = port_intr.loc[valid]
spy_ov = spy_ov.loc[valid]
spy_intr = spy_intr.loc[valid]

mid = valid[len(valid) // 2]


def stats(s: pd.Series) -> dict:
    s = s.dropna()
    t = s.mean() / s.std() * np.sqrt(len(s))
    cum = s.cumsum()
    dd = float((cum - cum.cummax()).min())
    return {"n": len(s), "mean_bps": s.mean() * 1e4, "t": t, "ann_pct": s.mean() * 252 * 100,
            "win": 100 * (s > 0).mean(), "maxdd_bps": dd * 1e4}


def line(label, s):
    x = stats(s)
    h1 = s.loc[:mid]; h2 = s.loc[mid:].iloc[1:]
    return (f"| {label} | {x['n']} | {x['mean_bps']:+.2f} | {x['t']:+.2f} | {x['ann_pct']:+.1f}% | "
            f"{x['win']:.0f}% | {x['maxdd_bps']:.0f} | {h1.mean()*1e4:+.2f} / {h2.mean()*1e4:+.2f} |")


L = ["# Overnight drift — 10 stocks, 594 sessions (2026-12-16)", "",
     f"Window {valid[0]} → {valid[-1]} (n={len(valid)}), split at {mid}. "
     "Equal-weight 10 names; buy close(t), sell open(t+1); $0.03/share round-trip cost.", "",
     "## R1. Portfolio vs benchmarks", "",
     "| book | n | mean bps/day | t | ann % | win% | maxDD bps | H1 / H2 bps |",
     "|---|---:|---:|---:|---:|---:|---:|---|",
     line("10-name OVERNIGHT (the trade)", port_ov),
     line("SPY overnight (beta benchmark)", spy_ov),
     line("10-name INTRADAY (mirror)", port_intr),
     line("SPY intraday", spy_intr), ""]

# excess over SPY overnight after beta
x = spy_ov.loc[valid].to_numpy(); y = port_ov.loc[valid].to_numpy()
beta = np.cov(y, x)[0, 1] / np.var(x, ddof=1)
alpha = y.mean() - beta * x.mean()
resid = y - (alpha + beta * x)
n = len(y)
sxx = ((x - x.mean()) ** 2).sum()
se_alpha = np.sqrt((resid ** 2).sum() / (n - 2) * (1 / n + x.mean() ** 2 / sxx))
t_alpha = alpha / se_alpha
L += ["## R2. Is it just market beta? (regress 10-name overnight on SPY overnight)", "",
      f"beta = {beta:.2f} | alpha = {alpha*1e4:+.2f} bps/day | alpha t = {t_alpha:+.2f} | "
      f"R² = {1 - (resid**2).sum()/((y-y.mean())**2).sum():.2f}",
      ("PASS: alpha survives." if t_alpha >= 2 else
       "FAIL: edge is market beta, not name selection."), ""]

L += ["## R3. Per-name overnight (bps/day, t)", "",
      "| sym | mean bps | t | H1 / H2 |", "|---|---:|---:|---|"]
for s in NAMES:
    v = ov[s].dropna()
    h1 = v.loc[:mid].mean() * 1e4; h2 = v.loc[mid:].mean() * 1e4
    L.append(f"| {s} | {v.mean()*1e4:+.2f} | {v.mean()/v.std()*np.sqrt(len(v)):+.2f} | {h1:+.2f} / {h2:+.2f} |")
L.append("")

# VIX regimes
pv = vix.shift(1)
b = pd.cut(pv.reindex(valid), [-1, 18, 22, 100], labels=["<18", "18-22", ">22"])
L += ["## R4. Prior-VIX buckets (10-name overnight)", "",
      "| VIX | n | mean bps | t |", "|---|---:|---:|---:|"]
for lab in ["<18", "18-22", ">22"]:
    s = port_ov[b == lab]
    if len(s):
        L.append(f"| {lab} | {len(s)} | {s.mean()*1e4:+.2f} | {s.mean()/s.std()*np.sqrt(len(s)):+.2f} |")
L.append("")

h1 = port_ov.loc[:mid]; h2 = port_ov.loc[mid:].iloc[1:]
L += ["## Verdict",
      f"1. Full sample {port_ov.mean()*1e4:+.2f} bps/day (t {port_ov.mean()/port_ov.std()*np.sqrt(len(port_ov)):+.2f}); "
      f"H1 {h1.mean()*1e4:+.2f}, H2 {h2.mean()*1e4:+.2f}.",
      f"2. Beta-adjusted alpha {alpha*1e4:+.2f} bps/day (t {t_alpha:+.2f}) — "
      f"{'survives vs SPY overnight' if t_alpha >= 2 else 'does NOT survive vs SPY overnight; this is market beta'}.",
      "3. Promotion bar (both halves positive, t≥2, alpha≥0) " +
      ("MET." if (h1.mean() > 0 and h2.mean() > 0 and t_alpha >= 2) else "NOT MET."),
      "4. Scope: 594 sessions, one regime-heavy window; no short/borrow costs modelled; "
      "no extended-hours fill check. If rejected, delete — do not re-parameterise."]
(OUT / "overnight_drift_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
print("\nwrote backtests/overnight_drift_report.md")
