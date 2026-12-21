#!/usr/bin/env python3
"""Last-30-minute reversal → overnight gap strategy test (frozen spec
strategies/last30_overnight_spec.md). Reads data/day_features_1m.parquet.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def stat(r):
    r = pd.Series(r).dropna().astype(float)
    if len(r) < 2:
        return len(r), np.nan, np.nan, np.nan
    return len(r), r.mean() * 100, r.mean() / r.std() * np.sqrt(len(r)), 100 * (r > 0).mean()


def main():
    df = pd.read_parquet(ROOT / "data" / "day_features_1m.parquet")
    df["year"] = df.date.str[:4].astype(int)
    spy = df[df.symbol == "SPY"].set_index("date")["fwd_gap"]

    L = ["# Last-30m reversal → overnight gap — test (frozen spec strategies/last30_overnight_spec.md)", ""]
    runs = {"R30<0": df.last30 < 0, "R30<-0.1%": df.last30 < -0.001, "R30<-0.2%": df.last30 < -0.002,
            "R30<-0.3%": df.last30 < -0.003, "R30<-0.5%": df.last30 < -0.005,
            "ALL_DAYS(ctrl)": pd.Series(True, index=df.index)}
    for name, mask in runs.items():
        t = df.loc[mask, ["date", "symbol", "last30", "fwd_gap"]].dropna().copy()
        t["net"] = t.fwd_gap - COST
        t["xspy"] = t.net - t.date.map(spy) + COST
        n, m, ts, w = stat(t.net)
        dates = np.sort(t.date.unique()); mid = dates[len(dates) // 2]
        h1 = t.loc[t.date <= mid, "net"]; h2 = t.loc[t.date > mid, "net"]
        print(f"{name:16s} n={n:5d} mean={m:+.3f}% t={ts:+.2f} win={w:.0f}% H1 {h1.mean()*100:+.3f} H2 {h2.mean()*100:+.3f} "
              f"exSPY {t.xspy.mean()*100:+.3f}% t {t.xspy.mean()/t.xspy.std()*np.sqrt(len(t)):+.2f} worst {t.net.min()*100:+.1f}%")
        L += [f"## {name}", "",
              f"n={n}  mean={m:+.3f}%  t={ts:+.2f}  win={w:.0f}%  H1 {h1.mean()*100:+.3f}% / H2 {h2.mean()*100:+.3f}%  "
              f"excess-vs-SPY {t.xspy.mean()*100:+.3f}% (t {t.xspy.mean()/t.xspy.std()*np.sqrt(len(t)):+.2f})  worst {t.net.min()*100:+.2f}%", ""]
        if name == "R30<0":
            t.to_csv(OUT / "last30_overnight_trades.csv", index=False)
            per = t.groupby("symbol").net.agg(["count", "mean"])
            L += ["| symbol | n | mean % |", "|---|---:|---:|"]
            for s, row in per.iterrows():
                L.append(f"| {s} | {int(row['count'])} | {row['mean']*100:+.3f} |")
            L += ["", "| year | n | mean % |", "|---|---:|---:|"]
            for y, g in t.groupby(t.date.str[:4]):
                L.append(f"| {y} | {len(g)} | {g.net.mean()*100:+.3f} |")
            # compounding per symbol (sequential nights, full notional)
            L += ["", "| symbol | compounded 10y | CAGR |", "|---|---:|---:|"]
            for s, g in t.groupby("symbol"):
                yrs = (pd.to_datetime(g.date.max()) - pd.to_datetime(g.date.min())).days / 365.25
                eq = (1 + g.net).prod()
                L.append(f"| {s} | x{eq:.2f} | {100*(eq**(1/yrs)-1):+.1f}%/yr |")
            print("\nper symbol:\n", per.round(4).to_string())
    (OUT / "last30_overnight_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\nwrote", OUT / "last30_overnight_report.md")


if __name__ == "__main__":
    main()
