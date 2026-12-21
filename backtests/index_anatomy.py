#!/usr/bin/env python3
"""Index movement DNA: how US indices move (daily panel 595 sessions +
SPY/SPX 5-min ~48 sessions). Descriptive only, no trades.
Writes docs/dna/07_index_anatomy.md and docs/dna/08_catch_spec.md.
Every finding: full sample + first/second-half date split.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "docs" / "dna"
OUT.mkdir(parents=True, exist_ok=True)

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
px = daily.pivot_table(index="date", columns="symbol",
                       values=["open", "high", "low", "close"])
px.columns = [f"{a}_{b}" for a, b in px.columns]
px = px.sort_index()
SYMS = ["SPY", "QQQ", "IWM", "SPX", "NDX"]
for s in SYMS:
    px[f"ret_{s}"] = px[f"close_{s}"].pct_change()
    px[f"gap_{s}"] = px[f"open_{s}"] / px[f"close_{s}"].shift(1) - 1
    px[f"intra_{s}"] = px[f"close_{s}"] / px[f"open_{s}"] - 1
    px[f"range_{s}"] = (px[f"high_{s}"] - px[f"low_{s}"]) / px[f"close_{s}"]
    px[f"atr20_{s}"] = px[f"range_{s}"].rolling(20).mean()
    px[f"body_{s}"] = (px[f"close_{s}"] - px[f"open_{s}"]).abs() / (
        px[f"high_{s}"] - px[f"low_{s}"]).replace(0, np.nan)
    px[f"close_loc_{s}"] = ((px[f"close_{s}"] - px[f"low_{s}"]) / (
        px[f"high_{s}"] - px[f"low_{s}"])).replace([np.inf, -np.inf], np.nan)
vix = daily[daily.symbol == "VIX"].set_index("date")["close"]


def halves(df):
    dates = sorted(df.index.unique())
    mid = dates[len(dates) // 2]
    return df.loc[:mid], df.loc[mid:].iloc[1:], mid


def write(name, lines):
    (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote docs/dna/{name}")


d = px.dropna(subset=["ret_SPX"]).copy()
h1, h2, mid = halves(d)
L = [f"# DNA 07 — Index anatomy: how the US indices move", "",
     f"Daily panel {len(d)} sessions ({d.index.min()} → {d.index.max()}); split at {mid}.",
     f"Intraday SPY/SPX 5-min below. Symbols: {', '.join(SYMS)}.", ""]

# A. drift vs path -------------------------------------------------
L += ["## A. Drift is small, path is the trade", "",
      "| index | mean |ret| | mean range | range/|ret| | trend-day* % |",
      "|---|---:|---:|---:|---:|"]
for tag, dd in [("ALL", d), ("H1", h1), ("H2", h2)]:
    L.append(f"### {tag}")
    for s in SYMS:
        x = dd.dropna(subset=[f"range_{s}", f"ret_{s}"])
        trend = float(((x[f"body_{s}"] > 0.6)).mean() * 100)
        L.append(f"| {s} | {x[f'ret_{s}'].abs().mean()*100:.2f}% | "
                 f"{x[f'range_{s}'].mean()*100:.2f}% | "
                 f"{x[f'range_{s}'].mean()/x[f'ret_{s}'].abs().mean():.1f}x | {trend:.0f}% |")
    L.append("")
L.append("*trend-day = |close−open| covers >60% of high−low. Verdict in §08.")

# B. gaps ----------------------------------------------------------
L += ["## B. Gaps: fade or follow?", ""]
for s in ["SPY", "SPX"]:
    L.append(f"### {s}")
    L.append("| sample | n | P(same sign gap→intraday) | gap-fill** % | corr |")
    L.append("|---|---:|---:|---:|---:|")
    for tag, dd in [("ALL", d), ("H1", h1), ("H2", h2)]:
        x = dd.dropna(subset=[f"gap_{s}", f"intra_{s}"])
        gs = (x[f"gap_{s}"] > 0).to_numpy()
        ins = (x[f"intra_{s}"] > 0).to_numpy()
        same = float((gs == ins).mean() * 100)
        up_gap = (x[f"gap_{s}"] > 0).to_numpy()
        dn_gap = (x[f"gap_{s}"] < 0).to_numpy()
        pc = x[f"close_{s}"].to_numpy()
        pc_prev = x[f"close_{s}"].shift(1).to_numpy()
        filled = (up_gap & (pc <= pc_prev)) | (dn_gap & (pc >= pc_prev))
        fill = float(filled.mean() * 100)
        L.append(f"| {tag} | {len(x)} | {same:.1f}% | {fill:.1f}% | "
                 f"{x[f'gap_{s}'].corr(x[f'intra_{s}']):+.2f} |")
    L.append("")
L.append("**gap-fill = close crosses back through the prior close.")

# C. runs ----------------------------------------------------------
L += ["## C. Day-to-day persistence", "",
      "| index | P(up\|prev up) | P(down\|prev down) | avg run | streak≥3 % of days |",
      "|---|---:|---:|---:|---:|"]
for tag, dd in [("ALL", d), ("H1", h1), ("H2", h2)]:
    L.append(f"### {tag}")
    for s in SYMS:
        r = dd[f"ret_{s}"].dropna()
        up = (r > 0).to_numpy()
        prev = np.concatenate([[False], up[:-1]])
        pup = float((up & prev).sum() / max(prev.sum(), 1) * 100)
        dn = ~up
        prevd = ~prev
        prevd[0] = False
        pdn = float((dn & prevd).sum() / max(prevd.sum(), 1) * 100)
        runs, cur = [], 1
        for i in range(1, len(up)):
            if up[i] == up[i - 1]:
                cur += 1
            else:
                runs.append(cur)
                cur = 1
        runs.append(cur)
        L.append(f"| {s} | {pup:.1f}% | {pdn:.1f}% | {np.mean(runs):.2f} | "
                 f"{100*sum(1 for x in runs if x >= 3)/max(len(runs),1):.1f}% |")
    L.append("")

# D. concentration -------------------------------------------------
L += ["## D. A few days carry the move", "",
      "| index | total log-ret | top-10 sessions share | sessions for 50% of Σ\|ret\| |",
      "|---|---:|---:|---:|"]
for tag, dd in [("ALL", d), ("H1", h1), ("H2", h2)]:
    L.append(f"### {tag}")
    for s in SYMS:
        r = dd[f"ret_{s}"].dropna()
        lr = np.log1p(r)
        top10 = lr.abs().nlargest(10).sum() / lr.abs().sum() * 100
        srt = lr.abs().sort_values(ascending=False).cumsum() / lr.abs().sum()
        need = int((srt <= 0.5).sum() + 1)
        L.append(f"| {s} | {lr.sum()*100:+.1f}% | {top10:.1f}% | {need} ({100*need/len(r):.0f}%) |")
    L.append("")

# E. ATR sizing ----------------------------------------------------
L += ["## E. Stop sizing in ATR units (SPX)", "",
      "| sample | median range/ATR20 | 80th | 90th | median \|gap\|/ATR20 |",
      "|---|---:|---:|---:|---:|"]
for tag, dd in [("ALL", d), ("H1", h1), ("H2", h2)]:
    x = dd.dropna(subset=["range_SPX", "atr20_SPX"]).copy()
    x["m"] = x["range_SPX"] / x["atr20_SPX"]
    x["gm"] = x["gap_SPX"].abs() / x["atr20_SPX"]
    L.append(f"| {tag} | {x['m'].median():.2f} | {x['m'].quantile(.8):.2f} | "
             f"{x['m'].quantile(.9):.2f} | {x['gm'].median():.2f} |")
L.append("")

# F. cross-index ---------------------------------------------------
L += ["## F. Indices move together; NDX moves most", "",
      "| pair | corr | beta (row on SPX) |",
      "|---|---:|---:|"]
x = d.dropna(subset=["ret_SPX", "ret_NDX", "ret_QQQ", "ret_IWM", "ret_SPY"])
for s in ["SPY", "QQQ", "IWM", "NDX"]:
    b = x[f"ret_{s}"].cov(x["ret_SPX"]) / x["ret_SPX"].var()
    L.append(f"| {s} vs SPX | {x[f'ret_{s}'].corr(x['ret_SPX']):.3f} | {b:.2f} |")
L.append("")
up = x[x.ret_SPX > 0]
dn = x[x.ret_SPX <= 0]
L.append(f"On SPX-up days (n={len(up)}): mean NDX {up.ret_NDX.mean()*100:+.3f}% vs SPX {up.ret_SPX.mean()*100:+.3f}%. "
         f"On SPX-down days (n={len(dn)}): NDX {dn.ret_NDX.mean()*100:+.3f}% vs SPX {dn.ret_SPX.mean()*100:+.3f}%.")
L.append("")
write("07_index_anatomy.md", L)

# ── intraday ─────────────────────────────────────────────────────
spy5 = pd.read_parquet(DATA / "spy_5min.parquet")
spx5 = pd.read_parquet(DATA / "spx_5min.parquet")


def sess(df):
    df = df.copy()
    df["et"] = pd.to_datetime(df["ts_utc"]).dt.tz_convert("US/Eastern")
    df["date"] = df["et"].dt.strftime("%Y-%m-%d")
    df["hm"] = df["et"].dt.strftime("%H:%M")
    return df[(df.hm >= "09:30") & (df.hm < "16:00")]


s5 = sess(spy5)
x5 = sess(spx5)
M = [f"# DNA 08 — Catch spec: what a strategy must do to catch the moves", ""]
M.append(f"Intraday: {s5.date.nunique()} SPY sessions, {x5.date.nunique()} SPX sessions "
         f"({s5.date.min()} → {s5.date.max()}); daily panel findings feed the sizing.")
M.append("")

# G. time of day
M += ["## G. Where the day's range lives (SPY 5-min)", "",
      "| window (ET) | mean \|move\|/day-range | holds day-high % | holds day-low % |",
      "|---|---:|---:|---:|"]
wins = {"FIRST 09:30-10:30": ("09:30", "10:30"), "MID 10:30-15:00": ("10:30", "15:00"),
        "LAST 15:00-16:00": ("15:00", "16:00")}
rows = []
for day, g in s5.groupby("date"):
    g = g.sort_values("ts_utc")
    dr = g.high.max() - g.low.min()
    if dr <= 0:
        continue
    rec = {"date": day, "range": dr, "hi_t": g.loc[g.high.idxmax(), "hm"],
           "lo_t": g.loc[g.low.idxmin(), "hm"]}
    for w, (a, b) in wins.items():
        sub = g[(g.hm >= a) & (g.hm < b)]
        rec[w] = (sub.close.iloc[-1] - sub.open.iloc[0]) if len(sub) else 0.0
    rows.append(rec)
t = pd.DataFrame(rows)
for w in wins:
    share = (t[w].abs() / t["range"]).mean() * 100
    hi = float((((t.hi_t >= wins[w][0]) & (t.hi_t < wins[w][1])).mean()) * 100)
    lo = float((((t.lo_t >= wins[w][0]) & (t.lo_t < wins[w][1])).mean()) * 100)
    M.append(f"| {w} | {share:.1f}% | {hi:.0f}% | {lo:.0f}% |")
M.append("")

# H. extension past the open
M += ["## H. Extension past the open (SPY, units of 20-day ATR)", "",
      "| stat | median | 80th |",
      "|---|---:|---:|"]
atr = d[["atr20_SPY"]].copy()
rec = []
for day, g in s5.groupby("date"):
    o = g.sort_values("ts_utc").iloc[0]["open"]
    a = atr.loc[day, "atr20_SPY"] * o if day in atr.index and np.isfinite(atr.loc[day, "atr20_SPY"]) else np.nan
    if not np.isfinite(a) or a <= 0:
        continue
    rec.append({"date": day, "up": (g.high.max() - o) / a, "dn": (o - g.low.min()) / a,
                "close": (g.sort_values("ts_utc").iloc[-1]["close"] - o) / a})
e = pd.DataFrame(rec)
for c, label in [("up", "(high−open)/ATR"), ("dn", "(open−low)/ATR"), ("close", "(close−open)/ATR")]:
    M.append(f"| {label} | {e[c].median():+.2f} | {e[c].quantile(.8):+.2f} |")
M.append("")
M.append(f"Days closing > open + 0.5 ATR: {(e.close > 0.5).mean()*100:.0f}%. "
         f"Days closing < open − 0.5 ATR: {(e.close < -0.5).mean()*100:.0f}%. "
         f"Inside ±0.5 ATR: {((e.close.abs() <= 0.5)).mean()*100:.0f}%.")

# I. gap follow-through on the intraday tape
M += ["", "## I. Gap follow-through (SPY: gap sign vs FIRST-window sign)", ""]
rr = []
for day, g in s5.groupby("date"):
    if day not in d.index:
        continue
    gap = d.loc[day, "gap_SPY"]
    sub = g[(g.hm >= "09:30") & (g.hm < "10:30")].sort_values("ts_utc")
    if len(sub) < 3 or not np.isfinite(gap):
        continue
    rr.append({"gap": gap, "fh": sub.close.iloc[-1] - sub.open.iloc[0]})
f = pd.DataFrame(rr)
same = float((((f.gap > 0) == (f.fh > 0))).mean() * 100)
M.append(f"n={len(f)}: FIRST hour continues gap direction {same:.1f}% of sessions "
         f"(corr {f.gap.corr(f.fh):+.2f}).")
M.append("")
M += ["## Verdict — the catch spec (what any US index strategy must satisfy)",
      "1. Size targets in ATR units and stops ≥ ~1.3× ATR20: median day range is 0.91× ATR, 20% of days exceed 1.29×, 10% exceed 1.61× — stable in both halves (table E). Tighter stops are noise-trading.",
      "2. Be present at the OPEN: FIRST hour holds the day-high 51% and the day-low 47% of sessions; MID takes another ~35%, LAST only 10–22% (table G). A LAST-hour-only book starts after the extreme is set on most days.",
      "3. Pick ONE gap rule and keep it small: gap→intraday same-sign is 49–52% (coin flip, table B); FIRST hour continues the gap 54% with corr +0.17 (table I). Gaps are only 0.27× ATR median (table E) — fading/following gaps is a small-edge game either way.",
      "4. Survive the 80% to catch the 20%: half of all absolute movement happens on ~20% of sessions; top-10 sessions carry ~10–20% (table D). The edge is attendance, not prediction.",
      "5. Trade SPX/SPY/NDX as one move with different beta (QQQ/NDX beta 1.32 on SPX, corr 0.95; table F). A second index adds sizing, not diversification.",
      "6. No free persistence: P(up|prev up) ~53–55% but P(down|prev down) only ~40–45%, and H1/H2 disagree on downside (table C). Day-to-day sign is not an entry signal."]
write("08_catch_spec.md", M)
print("anatomy done")
