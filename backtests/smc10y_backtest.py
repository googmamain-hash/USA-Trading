#!/usr/bin/env python3
"""SMC 10-year validation on LSE 5-min data — same frozen spec (smc_ob_spec.md),
reusing the exact trade engine from backtests/smc_ob_backtest.py.
Arms: OB_RETEST, CHASE, SWEEP_RECLAIM. Symbols: those already pulled (5).
Usage: python backtests/smc10y_backtest.py [SYM ...]
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LSE = DATA / "lse"
OUT = ROOT / "backtests"
sys.path.insert(0, str(ROOT / "backtests"))
import smc_ob_backtest as smc  # noqa: E402


def load_lse(sym: str) -> pd.DataFrame:
    f = pd.read_parquet(LSE / f"{sym}_5m.parquet").copy()
    f["et"] = pd.to_datetime(f["time"]).dt.tz_convert("America/New_York")
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    f = f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("time").reset_index(drop=True)
    f["open"] = f["open"].astype(float); f["high"] = f["high"].astype(float)
    f["low"] = f["low"].astype(float); f["close"] = f["close"].astype(float)
    return f


def main(syms):
    rows = []
    for sym in syms:
        f = load_lse(sym)
        n = 0
        for day, g in f.groupby("date"):
            t = smc.day_events(g.reset_index(drop=True), day, sym)
            rows += t
            n += len(t)
        print(f"[{sym}] sessions={f.date.nunique()} trades={n}")
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "smc10y_trades.csv", index=False)
    lines = ["# SMC 10-year validation (LSE 5-min, 2016-12 → 2026-12)", "",
             "Same frozen spec as smc_ob_spec.md — 20-bar structure, OB retest, sweep reclaim, chase.",
             "Symbols: " + ", ".join(syms) + f". Sessions: {res.date.nunique()}.", "",
             "| arm | n | win% | total R | avg R | PF | H1 / H2 |", "|---|---:|---:|---:|---:|---:|---|"]
    for arm in ["OB_RETEST", "CHASE", "SWEEP_RECLAIM"]:
        s = res[res.arm == arm]
        if s.empty:
            continue
        r = s.r.to_numpy(float)
        pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
        d = sorted(s.date.unique()); mid = d[len(d) // 2]
        lines.append(f"| {arm} | {len(s)} | {100*(r>0).mean():.0f}% | {r.sum():+.2f} | {r.mean():+.3f} | "
                     f"{pf:.2f} | {s[s.date<=mid].r.sum():+.1f} / {s[s.date>mid].r.sum():+.1f} |")
    lines += ["", "## OB_RETEST by year", "", "| year | n | total R | win% |", "|---|---:|---:|---:|"]
    s = res[res.arm == "OB_RETEST"].copy()
    s["year"] = s.date.str[:4]
    for y, ss in s.groupby("year"):
        r = ss.r.to_numpy(float)
        lines.append(f"| {y} | {len(ss)} | {r.sum():+.1f} | {100*(r>0).mean():.0f}% |")
    lines += ["", "## OB_RETEST by symbol", "", "| sym | n | total R | PF |", "|---|---:|---:|---:|"]
    for sym, ss in s.groupby("symbol"):
        r = ss.r.to_numpy(float)
        pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
        lines.append(f"| {sym} | {len(ss)} | {r.sum():+.1f} | {pf:.2f} |")
    (OUT / "smc10y_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    syms = sys.argv[1:] or ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
    main(syms)
