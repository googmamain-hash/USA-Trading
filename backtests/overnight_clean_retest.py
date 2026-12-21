#!/usr/bin/env python3
"""Clean re-test of the frozen overnight-drift spec (strategies/overnight_drift_spec.md)
after the cost-model fix: drawdown, universe sizes, ETF basket, cost sensitivity.
Diagnostics only — no new arms added to the spec.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"
sys.path.insert(0, str(ROOT / "backtests"))
import explore_lse as ex  # noqa: E402

NAMES10 = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]


def perf(r: pd.Series, cost: float, label: str):
    """r = gross daily return series (already net of cost if cost>0 passed in bp)."""
    r = r.dropna() - cost
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    yrs = len(r) / 252
    cagr = eq.iloc[-1] ** (1 / yrs) - 1 if len(r) else np.nan
    vol = r.std() * np.sqrt(252)
    sharpe = r.mean() / r.std() * np.sqrt(252) if r.std() > 0 else np.nan
    t = r.mean() / r.std() * np.sqrt(len(r))
    return {"label": label, "n": len(r), "mean_bp": r.mean() * 1e4, "t": t,
            "cagr_pct": cagr * 100, "vol_pct": vol * 100, "sharpe": sharpe,
            "maxdd_pct": dd * 100, "win%": 100 * (r > 0).mean()}


def main():
    raw = pd.read_parquet(DATA / "underlying_daily_long.parquet")
    cl = raw.pivot_table(index="date", columns="symbol", values="close").sort_index()
    op = raw.pivot_table(index="date", columns="symbol", values="open").sort_index()
    ov_all = (op.shift(-1) / cl - 1)
    bh_all = cl.pct_change()
    spy_ov = ov_all["SPY"]

    lines = ["# Overnight drift — clean re-test (cost-fixed, 2026-12-17)", "",
             "Frozen spec strategies/overnight_drift_spec.md (unchanged). Cost now 2bp RT of notional. "
             "Diagnostics: drawdown, universe, ETF basket, cost sensitivity.", ""]

    # 1. 10 names vs 5 names (daily-long, 2015-2026)
    sub5 = ["SPY", "AAPL", "MSFT", "NVDA", "TSLA"]
    L = ["## 1. Universe (2015-01 → 2026-12, cost 2bp RT)", "",
         "| book | n | mean bp/day | t | CAGR | vol | Sharpe | maxDD | win% |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for lab, names in [("10 names EW overnight", NAMES10), ("5 names EW overnight", sub5), ("SPY overnight", ["SPY"])]:
        p = perf(ov_all[names].mean(axis=1), 0.0002, lab)
        L.append(f"| {lab} | {p['n']} | {p['mean_bp']:+.2f} | {p['t']:+.2f} | {p['cagr_pct']:+.1f}% | "
                 f"{p['vol_pct']:.1f}% | {p['sharpe']:.2f} | {p['maxdd_pct']:.1f}% | {p['win%']:.0f}% |")
    # buy-hold benchmarks
    for lab, names in [("10 names buy-hold", NAMES10), ("SPY buy-hold", ["SPY"])]:
        p = perf(bh_all[names].mean(axis=1), 0.0, lab)
        L.append(f"| {lab} (full-day) | {p['n']} | {p['mean_bp']:+.2f} | {p['t']:+.2f} | {p['cagr_pct']:+.1f}% | "
                 f"{p['vol_pct']:.1f}% | {p['sharpe']:.2f} | {p['maxdd_pct']:.1f}% | {p['win%']:.0f}% |")
    L.append("")

    # 2. cost sensitivity
    L += ["## 2. Cost sensitivity (10 names EW overnight, 2015-2026)", "",
          "| cost RT | mean bp | t | CAGR | Sharpe |", "|---|---:|---:|---:|---:|"]
    for c in [0, 0.0001, 0.0002, 0.0005]:
        p = perf(ov_all[NAMES10].mean(axis=1), c, f"{c*1e4:.0f}bp")
        L.append(f"| {c*1e4:.0f}bp | {p['mean_bp']:+.2f} | {p['t']:+.2f} | {p['cagr_pct']:+.1f}% | {p['sharpe']:.2f} |")
    L.append("")

    # 3. LSE 5m world: ETF basket (SPY, QQQ) overnight & baseline-long, 2017-2026
    etf = {}
    for sym in ["SPY", "QQQ"]:
        f = ex.load(sym)
        g = f.groupby("date")
        d = pd.DataFrame({"open": g["open"].first(), "close": g["close"].last()})
        d["next_open"] = d["open"].shift(-1)
        d["ov"] = d["next_open"] / d["close"] - 1
        d["bh"] = d["close"].pct_change()
        etf[sym] = d.loc["2017-01-01":"2026-12-16"].dropna(subset=["ov"])
    e = pd.DataFrame({"spy_ov": etf["SPY"]["ov"], "qqq_ov": etf["QQQ"]["ov"]})

    L += ["## 3. ETF basket on LSE 5-min bars (2017-01 → 2026-12, cost 2bp RT)", "",
          "| book | n | mean bp/day | t | CAGR | vol | Sharpe | maxDD | win% |", "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for lab, s in [("SPY overnight", e.spy_ov), ("QQQ overnight", e.qqq_ov),
                   ("SPY+QQQ EW overnight", e.mean(axis=1))]:
        p = perf(s, 0.0002, lab)
        L.append(f"| {lab} | {p['n']} | {p['mean_bp']:+.2f} | {p['t']:+.2f} | {p['cagr_pct']:+.1f}% | "
                 f"{p['vol_pct']:.1f}% | {p['sharpe']:.2f} | {p['maxdd_pct']:.1f}% | {p['win%']:.0f}% |")
    for lab, s in [("SPY buy-hold", etf["SPY"]["bh"].loc[e.index]), ("QQQ buy-hold", etf["QQQ"]["bh"].loc[e.index])]:
        p = perf(s, 0.0, lab)
        L.append(f"| {lab} | {p['n']} | {p['mean_bp']:+.2f} | {p['t']:+.2f} | {p['cagr_pct']:+.1f}% | "
                 f"{p['vol_pct']:.1f}% | {p['sharpe']:.2f} | {p['maxdd_pct']:.1f}% | {p['win%']:.0f}% |")
    L.append("")

    # 4. halves 2015-2020 / 2021-2026 and year table already exist; add halves perf
    L += ["## 4. Halves (10 names, cost 2bp)", "",
          "| period | n | mean bp | t | CAGR | maxDD |", "|---|---:|---:|---:|---:|---:|"]
    o10 = ov_all[NAMES10].mean(axis=1)
    for lab, s in [("2015-2020", o10.loc[:"2020-12-31"]), ("2021-2026", o10.loc["2021-01-01":])]:
        p = perf(s, 0.0002, lab)
        L.append(f"| {lab} | {p['n']} | {p['mean_bp']:+.2f} | {p['t']:+.2f} | {p['cagr_pct']:+.1f}% | {p['maxdd_pct']:.1f}% |")
    L.append("")
    L += ["## 5. Alpha vs SPY overnight (2015-2026, 10 names, 2bp RT)", ""]
    y = (o10 - 0.0002).dropna()
    x = spy_ov.reindex(y.index)
    m = x.notna()
    xx, yy = x[m].to_numpy(), y[m].to_numpy()
    beta = np.cov(yy, xx)[0, 1] / np.var(xx, ddof=1)
    alpha = yy.mean() - beta * xx.mean()
    resid = yy - (alpha + beta * xx)
    n = len(yy)
    se = np.sqrt((resid ** 2).sum() / (n - 2) * (1 / n + xx.mean() ** 2 / ((xx - xx.mean()) ** 2).sum()))
    L.append(f"beta {beta:.2f} | alpha {alpha*1e4:+.2f} bp/day | t {alpha/se:+.2f}")
    L.append("")
    (OUT / "overnight_clean_retest.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
