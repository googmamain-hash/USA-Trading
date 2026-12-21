#!/usr/bin/env python3
"""LAST30 on the expanded S&P100 universe (3y 1-minute files from the 05:50 batch pull).
Frozen rule: R30 = close(15:59)/close(15:29) - 1; R30 < 0 -> buy 15:59 close, sell next
09:30 open; cost 2bp. Reports n / mean / t / win / H1-H2 / per-symbol breadth / deep arm.
Usage: backtests/last30_sp100.py [--all] [--limit N]
  default = data/lse/*_1m_3y.parquet ; --all adds the original *_1m.parquet (10y names)
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def load(p: Path) -> pd.DataFrame | None:
    d = pd.read_parquet(p)
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= 570) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d["idx"] = (d.et.dt.hour * 60 + d.et.dt.minute - 570).astype(int)
    d = d.sort_values("et")
    P = d.pivot_table(index="date", columns="idx", values="close", aggfunc="last").reindex(columns=range(390)).ffill(axis=1)
    O = d.groupby("date")["open"].first()
    if len(P) < 200:
        return None
    return pd.DataFrame({"date": P.index, "c389": P[389].to_numpy(), "c359": P[359].to_numpy(),
                         "open": O.reindex(P.index).to_numpy()})


def main():
    pat = "*_1m*.parquet" if "--all" in sys.argv else "*_1m_3y.parquet"
    files = sorted(f for f in (ROOT / "data" / "lse").glob(pat)
                   if not re.search(r"_\d+\.parquet$", f.name))  # exclude part files
    if "--limit" in sys.argv:
        files = files[: int(sys.argv[sys.argv.index("--limit") + 1])]
    if not files:
        print("no files matching", pat, "— run the 05:50 batch pull first")
        return 1
    frames = []
    for f in files:
        sym = f.name.split("_1m")[0].lstrip("_")
        d = load(f)
        if d is None:
            continue
        d["symbol"] = sym
        frames.append(d)
    t = pd.concat(frames, ignore_index=True).sort_values(["symbol", "date"])
    t["r30"] = t.c389 / t.c359 - 1
    t["next_open"] = t.groupby("symbol").open.shift(-1)
    t["next_date"] = t.groupby("symbol").date.shift(-1)
    t["net"] = np.where(t.r30 < 0, (t.next_open / t.c389 - 1 - COST) * 100, np.nan)
    sig = t.dropna(subset=["net"]).copy()
    sig["year"] = sig.date.str[:4]

    print(f"files {len(frames)} symbols {t.symbol.nunique()} sessions/sym ~{t.groupby('symbol').date.nunique().median():.0f}")
    print(f"signals {len(sig)}  mean {sig.net.mean():+.3f}%  t {sig.net.mean()/sig.net.std()*np.sqrt(len(sig)):+.2f}  "
          f"win {100*(sig.net>0).mean():.0f}%")
    dates = sorted(sig.date.unique()); mid = dates[len(dates)//2]
    h1 = sig.loc[sig.date <= mid, "net"]; h2 = sig.loc[sig.date > mid, "net"]
    print(f"H1 {h1.mean():+.3f}% (n {len(h1)})  H2 {h2.mean():+.3f}% (n {len(h2)})")
    per = sig.groupby("symbol").net.agg(["count", "mean"])
    print(f"per-symbol positive: {(per['mean']>0).sum()}/{len(per)}")
    print(per.round(3).sort_values("mean", ascending=False).head(20).to_string())
    deep = sig[sig.r30 <= -0.005]
    if len(deep) > 30:
        print(f"deep r30<=-0.5%: n={len(deep)} mean {deep.net.mean():+.3f}% "
              f"t {deep.net.mean()/deep.net.std()*np.sqrt(len(deep)):+.2f}")
    print("by year:"); print(sig.groupby("year").net.agg(["count", "mean"]).round(3).to_string())

    L = ["# LAST30 on expanded S&P100 universe (3y 1m batches)", "",
         f"files {len(frames)}, symbols {t.symbol.nunique()}, signals {len(sig)}, "
         f"mean {sig.net.mean():+.3f}%, t {sig.net.mean()/sig.net.std()*np.sqrt(len(sig)):+.2f}, win {100*(sig.net>0).mean():.0f}%",
         f"H1 {h1.mean():+.3f}% / H2 {h2.mean():+.3f}%; symbols positive {int((per['mean']>0).sum())}/{len(per)}",
         f"deep: n={len(deep)} mean {deep.net.mean():+.3f}%" if len(deep) > 30 else "", "",
         "| symbol | n | mean |", "|---|---:|---:|"]
    for s_, r in per.sort_values("mean", ascending=False).iterrows():
        L.append(f"| {s_} | {int(r['count'])} | {r['mean']:+.3f}% |")
    (OUT / "last30_sp100_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "last30_sp100_report.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
