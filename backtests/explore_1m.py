#!/usr/bin/env python3
"""1-minute exploratory battery on the 5 US symbols (2017–2026).
Pre-declared hypotheses; conditional means with t-stats and H1/H2 halves.
Writes docs/explore_1m.md (exploration only — nothing here is a validated edge).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LSE = ROOT / "data" / "lse"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
OUT = ROOT / "docs" / "explore_1m.md"
MIN0 = 570          # 09:30 ET in minutes


def load(sym):
    d = pd.read_parquet(LSE / f"{sym}_1m.parquet")
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= MIN0) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d["idx"] = (d.et.dt.hour * 60 + d.et.dt.minute - MIN0).astype(int)
    return d.sort_values("et").reset_index(drop=True)


def tstat(x):
    x = pd.Series(x).dropna().to_numpy(float)
    if len(x) < 5 or x.std() == 0:
        return len(x), np.nan, np.nan
    return len(x), x.mean(), x.mean() / x.std() * np.sqrt(len(x))


def main():
    L = ["# 1-minute exploration — US 5 symbols, 2017-2026 (exploration only)", ""]
    day_rows = []
    minute_R = []          # per-symbol minute return matrix (dates x 390)
    autocorr = {}

    for sym in SYMS:
        d = load(sym)
        sides = d.groupby("idx").agg(open=("open", "first"), high=("high", "max"),
                                     low=("low", "min"), close=("close", "last"),
                                     vol=("volume", "sum"))
        # pivot matrices
        P = d.pivot_table(index="date", columns="idx", values="close", aggfunc="last")
        H = d.pivot_table(index="date", columns="idx", values="high", aggfunc="max")
        LO = d.pivot_table(index="date", columns="idx", values="low", aggfunc="min")
        V = d.pivot_table(index="date", columns="idx", values="volume", aggfunc="sum")
        P = P.reindex(columns=range(390)).ffill(axis=1)
        H = H.reindex(columns=range(390)).ffill(axis=1)
        LO = LO.reindex(columns=range(390)).ffill(axis=1)
        V = V.reindex(columns=range(390)).fillna(0)
        typ = (H + LO + P) / 3.0
        vwap = (typ * V).cumsum(axis=1) / V.cumsum(axis=1).replace(0, np.nan)
        prev_c = P[389].shift(1)
        g = pd.DataFrame(index=P.index)
        g["symbol"] = sym
        g["open"] = P[0]
        g["close"] = P[389]
        g["high"] = H.max(axis=1)
        g["low"] = LO.min(axis=1)
        g["prev_c"] = prev_c
        g["gap"] = g.open / g.prev_c - 1
        g["r30"] = P[29] / P[0] - 1
        g["rest"] = P[389] / P[29] - 1
        g["last30"] = P[389] / P[359] - 1
        g["r_14_15"] = P[389] / P[269] - 1          # 14:00 -> close
        g["vwap_dev10"] = P[29] / vwap[29] - 1
        g["vol30_rel"] = V.iloc[:, :30].sum(axis=1) / V.sum(axis=1)
        g["vm20"] = V.iloc[:, :30].sum(axis=1).shift(1).rolling(20).mean()
        g["pdh"] = H.max(axis=1).shift(1)
        g["pdl"] = LO.min(axis=1).shift(1)
        g["open_above_pdh"] = g.open > g.pdh
        g["open_below_pdl"] = g.open < g.pdl
        g["day"] = g.close / g.prev_c - 1
        g["intraday"] = g.close / g.open - 1
        g["dow"] = pd.to_datetime(g.index).weekday
        g["fwd_gap"] = g.gap.shift(-1)             # next session's gap
        day_rows.append(g.reset_index())

        # minute-of-day return stats (pooled later)
        r = np.log(P).diff(axis=1)
        r.iloc[:, 0] = np.log(P.iloc[:, 0] / prev_c)     # overnight gap in minute 0
        minute_R.append(("symbol", r))
        ac = r.stack().dropna()
        autocorr[sym] = (ac.autocorr(1), ac.autocorr(5), ac.autocorr(15))

    df = pd.concat(day_rows, ignore_index=True).sort_values(["symbol", "date"]).reset_index(drop=True)
    # halves by date
    dates = np.sort(df.date.unique()); mid = dates[len(dates) // 2]
    df["half"] = np.where(df.date <= mid, "H1", "H2")

    def line(test, mask, ret="rest", scale=100):
        a = df.loc[mask].groupby("symbol")[ret].mean() * scale
        n, m, t = tstat(df.loc[mask, ret] * scale)
        h1 = tstat(df.loc[mask & (df.half == "H1"), ret] * scale)
        h2 = tstat(df.loc[mask & (df.half == "H2"), ret] * scale)
        L.append(f"| {test} | {n:,} | {m:+.2f}bp | t {t:+.2f} | {h1[1]:+.2f} / {h2[1]:+.2f} | "
                 + " ".join(f"{s}:{v:+.1f}" for s, v in a.items()) + " |")

    L += ["## A. Gap (open vs prev close) → intraday (open→close)", "",
          "| bucket | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    df["gq"] = df.groupby("symbol")["gap"].transform(lambda s: pd.qcut(s, 5, labels=False, duplicates="drop"))
    for q in range(5):
        line(f"gap quintile {q+1}", df.gq == q, "intraday")

    L += ["", "## B. First-30m sign → rest of day (10:00→close)", "",
          "| test | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    line("first30 up → rest", df.r30 > 0)
    line("first30 down → rest", df.r30 < 0)

    L += ["", "## C. Last-30m → NEXT session gap", "",
          "| test | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    line("last30 up → next gap", df.last30 > 0, "fwd_gap")
    line("last30 down → next gap", df.last30 < 0, "fwd_gap")
    df["lq"] = df.groupby("symbol")["last30"].transform(lambda s: pd.qcut(s, 5, labels=False, duplicates="drop"))
    for q in range(5):
        line(f"last30 quintile {q+1} → gap", df.lq == q, "fwd_gap")

    L += ["", "## D. VWAP deviation at 10:00 → rest of day", "",
          "| test | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    line("vwap_dev10 > +0.1% → rest", df.vwap_dev10 > 0.001)
    line("vwap_dev10 < -0.1% → rest", df.vwap_dev10 < -0.001)

    L += ["", "## E. Previous day high/low breaks at the open", "",
          "| test | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    line("open above PDH → day", df.open_above_pdh.fillna(False), "day")
    line("open below PDL → day", df.open_below_pdl.fillna(False), "day")
    line("gap>0 → day", df.gap > 0, "day")
    line("gap<0 → day", df.gap < 0, "day")

    L += ["", "## F. Day of week (day return, close→close)", "",
          "| dow | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    for dw, nm in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri"]):
        line(nm, df.dow == dw, "day")

    L += ["", "## G. Afternoon momentum (14:00→close) → next gap", "",
          "| test | n | mean | t | H1 / H2 | per-symbol bp |", "|---|---:|---:|---:|---|---|"]
    line("14:00→close up → next gap", df.r_14_15 > 0, "fwd_gap")
    line("14:00→close down → next gap", df.r_14_15 < 0, "fwd_gap")

    L += ["", "## H. 1-minute autocorrelation (mean-reversion check)", "",
          "| symbol | AR(1) | AR(5) | AR(15) |", "|---|---:|---:|---:|"]
    for s, (a1, a5, a15) in autocorr.items():
        L.append(f"| {s} | {a1:+.4f} | {a5:+.4f} | {a15:+.4f} |")

    # minute-of-day seasonality (pooled across symbols)
    M = pd.concat([m.set_index(r.index) for _, m in minute_R])
    mm = M.mean(axis=0); tt = M.apply(lambda c: c.mean() / c.std() * np.sqrt(c.notna().sum()) if c.std() > 0 else np.nan)
    L += ["", "## I. Minute-of-day seasonality (mean 1m log return by minute, pooled)", "",
          "| minute (ET) | mean | t |", "|---|---:|---:|"]
    ser = pd.DataFrame({"mean": mm, "t": tt}).sort_values("t", ascending=False)
    for idx in list(ser.head(5).index) + list(ser.tail(5).index):
        hm = MIN0 + int(idx)
        L.append(f"| {hm//60:02d}:{hm%60:02d} | {ser.loc[idx,'mean']*1e4:+.2f} bp | {ser.loc[idx,'t']:+.2f} |")

    df.to_parquet(ROOT / "data" / "day_features_1m.parquet", index=False)
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[-40:]))
    print("wrote", OUT)


if __name__ == "__main__":
    main()
