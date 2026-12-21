#!/usr/bin/env python3
"""Try to turn the SPX VRP put-spread (RANK_LOW gate) into something more robust:
exploratory variant grid on the same 118 monthly cycles (2017-02 → 2026-11).
NOT a frozen spec — a search. Anything that looks good here is in-sample.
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
COST_PTS = 0.64

sv = pd.read_parquet(ROOT / "data" / "spx_vix_daily.parquet").sort_values("date")
sv["date"] = sv["date"].astype(str)
S = sv.set_index("date")["spx"]; V = sv.set_index("date")["vix"]
sessions = list(S.index)
vrank = V.rolling(252).apply(lambda x: (x <= x.iloc[-1]).mean(), raw=False)
sma50 = S.rolling(50).mean(); sma200 = S.rolling(200).mean()
vix3m_path = ROOT / "data" / "vix3m_daily.parquet"
V3 = None
if vix3m_path.exists():
    t3 = pd.read_parquet(vix3m_path); t3["date"] = t3["date"].astype(str)
    V3 = t3.set_index("date")["vix3m"]


def parse(sym: str):
    t = sym.strip()[-15:]
    return ("C" if t[6] == "C" else "P"), int(t[7:]) / 1000.0


cycles = []
for f in sorted(VRP.glob("SPX_*.parquet")):
    e = f.stem.replace("SPX_", "")
    E = date.fromisoformat(e)
    i0 = bisect.bisect_left(sessions, (E - timedelta(days=45)).isoformat())
    i1 = bisect.bisect_left(sessions, (E - timedelta(days=21)).isoformat())
    if i0 >= len(sessions) - 1 or i1 >= len(sessions):
        continue
    d0 = sessions[i0]
    df = pd.read_parquet(f); df["date"] = df["date"].astype(str)
    tk = [parse(s) for s in df["symbol"].astype(str)]
    df["typ"] = [t[0] for t in tk]; df["strike"] = [t[1] for t in tk]
    p = df[df["typ"] == "P"]
    pxs = p.pivot_table(index="date", columns="strike", values="close", aggfunc="last")
    pxs = pxs.reindex(sessions[i0:i1 + 1]).ffill()
    Sd = float(S.loc[d0])
    row0 = pxs.loc[d0].dropna()
    k1c = row0.index[row0.index <= 0.95 * Sd]; k2c = row0.index[row0.index <= 0.90 * Sd]
    if len(k1c) == 0 or len(k2c) == 0:
        continue
    k1 = float(max(k1c)); k2 = float(max(k2c)); credit = float(row0[k1] - row0[k2])
    if k2 >= k1 or credit <= 0 or (k1 - k2) <= credit:
        continue
    costs = []
    for j in range(i0 + 1, i1 + 1):
        row = pxs.loc[sessions[j]]
        costs.append(float(row[k1] - row[k2]) if (np.isfinite(row.get(k1, np.nan)) and np.isfinite(row.get(k2, np.nan))) else np.nan)
    cycles.append({
        "expiry": e, "entry": d0, "k1": k1, "k2": k2, "credit": credit, "spot": Sd,
        "vrank": float(vrank.loc[d0]) if pd.notna(vrank.get(d0)) else np.nan,
        "vix": float(V.loc[d0]),
        "trend200": bool(Sd > float(sma200.loc[d0])) if pd.notna(sma200.get(d0)) else False,
        "trend50": bool(Sd > float(sma50.loc[d0])) if pd.notna(sma50.get(d0)) else False,
        "contango": bool(V.loc[d0] < float(V3.get(d0))) if (V3 is not None and pd.notna(V3.get(d0))) else True,
        "costs": costs,
    })

print("cycles rebuilt:", len(cycles))


def evaluate(rows, tp=0.5, stop=2.0, gate=None):
    out = []
    for c in rows:
        if gate and not gate(c):
            continue
        credit = c["credit"]; costs = c["costs"]
        exit_cost = None; reason = "TIME"
        for k, x in enumerate(costs):
            if not np.isfinite(x):
                continue
            if x <= tp * credit:
                exit_cost, reason = x, "TP"; break
            if stop is not None and x >= stop * credit:
                exit_cost, reason = x, "STOP"; break
        if exit_cost is None:
            last = [x for x in costs if np.isfinite(x)]
            exit_cost, reason = (last[-1] if last else credit), "TIME"
        pnl = (credit - exit_cost) * 100 - COST_PTS * 100
        out.append({"entry": c["entry"], "pnl": pnl, "reason": reason, "credit": credit})
    return pd.DataFrame(out)


def stats(d):
    if len(d) < 3:
        return None
    x = d.pnl
    return {"n": len(d), "mean": x.mean(), "t": x.mean() / x.std() * np.sqrt(len(x)),
            "win": 100 * (x > 0).mean(), "tot": x.sum(),
            "stop%": 100 * (d.reason == "STOP").mean() if "STOP" in set(d.reason) else 0.0}


def halves(d):
    d = d.sort_values("entry")
    mid = d.entry.iloc[len(d) // 2]
    h1 = d[d.entry <= mid]; h2 = d[d.entry > mid]
    return (h1.pnl.mean(), h1.pnl.mean() / h1.pnl.std() * np.sqrt(len(h1)),
            h2.pnl.mean(), h2.pnl.mean() / h2.pnl.std() * np.sqrt(len(h2)))


ARMS = [
    ("ALL base (TP.5/stop2)", lambda c: True, 0.5, 2.0),
    ("LOW base (vrank<0.5)", lambda c: c["vrank"] < 0.5, 0.5, 2.0),
    ("LOW + trend200", lambda c: c["vrank"] < 0.5 and c["trend200"], 0.5, 2.0),
    ("LOW + trend50", lambda c: c["vrank"] < 0.5 and c["trend50"], 0.5, 2.0),
    ("LOW + contango", lambda c: c["vrank"] < 0.5 and c["contango"], 0.5, 2.0),
    ("LOW + stop3", lambda c: c["vrank"] < 0.5, 0.5, 3.0),
    ("LOW + no stop (TP.5)", lambda c: c["vrank"] < 0.5, 0.5, None),
    ("LOW + TP.75", lambda c: c["vrank"] < 0.5, 0.75, 2.0),
    ("LOW + TP1.0*", lambda c: c["vrank"] < 0.5, 1.0, 2.0),
    ("LOW + no stop + TP1.0", lambda c: c["vrank"] < 0.5, 1.0, None),
    ("ALL + trend200 base", lambda c: c["trend200"], 0.5, 2.0),
    ("ALL + stop3", lambda c: True, 0.5, 3.0),
    ("ALL + trend200 + stop3", lambda c: c["trend200"], 0.5, 3.0),
    ("ALL + trend50 + stop3", lambda c: c["trend50"], 0.5, 3.0),
    ("LOW + trend50 + stop3", lambda c: c["vrank"] < 0.5 and c["trend50"], 0.5, 3.0),
    ("LOW + stop3 + TP.75", lambda c: c["vrank"] < 0.5, 0.75, 3.0),
]

L = ["# SPX VRP — trying to make RANK_LOW tradable (variant grid, same 118 cycles, 2026-12-17)", "",
     "EXPLORATORY SEARCH — in-sample; cells are small (n≈30–60). A grid this size will show false positives.",
     "", "| arm | n | mean $ | t | win% | total $ | H1 mean/t | H2 mean/t | stop% |",
     "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
print(f"{'arm':28s} {'n':>4s} {'mean':>8s} {'t':>6s} {'win%':>5s} {'H1 m/t':>14s} {'H2 m/t':>14s}")
for lab, gate, tp, stop in ARMS:
    d = evaluate(cycles, tp=tp, stop=stop, gate=gate)
    s = stats(d)
    if not s:
        print(lab, "n<3"); continue
    h = halves(d)
    L.append(f"| {lab} | {s['n']} | {s['mean']:+.0f} | {s['t']:+.2f} | {s['win']:.0f}% | {s['tot']:+.0f} | "
             f"{h[0]:+.0f}/{h[1]:+.2f} | {h[2]:+.0f}/{h[3]:+.2f} | {s['stop%']:.0f}% |")
    print(f"{lab:28s} {s['n']:4d} {s['mean']:8.0f} {s['t']:6.2f} {s['win']:5.0f} "
          f"{h[0]:7.0f}/{h[1]:4.2f} {h[2]:7.0f}/{h[3]:4.2f}")

(OUT / "spx_vrp_improve.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("wrote", OUT / "spx_vrp_improve.md")
