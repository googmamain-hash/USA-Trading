#!/usr/bin/env python3
"""S&P 100 validation of the Form-4 insider purchase signal (frozen probe:
strategies/edgar_insider_spec.md). Reads data/edgar/sp100/form4_transactions.parquet
+ data/sp100_daily.parquet; benchmark SPY from underlying_daily_long.parquet.
Event = (symbol, filing_date) with >=1 code-P transaction. Entry next session open;
excess vs SPY at +5/+10/+20 sessions; 2bp cost. Cluster = >=2 distinct owners buying
within 10 calendar days.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    t = pd.read_parquet(ROOT / "data" / "edgar" / "sp100" / "form4_transactions.parquet")
    d = pd.read_parquet(ROOT / "data" / "sp100_daily.parquet").sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].set_index("date")["close"]

    # map symbol+date -> index per symbol
    by_sym = {}
    for s, g in d.groupby("symbol"):
        dates = g.date.tolist()
        by_sym[s] = (dates, g.open.to_numpy(float), g.close.to_numpy(float), {x: i for i, x in enumerate(dates)})

    def fwd(sym, fdate, h):
        if sym not in by_sym:
            return np.nan
        dates, op, cl, idx = by_sym[sym]
        i = next((k for k, x in enumerate(dates) if x > fdate), None)
        if i is None or i + h >= len(dates):
            return np.nan
        entry = op[i]; exd = dates[i + h]; ex = cl[i + h]
        s0 = spy.get(dates[i]); s1 = spy.get(exd)
        if s0 is None or s1 is None:
            return np.nan
        try:
            s0 = float(s0); s1 = float(s1)
        except Exception:
            return np.nan
        if not (np.isfinite(s0) and np.isfinite(s1) and s0 > 0):
            return np.nan
        return (ex / entry - 1) - (s1 / s0 - 1) - COST

    P = t[t.code == "P"].copy()
    ev = P.groupby(["symbol", "filing_date"]).agg(n_owners=("owner", "nunique"), n_txn=("code", "size")).reset_index()
    # clusters: >=2 distinct owners within 10 days
    ev = ev.sort_values(["symbol", "filing_date"]).reset_index(drop=True)
    cl = []
    for sym, g in P.groupby("symbol"):
        od = g.groupby("filing_date").owner.apply(lambda x: set(x)).to_dict()
        dts = sorted(od)
        for fd in dts:
            lo = (pd.Timestamp(fd) - pd.Timedelta(days=9)).strftime("%Y-%m-%d")
            o = set()
            for x in dts:
                if lo <= x <= fd:
                    o |= od[x]
            cl.append((sym, fd, len(o)))
    cl = pd.DataFrame(cl, columns=["symbol", "filing_date", "owners"])
    ev = ev.merge(cl, on=["symbol", "filing_date"], how="left")
    print("P events", len(ev), "clusters(>=2 owners)", int((ev.owners >= 2).sum()))

    L = ["# S&P 100 — Form-4 insider purchases forward excess (validation probe)", "",
         f"P events {len(ev)}, clusters(>=2 owners/10d) {int((ev.owners>=2).sum())}", ""]
    for label, sub in [("P any", ev), ("P cluster", ev[ev.owners >= 2])]:
        for h in (5, 10, 20):
            ex = pd.Series([fwd(r.symbol, r.filing_date, h) for r in sub.itertuples()]).dropna() * 100
            if len(ex) < 5:
                continue
            ts = ex.mean() / ex.std() * np.sqrt(len(ex))
            mid = sorted(sub.filing_date)[len(sub) // 2]
            h1 = pd.Series([fwd(r.symbol, r.filing_date, h) for r in sub.itertuples()
                            if r.filing_date <= mid]).dropna() * 100
            h2 = pd.Series([fwd(r.symbol, r.filing_date, h) for r in sub.itertuples()
                            if r.filing_date > mid]).dropna() * 100
            print(f"{label:10s} h={h:2d} n={len(ex):4d} ex {ex.mean():+.3f}% t {ts:+.2f} win {100*(ex>0).mean():.0f}% "
                  f"| H1 {h1.mean():+.3f} H2 {h2.mean():+.3f}")
            L.append(f"| {label} | {h} | {len(ex)} | {ex.mean():+.3f}% | {ts:+.2f} | {100*(ex>0).mean():.0f}% | {h1.mean():+.3f} / {h2.mean():+.3f} |")
    (OUT / "edgar_insider_sp100_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "edgar_insider_sp100_report.md")


if __name__ == "__main__":
    main()
