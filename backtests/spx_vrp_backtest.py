#!/usr/bin/env python3
"""SPX VRP put-spread backtest — exact implementation of strategies/spx_vrp_spec.md.
Data: data/lse/vrp/SPX_{E}.parquet (118 monthly expiries 2017-02..2026-11),
SPX/VIX daily close from data/spx_vix_daily.parquet.
"""
from __future__ import annotations

import bisect
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
VRP = ROOT / "data" / "lse" / "vrp"
OUT = ROOT / "backtests"
COST_PTS = 0.64   # $0.15/share per leg per side x4 = 0.60 + $4 commission per spread = 0.04 pts

sv = pd.read_parquet(ROOT / "data" / "spx_vix_daily.parquet").sort_values("date")
sv["date"] = sv["date"].astype(str)
S = sv.set_index("date")["spx"]
V = sv.set_index("date")["vix"]
sessions = list(S.index)
pos = {d: i for i, d in enumerate(sessions)}
vrank = V.rolling(252).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)


def parse(sym: str):
    t = sym.strip()[-15:]
    return ("C" if t[6] == "C" else "P"), int(t[7:]) / 1000.0


rows, skips = [], {}

for f in sorted(VRP.glob("SPX_*.parquet")):
    e = f.stem.replace("SPX_", "")
    E = date.fromisoformat(e)
    i0 = bisect.bisect_left(sessions, (E - timedelta(days=45)).isoformat())
    i1 = bisect.bisect_left(sessions, (E - timedelta(days=21)).isoformat())
    if i0 >= len(sessions) - 1 or i1 >= len(sessions):
        skips[e] = "NO_SESSION"; continue
    d0 = sessions[i0]; d1 = sessions[i1]
    if (E - date.fromisoformat(d0)).days > 45 or (E - date.fromisoformat(d1)).days > 21:
        skips[e] = "DTE_MISS"; continue

    df = pd.read_parquet(f)
    df["date"] = df["date"].astype(str)
    tk = [parse(s) for s in df["symbol"].astype(str)]
    df["typ"] = [t[0] for t in tk]; df["strike"] = [t[1] for t in tk]
    p = df[df["typ"] == "P"]
    pxs = p.pivot_table(index="date", columns="strike", values="close", aggfunc="last")
    pxs = pxs.reindex(sessions[i0:i1 + 1]).ffill()
    if d0 not in pxs.index or pxs.loc[d0].notna().sum() == 0:
        skips[e] = "NO_PRICE"; continue
    Sd = float(S.loc[d0])
    row0 = pxs.loc[d0].dropna()
    k1c = row0.index[row0.index <= 0.95 * Sd]
    k2c = row0.index[row0.index <= 0.90 * Sd]
    if len(k1c) == 0 or len(k2c) == 0:
        skips[e] = "NO_STRIKE"; continue
    k1 = float(max(k1c)); k2 = float(max(k2c))
    if k2 >= k1:
        skips[e] = "BAD_STRIKE"; continue
    credit = float(row0[k1] - row0[k2])
    width = k1 - k2
    if credit <= 0 or width <= credit:
        skips[e] = "BAD_CREDIT"; continue

    exit_d, exit_c, reason = None, None, None
    for j in range(i0 + 1, i1 + 1):
        d = sessions[j]; row = pxs.loc[d]
        if not (np.isfinite(row.get(k1, np.nan)) and np.isfinite(row.get(k2, np.nan))):
            continue
        cost = float(row[k1] - row[k2])
        if cost <= 0.5 * credit:
            exit_d, exit_c, reason = d, cost, "TAKE_PROFIT"; break
        if cost >= 2.0 * credit:
            exit_d, exit_c, reason = d, cost, "STOP"; break
        if j == i1:
            exit_d, exit_c, reason = d, cost, "TIME"; break
    if exit_d is None:
        # exit day price missing → use last available ffill row at i1
        row = pxs.loc[d1]
        exit_d, exit_c, reason = d1, float(row[k1] - row[k2]), "TIME"
    pnl = (credit - exit_c) * 100 - COST_PTS * 100
    risk = (width - credit) * 100
    rows.append({
        "expiry": e, "entry": d0, "exit": exit_d, "dte_entry": (E - date.fromisoformat(d0)).days,
        "dte_exit": (E - date.fromisoformat(exit_d)).days, "spot": Sd, "k1": k1, "k2": k2,
        "credit": credit, "exit_cost": exit_c, "reason": reason, "pnl": round(pnl, 2),
        "risk": round(risk, 2), "r": round(pnl / risk, 4),
        "vix": float(V.loc[d0]), "vrank": float(vrank.loc[d0]) if pd.notna(vrank.get(d0)) else np.nan,
    })

res = pd.DataFrame(rows).sort_values("entry").reset_index(drop=True)
res.to_csv(OUT / "spx_vrp_trades.csv", index=False)
print(f"cycles {len(res)}, skips {len(skips)}: {pd.Series(skips).value_counts().to_dict() if skips else {}}")
print(res.reason.value_counts().to_dict())


