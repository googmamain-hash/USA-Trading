#!/usr/bin/env python3
"""PEAD — post-earnings reaction drift test (frozen spec strategies/pead_us_spec.md).
10 stocks, 50 quarters each (2015-01 → 2026-11), market-adjusted vs SPY."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    d = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")[["symbol", "date", "open", "close"]].copy()
    d = d.sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = d[d.symbol == "SPY"].set_index("date")["close"]

    e = pd.read_parquet(ROOT / "data" / "earnings_dates.parquet")
    e["dt"] = pd.to_datetime(e.datetime, utc=True).dt.tz_convert("America/New_York")
    e["edate"] = e.dt.dt.strftime("%Y-%m-%d")
    e["hour"] = e.dt.dt.hour
    e = e.dropna(subset=["eps_rep", "eps_est"])
    e["surp"] = (e.eps_rep - e.eps_est) / e.eps_est.abs()
    e = e[(e.edate >= "2015-01-01") & (e.edate <= "2026-11-30") & (~e.symbol.isin(["SPY", "QQQ"]))]

    rows = []
    for s, g in d.groupby("symbol"):
        if s == "SPY":
            continue
        g = g.reset_index(drop=True)
        dates = g.date.tolist()
        for _, ev in e[e.symbol == s].iterrows():
            cand = [x for x in dates if x > ev.edate] if ev.hour >= 16 else [x for x in dates if x >= ev.edate]
            if not cand:
                continue
            D = cand[0]
            i = dates.index(D)
            r = g.iloc[i]
            rec = {"symbol": s, "D": D, "surp": ev.surp, "react": r.close / g.iloc[i - 1].close - 1,
                   "open_D1": g.iloc[i + 1].open if i + 1 < len(g) else np.nan}
            for h in (5, 10, 20):
                if i + h < len(g):
                    rec[f"c{h}"] = g.iloc[i + h].close
                    exd = dates[i + h]
                    rec[f"spy{h}"] = spy.get(exd, np.nan)
            rec["spyD"] = spy.get(D, np.nan)
            rec["closeD"] = r.close
            rows.append(rec)
    ev = pd.DataFrame(rows)
    ev.to_parquet(ROOT / "data" / "pead_events.parquet", index=False)

    arms = {
        "P5": ("react>0", 0, 5, "close"),
        "P10": ("react>0", 0, 10, "close"),
        "P20": ("react>0", 0, 20, "close"),
        "P10_STRONG": ("react>=2%", 0, 10, "close"),
        "P10_OPEN": ("react>0", 1, 10, "open"),
        "N10": ("react<0", 0, 10, "close"),
    }
    L = ["# PEAD — post-earnings reaction drift (frozen strategies/pead_us_spec.md)", ""]
    for name, (trig, open_entry, h, _) in arms.items():
        if trig == "react>0":
            x = ev[ev.react > 0]
        elif trig == "react>=2%":
            x = ev[ev.react >= 0.02]
        else:
            x = ev[ev.react < 0]
        x = x.dropna(subset=[f"c{h}", f"spy{h}", "spyD"])
        if open_entry:
            entry = x.open_D1
            base = x.spyD
        else:
            entry = x.closeD
            base = x.spyD
        ret = (x[f"c{h}"] / entry - 1)
        bench = (x[f"spy{h}"] / base - 1)
        ex = (ret - bench - COST) * 100
        if name == "N10":
            ex = -ex   # short side
        t = ex.mean() / ex.std() * np.sqrt(len(ex))
        mid = sorted(x.D)[len(x) // 2]
        h1 = ex[x.D <= mid]; h2 = ex[x.D > mid]
        per = pd.DataFrame({"symbol": x.symbol.values, "ex": ex.values}).groupby("symbol").ex.agg(["count", "mean"])
        pos = int((per["mean"] > 0).sum())
        print(f"{name:11s} n={len(ex):3d} excess {ex.mean():+.3f}% t {t:+.2f} | H1 {h1.mean():+.3f} H2 {h2.mean():+.3f} | symbols+ {pos}/{len(per)}")
        L += ["", f"## {name}", "",
              f"n={len(ex)}  mean excess={ex.mean():+.3f}%  t={t:+.2f}  H1={h1.mean():+.3f}%  H2={h2.mean():+.3f}%  symbols+ {pos}/{len(per)}", "",
              "| sym | n | mean excess |", "|---|---:|---:|"]
        for sy, rr in per.iterrows():
            L.append(f"| {sy} | {int(rr['count'])} | {rr['mean']:+.3f}% |")
    (OUT / "pead_us_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "pead_us_report.md")


if __name__ == "__main__":
    main()
