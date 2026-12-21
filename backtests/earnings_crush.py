#!/usr/bin/env python3
"""Earnings-day volatility crush — exact implementation of strategies/earnings_crush_spec.md.
Reads data/lse/earn/*.parquet (LSE us_options daily candles) + manifest.
Outputs backtests/earnings_crush_trades.csv and backtests/earnings_crush_report.md.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
EARN = DATA / "lse" / "earn"
OUT = ROOT / "backtests"

SLIP = 0.05           # $/share per leg per side
COMM = 0.65           # $/contract per fill
COST_NAKED = 4 * SLIP * 100 + 4 * COMM      # 2 legs x 2 sides
COST_WINGED = 8 * SLIP * 100 + 8 * COMM     # 4 legs x 2 sides
COST_NAKED10 = 4 * 0.10 * 100 + 4 * COMM


def parse_occ(sym: str):
    t = sym.strip()[-15:]
    return ("call" if t[6] == "C" else "put"), int(t[7:]) / 1000.0


def main():
    man = json.loads((EARN / "manifest.json").read_text())
    ev = pd.DataFrame([v for v in man.values() if v.get("status") == "ok"])
    dly = pd.read_parquet(DATA / "underlying_daily_long.parquet")
    spot_tab = dly.pivot_table(index="date", columns="symbol", values="close")
    rows, skipped = [], {"NO_FILE": 0, "NO_SPOT": 0, "NO_ATM": 0, "NO_WING": 0}

    for _, e in ev.iterrows():
        sym, d, ex1, ex2, ex = e["symbol"], e["date"], e["exit1"], e.get("exit2"), e["expiry"]
        f = ROOT / e["file"]
        if not f.exists():
            skipped["NO_FILE"] += 1; continue
        if d not in spot_tab.index or sym not in spot_tab.columns or not np.isfinite(spot_tab.loc[d, sym]):
            skipped["NO_SPOT"] += 1; continue
        S = float(spot_tab.loc[d, sym])
        df = pd.read_parquet(f)
        df["date"] = df["date"].astype(str)
        dates = [x for x in [d, ex1, ex2] if x]
        df = df[df.date.isin(dates)]
        if df.empty:
            skipped["NO_ATM"] += 1; continue
        px = df.pivot_table(index="symbol", columns="date", values="close", aggfunc="last")
        typ, strike = zip(*[parse_occ(s) for s in px.index])
        P = pd.DataFrame({"type": typ, "strike": strike}, index=px.index)
        P["pD"] = px.get(d); P["p1"] = px.get(ex1)
        P["p2"] = px.get(ex2) if ex2 else np.nan
        both = P.reset_index().pivot_table(index="strike", columns="type", values=["pD", "p1", "p2"])

        def gv(kk, col, typ):
            try:
                v = both.loc[kk, (col, typ)]
                return float(v) if np.isfinite(v) else np.nan
            except (KeyError, TypeError):
                return np.nan

        # candidates: strikes with call & put prices on D and D+1
        cands = []
        for kk in both.index:
            vals = [gv(kk, "pD", "call"), gv(kk, "pD", "put"), gv(kk, "p1", "call"), gv(kk, "p1", "put")]
            if all(np.isfinite(vals)):
                cands.append((abs(kk - S), kk))
        if not cands:
            skipped["NO_ATM"] += 1; continue
        cands.sort()
        k = cands[0][1]
        prem = gv(k, "pD", "call") + gv(k, "pD", "put")
        out1 = gv(k, "p1", "call") + gv(k, "p1", "put")
        pnl = (prem - out1) * 100 - COST_NAKED
        pnl10 = (prem - out1) * 100 - COST_NAKED10
        # T2 (naked, exit D+2)
        pnl_t2 = np.nan
        if ex2 and np.isfinite(gv(k, "p2", "call")) and np.isfinite(gv(k, "p2", "put")):
            pnl_t2 = (prem - (gv(k, "p2", "call") + gv(k, "p2", "put"))) * 100 - COST_NAKED
        # wings
        calls = P[(P.type == "call") & np.isfinite(P.pD) & np.isfinite(P.p1)]
        puts = P[(P.type == "put") & np.isfinite(P.pD) & np.isfinite(P.p1)]
        cw = calls[calls.strike >= 1.05 * S].sort_values("strike").head(1)
        pw = puts[puts.strike <= 0.95 * S].sort_values("strike", ascending=False).head(1)
        pnl_w, r_w, maxloss = np.nan, np.nan, np.nan
        if len(cw) and len(pw):
            kw, kwp = float(cw.strike.iloc[0]), float(pw.strike.iloc[0])
            net_in = prem - float(cw.pD.iloc[0] + pw.pD.iloc[0])
            net_out = out1 - float(cw.p1.iloc[0] + pw.p1.iloc[0])
            pnl_w = (net_in - net_out) * 100 - COST_WINGED
            maxloss = max(kw - k, k - kwp, 1e-9) - net_in
            if maxloss > 0:
                r_w = pnl_w / (maxloss * 100)
            else:
                maxloss = np.nan
        else:
            skipped["NO_WING"] += 1
        rows.append({"symbol": sym, "date": d, "expiry": ex, "dte": int(e["dte"]), "strike": k,
                     "spot": S, "prem": prem, "pnl": pnl, "pnl10": pnl10, "pnl_t2": pnl_t2,
                     "pnl_w": pnl_w, "r_w": r_w, "maxloss": maxloss,
                     "implied_move_pct": prem / S * 100,
                     "realized_move_pct": (abs(float(spot_tab.loc[ex1, sym]) / S - 1) * 100)
                     if (ex1 in spot_tab.index and sym in spot_tab.columns and np.isfinite(spot_tab.loc[ex1, sym])) else np.nan})
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "earnings_crush_trades.csv", index=False)

    def st(x):
        x = pd.Series(x).dropna()
        return len(x), x.mean() if len(x) else np.nan, x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 1 else np.nan, \
               100 * (x > 0).mean() if len(x) else np.nan, x.sum() if len(x) else np.nan

    L = ["# Earnings-day vol crush — 10 names, 2021→2026 (LSE option candles)", "",
         f"Spec: strategies/earnings_crush_spec.md (frozen 2026-12-17). Events: {len(res)}; "
         f"skipped: {skipped}. Costs naked ${COST_NAKED:.2f} (slip $0.05/leg/side + $0.65/contract); "
         f"winged ${COST_WINGED:.2f}.", "",
         "## E1. Pooled (per 1-lot structure)", "",
         "| arm | n | mean $ | t | win% | total $ |", "|---|---:|---:|---:|---:|---:|"]
    for lab, col in [("NAKED (slip .05)", "pnl"), ("NAKED (slip .10)", "pnl10"),
                     ("T2 exit D+2", "pnl_t2"), ("WINGED", "pnl_w")]:
        n, m, t, w, tot = st(res[col])
        L.append(f"| {lab} | {n} | {m:+.0f} | {t:+.2f} | {w:.0f}% | {tot:+.0f} |")
    n, m, t, w, tot = st(res.r_w)
    L += ["", f"WINGED in R: n={n} meanR={m:+.3f} t={t:+.2f} win%={w:.0f}% totalR={tot:+.1f}", ""]

    # implied vs realized
    im = res.implied_move_pct.dropna(); rm = res.realized_move_pct.dropna()
    L += ["## E2. Implied vs realized move (diagnostic)", "",
          f"Mean implied move (straddle/spot) {im.mean():.2f}% vs mean |realized D→D+1| {rm.mean():.2f}%; "
          f"realized < implied in {100*(rm < im.reindex(rm.index)).mean():.0f}% of events.", ""]

    # halves / per symbol / per year
    dates = sorted(res.date.unique()); mid = dates[len(dates) // 2]
    L += ["## E3. Halves, symbols, years (NAKED $)", "",
          "| split | n | mean $ | t | win% | total $ |", "|---|---:|---:|---:|---:|---:|"]
    for lab, s in [("H1", res[res.date <= mid]), ("H2", res[res.date > mid])]:
        nn, mm, tt, ww, tott = st(s.pnl); L.append(f"| {lab} | {nn} | {mm:+.0f} | {tt:+.2f} | {ww:.0f}% | {tott:+.0f} |")
    for sym, s in res.groupby("symbol"):
        nn, mm, tt, ww, tott = st(s.pnl); L.append(f"| {sym} | {nn} | {mm:+.0f} | {tt:+.2f} | {ww:.0f}% | {tott:+.0f} |")
    res["year"] = res.date.str[:4]
    for y, s in res.groupby("year"):
        nn, mm, tt, ww, tott = st(s.pnl); L.append(f"| {y} | {nn} | {mm:+.0f} | {tt:+.2f} | {ww:.0f}% | {tott:+.0f} |")
    L.append("")

    nn, mm, tt, ww, tott = st(res.pnl); n2, m2, t2, w2, tot2 = st(res.pnl_w)
    h1 = st(res[res.date <= mid].pnl); h2 = st(res[res.date > mid].pnl)
    promo = (h1[1] > 0 and h2[1] > 0 and abs(tt) >= 2 and n2 > 0 and m2 > 0 and len(res) >= 100)
    nsym_pos = sum(1 for _, s in res.groupby("symbol") if st(s.pnl)[1] > 0)
    L += ["## Verdict",
          f"1. NAKED: mean {mm:+.0f} $/straddle (t {tt:+.2f}), win {ww:.0f}%, total {tott:+.0f} $ over {nn} events; "
          f"with $0.10 slip mean {st(res.pnl10)[1]:+.0f} $.",
          f"2. WINGED: mean {m2:+.0f} $ (t {t2:+.2f}, win {w2:.0f}%), mean R {st(res.r_w)[1]:+.3f} → "
          f"{'positive' if m2 > 0 else 'negative'} after wings.",
          f"3. Halves NAKED: H1 {h1[1]:+.0f} $, H2 {h2[1]:+.0f} $ (both positive: {h1[1] > 0 and h2[1] > 0}); "
          f"names positive: {nsym_pos}/{res.symbol.nunique()}.",
          f"4. Promotion bar: {'MET' if promo else 'NOT MET'} → "
          + ("candidate; needs OOS/next data" if promo else "earnings crush is not a validated edge on this sample"),
          "5. Caveats: daily option candle 'close' = last trade of the day (stale-print risk); no bid/ask; "
          f"AMC-only events; 1-3 DTE expiries; n={nn} events; H1/H2 is time, not regime."]
    (OUT / "earnings_crush_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
