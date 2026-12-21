#!/usr/bin/env python3
"""SMC mechanical rules on 1-MINUTE bars (frozen spec strategies/smc_1m_spec.md).
Same logic/parameters as the 5m spec (20-bar structure, 10-bar OB search, 30-bar retest
window, 2R target, 1 trade/arm/symbol/day, 2bp round-trip) but computed on 1-minute bars.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LSE = ROOT / "data" / "lse"
OUT = ROOT / "backtests"
sys.path.insert(0, str(ROOT / "backtests"))
import smc_ob_backtest as smc  # noqa: E402

SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
LOOKBACK = smc.LOOKBACK
OB_LOOKBACK = smc.OB_LOOKBACK
RETEST_WINDOW = smc.RETEST_WINDOW


def load(sym):
    f = pd.read_parquet(LSE / f"{sym}_1m.parquet").copy()
    f["et"] = pd.to_datetime(f["time"]).dt.tz_convert("America/New_York")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    f = f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("time").reset_index(drop=True)
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    for c in ("open", "high", "low", "close"):
        f[c] = f[c].astype(float)
    return f


def day_events(g, day, sym):
    h, l, c, o = (g.high.to_numpy(float), g.low.to_numpy(float),
                  g.close.to_numpy(float), g.open.to_numpy(float))
    n = len(g)
    hi20 = pd.Series(h).rolling(LOOKBACK).max().shift(1).to_numpy()
    lo20 = pd.Series(l).rolling(LOOKBACK).min().shift(1).to_numpy()
    out = []
    used = {"OB": False, "SWEEP": False, "CHASE": False}
    for i in range(LOOKBACK, n - 1):
        if not (np.isfinite(hi20[i]) and np.isfinite(lo20[i])):
            continue
        bos_long = c[i] > hi20[i]
        bos_short = c[i] < lo20[i]
        sweep_long = (l[i] < lo20[i]) and (c[i] > lo20[i])
        sweep_short = (h[i] > hi20[i]) and (c[i] < hi20[i])
        if not used["SWEEP"]:
            if sweep_long:
                t = smc.run_trade(g, i, 1, float(c[i]), float(l[i]), day, sym, "SWEEP_RECLAIM",
                                  same_bar_stop=False)
                if t:
                    out.append(t); used["SWEEP"] = True
            elif sweep_short:
                t = smc.run_trade(g, i, -1, float(c[i]), float(h[i]), day, sym, "SWEEP_RECLAIM",
                                  same_bar_stop=False)
                if t:
                    out.append(t); used["SWEEP"] = True
        if (bos_long or bos_short) and not (used["OB"] and used["CHASE"]):
            direction = 1 if bos_long else -1
            k = None
            for j in range(i - 1, max(i - OB_LOOKBACK, -1), -1):
                if (direction == 1 and c[j] < o[j]) or (direction == -1 and c[j] > o[j]):
                    k = j
                    break
            if k is None:
                continue
            ob_hi, ob_lo = float(h[k]), float(l[k])
            entry_retest = ob_hi if direction == 1 else ob_lo
            stop = ob_lo if direction == 1 else ob_hi
            if not used["CHASE"]:
                t = smc.run_trade(g, i, direction, float(c[i]), stop, day, sym, "CHASE")
                if t:
                    out.append(t); used["CHASE"] = True
            if not used["OB"]:
                for jj in range(i + 1, min(i + RETEST_WINDOW + 1, n)):
                    touch = (l[jj] <= entry_retest) if direction == 1 else (h[jj] >= entry_retest)
                    if touch:
                        t = smc.run_trade(g, jj, direction, entry_retest, stop, day, sym, "OB_RETEST")
                        if t:
                            out.append(t); used["OB"] = True
                        break
    return out


def main():
    rows = []
    for sym in SYMS:
        f = load(sym)
        n = 0
        for day, g in f.groupby("date"):
            t = day_events(g.reset_index(drop=True), day, sym)
            rows += t
            n += len(t)
        print(f"[{sym}] sessions={f.date.nunique()} trades={n}", flush=True)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "smc1m_trades.csv", index=False)
    lines = ["# SMC on 1-minute bars — 5 symbols 2017-2026 (spec strategies/smc_1m_spec.md)", "",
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
        print(f"{arm}: n={len(s)} win%={100*(r>0).mean():.0f} totalR={r.sum():+.1f} avgR={r.mean():+.3f} "
              f"PF={pf:.2f} H1={s[s.date<=mid].r.sum():+.1f} H2={s[s.date>mid].r.sum():+.1f}", flush=True)
    s = res[res.arm == "OB_RETEST"].copy()
    if not s.empty:
        lines += ["", "## OB_RETEST by symbol", "", "| sym | n | total R | mean R |", "|---|---:|---:|---:|"]
        for sym, ss in s.groupby("symbol"):
            lines.append(f"| {sym} | {len(ss)} | {ss.r.sum():+.1f} | {ss.r.mean():+.3f} |")
        s["year"] = s.date.str[:4]
        lines += ["", "## OB_RETEST by year", "", "| year | n | total R |", "|---|---:|---:|"]
        for y, ss in s.groupby("year"):
            lines.append(f"| {y} | {len(ss)} | {ss.r.sum():+.1f} |")
    (OUT / "smc1m_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", OUT / "smc1m_report.md")


if __name__ == "__main__":
    main()
