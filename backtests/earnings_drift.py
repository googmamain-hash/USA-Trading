#!/usr/bin/env python3
"""PEAD (earnings-drift) test — exact implementation of strategies/earnings_drift_spec.md."""
from __future__ import annotations

import numpy as np
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"
COST_PS = 0.03
HOLD = 5

raw = pd.read_parquet(DATA / "underlying_daily_long.parquet")
cl = raw.pivot_table(index="date", columns="symbol", values="close").sort_index()
op = raw.pivot_table(index="date", columns="symbol", values="open").sort_index()
dates = list(cl.index)
pos = {d: i for i, d in enumerate(dates)}

ev = pd.read_parquet(DATA / "earnings_dates.parquet")
ev = ev.dropna(subset=["surprise_pct"]).copy()
ev["dt"] = pd.to_datetime(ev["datetime"], utc=True).dt.tz_convert("US/Eastern")
ev["d"] = ev["dt"].dt.strftime("%Y-%m-%d")
ev["hour"] = ev["dt"].dt.hour

NAMES = sorted(cl.columns.intersection(ev.symbol.unique()))
rows = []
for _, e in ev.iterrows():
    s = e["symbol"]
    if s not in cl.columns:
        continue
    # index of first session on/after report date
    cand = [i for i, d in enumerate(dates) if d >= e["d"]]
    if not cand:
        continue
    i = cand[0]
    if e["hour"] >= 16:  # after close -> next session
        i += 1
    if i + HOLD >= len(dates):
        continue
    rd = dates[i]; xd = dates[i + HOLD]
    p0 = cl[s].iloc[i]; p1 = cl[s].iloc[i + HOLD]
    if not np.isfinite(p0) or not np.isfinite(p1) or p0 <= 0:
        continue
    d = 1 if e["surprise_pct"] > 0 else -1
    ret = d * (p1 / p0 - 1) - COST_PS / p0
    spy0 = cl["SPY"].iloc[i]; spy1 = cl["SPY"].iloc[i + HOLD]
    mkt = d * (spy1 / spy0 - 1) if np.isfinite(spy0) and np.isfinite(spy1) else np.nan
    # reaction-day gap (reaction day open vs prior close)
    gap = (op[s].iloc[i] / cl[s].iloc[i - 1] - 1) if i > 0 else np.nan
    rows.append({"symbol": s, "report": e["d"], "reaction": rd, "surprise": e["surprise_pct"],
                 "dir": d, "ret": ret, "mkt": mkt, "gap": gap})

t = pd.DataFrame(rows).dropna(subset=["ret"])
t["excess"] = t.ret - t.mkt
t["abs_surp"] = t.surprise.abs()
t["era"] = np.where(t.report < "2020-01-01", "2015-2019",
                    np.where(t.report < "2023-01-01", "2020-2022", "2023-2026"))

mid = t.report.sort_values().iloc[len(t) // 2]


def st(x: pd.Series) -> dict:
    x = x.dropna()
    return {"n": len(x), "mean_bps": x.mean() * 1e4,
            "t": x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 1 else np.nan,
            "win": 100 * (x > 0).mean() if len(x) else np.nan}


L = ["# Earnings drift (PEAD) — 10 stocks, 2015→2026", "",
     f"Events: {len(t)}. Entry reaction-day close, hold {HOLD} sessions, cost 3c/share. "
     "Spec: strategies/earnings_drift_spec.md.", "",
     "## E1. All events", "",
     "| book | n | mean bps/trade | t | win% |", "|---|---:|---:|---:|---:|"]
for lab, col in [("Long positive surprise", "ret"), ("Market-adjusted excess", "excess")]:
    a = st(t[col] if col == "ret" else t["excess"])
    L.append(f"| {lab} | {a['n']} | {a['mean_bps']:+.1f} | {a['t']:+.2f} | {a['win']:.0f}% |")

for sign, lab in [(1, "positive surprise (long)"), (-1, "negative surprise (short)")]:
    a = st(t[t.dir == sign].ret)
    L.append(f"| {lab} | {a['n']} | {a['mean_bps']:+.1f} | {a['t']:+.2f} | {a['win']:.0f}% |")
L.append("")
h1 = t[t.report <= mid]; h2 = t[t.report > mid]
L += ["## E2. Halves and eras (long+short combined)", "",
      "| split | n | mean bps | t | win% |", "|---|---:|---:|---:|---:|"]
for lab, d in [("H1", h1), ("H2", h2)] + [(e, t[t.era == e]) for e in ["2015-2019", "2020-2022", "2023-2026"]]:
    a = st(d.ret)
    L.append(f"| {lab} | {a['n']} | {a['mean_bps']:+.1f} | {a['t']:+.2f} | {a['win']:.0f}% |")
L.append("")

L += ["## E3. By surprise magnitude tercile and by name", "",
      "| bucket | n | mean bps | t |", "|---|---:|---:|---:|"]
t["surp_t"] = pd.qcut(t.abs_surp.rank(method="first"), 3, labels=["small", "mid", "big"])
for b, d in t.groupby("surp_t", observed=True):
    a = st(d.ret); L.append(f"| surp {b} | {a['n']} | {a['mean_bps']:+.1f} | {a['t']:+.2f} |")
L.append("")
L += ["| sym | n | mean bps | t |", "|---|---:|---:|---:|"]
for s, d in t.groupby("symbol"):
    a = st(d.ret); L.append(f"| {s} | {a['n']} | {a['mean_bps']:+.1f} | {a['t']:+.2f} |")
L.append("")

allst = st(t.ret); h1s = st(h1.ret); h2s = st(h2.ret); ex = st(t.excess)
long_share = 100 * (t.dir > 0).mean()
promo_letter = (h1s["mean_bps"] > 0 and h2s["mean_bps"] > 0 and abs(allst["t"]) >= 2
                and ex["mean_bps"] > 0 and len(t) >= 200)
weak = (ex["t"] < 2) or (h1s["t"] < 2 and h2s["t"] < 2)
L += ["## Verdict",
      f"1. Full sample {allst['mean_bps']:+.1f} bps/trade, t {allst['t']:+.2f}, "
      f"win {allst['win']:.0f}%, n={allst['n']}. Excess vs SPY {ex['mean_bps']:+.1f} bps (t {ex['t']:+.2f}).",
      f"2. Halves: H1 {h1s['mean_bps']:+.1f} bps (t {h1s['t']:+.2f}), H2 {h2s['mean_bps']:+.1f} bps (t {h2s['t']:+.2f}).",
      f"3. Letter of bar: {'MET' if promo_letter else 'NOT MET'}; substance: "
      f"{'WEAK — excess t<2 and/or halves insignificant' if weak else 'solid'}.",
      f"4. The book is {long_share:.0f}% LONG — raw return is mostly market drift. "
      "Market-adjusted excess is the real number: "
      f"{ex['mean_bps']:+.1f} bps/trade (t {ex['t']:+.2f}). Era 2015-2019: {t[t.era=='2015-2019'].ret.mean()*1e4:+.1f} bps (nothing).",
      "5. Limits: daily closes only (entry at close, no intraday reaction capture), yfinance surprise "
      "field, no borrow cost for shorts. Candidate only — no paper book until intraday capture is tested."]
(OUT / "earnings_drift_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
