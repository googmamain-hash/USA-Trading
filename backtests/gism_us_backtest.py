#!/usr/bin/env python3
"""GISM on US data — exact implementation of strategies/gism_us_spec.md.
Replica of GISM DHAN Indicator logic (EMA5/13, ATR14 Wilder, dual-TF, I-Flow gate)
tested on LSE 5-min RTH data, 5 symbols, 2017-01 → 2026-12.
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
COST_RT = 0.0002
ATR_N = 14
FLAT_PCT = 0.0005


def atr_wilder(high, low, close, n=ATR_N):
    prev = np.concatenate([[close[0]], close[:-1]])
    tr = np.maximum(high - low, np.maximum(np.abs(high - prev), np.abs(low - prev)))
    return pd.Series(tr).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy()


def ema(x, span):
    return pd.Series(x).ewm(span=span, adjust=False).mean().to_numpy()


def prep(sym: str):
    f = ex.load(sym)
    f = f.sort_values("et").reset_index(drop=True)
    f["is_last"] = f["hm"] == "15:55"
    close = f["close"].to_numpy(float)
    high = f["high"].to_numpy(float)
    low = f["low"].to_numpy(float)
    vol = f["volume"].to_numpy(float)
    e5 = ema(close, 5); e13 = ema(close, 13)
    s5 = np.where(e5 > e13, 1, np.where(e5 < e13, -1, 0))
    a5 = atr_wilder(high, low, close)

    # 15-min bars
    blk = f["et"].dt.floor("15min")
    g = f.groupby(blk).agg(o=("open", "first"), h=("high", "max"), l=("low", "min"),
                           c=("close", "last"), end=("et", "last")).reset_index().rename(columns={"et": "blk"})
    b15e5 = ema(g["c"].to_numpy(float), 5); b15e13 = ema(g["c"].to_numpy(float), 13)
    g["s15"] = np.where(b15e5 > b15e13, 1, np.where(b15e5 < b15e13, -1, 0))
    g["a15"] = atr_wilder(g["h"].to_numpy(float), g["l"].to_numpy(float), g["c"].to_numpy(float))
    # map: for each 5-min bar, most recent COMPLETED 15m block (end <= et)
    m = pd.merge_asof(f[["et"]].sort_values("et"), g[["end", "s15", "a15"]].sort_values("end"),
                      left_on="et", right_on="end", direction="backward")
    s15 = m["s15"].fillna(0).to_numpy(float).astype(int)
    a15 = m["a15"].fillna(0).to_numpy(float)
    atr = np.maximum(a5, a15)
    confirmed = np.where((s5 == s15) & (s5 != 0), s5, 0)

    # I-Flow: signed volume, rolling 100 window cumulative, EMA8, slope, flat threshold
    d = np.diff(close, prepend=close[0])
    sv = np.where(d > 0, vol, np.where(d < 0, -vol, 0.0))
    cum = np.cumsum(sv)
    window = cum - np.concatenate([np.zeros(100), cum[:-100]])   # sum of last 100 signed vols
    sm = pd.Series(window).ewm(span=8, adjust=False).mean().to_numpy()
    slope = np.diff(sm, prepend=sm[0])
    ref = pd.Series(np.abs(sm)).rolling(20, min_periods=5).mean().to_numpy()
    thr = FLAT_PCT * np.nan_to_num(ref)
    iflow = np.where((slope > 0) & (np.abs(slope) >= thr), 1,
                     np.where((slope < 0) & (np.abs(slope) >= thr), -1, 0))
    action = ((confirmed != 0) & (iflow == confirmed)).astype(bool)
    return {"et": f["et"], "date": f["date"].to_numpy(), "hm": f["hm"].to_numpy(),
            "is_last": f["is_last"].to_numpy(), "high": high, "low": low, "close": close,
            "confirmed": confirmed, "s5": s5, "iflow": iflow, "action": action, "atr": atr}


def simulate(sym, d, gate, direction, target_mult):
    n = len(d["close"])
    hi, lo, cl = d["high"], d["low"], d["close"]
    hm = d["hm"]; dates = d["date"]; is_last = d["is_last"]
    atr = d["atr"]; conf = d["confirmed"]; s5 = d["s5"]
    trades = []
    pos = None
    for i in range(1, n):
        g = bool(gate[i]); gprev = bool(gate[i - 1]); dirn = int(direction[i])
        if pos is not None:
            dd = pos["dir"]; stop = pos["stop"]; tgt = pos["tgt"]
            ex = None; rs = None
            if dd == 1:
                if lo[i] <= stop: ex, rs = stop, "STOP"
                elif hi[i] >= tgt: ex, rs = tgt, "TARGET"
            else:
                if hi[i] >= stop: ex, rs = stop, "STOP"
                elif lo[i] <= tgt: ex, rs = tgt, "TARGET"
            if ex is None and conf[i] != 0 and conf[i] != dd:
                ex, rs = cl[i], "FLIP"
            if ex is None and is_last[i]:
                ex, rs = cl[i], "EOD"
            if ex is not None:
                risk = pos["risk"]
                gross = dd * (ex - pos["entry"]) / risk
                cost = COST_RT * pos["entry"] / risk
                trades.append({"symbol": sym, "date": dates[pos["i"]], "dir": dd,
                               "entry": pos["entry"], "exit": ex, "reason": rs,
                               "risk": risk, "r": gross - cost,
                               "bars": i - pos["i"]})
                pos = None
        if pos is None and g and (not gprev or dirn != int(direction[i - 1])) and dirn != 0:
            if is_last[i]:
                continue
            risk = float(atr[i]) * 1.5
            if not np.isfinite(risk) or risk <= 0:
                continue
            entry = float(cl[i])
            pos = {"i": i, "dir": dirn, "entry": entry, "risk": risk,
                   "stop": entry - dirn * risk, "tgt": entry + dirn * target_mult * risk}
    return pd.DataFrame(trades)


def stats(t):
    if len(t) < 2:
        return {"n": len(t), "mean": np.nan, "t": np.nan, "win": np.nan, "tot": np.nan, "pf": np.nan}
    r = t.r.to_numpy(float)
    pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
    return {"n": len(r), "mean": r.mean(), "t": r.mean() / r.std() * np.sqrt(len(r)) if r.std() > 0 else np.nan,
            "win": 100 * (r > 0).mean(), "tot": r.sum(), "pf": pf}


def main():
    data = {s: prep(s) for s in SYMS}
    print("prepared", list(data))

    adv = lambda d: d["action"]
    cnf = lambda d: (d["confirmed"] != 0)
    act5 = lambda d: (d["s5"] != 0) & (d["iflow"] == d["s5"])

    arms = {
        "A_GISM_1R": (adv, "confirmed", 1.0),
        "B_GISM_3R": (adv, "confirmed", 3.0),
        "C_NOFLOW_1R": (cnf, "confirmed", 1.0),
        "D_5M_1R": (act5, "s5", 1.0),
    }
    L = ["# GISM on US — 5 symbols, 2017-01 → 2026-12 (frozen spec strategies/gism_us_spec.md)", ""]
    for name, (gatef, dirf, tm) in arms.items():
        frames = []
        for s in SYMS:
            d = data[s]
            frames.append(simulate(s, d, gatef(d), d[dirf], tm))
        t = pd.concat(frames, ignore_index=True)
        t.to_csv(OUT / f"gism_{name.lower()}_trades.csv", index=False)
        st = stats(t)
        dates = sorted(t.date.unique()) if len(t) else []
        mid = dates[len(dates) // 2] if dates else None
        h1 = t[t.date <= mid] if len(t) and mid else t
        h2 = t[t.date > mid] if len(t) and mid else t
        s1 = stats(h1); s2 = stats(h2)
        print(f"\n{name}: n={st['n']} win%={st['win']:.0f} totalR={st['tot']:+.1f} avgR={st['mean']:+.3f} "
              f"t={st['t']:+.2f} PF={st['pf']:.2f} | H1 {s1['tot']:+.1f} H2 {s2['tot']:+.1f}")
        per = t.groupby("symbol").r.agg(["count", "sum", "mean"])
        print(per.round(2).to_string())
        exr = t.reason.value_counts().to_dict()
        print("exits", exr)
        L += ["", f"## {name}", "",
              f"n={st['n']}  win%={st['win']:.0f}  totalR={st['tot']:+.1f}  avgR={st['mean']:+.3f}  t={st['t']:+.2f}  PF={st['pf']:.2f}",
              f"H1 totalR {s1['tot']:+.1f} / H2 {s2['tot']:+.1f}; exits {exr}", "",
              "| symbol | n | total R | mean R |", "|---|---:|---:|---:|"]
        for s, row in per.iterrows():
            L.append(f"| {s} | {int(row['count'])} | {row['sum']:+.1f} | {row['mean']:+.3f} |")
        t["year"] = t.date.str[:4]
        L += ["", "| year | n | total R |", "|---|---:|---:|"]
        for y, g in t.groupby("year"):
            L.append(f"| {y} | {len(g)} | {g.r.sum():+.1f} |")
    (OUT / "gism_us_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\nwrote", OUT / "gism_us_report.md")


if __name__ == "__main__":
    main()
