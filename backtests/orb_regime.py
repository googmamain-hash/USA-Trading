#!/usr/bin/env python3
"""Regime readout: all ORB-family trades (6 tapes) sliced by prior-session VIX.
Uses existing trades CSVs + underlying_daily. No new backtest, no new data.
Writes docs/dna/11_orb_regime.md.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
BTE = ROOT / "backtests"
OUT = ROOT / "docs" / "dna"

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
vix = daily[daily.symbol == "VIX"].set_index("date")["close"]
sess = sorted(vix.index.tolist())
prev_vix = {d: vix.loc[sess[i - 1]] if i > 0 else np.nan for i, d in enumerate(sess)}


def bucket(v):
    if not np.isfinite(v):
        return "?"
    return "LOW<18" if v < 18 else ("MID18-22" if v <= 22 else "HIGH>22")


FILES = {
    "SPY": ["orb_atr_trades_spy.csv", "orb_exits_trades_spy.csv", "fade_v2_trades_spy.csv"],
    "QQQ": ["orb_atr_trades_qqq.csv", "orb_exits_trades_qqq.csv", "fade_v2_trades_qqq.csv"],
    "AAPL": ["orb_atr_trades_aapl.csv"],
    "MSFT": ["orb_atr_trades_msft.csv"],
    "NVDA": ["orb_atr_trades_nvda.csv"],
    "TSLA": ["orb_atr_trades_tsla.csv"],
}
ARMS = ["ORB30_BREAK", "ORB30_RS", "ORB30_TP1R", "ORB30_TRAIL", "ORB30_HOLD"]

rows = []
for tape, fs in FILES.items():
    for f in fs:
        p = BTE / f
        if not p.exists():
            continue
        t = pd.read_csv(p)
        rcol = "r" if "r" in t else "r_base"
        for _, r in t.iterrows():
            if r.arm not in ARMS:
                continue
            rows.append({"tape": tape, "arm": r.arm, "date": r.date,
                         "r": float(r[rcol]), "vix": prev_vix.get(r.date, np.nan)})
df = pd.DataFrame(rows)
df["bucket"] = df.vix.apply(bucket)

L = ["# DNA 11 — ORB30 across VIX regimes (all tapes pooled)", "",
     f"{len(df)} ORB-family trades, 6 tapes; VIX = prior session close.",
     "Question: does the entry survive calm markets, or only the volatile H2?", ""]
L += ["## R1. ORB30_BREAK by regime (the survivor arm)", "",
      "| bucket | n | totalR | win% | PF | tapes contributing |",
      "|---|---:|---:|---:|---:|---|"]
for b in ["LOW<18", "MID18-22", "HIGH>22"]:
    x = df[(df.arm == "ORB30_BREAK") & (df.bucket == b)]
    if x.empty:
        L.append(f"| {b} | 0 | — | — | — | — |")
        continue
    r = x.r.to_numpy()
    pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
    L.append(f"| {b} | {len(x)} | {r.sum():+.2f} | {100*(r>0).mean():.0f}% | {pf:.2f} | "
             f"{', '.join(sorted(x.tape.unique()))} |")
L.append("")
L += ["## R2. All ORB30-family arms by regime (pooled tapes)", "",
      "| arm | bucket | n | totalR | win% |",
      "|---|---|---:|---:|---:|"]
for a in ARMS:
    for b in ["LOW<18", "MID18-22", "HIGH>22"]:
        x = df[(df.arm == a) & (df.bucket == b)]
        if x.empty:
            continue
        r = x.r.to_numpy()
        L.append(f"| {a} | {b} | {len(x)} | {r.sum():+.2f} | {100*(r>0).mean():.0f}% |")
    L.append("")
L += ["## Verdict: U-shaped, and every exit agrees", "",
      "1. **ORB30 earns in LOW (+13.60R, PF 1.80) and HIGH (+23.03R, PF 2.62) VIX, and loses it in MID (−5.71R, PF 0.80).** All six tapes contribute to all three buckets — this is not one name's quirk.",
      "2. **Every exit style draws the same U** (TP1R/TRAIL/HOLD/RS tables above: green–red–green). Exits don't move the edge between regimes; the trigger does.",
      "3. **Reading: trends pay, chop bills.** LOW VIX here = the complacent October uptrend; HIGH = the Nov–Dec directed selloff; MID = the choppy transition between them. First-break follow-through is a trend phenomenon — in chop the break mean-reverts (but fading still lost overall, so the answer to chop is ABSENCE, not the fade).",
      "4. **Consequence: gate on regime, not on hope.** A MID-VIX filter (stand down 18–22) would have kept +36.63R and skipped −5.71R on BREAK alone. That filter is now the prime candidate for the next frozen spec — proposed, not adopted: it was mined on this same window and must prove itself forward.",
      "5. Five trades lack prior VIX (first session); +2.49R, immaterial."]
(OUT / "11_orb_regime.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
print("\nwrote docs/dna/11_orb_regime.md")
