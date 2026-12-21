#!/usr/bin/env python3
"""GISM "Dhan Indicator" base replica on US 1-minute data (3m + 5m dual-TF).
Implements strategies/gism_base_us_spec.md (FROZEN 2026-12-18).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LSE = ROOT / "data" / "lse"
OUT = ROOT / "backtests"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
COST_RT = 0.0002
ATR_N = 14
MIN_BODY_FRAC = 0.4 / 100.0
SL_MULT = 1.5
FLAT_THR = 0.5


def load_1m(sym):
    d = pd.read_parquet(LSE / f"{sym}_1m.parquet")
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= 570) & (hm < 960)].copy()          # 09:30–15:59 ET
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    return d.sort_values("et").reset_index(drop=True)


def bars(d, tf_min):
    blk = d.et.dt.floor(f"{tf_min}min")
    g = d.groupby(blk).agg(open=("open", "first"), high=("high", "max"), low=("low", "min"),
                           close=("close", "last"), volume=("volume", "sum")).reset_index()
    g = g.rename(columns={"et": "blk"})
    g["end"] = g["blk"] + pd.Timedelta(minutes=tf_min)
    g["date"] = g["blk"].dt.strftime("%Y-%m-%d")
    return g.sort_values("blk").reset_index(drop=True)


def atr_wilder(h, l, c, n=ATR_N):
    prev = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev), np.abs(l - prev)))
    return pd.Series(tr).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy()


def sig_of(g):
    c, o = g.close.to_numpy(float), g.open.to_numpy(float)
    h, l = g.high.to_numpy(float), g.low.to_numpy(float)
    a = atr_wilder(h, l, c)
    mb = a * MIN_BODY_FRAC
    body = np.abs(c - o)
    ph = np.concatenate([[np.nan], h[:-1]])
    pl = np.concatenate([[np.nan], l[:-1]])
    with np.errstate(invalid="ignore"):
        bull = (c > o) & (body >= mb) & (c > ph)
        bear = (c < o) & (body >= mb) & (c < pl)
    s = np.where(bull & ~bear, 1, np.where(bear & ~bull, -1, 0)).astype(int)
    return s, a


def prep(sym):
    d = load_1m(sym)
    b3 = bars(d, 3)
    b5 = bars(d, 5)
    s3, _ = sig_of(b3)
    s5, a5 = sig_of(b5)
    b3["sig3"] = s3
    b5["sig5"] = s5
    b5["atr5"] = a5
    m = pd.merge_asof(b5.sort_values("end"), b3[["end", "sig3"]].sort_values("end"),
                      on="end", direction="backward")
    b5 = m.sort_values("blk").reset_index(drop=True)
    b5["sig3"] = b5["sig3"].fillna(0).astype(int)
    conf = np.where((b5.sig3.to_numpy() == b5.sig5.to_numpy()) & (b5.sig5.to_numpy() != 0),
                    b5.sig5.to_numpy(), 0).astype(int)
    b5["confirmed"] = conf
    typ = (b5.high + b5.low + b5.close) / 3.0
    fd = (typ - typ.shift(1)) * b5.volume
    cum = fd.rolling(50, min_periods=50).sum()
    slope = cum - cum.shift(1)
    fdir = np.where(slope.abs() < FLAT_THR, 0, np.sign(slope))
    fdir = np.nan_to_num(fdir, nan=0.0).astype(int)
    b5["fdir"] = fdir
    b5["is_last"] = b5.groupby("date")["blk"].transform("max") == b5["blk"]
    return b5


def simulate(sym, b5, confirmed, gate, tgt_mult):
    n = len(b5)
    hi, lo, cl = b5.high.to_numpy(float), b5.low.to_numpy(float), b5.close.to_numpy(float)
    atr = b5.atr5.to_numpy(float)
    is_last = b5.is_last.to_numpy(bool)
    dts = b5.date.to_numpy()
    blk = b5.blk.dt.strftime("%H:%M").to_numpy()
    trades = []
    pos = None
    for i in range(n):
        if pos is not None:
            d = pos["dir"]
            ex = None
            rs = None
            if d == 1:
                if lo[i] <= pos["stop"]:
                    ex, rs = pos["stop"], "STOP"
                elif hi[i] >= pos["tgt"]:
                    ex, rs = pos["tgt"], "TARGET"
            else:
                if hi[i] >= pos["stop"]:
                    ex, rs = pos["stop"], "STOP"
                elif lo[i] <= pos["tgt"]:
                    ex, rs = pos["tgt"], "TARGET"
            if ex is None and confirmed[i] != 0 and confirmed[i] != d:
                ex, rs = cl[i], "FLIP"
            if ex is None and is_last[i]:
                ex, rs = cl[i], "EOD"
            if ex is not None:
                risk = pos["risk"]
                gross = d * (ex - pos["entry"]) / risk
                cost = COST_RT * pos["entry"] / risk
                trades.append({"symbol": sym, "date": dts[pos["i"]], "t_in": blk[pos["i"]],
                               "dir": d, "entry": pos["entry"], "exit": ex, "reason": rs,
                               "risk": risk, "r": gross - cost, "bars": i - pos["i"]})
                pos = None
        if pos is None and confirmed[i] != 0 and not is_last[i] and bool(gate[i]):
            risk = float(atr[i]) * SL_MULT
            if not np.isfinite(risk) or risk <= 0:
                continue
            e = float(cl[i])
            dd = int(confirmed[i])
            pos = {"i": i, "dir": dd, "entry": e, "risk": risk,
                   "stop": e - dd * risk, "tgt": e + dd * risk * tgt_mult}
    return pd.DataFrame(trades)


def stats(t):
    if len(t) < 2:
        return {"n": len(t), "win": np.nan, "tot": np.nan, "mean": np.nan, "t": np.nan, "pf": np.nan}
    r = t.r.to_numpy(float)
    pf = r[r > 0].sum() / abs(r[r < 0].sum()) if (r < 0).any() else float("inf")
    return {"n": len(r), "win": 100 * (r > 0).mean(), "tot": r.sum(), "mean": r.mean(),
            "t": r.mean() / r.std() * np.sqrt(len(r)) if r.std() > 0 else np.nan, "pf": pf}


def main():
    data = {s: prep(s) for s in SYMS}
    print("prepped", {s: len(v) for s, v in data.items()}, flush=True)

    def gate_all(d):
        return np.ones(len(d), bool)

    def gate_iflow(d):
        return (d.fdir.to_numpy() == d.confirmed.to_numpy()) & (d.confirmed.to_numpy() != 0)

    def gate_trans(d):
        c = d.confirmed.to_numpy()
        prev = np.concatenate([[0], c[:-1]])
        return (c != 0) & (prev == 0)

    arms = {
        "A_GISM_BASE_1R": ("confirmed", gate_all, 1.0),
        "B_GISM_BASE_3R": ("confirmed", gate_all, 3.0),
        "C_GISM_IFLOW_1R": ("confirmed", gate_iflow, 1.0),
        "D_GISM_IFLOW_3R": ("confirmed", gate_iflow, 3.0),
        "E_GISM_5M_1R": ("sig5", gate_all, 1.0),
        "F_GISM_TRANS_1R": ("confirmed", gate_trans, 1.0),
        "G_GISM_TRANS_3R": ("confirmed", gate_trans, 3.0),
    }
    L = ["# GISM Dhan base replica — US 5 symbols, 1m→3m/5m, 2017-2026 (frozen spec strategies/gism_base_us_spec.md)", ""]
    for name, (col, gatef, tm) in arms.items():
        frames = []
        for s in SYMS:
            d = data[s]
            conf = d[col].to_numpy().astype(int)
            frames.append(simulate(s, d, conf, gatef(d), tm))
        t = pd.concat(frames, ignore_index=True)
        t.to_csv(OUT / f"gism_base_{name.lower()}_trades.csv", index=False)
        st = stats(t)
        dates = sorted(t.date.unique()) if len(t) else []
        mid = dates[len(dates) // 2] if dates else None
        h1 = t[t.date <= mid] if len(t) and mid else t
        h2 = t[t.date > mid] if len(t) and mid else t
        s1, s2 = stats(h1), stats(h2)
        print(f"\n{name}: n={st['n']} win%={st['win']:.0f} totalR={st['tot']:+.1f} avgR={st['mean']:+.3f} "
              f"t={st['t']:+.2f} PF={st['pf']:.2f} | H1 {s1['tot']:+.1f} H2 {s2['tot']:+.1f} | "
              f"exits {t.reason.value_counts().to_dict()}", flush=True)
        per = t.groupby("symbol").r.agg(["count", "sum", "mean"])
        print(per.round(2).to_string(), flush=True)
        L += ["", f"## {name}", "",
              f"n={st['n']}  win%={st['win']:.0f}  totalR={st['tot']:+.1f}  avgR={st['mean']:+.3f}  t={st['t']:+.2f}  PF={st['pf']:.2f}",
              f"H1 {s1['tot']:+.1f} / H2 {s2['tot']:+.1f}; exits {t.reason.value_counts().to_dict()}", "",
              "| symbol | n | total R | mean R |", "|---|---:|---:|---:|"]
        for sym, row in per.iterrows():
            L.append(f"| {sym} | {int(row['count'])} | {row['sum']:+.1f} | {row['mean']:+.3f} |")
        t["year"] = t.date.str[:4]
        L += ["", "| year | n | total R |", "|---|---:|---:|"]
        for y, g in t.groupby("year"):
            L.append(f"| {y} | {len(g)} | {g.r.sum():+.1f} |")
    (OUT / "gism_base_us_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\nwrote", OUT / "gism_base_us_report.md")


if __name__ == "__main__":
    main()
