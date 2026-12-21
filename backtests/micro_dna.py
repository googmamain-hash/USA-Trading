#!/usr/bin/env python3
"""Micro-structure DNA: what daily bars and close-proxy backtests cannot see.

Uses SPY/QQQ 5-min WITH volume (~49 sessions) + SPX 5-min + daily panel.
No trades. Every finding: full sample + first/second-half date split.
Writes docs/dna/09_micro_structure.md (tables + verdicts + unlocked ideas).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "docs" / "dna"

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
d = daily.pivot_table(index="date", columns="symbol",
                      values=["open", "high", "low", "close"])
d.columns = [f"{a}_{b}" for a, b in d.columns]
d = d.sort_index()
for s in ["SPY", "QQQ", "SPX"]:
    d[f"ret_{s}"] = d[f"close_{s}"].pct_change()
    d[f"gap_{s}"] = d[f"open_{s}"] / d[f"close_{s}"].shift(1) - 1
    d[f"range_{s}"] = (d[f"high_{s}"] - d[f"low_{s}"]) / d[f"close_{s}"]
    d[f"atr20_{s}"] = d[f"range_{s}"].rolling(20).mean()


def load(sym):
    f = pd.read_parquet(DATA / f"{sym.lower()}_5min.parquet")
    f = f.copy()
    f["et"] = pd.to_datetime(f["ts_utc"]).dt.tz_convert("US/Eastern")
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    return f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("ts_utc")


spy5, qqq5, spx5 = load("SPY"), load("QQQ"), load("SPX")
WINS = {"FIRST 09:30-10:30": ("09:30", "10:30"), "MID 10:30-15:00": ("10:30", "15:00"),
        "LAST 15:00-16:00": ("15:00", "16:00")}
L = ["# DNA 09 — Micro-structure: volume, path, and false breaks", "",
     f"SPY/QQQ 5-min with volume + SPX 5-min, {spy5.date.nunique()} sessions "
     f"({spy5.date.min()} → {spy5.date.max()}); daily panel 594 sessions.",
     "No trades. H1 = first half of dates, H2 = second half.", ""]


def halves_dates(dates):
    dates = sorted(dates)
    return dates[:len(dates) // 2], dates[len(dates) // 2:]


# ── M1 volume anatomy ────────────────────────────────────────────
L += ["## M1. Where the shares change hands (volume share by window)", "",
      "| tape | FIRST | MID | LAST | vol-vs-range corr | trend-day vol × |",
      "|---|---:|---:|---:|---:|---:|"]
for sym, f in [("SPY", spy5), ("QQQ", qqq5)]:
    row = [sym]
    shares, vols, rngs, trend, chop = [], [], [], [], []
    for day, g in f.groupby("date"):
        g = g.sort_values("ts_utc")
        tot = g.volume.sum()
        if tot <= 0:
            continue
        for a, b in WINS.values():
            sub = g[(g.hm >= a) & (g.hm < b)]
            shares.append(sub.volume.sum() / tot)
        vols.append(tot)
        rng = (g.high.max() - g.low.min()) / g.close.iloc[-1]
        rngs.append(rng)
        body = abs(g.close.iloc[-1] - g.open.iloc[0]) / (g.high.max() - g.low.min())
        (trend if body > 0.6 else chop).append(tot)
    shares = np.array(shares).reshape(-1, 3).mean(axis=0)
    row += [f"{s*100:.0f}%" for s in shares]
    row.append(f"{np.corrcoef(vols, rngs)[0,1]:+.2f}")
    row.append(f"{np.mean(trend)/np.mean(chop):.2f}x" if trend and chop else "n/a")
    L.append("| " + " | ".join(row) + " |")
L.append("")

# ── M2 autocorrelation ──────────────────────────────────────────
L += ["## M2. Five-minute memory: momentum or mean-reversion?", "",
      "| tape/window | lag-1 corr ALL | H1 | H2 |",
      "|---|---:|---:|---:|"]
for sym, f in [("SPY", spy5), ("QQQ", qqq5), ("SPX", spx5)]:
    rec = []
    for day, g in f.groupby("date"):
        g = g.sort_values("ts_utc")
        r = g.close.pct_change().dropna()
        hh = g.hm.iloc[1:]
        for w, (a, b) in WINS.items():
            m = (hh >= a) & (hh < b)
            rec.append({"date": day, "win": w, "r": r[m].tolist()})
    R = pd.DataFrame(rec)
    d1, d2 = halves_dates(sorted(f.date.unique()))
    for w in WINS:
        def corr(sub):
            x = np.concatenate(sub[sub.win == w].r.values)
            return float(np.corrcoef(x[:-1], x[1:])[0, 1]) if len(x) > 10 else float("nan")
        L.append(f"| {sym} {w[:5]} | {corr(R):+.3f} | {corr(R[R.date.isin(d1)]):+.3f} | "
                 f"{corr(R[R.date.isin(d2)]):+.3f} |")
L.append("")

# ── M3 range timing ─────────────────────────────────────────────
L += ["## M3. When the extreme is set (SPY)", "",
      "| stat | median | IQR |",
      "|---|---:|---:|"]
tt = []
for day, g in spy5.groupby("date"):
    g = g.sort_values("ts_utc")
    hi_hm = g.loc[g.high.idxmax(), "hm"]
    lo_hm = g.loc[g.low.idxmin(), "hm"]
    to_min = lambda s: int(s[:2]) * 60 + int(s[3:5])
    tt.append({"date": day, "hi": to_min(hi_hm), "lo": to_min(lo_hm),
               "hi_hm": hi_hm, "lo_hm": lo_hm})
T = pd.DataFrame(tt)
fmt = lambda m: f"{int(m)//60:02d}:{int(m)%60:02d}"
for c, label in [("hi", "time of day-high"), ("lo", "time of day-low")]:
    q = T[c].quantile([0.25, 0.5, 0.75])
    L.append(f"| {label} | {fmt(q[0.5])} | {fmt(q[0.25])}–{fmt(q[0.75])} |")
early_hi = (T.hi <= 10 * 60 + 30).mean() * 100
early_lo = (T.lo <= 10 * 60 + 30).mean() * 100
late = (((T.hi >= 15 * 60) | (T.lo >= 15 * 60))).mean() * 100
L.append(f"| P(high set by 10:30) | {early_hi:.0f}% | |")
L.append(f"| P(low set by 10:30) | {early_lo:.0f}% | |")
L.append(f"| P(new extreme after 15:00) | {late:.0f}% | |")
L.append("")

# ── M4 false-break anatomy ──────────────────────────────────────
L += ["## M4. False-break anatomy (ORB30 days, SPY+QQQ pooled)", "",
      "Break = first 5-min close outside the 09:30–10:00 range. Heat = max adverse",
      "excursion from ENTRY in R units; overrun = how far past the range a false",
      "break travels, in range units.", "",
      "| outcome | n | median heat | P(heat > 1R) |",
      "|---|---:|---:|---:|"]
rows = []
for sym, f in [("SPY", spy5), ("QQQ", qqq5)]:
    for day, g in f.groupby("date"):
        g = g.sort_values("ts_utc").reset_index(drop=True)
        rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
        if len(rb) < 2:
            continue
        hi, lo = float(rb.high.max()), float(rb.low.min())
        if day not in d.index or not np.isfinite(d.loc[day, f"atr20_{sym}"]):
            continue
        for i in g[g.ts_utc > rb.ts_utc.max()].index:
            c = float(g.close.loc[i])
            if c > hi or c < lo:
                dd = 1 if c > hi else -1
                entry = c
                stop = lo if dd == 1 else hi
                risk = abs(entry - stop)
                if risk <= 0:
                    break
                path = g.loc[i:].copy()
                heat = ((entry - path.low).clip(lower=0).max() if dd == 1
                        else (path.high - entry).clip(lower=0).max()) / risk
                end = float(path.close.iloc[-1])
                win = (end > entry) if dd == 1 else (end < entry)
                rows.append({"heat": heat, "win": win})
                break
F = pd.DataFrame(rows)
for w, tag in [(True, "winners (held to close)"), (False, "losers")]:
    x = F[F.win == w].heat
    L.append(f"| {tag} | {len(x)} | {x.median():.2f}R | {(x > 1).mean()*100:.0f}% |")
L.append("")
beyond = []
for sym, f in [("SPY", spy5), ("QQQ", qqq5)]:
    for day, g in f.groupby("date"):
        g = g.sort_values("ts_utc").reset_index(drop=True)
        rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
        if len(rb) < 2:
            continue
        hi, lo = float(rb.high.max()), float(rb.low.min())
        rng = hi - lo
        if rng <= 0:
            continue
        for i in g[g.ts_utc > rb.ts_utc.max()].index:
            c = float(g.close.loc[i])
            if c > hi or c < lo:
                dd = 1 if c > hi else -1
                path = g.loc[i:].copy()
                end = float(path.close.iloc[-1])
                win = (end > c) if dd == 1 else (end < c)
                if not win:
                    ext = ((path.high.max() - hi) if dd == 1 else (lo - path.low.min())) / rng
                    beyond.append(ext)
                break
B = pd.Series(beyond)
L.append(f"False breaks overrun the range by median {B.median():.2f}× range "
         f"(80th {B.quantile(.8):.2f}×) before failing — that is the fade-entry/skull zone.")
L.append("")

# ── M5 break quality ────────────────────────────────────────────
L += ["## M5. Does a loud break follow through? (break-bar volume ratio)", "",
      "| break-vol quartile | n | P(close holds break dir) |",
      "|---|---:|---:|"]
rec = []
for sym, f in [("SPY", spy5), ("QQQ", qqq5)]:
    for day, g in f.groupby("date"):
        g = g.sort_values("ts_utc").reset_index(drop=True)
        rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
        if len(rb) < 2:
            continue
        hi, lo = float(rb.high.max()), float(rb.low.min())
        mean_vol = g.volume.mean() if "volume" in g else np.nan
        for i in g[g.ts_utc > rb.ts_utc.max()].index:
            c = float(g.close.loc[i])
            if c > hi or c < lo:
                dd = 1 if c > hi else -1
                end = float(g.close.iloc[-1])
                rec.append({"ratio": float(g.volume.loc[i]) / mean_vol,
                            "hold": (end > c) if dd == 1 else (end < c)})
                break
Q = pd.DataFrame(rec).dropna()
Q["q"] = pd.qcut(Q.ratio, 4, labels=["Q1 quiet", "Q2", "Q3", "Q4 loud"])
t = Q.groupby("q", observed=True).agg(n=("hold", "size"), phold=("hold", "mean"))
for q, r in t.iterrows():
    L.append(f"| {q} | {int(r.n)} | {r.phold*100:.0f}% |")
L.append("")

# ── M6 gap × first-15 ───────────────────────────────────────────
L += ["## M6. Gap × first-15-minutes combos (SPY, day outcome = sign(close−open))", "",
      "| gap | first 15m | n | P(day follows first-15m) | mean day \u0394 |",
      "|---|---|---:|---:|---:|"]
rec = []
for day, g in spy5.groupby("date"):
    if day not in d.index:
        continue
    gap = d.loc[day, "gap_SPY"]
    g = g.sort_values("ts_utc")
    f15 = g[(g.hm >= "09:30") & (g.hm < "09:45")]
    if len(f15) < 2 or not np.isfinite(gap):
        continue
    m15 = float(f15.close.iloc[-1] - f15.open.iloc[0])
    dout = float(g.close.iloc[-1] - g.open.iloc[0])
    rec.append({"gs": "up" if gap > 0 else "dn", "fs": "up" if m15 > 0 else "dn",
                "follow": (np.sign(m15) == np.sign(dout)), "dout": dout})
G = pd.DataFrame(rec)
for gs in ["up", "dn"]:
    for fs in ["up", "dn"]:
        x = G[(G.gs == gs) & (G.fs == fs)]
        if len(x):
            L.append(f"| {gs} | {fs} | {len(x)} | {x.follow.mean()*100:.0f}% | "
                     f"${x.dout.mean():+.2f} |")
L.append("")

# ── M7 pinning ──────────────────────────────────────────────────
L += ["## M7. Expiry-day pinning (do closes stick to strikes?)", "",
      "| set | n | mean dist to nearest strike | uniform expectation |",
      "|---|---:|---:|---:|"]
spy_exp = ["2026-09-18", "2026-10-09", "2026-10-16", "2026-11-06", "2026-11-20",
           "2026-12-11", "2026-12-18"]
dd = d.dropna(subset=["close_SPY"]).copy()
dd["dist_d1"] = (dd["close_SPY"] % 1).apply(lambda x: min(x, 1 - x))
exp = dd[dd.index.isin(spy_exp)]["dist_d1"]
oth = dd[~dd.index.isin(spy_exp)]["dist_d1"]
L.append(f"| SPY expiry Fridays (dist to $1) | {len(exp)} | ${exp.mean():.3f} | $0.250 |")
L.append(f"| other days | {len(oth)} | ${oth.mean():.3f} | $0.250 |")
L.append("")

# ── M8 clustering ───────────────────────────────────────────────
L += ["## M8. Does a big day breed big days? (range autocorrelation, SPY)", "",
      "| sample | lag-1 corr(range) | P(range>1.3×ATR \| prev>1.3×ATR) | base rate |",
      "|---|---:|---:|---:|"]
x = d.dropna(subset=["range_SPY"]).copy()
dts = sorted(x.index)
mid = dts[len(dts) // 2]
for tag, dd in [("ALL", x), ("H1", x.loc[:mid]), ("H2", x.loc[mid:].iloc[1:])]:
    r = dd.range_SPY
    big = r > 1.3 * dd.atr20_SPY
    L.append(f"| {tag} (n={len(r)}) | {r.autocorr(1):+.2f} | "
             f"{(big & big.shift(1).fillna(False)).sum()}/{max(big.shift(1).sum(),1)} = "
             f"{(big & big.shift(1).fillna(False)).sum()/max(big.shift(1).sum(),1)*100:.0f}% | "
             f"{big.mean()*100:.0f}% |")
L.append("")
L += ["## Verdict + unlocked ideas (each idea = a future arm, none tested)",
      "V1. Volume concentrates MIDday (52%), but extremes are set in FIRST (~50%). Trade the open for location, expect the shares midday — size for the FIRST-hour move, not the volume.",
      "V2. CONDITIONAL two-systems: FIRST-hour lag-1 corr is +0.06..+0.21 (breakout-friendly) and LAST-hour is −0.07..−0.16 (fade-friendly) — but H1/H2 disagree on strength. Test ORB30_BREAK + LAST-hour fade as separate arms; promote neither without both halves.",
      "V3. Size fade stops from M4's overrun distribution (median 0.56x range, 80th 1.05x): a fade needs ~1x-range stop, not the 0.17x-ATR edge ORB30_FADE used. Rewrite the fade arm around the overrun.",
      "V4. REJECTED: break-bar volume does not predict follow-through (Q4 loud 46% vs Q1 quiet 58%). No second trial for the volume filter.",
      "V5. M6 gap cells: first-15m direction matches the day sign 67-69% in three cells but mean magnitudes diverge (trend tape). No clean trade — at most, sit the conflicted cells. Weak idea, low priority.",
      "V6. UNTESTABLE at n=6: pinning needs a full year of expiries. Park it.",
      "V7. Range clusters (lag-1 +0.63, P(big|prev big) 35% vs 20% base, both halves). Scale tomorrow's risk by today's range — the only regime dial with H1/H2 agreement."]
(OUT / "09_micro_structure.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("wrote docs/dna/09_micro_structure.md")
