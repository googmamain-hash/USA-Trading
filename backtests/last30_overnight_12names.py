#!/usr/bin/env python3
"""LAST30 overnight — generalization test on the expanded 1m universe (11 names).
Rule (frozen strategies/last30_overnight_spec.md): R30 = close(15:59)/close(15:29) − 1;
R30 < 0 → buy at the 15:59 close, sell at the next session's 09:30 open; cost 2bp.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LSE = ROOT / "data" / "lse"
OUT = ROOT / "backtests"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO"]
NEW = ["TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO"]
COST = 0.0002
MIN0 = 570


def one(sym):
    d = pd.read_parquet(LSE / f"{sym}_1m.parquet")
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= MIN0) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d["idx"] = (d.et.dt.hour * 60 + d.et.dt.minute - MIN0).astype(int)
    P = d.pivot_table(index="date", columns="idx", values="close", aggfunc="last").reindex(columns=range(390)).ffill(axis=1)
    O = d.groupby("date")["open"].first()
    df = pd.DataFrame({"date": P.index, "symbol": sym})
    df["entry"] = P[389].to_numpy(float)
    df["r30"] = (P[389] / P[359] - 1).to_numpy(float)
    df["gap"] = (O.shift(-1) / P[389] - 1).to_numpy(float)
    df["next_date"] = pd.Series(P.index).shift(-1).to_numpy()
    return df.dropna(subset=["r30", "gap"])


def st(x, lab, L):
    x = pd.Series(x).dropna() * 100
    if len(x) < 5:
        return
    print(f"{lab:30s} n={len(x):5d} mean {x.mean():+.3f}% t {x.mean()/x.std()*np.sqrt(len(x)):+.2f} win {100*(x>0).mean():.0f}%")
    L.append(f"| {lab} | {len(x)} | {x.mean():+.3f}% | {x.mean()/x.std()*np.sqrt(len(x)):+.2f} | {100*(x>0).mean():.0f}% |")


def main():
    frames = []
    for s in SYMS:
        try:
            frames.append(one(s))
            print("loaded", s, flush=True)
        except Exception as e:
            print("ERR", s, repr(e)[:200], flush=True)
    df = pd.concat(frames, ignore_index=True)
    df.to_parquet(ROOT / "data" / "last30_12names.parquet", index=False)
    sig = df.r30 < 0
    df["net"] = np.where(sig, df.gap - COST, np.nan)
    L = ["# LAST30 overnight — generalization test, 11 names (5 old + 6 new), 2017-2026", "",
         "| slice | n | mean net | t | win% |", "|---|---:|---:|---:|---:|"]
    st(df.net, "ALL 11", L)
    st(df.loc[df.symbol.isin(NEW)].net, "NEW 6 names", L)
    st(df.loc[~df.symbol.isin(NEW)].net, "OLD 5 names", L)
    L += ["", "## per symbol", "", "| sym | n | mean net | t |", "|---|---:|---:|---:|"]
    for s, g in df.groupby("symbol"):
        x = g.net.dropna()
        L.append(f"| {s} | {len(x)} | {x.mean()*100:+.3f}% | {x.mean()/x.std()*np.sqrt(len(x)):+.2f} |")
        print(f"  {s}: n={len(x)} mean {x.mean()*100:+.3f}% t {x.mean()/x.std()*np.sqrt(len(x)):+.2f}")
    d = df.net.dropna()
    mid = sorted(df.dropna(subset=["net"]).date.unique())[len(df.dropna(subset=["net"]).date.unique()) // 2]
    for h, m in [("H1", df.date <= mid), ("H2", df.date > mid)]:
        x = df.loc[m, "net"].dropna() * 100
        print(f"{h}: n={len(x)} mean {x.mean():+.3f}% t {x.mean()/x.std()*np.sqrt(len(x)):+.2f}")
        L.append(f"\n{h}: n={len(x)} mean {x.mean():+.3f}% t {x.mean()/x.std()*np.sqrt(len(x)):+.2f}")
    deep = df.r30 <= -0.005
    st(df.loc[deep, "net"], "R30<=-0.5% (all 11)", L)
    st(df.loc[deep & df.symbol.isin(NEW), "net"], "R30<=-0.5% NEW 6", L)
    df["year"] = df.date.str[:4]
    L += ["", "| year | n | mean net |", "|---|---:|---:|"]
    for y, g in df.dropna(subset=["net"]).groupby("year"):
        L.append(f"| {y} | {len(g)} | {g.net.mean()*100:+.3f}% |")
    (OUT / "last30_12names_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print("wrote", OUT / "last30_12names_report.md")


if __name__ == "__main__":
    main()
