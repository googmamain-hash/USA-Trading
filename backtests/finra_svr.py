#!/usr/bin/env python3
"""FINRA short-volume-ratio (SVR) forward-return probe (free data).
Event = symbol-day where SVR crosses an extreme; forward 1/5/20-session returns,
excess vs SPY, 2bp cost. Data: data/finra_shortvol.parquet + data/sp100_daily.parquet.
Spec: strategies/finra_svr_spec.md
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    sv = pd.read_parquet(ROOT / "data" / "finra_shortvol.parquet")
    sv["date"] = pd.to_datetime(sv.Date, format="%Y%m%d").dt.strftime("%Y-%m-%d")
    d = pd.read_parquet(ROOT / "data" / "sp100_daily.parquet").sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = d[d.symbol == "SPY"].set_index("date")["close"] if (d.symbol == "SPY").any() else None
    if spy is None:
        spy = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
        spy = spy[spy.symbol == "SPY"].set_index("date")["close"]
    m = d.merge(sv[["date", "Symbol", "svr"]], left_on=["date", "symbol"], right_on=["date", "Symbol"], how="inner")
    m["svr5"] = m.groupby("symbol").svr.transform(lambda s: s.rolling(5).mean())
    for h in (1, 5, 20):
        m[f"fwd{h}"] = m.groupby("symbol").close.shift(-h) / m.close - 1
    # SPY forward per date (from spy series)
    s = spy.copy(); s.index = pd.to_datetime(s.index)
    for h in (1, 5, 20):
        m[f"spy{h}"] = pd.to_datetime(m.date).map(lambda x: (s.shift(-h).get(x, np.nan) / s.get(x, np.nan) - 1) if (x in s.index and pd.notna(s.shift(-h).get(x, np.nan))) else np.nan)
        m[f"ex{h}"] = (m[f"fwd{h}"] - m[f"spy{h}"]) * 100

    tests = {
        "svr>=0.45": m.svr >= 0.45,
        "svr<=0.25": m.svr <= 0.25,
        "svr5>=0.42": m.svr5 >= 0.42,
        "svr5<=0.30": m.svr5 <= 0.30,
        "svr>=0.45 & price5 up": (m.svr >= 0.45) & (m.close / m.groupby("symbol").close.shift(5) - 1 > 0),
        "svr>=0.45 & price5 down": (m.svr >= 0.45) & (m.close / m.groupby("symbol").close.shift(5) - 1 < 0),
    }
    L = ["# FINRA short-volume-ratio probe (free data, 2019-2026)", ""]
    print("merged rows", len(m), "symbols", m.symbol.nunique())
    for lab, mask in tests.items():
        for h in (1, 5, 20):
            x = m.loc[mask, f"ex{h}"].dropna()
            if len(x) < 30:
                continue
            t = x.mean() / x.std() * np.sqrt(len(x))
            mid = sorted(m.loc[mask, "date"].unique())[len(m.loc[mask, "date"].unique()) // 2]
            h1 = m.loc[mask & (m.date <= mid), f"ex{h}"].dropna(); h2 = m.loc[mask & (m.date > mid), f"ex{h}"].dropna()
            print(f"{lab:26s} h={h:2d} n={len(x):6d} ex {x.mean():+.3f}% t {t:+.2f} win {100*(x>0).mean():.0f}% "
                  f"| H1 {h1.mean():+.3f} H2 {h2.mean():+.3f}")
            L.append(f"| {lab} | {h} | {len(x)} | {x.mean():+.3f}% | {t:+.2f} | {100*(x>0).mean():.0f}% | {h1.mean():+.3f} / {h2.mean():+.3f} |")
    (OUT / "finra_svr_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "finra_svr_report.md")


if __name__ == "__main__":
    main()
