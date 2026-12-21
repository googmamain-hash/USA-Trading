#!/usr/bin/env python3
"""Exploratory probe: do insider open-market PURCHASES (Form 4 code P) predict
forward excess returns vs SPY? Data: data/edgar/form4_transactions.parquet (2015+).

Event = (symbol, filing_date) with >=1 code-P transaction; entry at next session's open
(after the filing became public); forward at +5/+10/+20 sessions, excess vs SPY; 2bp cost.
Clusters: >=2 distinct insiders purchasing within 10 calendar days (includes event).
Control: sales (code S, first filing per symbol-quarter? just all events) and a
benchmark of random/any-day excess.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    t = pd.read_parquet(ROOT / "data" / "edgar" / "form4_transactions.parquet")
    for c in ("shares", "price"):
        t[c] = pd.to_numeric(t[c], errors="coerce")
    d = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")[["symbol", "date", "open", "close"]]
    d = d.sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = d[d.symbol == "SPY"].set_index("date")["close"]

    def fwd(sym, fdate, h):
        g = d[d.symbol == sym].reset_index(drop=True)
        dates = g.date.tolist()
        i = next((k for k, x in enumerate(dates) if x > fdate), None)
        if i is None or i + h >= len(dates):
            return np.nan, np.nan
        entry = float(g.open.iloc[i]); ex_date = dates[i + h]
        exitp = float(g.close.iloc[i + h])
        s0 = spy.get(dates[i]); s1 = spy.get(ex_date)
        if not (np.isfinite(s0) and np.isfinite(s1) and s0 > 0):
            return np.nan, np.nan
        return exitp / entry - 1 - COST, (exitp / entry - 1) - (s1 / s0 - 1) - COST

    # build events
    P = t[t.code == "P"].copy()
    S = t[t.code == "S"].copy()
    ev = P.groupby(["symbol", "filing_date"]).agg(n_owners=("owner", "nunique"), n_txn=("code", "size"),
                                                    value=("shares", "size")).reset_index()
    ev["value"] = ev["value"] * 0  # placeholder
    ev = ev.sort_values(["symbol", "filing_date"])
    ev["dt"] = pd.to_datetime(ev.filing_date)
    # clusters: >=2 distinct owners cumulated over 10 calendar days per symbol
    ev["cluster"] = 0
    for s, g in ev.groupby("symbol"):
        owners = P[P.symbol == s].groupby("filing_date").owner.apply(lambda x: set(x)).to_dict()
        for i, row in g.iterrows():
            lo = (row["dt"] - pd.Timedelta(days=9)).strftime("%Y-%m-%d")
            o = set()
            for fd in [x for x in owners if lo <= x <= row.filing_date]:
                o |= owners[fd]
            if len(o) >= 2:
                ev.loc[i, "cluster"] = 1
    print("P events", len(ev), "clusters", int(ev.cluster.sum()))
    L = ["# EDGAR Form 4 insider purchases — forward excess return probe (2015-2026, 10 stocks)", ""]
    for label, sub in [("P any", ev), ("P cluster>=2 owners/10d", ev[ev.cluster == 1])]:
        for h in (5, 10, 20):
            res = [fwd(r.symbol, r.filing_date, h) for r in sub.itertuples()]
            ex = pd.Series([x[1] for x in res]).dropna() * 100
            if len(ex) < 3:
                continue
            tstat = ex.mean() / ex.std() * np.sqrt(len(ex))
            mid = sorted(sub.filing_date)[len(sub) // 2]
            h1 = pd.Series([x[1] for x, fd in zip(res, sub.filing_date) if fd <= mid]).dropna() * 100
            h2 = pd.Series([x[1] for x, fd in zip(res, sub.filing_date) if fd > mid]).dropna() * 100
            print(f"{label:24s} h={h:2d} n={len(ex):4d} excess {ex.mean():+.3f}% t {tstat:+.2f} win {100*(ex>0).mean():.0f}% | H1 {h1.mean():+.3f} H2 {h2.mean():+.3f}")
            L += [f"{label} | h={h} | n={len(ex)} | excess {ex.mean():+.3f}% | t {tstat:+.2f} | H1 {h1.mean():+.3f} | H2 {h2.mean():+.3f}"]
    (OUT / "edgar_insider_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "edgar_insider_report.md")


if __name__ == "__main__":
    main()
