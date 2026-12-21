#!/usr/bin/env python3
"""Overnight drift on 12 years of daily data (2015→2026): same frozen spec,
split by era. Decides whether the 2024-26 result was beta or a standing premium.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"

NAMES = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
COST = 0.0002   # round-trip 2bp of notional (percent cost — $/share on split-adjusted prices distorted early years)

raw = pd.read_parquet(DATA / "underlying_daily_long.parquet")
cl = raw.pivot_table(index="date", columns="symbol", values="close").sort_index()
op = raw.pivot_table(index="date", columns="symbol", values="open").sort_index()

ov = (op.shift(-1) / cl - 1)
intr = (cl / op - 1)
port_ov = (ov[NAMES] - COST).mean(axis=1).dropna()
port_intr = (intr[NAMES] - COST).mean(axis=1).dropna()
spy_ov = (ov["SPY"] - COST).dropna()

idx = port_ov.index
L = ["# Overnight drift — 12 years (2015-01 → 2026-12), 10 stocks equal-weight", "",
     f"n={len(idx)} sessions. Buy close(t), sell open(t+1); cost 2bp round-trip of notional (CORRECTED 2026-12-17: old $0.03/share on split-adjusted prices was a bug). "
     "Spec: strategies/overnight_drift_spec.md (unchanged).", "",
     "## Era split", "",
     "| era | n | mean bps | t | ann % | win% |",
     "|---|---:|---:|---:|---:|---:|"]
eras = [("2015-2019", "2015-01-01", "2019-12-31"), ("2020-2022", "2020-01-01", "2022-12-31"),
        ("2023-2026", "2023-01-01", "2026-12-31")]
for lab, a, b in eras:
    s = port_ov.loc[a:b]
    t = s.mean() / s.std() * np.sqrt(len(s))
    L.append(f"| {lab} | {len(s)} | {s.mean()*1e4:+.2f} | {t:+.2f} | {s.mean()*252*100:+.1f}% | {100*(s>0).mean():.0f}% |")
L.append("")

x = spy_ov.reindex(idx).to_numpy()
y = port_ov.to_numpy()
mask = np.isfinite(x) & np.isfinite(y)
x, y = x[mask], y[mask]
beta = np.cov(y, x)[0, 1] / np.var(x, ddof=1)
alpha = y.mean() - beta * x.mean()
resid = y - (alpha + beta * x)
n = len(y)
se = np.sqrt((resid ** 2).sum() / (n - 2) * (1 / n + x.mean() ** 2 / ((x - x.mean()) ** 2).sum()))
L += ["## Beta check vs SPY overnight (full 12y)", "",
      f"beta {beta:.2f} | alpha {alpha*1e4:+.2f} bps/day | alpha t {alpha/se:+.2f} | R² {1-(resid**2).sum()/((y-y.mean())**2).sum():.2f}", ""]

L += ["## Yearly means (bps/day, t)", "", "| year | mean bps | t |", "|---|---:|---:|"]
for yr in sorted(pd.to_datetime(idx).year.unique()):
    s = port_ov[pd.to_datetime(idx).year == yr]
    if len(s) > 20:
        L.append(f"| {yr} | {s.mean()*1e4:+.2f} | {s.mean()/s.std()*np.sqrt(len(s)):+.2f} |")
L.append("")

full_t = port_ov.mean() / port_ov.std() * np.sqrt(len(port_ov))
L += ["## Verdict",
      f"1. 12y: {port_ov.mean()*1e4:+.2f} bps/day, t {full_t:+.2f}. Era means: "
      + ", ".join(f"{lab} {port_ov.loc[a:b].mean()*1e4:+.1f}" for lab, a, b in eras) + " bps.",
      f"2. Beta to SPY overnight {beta:.2f}, alpha {alpha*1e4:+.2f} bps (t {alpha/se:+.2f}) — "
      + ("alpha survives; the drift is more than market beta." if alpha/se >= 2 else
         "alpha does not survive; overnight drift is levered market beta. NOT a standalone strategy."),
      "3. Costs assumed 3c/share; no borrow/short side (this is a long-only overnight hold). "
      "Capture needs MOC/MOO orders at the US close (02:30 IST) — operational note for paper."]
(OUT / "overnight_drift_long.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
