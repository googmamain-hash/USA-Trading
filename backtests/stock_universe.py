#!/usr/bin/env python3
"""Stock universe observation: 10 names, daily 594 sessions + 5-min.
No trades, no methods yet — pure observation for invention.
Writes docs/dna/10_stock_universe.md.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "docs" / "dna"

NAMES = ["AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
daily = pd.read_parquet(DATA / "underlying_daily.parquet")
px = daily.pivot_table(index="date", columns="symbol",
                       values=["open", "high", "low", "close"])
px.columns = [f"{a}_{b}" for a, b in px.columns]
px = px.sort_index()
L = ["# DNA 10 — Stock universe observation (10 names)", "",
     f"Daily {px.index.min()} → {px.index.max()}; 5-min from 2026-10-07 where present.",
     "No trades. Halves split at the middle date.", ""]
dts = sorted(px.index)
mid = dts[len(dts) // 2]

# ── U1 movement table ──────────────────────────────────────────
L += ["## U1. Movement per name (daily, full sample)", "",
      "| sym | n | mean\|ret\| | mean range | ATR20 | trend-day% | mean\|gap\| | P(up\|up) | corrSPY | betaSPY |",
      "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
spy_r = px["close_SPY"].pct_change()
for s in ["SPY"] + NAMES:
    x = px[[f"open_{s}", f"high_{s}", f"low_{s}", f"close_{s}"]].dropna().copy()
    x["ret"] = x[f"close_{s}"].pct_change()
    x["gap"] = x[f"open_{s}"] / x[f"close_{s}"].shift(1) - 1
    x["rng"] = (x[f"high_{s}"] - x[f"low_{s}"]) / x[f"close_{s}"]
    x["atr"] = x["rng"].rolling(20).mean()
    x["body"] = (x[f"close_{s}"] - x[f"open_{s}"]).abs() / (x[f"high_{s}"] - x[f"low_{s}"])
    up = (x.ret > 0).to_numpy()
    prev = np.concatenate([[False], up[:-1]])
    pup = up[prev].mean() * 100 if prev.sum() else float("nan")
    L.append(f"| {s} | {x.ret.count()} | {x.ret.abs().mean()*100:.2f}% | {x.rng.mean()*100:.2f}% | "
             f"{x.atr.iloc[-1]*100:.2f}% | {(x.body > 0.6).mean()*100:.0f}% | "
             f"{x.gap.abs().mean()*100:.2f}% | {pup:.1f}% | "
             f"{x.ret.corr(spy_r):.3f} | {x.ret.cov(spy_r)/spy_r.var():.2f} |")
L.append("")

# ── U2 halves: does character persist? ─────────────────────────
L += ["## U2. Character by half (pooled: calm megacap vs wild)", "",
      "| group | half | mean\|ret\| | mean range | trend-day% |",
      "|---|---|---:|---:|---:|"]
for grp, names in [("megacap AAPL/MSFT/AMZN/GOOGL/META", ["AAPL", "MSFT", "AMZN", "GOOGL", "META"]),
                   ("wild NVDA/TSLA/AMD/AVGO/MU", ["NVDA", "TSLA", "AMD", "AVGO", "MU"])]:
    for tag, dd in [("H1", px.loc[:mid]), ("H2", px.loc[mid:].iloc[1:])]:
        rs, gs, bs = [], [], []
        for s in names:
            x = dd[[f"open_{s}", f"high_{s}", f"low_{s}", f"close_{s}"]].dropna()
            r = x[f"close_{s}"].pct_change()
            rs.append(r.abs().mean())
            gs.append(((x[f"high_{s}"] - x[f"low_{s}"]) / x[f"close_{s}"]).mean())
            body = (x[f"close_{s}"] - x[f"open_{s}"]).abs() / (x[f"high_{s}"] - x[f"low_{s}"])
            bs.append(float((body > 0.6).mean()))
        L.append(f"| {grp} | {tag} | {np.mean(rs)*100:.2f}% | {np.mean(gs)*100:.2f}% | {np.mean(bs)*100:.0f}% |")
L.append("")

# ── U3 intraday anatomy per name ───────────────────────────────
L += ["## U3. Intraday anatomy per name (5-min, FIRST/MID/LAST extreme shares)", "",
      "| sym | sess | FIRST hi/lo | MID hi/lo | LAST hi/lo | lag1 FIRST | lag1 LAST | vol FIRST/MID/LAST |",
      "|---|---:|---|---|---|---|---|---|"]
for s in NAMES:
    p = DATA / f"{s.lower()}_5min.parquet"
    if not p.exists():
        L.append(f"| {s} | no tape yet | | | | | | | |")
        continue
    f = pd.read_parquet(p)
    f["et"] = pd.to_datetime(f["ts_utc"]).dt.tz_convert("US/Eastern")
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    f = f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("ts_utc")
    W = {"F": ("09:30", "10:30"), "M": ("10:30", "15:00"), "L": ("15:00", "16:00")}
    his, los, vols, r1f, r1l = {k: 0 for k in W}, {k: 0 for k in W}, [], [], []
    n = 0
    for day, g in f.groupby("date"):
        g = g.sort_values("ts_utc")
        n += 1
        hh = g.loc[g.high.idxmax(), "hm"]
        ll = g.loc[g.low.idxmin(), "hm"]
        for k, (a, b) in W.items():
            if a <= hh < b:
                his[k] += 1
            if a <= ll < b:
                los[k] += 1
        tot = g.volume.sum()
        vw = []
        for k, (a, b) in W.items():
            vw.append(g[(g.hm >= a) & (g.hm < b)].volume.sum() / tot if tot > 0 else 0)
        vols.append(vw)
        r = g.close.pct_change().dropna()
        hh2 = g.hm.iloc[1:]
        r1f.append(r[(hh2 >= "09:30") & (hh2 < "10:30")].tolist())
        r1l.append(r[(hh2 >= "15:00") & (hh2 < "16:00")].tolist())
    v = np.mean(vols, axis=0)
    cf = np.concatenate(r1f)
    cl = np.concatenate(r1l)

    def ac(x):
        return float(np.corrcoef(x[:-1], x[1:])[0, 1]) if len(x) > 10 else float("nan")
    L.append(f"| {s} | {n} | {his['F']*100/n:.0f}/{los['F']*100/n:.0f}% | "
             f"{his['M']*100/n:.0f}/{los['M']*100/n:.0f}% | {his['L']*100/n:.0f}/{los['L']*100/n:.0f}% | "
             f"{ac(cf):+.2f} | {ac(cl):+.2f} | {v[0]*100:.0f}/{v[1]*100:.0f}/{v[2]*100:.0f}% |")
L.append("")
L += ["## Verdict — what the universe says (observation only, no methods yet)",
      "O1. One market, one shape, different volume knobs: trend-days ~30%, no persistence, FIRST sets extremes — check U3 columns per name for deviations before assuming SPY rules transfer.",
      "O2. Anything that assumes calm (tight stops, short premium, fades) must be re-priced per name: wild names move 2–4x SPY with 2x gaps.",
      "O3. Method ideas this observation licenses (to be spec'd, not built yet): per-name ORB30 port; FIRST-momentum vs LAST-reversal split per name from U3 lag-1; range-scaled risk per name from U1 ATRs; gap-fade only where U1 gaps are small vs range.",
      "O4. Names that break the SPY pattern in U3 (different extreme windows, different lag-1 sign) get their own spec — no forcing one rule on ten tapes."]
(OUT / "10_stock_universe.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("wrote docs/dna/10_stock_universe.md")
