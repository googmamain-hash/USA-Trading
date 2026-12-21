#!/usr/bin/env python3
"""Portfolio-level risk of the LAST30 book (the missing analysis: we only ever measured
per-trade stats). Equal unit notional per signal, 11 names, 2017-2026.
Outputs: nights/signals distribution, nightly P&L stats, max drawdown of the unit curve,
worst nights, market-beta check (corr with SPY same-night return), broad-dip nights.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    d = pd.read_parquet(ROOT / "data" / "last30_12names.parquet")
    d["net"] = np.where(d.r30 < 0, d.gap - COST, np.nan)
    t = d.dropna(subset=["net"]).copy()
    t["net"] = t.net * 100

    # SPY same-night returns for beta
    spy = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].set_index("date")["close"]
    spyr = spy.shift(-1) / spy - 1
    t["spy_net"] = t.date.map(spyr) * 100

    # nightly aggregation (signals share the same night = same next-open date)
    t["night"] = t.next_date if "next_date" in t else t.date
    nights = t.groupby("night").agg(n=("symbol", "count"), pnl=("net", "sum"),
                                    spy=("spy_net", "mean")).dropna(subset=["pnl"])
    eq = nights.pnl.cumsum()
    dd = eq - eq.cummax()

    print(f"signals {len(t)} over {len(nights)} nights | signals/night mean {nights.n.mean():.2f} max {int(nights.n.max())}")
    print(f"nightly unit-P&L: mean {nights.pnl.mean():+.3f}%  std {nights.pnl.std():.3f}%  "
          f"min {nights.pnl.min():+.2f}%  max {nights.pnl.max():+.2f}%")
    print(f"win nights {100*(nights.pnl>0).mean():.0f}%  | total {eq.iloc[-1]:+.1f} unit-%")
    print(f"MAX DRAWDOWN (unit curve): {dd.min():+.2f} unit-%  at {dd.idxmin()}")
    q = nights.pnl.quantile([0.01, 0.05, 0.5]).round(3)
    print(f"nightly quantiles 1% {q[0.01]:+.2f}%  5% {q[0.05]:+.2f}%  median {q[0.5]:+.2f}%")
    worst = nights.nsmallest(8, "pnl")
    print("worst nights:"); print(worst.round(3).to_string())
    print(f"corr(nightly pnl, SPY same-night) = {nights.pnl.corr(nights.spy):+.3f}")
    # broad-dip nights (>=5 names)
    for k in (1, 3, 5):
        s = nights[nights.n >= k]
        print(f"  nights with >={k} signals: n={len(s)} mean {s.pnl.mean():+.3f}% win {100*(s.pnl>0).mean():.0f}% "
              f"worst {s.pnl.min():+.2f}%")
    # year table
    nights["year"] = nights.index.str[:4]
    yr = nights.groupby("year").pnl.agg(["count", "sum", "mean"]).round(2)
    print(yr.to_string())
    # sizing illustration: if each night risks R% of equity sized by n, what's max DD?
    # simple: fixed unit per signal; DD in unit-% -> convert to % of equity if unit = 1% of equity
    print(f"\nif 1 unit = 1% of equity: max DD = {dd.min():.2f}% ; if 1 unit = 0.25%: {dd.min()/4:.2f}%")
    L = ["# LAST30 portfolio risk (unit notional per signal, 11 names, 2017-2026)", "",
         f"signals {len(t)} / {len(nights)} nights; signals/night mean {nights.n.mean():.2f} max {int(nights.n.max())}",
         f"nightly mean {nights.pnl.mean():+.3f}% std {nights.pnl.std():.3f}% win-nights {100*(nights.pnl>0).mean():.0f}%",
         f"**max drawdown {dd.min():+.2f} unit-%** (worst night {nights.pnl.min():+.2f}% on {nights.pnl.idxmin()})",
         f"1% quantile {q[0.01]:+.2f}%, 5% {q[0.05]:+.2f}%; corr vs SPY same-night {nights.pnl.corr(nights.spy):+.3f}", "",
         "| year | nights | sum unit-% | mean |", "|---|---:|---:|---:|"]
    for y, r in yr.iterrows():
        L.append(f"| {y} | {int(r['count'])} | {r['sum']:+.1f} | {r['mean']:+.3f} |")
    L += ["", "## worst 8 nights", "", "| night | n | pnl% |", "|---|---:|---:|"]
    for n_, r in worst.iterrows():
        L.append(f"| {n_} | {int(r['n'])} | {r['pnl']:+.2f} |")
    (OUT / "last30_portfolio_risk.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "last30_portfolio_risk.md")


if __name__ == "__main__":
    main()
