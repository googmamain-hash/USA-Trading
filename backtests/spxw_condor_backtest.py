#!/usr/bin/env python3
"""SPXW 0DTE iron-condor backtest on the leg-targeted tape (v3).

Fill convention (OHLC has no bid/ask — this is a PROXY, stated not verified):
  * Entry at the OPEN of the first bar at/after the entry ET (actionable price).
    Short legs filled at open, long legs at open, minus $0.10/contract
    slippage (4 legs = $0.40/condor).
  * Intraday marks and TP/SL triggers on bar CLOSEs (last-trade proxy).
    Exit fill = close-mark + $0.40 against us (shorts) / - $0.40 (LONG16).
  * Marks capped at no-arbitrage bounds (condor [0,2w], put spread [0,w]).
TP 50% / SL 200% of net credit (mirror for LONG16). Time exit last bar
<= 15:55 ET. $500 risk/session, 5-wide wings, $9.76/condor fees.
Skip rules (FOMC/CPI, range filter) NOT applied. n=20: exploratory only.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "backtests"

EQUITY = 100_000.0
RISK = 0.005 * EQUITY
FEE_RT = 4 * (1.72 + 0.72)
SLIP = 0.10 * 4          # $0.40/condor each way
MIN_EDGE = 0.75          # minimum net credit/debit: must cover round slip+fees
WING = 5
MULT = 100
ENTRY_MAP = {"0935": "09:35", "0945": "09:45", "1030": "10:30"}


def et(ts: str) -> str:
    return (pd.Timestamp(ts) - pd.Timedelta(hours=5)).strftime("%H:%M")


tape = pd.read_parquet(DATA / "spxw_condor_tape.parquet")
legs_map = json.loads((DATA / "spxw_condor_legs.json").read_text())
daily = pd.read_parquet(DATA / "underlying_daily.parquet")
spx = daily[daily.symbol == "SPX"].set_index("date").sort_index()

ARMS = [
    ("C16", "C16", "0935", "condor", True),
    ("C10", "C10", "0935", "condor", True),
    ("C25", "C25", "0935", "condor", True),
    ("PUT16", "C16", "0935", "putspread", True),
    ("C16_HOLD", "C16", "0935", "condor", False),
    ("C16_0945", "C16", "0945", "condor", True),
    ("C16_1030", "C16", "1030", "condor", True),
    ("LONG16", "C16", "0935", "longcondor", True),
]

CAP = {"condor": 2 * WING, "putspread": WING, "longcondor": 2 * WING}


def px(g: pd.DataFrame, strike: float, typ: str, ts: str, field: str):
    r = g[(g.strike == strike) & (g.type == typ) & (g.ts_utc == ts)]
    return None if r.empty else float(r.iloc[0][field])


def spread_mark(g, legs, kind, t, field):
    """Raw close/open mark of the SHORT structure (cost to close). Capped."""
    typ_of = lambda leg: "call" if leg in ("SC", "LC") else "put"  # noqa: E731
    v = {leg: px(g, k, typ_of(leg), t, field) for leg, k in legs.items()}
    if any(x is None for x in v.values()):
        return None
    m = ((v["SC"] + v["SP"]) - (v["LC"] + v["LP"]) if kind == "condor"
         else v["SP"] - v["LP"])
    return min(max(m, 0.0), CAP[kind])


def long_mark(g, legs, t, field):
    typ_of = lambda leg: "call" if leg in ("SC", "LC") else "put"  # noqa: E731
    v = {leg: px(g, k, typ_of(leg), t, field) for leg, k in legs.items()}
    if any(x is None for x in v.values()):
        return None
    m = (v["SC"] + v["SP"]) - (v["LC"] + v["LP"])
    return min(max(m, 0.0), CAP["longcondor"])


def run_arm(name: str, legset: str, entry_key: str, kind: str, manage: bool):
    rows = []
    entry_et = ENTRY_MAP[entry_key]
    for expiry in sorted(tape.expiry.unique()):
        g = tape[tape.expiry == expiry]
        day = expiry
        L = legs_map[expiry][legset]
        legs = {k: L[k] for k in (["SP", "LP"] if kind == "putspread"
                                  else ["SC", "SP", "LC", "LP"])}
        bars = sorted(t for t in g.ts_utc.unique() if et(t) <= "15:55")
        if not bars:
            rows.append({"date": day, "arm": name, "status": "NO_BARS"})
            continue
        entry_ts = next((t for t in bars if et(t) >= entry_et), None)
        if entry_ts is None:
            rows.append({"date": day, "arm": name, "status": "NO_ENTRY_BAR"})
            continue
        if kind == "longcondor":
            d = spread_mark(g, legs, "condor", entry_ts, "open")
            # long entry: buy inner at open + slip; value proxy via same structure
            if d is None:
                rows.append({"date": day, "arm": name, "status": "NO_PX"})
                continue
            # debit = value of inner-outer at open + slip (we lift the offer)
            debit = d + SLIP
            if debit < MIN_EDGE:
                rows.append({"date": day, "arm": name, "status": "NO_TRADE_COST",
                             "detail": f"debit=${debit*MULT:.0f}"})
                continue
            n = math.floor(RISK / (debit * MULT))
            if n < 1:
                rows.append({"date": day, "arm": name, "status": "NO_TRADE_SIZE",
                             "detail": f"debit=${debit*MULT:.0f}"})
                continue
            exit_v, reason, exit_ts = None, "TIME", bars[-1]
            for t in bars:
                if t <= entry_ts:
                    continue
                m = long_mark(g, legs, t, "close")
                if m is None:
                    continue
                fill = m - SLIP
                if manage and m >= 2.0 * debit:
                    exit_v, reason, exit_ts = max(fill, 0.0), "TARGET", t
                    break
                if manage and m <= 0.5 * debit:
                    exit_v, reason, exit_ts = max(fill, 0.0), "STOP", t
                    break
                exit_v, exit_ts = max(fill, 0.0), t
            pnl = (exit_v - debit) * MULT * n - FEE_RT * n
            rows.append({"date": day, "arm": name, "status": "TRADED", "reason": reason,
                         "n": n, "entry_px": round(debit, 2), "exit_px": round(exit_v, 2),
                         "exit_ts": et(exit_ts), "pnl": round(pnl, 2),
                         "r": round(pnl / RISK, 3), "detail": f"SC{L['SC']}/SP{L['SP']}"})
            continue
        # short premium
        raw = spread_mark(g, legs, kind, entry_ts, "open")
        if raw is None:
            rows.append({"date": day, "arm": name, "status": "NO_PX"})
            continue
        credit = raw - SLIP
        if credit < MIN_EDGE:
            rows.append({"date": day, "arm": name, "status": "NO_TRADE_COST",
                         "detail": f"raw=${raw*MULT:.0f}"})
            continue
        max_loss = CAP[kind] * MULT - credit * MULT
        n = math.floor(RISK / max_loss) if max_loss > 0 else 0
        if n < 1:
            rows.append({"date": day, "arm": name, "status": "NO_TRADE_SIZE",
                         "detail": f"credit=${credit*MULT:.0f}"})
            continue
        exit_v, reason, exit_ts = None, "TIME", bars[-1]
        for t in bars:
            if t <= entry_ts:
                continue
            m = spread_mark(g, legs, kind, t, "close")
            if m is None:
                continue
            fill = m + SLIP
            if manage and m <= 0.5 * credit:
                exit_v, reason, exit_ts = fill, "TARGET", t
                break
            if manage and m >= 2.0 * credit:
                exit_v, reason, exit_ts = fill, "STOP", t
                break
            exit_v, exit_ts = fill, t
        pnl = (credit - exit_v) * MULT * n - FEE_RT * n
        rows.append({"date": day, "arm": name, "status": "TRADED", "reason": reason,
                     "n": n, "entry_px": round(credit, 2), "exit_px": round(exit_v, 2),
                     "exit_ts": et(exit_ts), "pnl": round(pnl, 2),
                     "r": round(pnl / RISK, 3), "detail": f"SC{L['SC']}/SP{L['SP']}"})
    return rows


all_rows = []
for arm in ARMS:
    all_rows += run_arm(*arm)
res = pd.DataFrame(all_rows)
res.to_csv(OUT / "spxw_condor_trades.csv", index=False)
tr = res[res.status == "TRADED"].copy()
print(f"sessions: {tape.expiry.nunique()}, rows: {len(res)}")
print("non-traded:", res[res.status != "TRADED"].groupby(["arm", "status"]).size().to_dict())
print()
for name, *_ in ARMS:
    sub = tr[tr.arm == name]
    if sub.empty:
        print(f"{name}: NO TRADES")
        continue
    r = sub["r"].to_numpy(dtype=float)
    curve = np.cumsum(r)
    dd = float(np.min(curve - np.maximum.accumulate(curve)))
    wins, losses = r[r > 0], r[r < 0]
    pf = float(wins.sum() / abs(losses.sum())) if len(losses) else float("inf")
    d = sorted(sub.date.unique())
    mid = d[len(d) // 2]
    h1 = sub[sub.date <= mid]["r"].sum()
    h2 = sub[sub.date > mid]["r"].sum()
    print(f"{name}: n={len(sub)} win%={100*(r > 0).mean():.1f} avgR={r.mean():+.3f} "
          f"totalR={r.sum():+.2f} PF={pf:.2f} maxDD={dd:.2f}R pnl=${sub.pnl.sum():+.0f}")
    print(f"   reasons: {sub.reason.value_counts().to_dict()}")
    print(f"   H1 ({d[0]}->{mid}): {h1:+.2f}R  H2 ({mid}->{d[-1]}): {h2:+.2f}R")
    w5 = sorted(sub[["date", "r"]].itertuples(index=False), key=lambda x: x[1])[:5]
    print(f"   worst5: {[(x[0], round(float(x[1]), 2)) for x in w5]}")
    s3 = sub[["date", "entry_px", "exit_px", "reason", "detail"]].head(3)
    print(f"   sample: {s3.to_dict('records')}")
print()
sess = sorted(tape.expiry.unique())
spx_sess = spx.loc[spx.index.intersection(sess)]
bh = ((1 + spx_sess["close"].pct_change().fillna(0)).prod() - 1) * 100
print(f"SPX buy-and-hold over the {len(sess)} sessions: {bh:+.2f}%")
