#!/usr/bin/env python3
"""Last-30m reversal test — exact implementation of strategies/last30_reversal_spec.md.
Universe: SPY QQQ AAPL MSFT NVDA, LSE 5-min RTH, 2017-01-02 → 2026-12-16.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backtests"))
import explore_lse as ex  # noqa: E402

OUT = ROOT / "backtests"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
COST_BP = 2.0


def main():
    day = {}
    for sym in SYMS:
        f = ex.load(sym)
        g = f.groupby("date")
        d = pd.DataFrame({"open": g["open"].first(), "close": g["close"].last(),
                          "p1525": f[f.hm == "15:25"].set_index("date")["close"]})
        d = d.sort_index()
        d["next_open"] = d["open"].shift(-1)
        d["next_close"] = d["close"].shift(-1)
        d["last30"] = d["close"] / d["p1525"] - 1
        sigma = d["last30"].rolling(20).std().shift(1)
        d["z"] = d["last30"] / sigma
        day[sym] = d

    # build long-format
    rows = []
    for sym in SYMS:
        d = day[sym]
        d = d.loc["2017-01-02":"2026-12-16"].dropna(subset=["last30", "next_open", "z"])
        dd = pd.DataFrame({
            "sym": sym, "date": d.index,
            "fade": -np.sign(d["last30"]),
            "extreme": d["z"].abs() >= 1.0,
            "last30": d["last30"], "z": d["z"],
            "gap": d["next_open"] / d["close"] - 1,
            "close_to_close": d["next_close"] / d["close"] - 1,
        })
        rows.append(dd)
    T = pd.concat(rows, ignore_index=True)

    def arm_stats(sub, retcol, cost=COST_BP):
        # per-symbol returns
        sub = sub.copy()
        sub["ret_bp"] = sub["fade"] * sub[retcol] * 1e4 - cost
        ew = sub.groupby("date")["ret_bp"].mean()
        t = ew.mean() / ew.std() * np.sqrt(len(ew))
        dates = sorted(sub.date.unique()); mid = dates[len(dates) // 2]
        h1 = sub[sub.date <= mid].groupby("date")["ret_bp"].mean()
        h2 = sub[sub.date > mid].groupby("date")["ret_bp"].mean()
        syms = sub.groupby("sym")["ret_bp"].mean()
        return ew, t, h1.mean(), h2.mean(), syms

    arms = {
        "A_FADE_ALL": (T.copy(), "gap"),
        "B_FADE_EXTREME": (T[T["extreme"]].copy(), "gap"),
        "C_FADE_ALL_CLOSE": (T.copy(), "close_to_close"),
    }
    L = ["# Last-30m reversal — 5 symbols, 2017→2026 (frozen spec strategies/last30_reversal_spec.md)", "",
         f"n days: {T.date.nunique()}; cost {COST_BP}bp round trip; entry close, exit next open (arm C: next close).", ""]
    print("n events", len(T), "days", T.date.nunique())

    print("\n=== ARMS (EW daily) ===")
    L += ["## Arm results (EW across 5 symbols)", "",
          "| arm | days | mean bp | t | H1 bp | H2 bp | positive symbols |", "|---|---:|---:|---:|---:|---:|---|"]
    for name, (sub, retcol) in arms.items():
        ew, t, h1, h2, syms = arm_stats(sub, retcol)
        L.append(f"| {name} | {len(ew)} | {ew.mean():+.2f} | {t:+.2f} | {h1:+.2f} | {h2:+.2f} | "
                 f"{(syms > 0).sum()}/5 |")
        print(f"{name}: days {len(ew)} mean {ew.mean():+.2f}bp t {t:+.2f} H1 {h1:+.2f} H2 {h2:+.2f} syms {syms.round(1).to_dict()}")
    # baseline long
    b = T.copy(); b["fade"] = 1
    ew, t, h1, h2, syms = arm_stats(b, "gap")
    L.append(f"| D_BASELINE_LONG | {len(ew)} | {ew.mean():+.2f} | {t:+.2f} | {h1:+.2f} | {h2:+.2f} | {(syms > 0).sum()}/5 |")
    print(f"BASELINE_LONG: days {len(ew)} mean {ew.mean():+.2f}bp t {t:+.2f} H1 {h1:+.2f} H2 {h2:+.2f} syms {syms.round(1).to_dict()}")

    # long / short leg of A
    A = T.copy(); A["ret_bp"] = A["fade"] * A["gap"] * 1e4 - COST_BP
    print("\n=== A legs ===")
    L += ["", "## Arm A legs (long days = weak last30; short days = strong last30)", "",
          "| leg | days | mean bp | t | win% |", "|---|---:|---:|---:|---:|"]
    for lab, s in [("LONG (last30<0)", A[A["last30"] < 0]), ("SHORT (last30>0)", A[A["last30"] > 0])]:
        ew = s.groupby("date")["ret_bp"].mean()
        t = ew.mean() / ew.std() * np.sqrt(len(ew))
        L.append(f"| {lab} | {len(ew)} | {ew.mean():+.2f} | {t:+.2f} | {100*(ew>0).mean():.0f}% |")
        print(lab, f"days {len(ew)} mean {ew.mean():+.2f} t {t:+.2f} win {100*(ew>0).mean():.0f}%")

    # yearly
    print("\n=== by year (A_FADE_ALL) ===")
    A["year"] = A.date.str[:4]
    L += ["", "## Arm A by year", "", "| year | days | mean bp | t |", "|---|---:|---:|---:|"]
    for y, s in A.groupby("year"):
        ew = s.groupby("date")["ret_bp"].mean()
        t = ew.mean() / ew.std() * np.sqrt(len(ew))
        L.append(f"| {y} | {len(ew)} | {ew.mean():+.2f} | {t:+.2f} |")
        print(y, f"{len(ew)} days {ew.mean():+.2f}bp t {t:+.2f}")
    # by symbol
    L += ["", "## Arm A by symbol", "", "| sym | days | mean bp | t |", "|---|---:|---:|---:|"]
    for sym, s in A.groupby("sym"):
        ew = s.groupby("date")["ret_bp"].mean()
        t = ew.mean() / ew.std() * np.sqrt(len(ew))
        L.append(f"| {sym} | {len(ew)} | {ew.mean():+.2f} | {t:+.2f} |")

    # verdict
    ewA, tA, h1A, h2A, symsA = arm_stats(arms["A_FADE_ALL"][0], "gap")
    ewB, tB, h1B, h2B, symsB = arm_stats(arms["B_FADE_EXTREME"][0], "gap")
    ewb, tb, h1b, h2b, symsb = arm_stats(b, "gap")
    promo = (ewA.mean() > 0 and tA >= 2 and h1A > 0 and h2A > 0 and (symsA > 0).sum() >= 4
             and ewA.mean() > ewb.mean())
    L += ["", "## Verdict",
          f"1. FADE_ALL: mean {ewA.mean():+.2f}bp/day (t {tA:+.2f}), H1 {h1A:+.2f} / H2 {h2A:+.2f}, "
          f"symbols positive {(symsA > 0).sum()}/5.",
          f"2. FADE_EXTREME (|z|≥1): mean {ewB.mean():+.2f}bp (t {tB:+.2f}), H1 {h1B:+.2f} / H2 {h2B:+.2f}, n days {ewB.size}.",
          f"3. BASELINE_LONG (overnight drift): mean {ewb.mean():+.2f}bp (t {tb:+.2f}) — fade "
          f"{'beats' if ewA.mean() > ewb.mean() else 'does NOT beat'} the drift benchmark.",
          f"4. Promotion bar: {'MET' if promo else 'NOT MET'}."]
    (OUT / "last30_reversal_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L[-5:]))


if __name__ == "__main__":
    main()
