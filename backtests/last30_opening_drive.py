#!/usr/bin/env python3
"""LAST30 opening-drive variants — frozen probe (2026-12-18).

Same signal as strategies/last30_overnight_spec.md (R30 = close 15:59 / close 15:29 − 1 < 0),
but now exits/conditions are driven by the OPENING DRIVE of the next session:
  - exit at 09:30 open (base) vs 09:34, 09:44, 09:59, 10:29, 10:59, next close
  - condition on the signal day's own first-30m direction (opening drive up vs down)
  - condition on the next open's gap sign
Writes backtests/last30_opening_drive_report.md
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LSE = ROOT / "data" / "lse"
OUT = ROOT / "backtests"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
COST = 0.0002
MIN0 = 570


def load(sym):
    d = pd.read_parquet(LSE / f"{sym}_1m.parquet")
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= MIN0) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d["idx"] = (d.et.dt.hour * 60 + d.et.dt.minute - MIN0).astype(int)
    return d.sort_values("et").reset_index(drop=True)


def rows_for(sym):
    d = load(sym)
    P = d.pivot_table(index="date", columns="idx", values="close", aggfunc="last").reindex(columns=range(390)).ffill(axis=1)
    O = d.groupby("date")["open"].first()
    dates = list(P.index)
    out = []
    for i in range(len(dates) - 1):
        dt, nd = dates[i], dates[i + 1]
        entry = float(P.loc[dt, 389])
        if not np.isfinite(entry) or entry <= 0:
            continue
        last30 = float(P.loc[dt, 389] / P.loc[dt, 359] - 1)
        first30 = float(P.loc[dt, 29] / P.loc[dt, 0] - 1)
        r = {"symbol": sym, "date": dt, "nd": nd, "last30": last30, "first30": first30,
             "entry": entry, "open_next": float(O.loc[nd])}
        for nm, idx in [("p09_34", 4), ("p09_44", 14), ("p09_59", 29), ("p10_29", 59),
                        ("p10_59", 89), ("close_next", 389)]:
            r[nm] = float(P.loc[nd, idx]) if idx in P.columns else np.nan
        out.append(r)
    return pd.DataFrame(out)


def stat(x, lab, L):
    x = pd.Series(x).dropna() * 100
    if len(x) < 10:
        return
    h1, h2 = x.iloc[:len(x) // 2], x.iloc[len(x) // 2:]
    print(f"{lab:34s} n={len(x):5d} mean {x.mean():+.3f}% t {x.mean()/x.std()*np.sqrt(len(x)):+.2f} "
          f"H1 {h1.mean():+.3f} H2 {h2.mean():+.3f}")
    L.append(f"| {lab} | {len(x)} | {x.mean():+.3f}% | {x.mean()/x.std()*np.sqrt(len(x)):+.2f} | {h1.mean():+.3f} / {h2.mean():+.3f} |")


def main():
    frames = []
    for s in SYMS:
        try:
            frames.append(rows_for(s))
        except Exception as e:
            print("ERR", s, repr(e)[:200])
    df = pd.concat(frames, ignore_index=True)
    sig = df.last30 < 0
    L = ["# LAST30 — opening-drive variants (spec strategies/last30_opening_drive_spec.md)", "",
         "## A. exit timing after signal (R30<0, buy 15:59 close)", "",
         "| exit | n | mean | t | H1 / H2 |", "|---|---:|---:|---:|---|"]
    for col, nm in [("open_next", "09:30 open (base)"), ("p09_34", "09:34 close (5-min drive)"),
                    ("p09_44", "09:44 close"), ("p09_59", "09:59 close (30-min)"),
                    ("p10_29", "10:29 close"), ("p10_59", "10:59 close"), ("close_next", "next 15:59 close")]:
        stat(df.loc[sig, col] / df.loc[sig, "entry"] - 1 - COST, nm, L)

    L += ["", "## B. signal-day opening drive (first-30m) split", "",
          "| condition | n | mean | t | H1 / H2 |", "|---|---:|---:|---:|---|"]
    stat(df.loc[sig & (df.first30 > 0), "open_next"] / df.loc[sig & (df.first30 > 0), "entry"] - 1 - COST,
         "R30<0 & first30 up (fade)", L)
    stat(df.loc[sig & (df.first30 < 0), "open_next"] / df.loc[sig & (df.first30 < 0), "entry"] - 1 - COST,
         "R30<0 & first30 down (weak day)", L)

    L += ["", "## C. next-open gap sign split (R30<0 nights)", "",
          "| condition | n | mean | t | H1 / H2 |", "|---|---:|---:|---:|---|"]
    g = df.open_next / df.entry - 1
    stat(df.loc[sig & (g > 0), "open_next"] / df.loc[sig & (g > 0), "entry"] - 1 - COST,
         "gap up nights → exit open", L)
    stat(df.loc[sig & (g <= 0), "open_next"] / df.loc[sig & (g <= 0), "entry"] - 1 - COST,
         "gap down nights → exit open", L)
    # hold after gap up to 09:59 vs exit at open
    sub = df.loc[sig & (g > 0)]
    stat(sub.p09_59 / sub.entry - 1 - COST, "gap up nights → hold to 09:59", L)
    sub = df.loc[sig & (g <= 0)]
    stat(sub.p09_59 / sub.entry - 1 - COST, "gap down nights → hold to 09:59", L)

    (OUT / "last30_opening_drive_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "last30_opening_drive_report.md")


if __name__ == "__main__":
    main()