def st(x):
    x = pd.Series(x).dropna()
    if len(x) < 2:
        return {"n": len(x), "mean": x.mean() if len(x) else np.nan, "t": np.nan, "win": np.nan, "tot": x.sum()}
    return {"n": len(x), "mean": x.mean(), "t": x.mean() / x.std() * np.sqrt(len(x)),
            "win": 100 * (x > 0).mean(), "tot": x.sum()}


L = ["# SPX VRP put-spread — 118 monthly expiries, 2017-02 → 2026-11", "",
     "Spec `strategies/spx_vrp_spec.md` (frozen 2026-12-17). Short put = highest strike ≤ 0.95×S, "
     "long put ≤ 0.90×S, exit ≤21 DTE / TP 50% / stop 2× credit, cost 0.64 pts per spread.", ""]
L += ["## Arm results ($ per 1-lot spread)", "",
      "| arm | n | mean $ | t | win% | total $ | mean R |", "|---|---:|---:|---:|---:|---:|---:|"]
for lab, sub in [("ALL", res), ("RANK_HIGH (vrank≥0.5)", res[res.vrank >= 0.5]),
                 ("RANK_LOW (vrank<0.5)", res[res.vrank < 0.5])]:
    s = st(sub.pnl); sr = st(sub.r)
    L.append(f"| {lab} | {s['n']} | {s['mean']:+.0f} | {s['t']:+.2f} | {s['win']:.0f}% | {s['tot']:+.0f} | {sr['mean']:+.3f} |")
    print(lab, s, 'meanR', round(sr['mean'], 3))
L += ["", "## ALL by VIX-rank quintile", "",
      "| quintile | n | mean $ | t | win% | total $ |", "|---|---:|---:|---:|---:|---:|"]
rq = res.copy(); rq["q"] = pd.qcut(rq.vrank, 5, labels=False)
for q, sub in rq.groupby("q"):
    s = st(sub.pnl)
    L.append(f"| Q{q+1} (vrank {sub.vrank.mean():.2f}) | {s['n']} | {s['mean']:+.0f} | {s['t']:+.2f} | {s['win']:.0f}% | {s['tot']:+.0f} |")
L += ["", "## ALL by year", "", "| year | n | mean $ | total $ | win% |", "|---|---:|---:|---:|---:|"]
res["year"] = res.entry.str[:4]
for y, sub in res.groupby("year"):
    s = st(sub.pnl)
    L.append(f"| {y} | {s['n']} | {s['mean']:+.0f} | {s['tot']:+.0f} | {s['win']:.0f}% |")
L += ["", "## Halves (by entry date)", "", "| half | n | mean $ | t | win% | total $ |", "|---|---:|---:|---:|---:|---:|"]
mid = res.entry.sort_values().iloc[len(res)//2]
for lab, sub in [("H1", res[res.entry <= mid]), ("H2", res[res.entry > mid])]:
    s = st(sub.pnl)
    L.append(f"| {lab} | {s['n']} | {s['mean']:+.0f} | {s['t']:+.2f} | {s['win']:.0f}% | {s['tot']:+.0f} |")
L += ["", "## Exit reasons / DTE", "",
      f"- reasons: {res.reason.value_counts().to_dict()}; mean DTE entry {res.dte_entry.mean():.1f}, exit {res.dte_exit.mean():.1f}",
      f"- mean credit {res.credit.mean():.1f} pts, mean width { (res.k1-res.k2).mean():.0f} pts, mean risk ${res.risk.mean():,.0f}"]
L += ["", "## Verdict"]
allst = st(res.pnl); h1 = st(res[res.entry <= mid].pnl); h2 = st(res[res.entry > mid].pnl)
hi = st(res[res.vrank >= 0.5].pnl); lo = st(res[res.vrank < 0.5].pnl)
promo = (allst["mean"] > 0 and h1["mean"] > 0 and h2["mean"] > 0 and allst["t"] >= 2 and hi["mean"] > allst["mean"] > lo["mean"])
L += [f"1. ALL: mean {allst['mean']:+.0f} $/spread (t {allst['t']:+.2f}), win {allst['win']:.0f}%, total {allst['tot']:+.0f} $; "
      f"H1 {h1['mean']:+.0f} / H2 {h2['mean']:+.0f} $.",
      f"2. Gate: RANK_HIGH {hi['mean']:+.0f} $ (t {hi['t']:+.2f}, n={hi['n']}) vs RANK_LOW {lo['mean']:+.0f} $ (t {lo['t']:+.2f}, n={lo['n']}).",
      f"3. Promotion bar: {'MET' if promo else 'NOT MET'}.",
      "4. Caveats: entry/exit/mgmt at daily trade-close prices (stale-print risk, no bid/ask), "
      "cost 0.64 pts per spread, 5% wide spread at 5% OTM (moneyness rule, no delta), n=118 cycles."]
(OUT / "spx_vrp_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("\n".join(L))
