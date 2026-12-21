#!/usr/bin/env python3
"""LAST30 rule replicated on the XM MT5 broker feed (US500Cash# 1-min, 2018-03 → 2026-12).
Independent data source + instrument (index CFD vs our LSE SPY ETF data) = out-of-source test.
Rule (frozen): R30 = close(15:59 ET)/close(15:29 ET) − 1; R30 < 0 → buy at 15:59 close,
sell at next session's 09:30 ET open; cost 2bp (spread ~0.65 index pts ≈ 1-2bp/side).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    d = pd.read_parquet(ROOT / "data" / "mt5" / "US500Cash_m1.parquet")
    d["dt"] = pd.to_datetime(d["date"], utc=True).dt.tz_convert("America/New_York")
    d["date"] = d.dt.dt.strftime("%Y-%m-%d")
    d["hm"] = d.dt.dt.strftime("%H:%M")
    d = d[(d.tick_volume > 0)].sort_values("dt").reset_index(drop=True)

    # per session: close at 15:59 (or last bar 15:55-15:59), close at 15:29 (or nearest <=), open at 09:30
    rows = []
    for dt_, g in d.groupby("date"):
        g = g.set_index("hm")
        def cl_at(target, lo=None):
            if target in g.index:
                _c = g.loc[target, "close"]
                return float(_c.iloc[0]) if hasattr(_c, "iloc") else float(_c)
            cands = [x for x in g.index if (lo is None or x >= lo) and x <= target]
            return float(g.loc[cands[-1], "close"]) if cands else np.nan
        c59 = cl_at("15:59", "15:55")
        c29 = cl_at("15:29", "15:25")
        _v = g.loc["09:30", "open"] if "09:30" in g.index else np.nan
        o30 = float(_v.iloc[0]) if hasattr(_v, "iloc") else float(_v)
        if not np.isfinite(c59) or not np.isfinite(c29) or not np.isfinite(o30):
            continue
        rows.append({"date": dt_, "c59": c59, "c29": c29, "open30": o30})
    s = pd.DataFrame(rows)
    s["r30"] = s.c59 / s.c29 - 1
    s["next_open"] = s.open30.shift(-1)
    s["net"] = (s.next_open / s.c59 - 1 - COST) * 100

    sig = s.dropna(subset=["net"])[s.dropna(subset=["net"]).r30 < 0]
    x = sig.net
    t = x.mean() / x.std() * np.sqrt(len(x))
    dates = sorted(sig.date); mid = dates[len(dates) // 2]
    h1 = sig.loc[sig.date <= mid, "net"]; h2 = sig.loc[sig.date > mid, "net"]
    base = s.dropna(subset=["net"]).net
    print(f"sessions {len(s)}  signals {len(sig)}  mean {x.mean():+.3f}%  t {t:+.2f}  win {100*(x>0).mean():.0f}%")
    print(f"H1 {h1.mean():+.3f}% (n {len(h1)})  H2 {h2.mean():+.3f}% (n {len(h2)})")
    print(f"baseline all sessions {base.mean():+.3f}% (t {base.mean()/base.std()*np.sqrt(len(base)):+.2f})")
    s["year"] = s.date.str[:4]
    print(sig.assign(year=sig.date.str[:4]).groupby("year").net.agg(["count", "mean"]).round(3).to_string())
    # deep
    deep = sig[sig.r30 <= -0.005]
    if len(deep) > 5:
        print(f"deep r30<=-0.5%: n={len(deep)} mean {deep.net.mean():+.3f}% t {deep.net.mean()/deep.net.std()*np.sqrt(len(deep)):+.2f}")
    L = [f"# LAST30 on XM MT5 broker feed (US500Cash# M1, 2018-03 → 2026-12)", "",
         f"sessions {len(s)}, signals {len(sig)}, mean {x.mean():+.3f}%, t {t:+.2f}, win {100*(x>0).mean():.0f}%",
         f"H1 {h1.mean():+.3f}% / H2 {h2.mean():+.3f}%; baseline (all sessions) {base.mean():+.3f}%",
         f"deep (r30<=-0.5%): n={len(deep)} mean {deep.net.mean():+.3f}%" if len(deep) > 5 else "", "",
         "| year | n | mean |", "|---|---:|---:|"]
    for y, g in sig.assign(year=sig.date.str[:4]).groupby("year"):
        L.append(f"| {y} | {len(g)} | {g.net.mean():+.3f}% |")
    (OUT / "last30_mt5_us500_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "last30_mt5_us500_report.md")


if __name__ == "__main__":
    main()
