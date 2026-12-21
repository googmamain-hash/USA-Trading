#!/usr/bin/env python3
"""PEAD on the S&P 500 (500+ names, 2015→2026) — extension of strategies/pead_us_spec.md.
Event: earnings release; D = first session after a 16:00 ET release (or on/after earlier release).
Reaction R = close(D)/close(D-1) - 1. Trigger R>0 -> long at close(D) or open(D+1),
exit at close(D+h). Excess vs SPY over same sessions; 2bp cost. Halves by D.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests"
COST = 0.0002


def main():
    e = pd.read_parquet(ROOT / "data" / "earnings_sp500.parquet")
    e["dt"] = pd.to_datetime(e.datetime, utc=True).dt.tz_convert("America/New_York")
    e["edate"] = e.dt.dt.strftime("%Y-%m-%d")
    e["hour"] = e.dt.dt.hour
    e = e[(e.edate >= "2015-01-01") & (e.edate <= "2026-11-30")]
    print("earnings rows", len(e), "symbols", e.symbol.nunique())

    d = pd.read_parquet(ROOT / "data" / "sp500_daily.parquet")[["symbol", "date", "open", "close"]]
    d = d.sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].set_index("date")["close"]

    by_sym = {}
    for s, g in d.groupby("symbol"):
        dates = g.date.tolist()
        by_sym[s] = (dates, g.open.to_numpy(float), g.close.to_numpy(float), {x: i for i, x in enumerate(dates)})

    rows = []
    for s, ev in e.groupby("symbol"):
        if s not in by_sym:
            continue
        dates, op, cl, _ = by_sym[s]
        darr = np.asarray(dates, dtype="U10")
        for _, r in ev.iterrows():
            i = int(np.searchsorted(darr, r.edate))
            if r.hour >= 16:  # release after 16:00 ET -> first session strictly after
                while i < len(darr) and darr[i] == r.edate:
                    i += 1
            if i < 1 or i >= len(darr):
                continue
            D = str(darr[i])
            rows.append({"symbol": s, "D": D, "react": cl[i] / cl[i - 1] - 1,
                         "closeD": cl[i], "openD1": op[i + 1] if i + 1 < len(dates) else np.nan,
                         "c5": cl[i + 5] if i + 5 < len(dates) else np.nan,
                         "c10": cl[i + 10] if i + 10 < len(dates) else np.nan,
                         "c20": cl[i + 20] if i + 20 < len(dates) else np.nan,
                         "spyD": spy.get(D, np.nan),
                         "spy5": spy.get(dates[i + 5], np.nan) if i + 5 < len(dates) else np.nan,
                         "spy10": spy.get(dates[i + 10], np.nan) if i + 10 < len(dates) else np.nan,
                         "spy20": spy.get(dates[i + 20], np.nan) if i + 20 < len(dates) else np.nan})
    ev = pd.DataFrame(rows).dropna(subset=["c10", "spy10", "spyD"])
    print("events", len(ev), "react>0", int((ev.react > 0).sum()))

    L = ["# PEAD on the S&P 500 (500+ names, 2015-2026) — extension of pead_us_spec.md", "",
         f"events {len(ev)}, reaction>0 {int((ev.react > 0).sum())}", "",
         "| arm | n | mean excess | t | win% | H1 / H2 | symbols+ |", "|---|---:|---:|---:|---:|---|---:|"]
    for arm, mask, h, entry in [("P5 close", ev.react > 0, 5, "closeD"),
                                ("P10 close", ev.react > 0, 10, "closeD"),
                                ("P10 open", ev.react > 0, 10, "openD1"),
                                ("P20 close", ev.react > 0, 20, "closeD"),
                                ("P10_STRONG react>=2%", ev.react >= 0.02, 10, "closeD"),
                                ("N10 react<0 (short)", ev.react < 0, 10, "closeD")]:
        x = ev[mask].dropna(subset=[f"c{h}", f"spy{h}", "spyD", entry])
        ex = ((x[f"c{h}"] / x[entry] - 1) - (x[f"spy{h}"] / x["spyD"] - 1) - COST) * 100
        if arm.startswith("N10"):
            ex = -ex
        if len(ex) < 30:
            continue
        t = ex.mean() / ex.std() * np.sqrt(len(ex))
        mid = sorted(x.D)[len(x) // 2]
        h1 = ex[x.D <= mid]; h2 = ex[x.D > mid]
        per = pd.DataFrame({"s": x.symbol.values, "e": ex.values}).groupby("s").e.mean()
        pos = int((per > 0).sum())
        print(f"{arm:24s} n={len(ex):6d} ex {ex.mean():+.3f}% t {t:+.2f} win {100*(ex>0).mean():.0f}% "
              f"| H1 {h1.mean():+.3f} H2 {h2.mean():+.3f} | sym+ {pos}/{len(per)}")
        L.append(f"| {arm} | {len(ex)} | {ex.mean():+.3f}% | {t:+.2f} | {100*(ex>0).mean():.0f}% | "
                 f"{h1.mean():+.3f} / {h2.mean():+.3f} | {pos}/{len(per)} |")
    (OUT / "pead_sp500_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "pead_sp500_report.md")


if __name__ == "__main__":
    main()
