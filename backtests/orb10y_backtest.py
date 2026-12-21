#!/usr/bin/env python3
"""ORB30 10-year validation on London Strategic Edge 5-min data (LSE, 2016-12→2026-12).
Exact frozen trigger (strategies/orb_atr_spec.md + orb_exits_spec.md):
range 09:30–10:00 ET, skip if range < 0.25×ATR20 (prior day), first 5-min close
outside, stop = opposite edge, 1 trade/session, 1.5c/share/side.
Arms: BREAK (2R), HOLD (time), TP1R (1R), TRAIL (breakeven+1R trail).
ATR20 = prior-day value (no same-day lookahead) — note: the 49-session harness
used same-day ATR; this is the lookahead-free version.
Usage: python backtests/orb10y_backtest.py [SYM ...]
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
LSE = DATA / "lse"
OUT = ROOT / "backtests"

RISK = 500.0
RATE = 0.0001   # 1bp per side of notional (split-adjusted prices make $/share costs distort early years)


def load(sym):
    f = pd.read_parquet(LSE / f"{sym}_5m.parquet").copy()
    f["et"] = pd.to_datetime(f["time"]).dt.tz_convert("America/New_York")
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    f = f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("time").reset_index(drop=True)
    d = f.groupby("date").agg(high=("high", "max"), low=("low", "min"), close=("close", "last"))
    d["atr20_pct"] = ((d.high - d.low) / d.close).rolling(20).mean().shift(1)
    d["prev_close"] = d.close.shift(1)
    return f, d


def run_arm(g, ei, direction, stop0, day, arm):
    entry = float(g.close.iloc[ei]) * (1.0 + direction * RATE)
    R = abs(entry - stop0)
    if R <= 0:
        return None
    shares = math.floor(RISK / R)
    if shares < 1:
        return None
    stop = stop0
    extreme = entry
    tgt = entry + direction * (R if arm == "TP1R" else 2 * R)
    for i in range(ei + 1, len(g)):
        hi, lo = float(g.high.iloc[i]), float(g.low.iloc[i])
        if arm == "TRAIL":
            if direction == 1:
                extreme = max(extreme, hi)
                if (extreme - entry) / R >= 1.0:
                    stop = max(stop, entry, extreme - R)
            else:
                extreme = min(extreme, lo)
                if (entry - extreme) / R >= 1.0:
                    stop = min(stop, entry, extreme + R)
        if direction == 1:
            if lo <= stop:
                ex, reason = stop * (1 - RATE), "STOP"
            elif arm in ("BREAK", "TP1R") and hi >= tgt:
                ex, reason = tgt * (1 - RATE), "TARGET"
            elif i == len(g) - 1:
                ex, reason = float(g.close.iloc[i]) * (1 - RATE), "TIME"
            else:
                continue
        else:
            if hi >= stop:
                ex, reason = stop * (1 + RATE), "STOP"
            elif arm in ("BREAK", "TP1R") and lo <= tgt:
                ex, reason = tgt * (1 + RATE), "TARGET"
            elif i == len(g) - 1:
                ex, reason = float(g.close.iloc[i]) * (1 + RATE), "TIME"
            else:
                continue
        pnl = direction * (ex - entry) * shares
        return {"date": day, "arm": arm, "dir": "L" if direction == 1 else "S",
                "entry": round(entry, 2), "stop": round(stop0, 2), "exit": round(ex, 2),
                "reason": reason, "shares": shares, "r": round(pnl / RISK, 3),
                "pnl": round(pnl, 2)}
    return None


def run(syms):
    all_rows = []
    for sym in syms:
        f, d = load(sym)
        rows, skips = [], {"NO_ATR": 0, "NO_RANGE": 0, "TIGHT": 0, "NO_BREAK": 0}
        for day, g in f.groupby("date"):
            g = g.reset_index(drop=True)
            if day not in d.index or not np.isfinite(d.loc[day, "atr20_pct"]):
                skips["NO_ATR"] += 1; continue
            atr_dollar = float(d.loc[day, "atr20_pct"] * d.loc[day, "prev_close"])
            rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
            if len(rb) < 2:
                skips["NO_RANGE"] += 1; continue
            hi, lo = float(rb.high.max()), float(rb.low.min())
            if hi - lo < 0.25 * atr_dollar:
                skips["TIGHT"] += 1; continue
            cands = g[g.hm >= "10:00"].reset_index(drop=True)
            took = False
            for i, r in cands.iterrows():
                if r.close > hi or r.close < lo:
                    dd = 1 if r.close > hi else -1
                    gg = pd.concat([g[(g.hm >= "09:30") & (g.hm < "10:00")], cands]).reset_index(drop=True)
                    stop0 = lo if dd == 1 else hi
                    for arm in ["BREAK", "HOLD", "TP1R", "TRAIL"]:
                        t = run_arm(gg, len(rb) + i, dd, stop0, day, arm)
                        if t:
                            t["symbol"] = sym
                            rows.append(t)
                    took = True
                    break
            if not took:
                skips["NO_BREAK"] += 1
        res = pd.DataFrame(rows)
        all_rows.append(res)
        print(f"[{sym}] sessions={f.date.nunique()} trades/arm={len(res)//4 if len(res) else 0} skips={skips}")
    res = pd.concat(all_rows, ignore_index=True)
    res.to_csv(OUT / "orb10y_trades.csv", index=False)

    lines = ["# ORB30 — 10-year validation (LSE 5-min, 2016-12 → 2026-12)", "",
             "Frozen trigger (orb_atr_spec + orb_exits_spec), lookahead-free prior-day ATR20.",
             "Symbols: " + ", ".join(syms) + f". Sessions: {res.date.nunique() if len(res) else 0}.", ""]
    print("\n=== POOLED ===")
    lines += ["## Pooled", "", "| arm | n | win% | total R | avg R | PF | H1 / H2 |", "|---|---:|---:|---:|---:|---:|---|"]
    for arm in ["BREAK", "HOLD", "TP1R", "TRAIL"]:
        s = res[res.arm == arm]
        r = s.r.to_numpy(float)
        pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
        dates = sorted(s.date.unique()); mid = dates[len(dates) // 2]
        line = (f"| {arm} | {len(s)} | {100*(r>0).mean():.0f}% | {r.sum():+.2f} | {r.mean():+.3f} | "
                f"{pf:.2f} | {s[s.date<=mid].r.sum():+.1f} / {s[s.date>mid].r.sum():+.1f} |")
        lines.append(line); print(line)
    print("\n=== PER SYMBOL (BREAK / HOLD) ===")
    lines += ["", "## Per symbol", "", "| sym | arm | n | win% | total R | PF |", "|---|---|---:|---:|---:|---:|"]
    for sym in syms:
        for arm in ["BREAK", "HOLD"]:
            s = res[(res.symbol == sym) & (res.arm == arm)]
            if s.empty: continue
            r = s.r.to_numpy(float)
            pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
            line = f"| {sym} | {arm} | {len(s)} | {100*(r>0).mean():.0f}% | {r.sum():+.1f} | {pf:.2f} |"
            lines.append(line); print(line)
    print("\n=== BY YEAR (BREAK) ===")
    lines += ["", "## By year (BREAK)", "", "| year | n | total R | win% |", "|---|---:|---:|---:|"]
    s = res[res.arm == "BREAK"].copy()
    s["year"] = s.date.str[:4]
    for y, ss in s.groupby("year"):
        r = ss.r.to_numpy(float)
        line = f"| {y} | {len(ss)} | {r.sum():+.1f} | {100*(r>0).mean():.0f}% |"
        lines.append(line); print(line)
    (OUT / "orb10y_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    syms = sys.argv[1:] or ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
    run(syms)
