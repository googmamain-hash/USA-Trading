#!/usr/bin/env python3
"""TTM Squeeze (John Carter / LazyBear formulation) on US data — daily + 5m.
Implements strategies/ttm_squeeze_spec.md (FROZEN 2026-12-18)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
LSE = ROOT / "data" / "lse"
OUT = ROOT / "backtests"
SYMS5 = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
COST = 0.0002
N = 20


def linreg_end(y, n=N):
    y = np.asarray(y, float)
    out = np.full(len(y), np.nan)
    if len(y) < n:
        return out
    k = np.arange(n)
    sx = k.mean()
    sxx = ((k - sx) ** 2).sum()
    w = 1.0 / n + ((n - 1) / 2.0) * ((k - sx) / sxx)
    sw = np.lib.stride_tricks.sliding_window_view(y, n)
    out[n - 1:] = sw @ w
    return out


def atr_wilder(h, l, c, n=N):
    prev = np.concatenate([[c[0]], c[:-1]])
    tr = np.maximum(h - l, np.maximum(np.abs(h - prev), np.abs(l - prev)))
    return pd.Series(tr).ewm(alpha=1.0 / n, adjust=False).mean().to_numpy()


def indicators(df):
    c = df.close.to_numpy(float)
    h = df.high.to_numpy(float)
    l = df.low.to_numpy(float)
    s = pd.Series(c)
    mid = s.rolling(N).mean().to_numpy()
    sd = s.rolling(N).std(ddof=0).to_numpy()
    atr = atr_wilder(h, l, c)
    bu, bl = mid + 2 * sd, mid - 2 * sd
    ku, kl = mid + 1.5 * atr, mid - 1.5 * atr
    sq = (bu < ku) & (bl > kl)
    fire = np.zeros(len(c), bool)
    fire[1:] = sq[:-1] & (~sq[1:])
    hh = pd.Series(h).rolling(N).max().to_numpy()
    ll = pd.Series(l).rolling(N).min().to_numpy()
    m = c - ((hh + ll) / 2 + mid) / 2
    val = linreg_end(m, N)
    df = df.copy()
    df["atr"] = atr
    df["val"] = val
    df["fire"] = fire
    return df


def load5(sym):
    d = pd.read_parquet(LSE / f"{sym}_5m.parquet")
    d["et"] = pd.to_datetime(d["time"]).dt.tz_convert("America/New_York")
    hm = d.et.dt.hour * 60 + d.et.dt.minute
    d = d[(hm >= 570) & (hm < 960)].copy()
    d["date"] = d.et.dt.strftime("%Y-%m-%d")
    d = d.sort_values("et").reset_index(drop=True)
    d["is_last"] = d.groupby("date")["et"].transform("max") == d["et"]
    return indicators(d)


def load_daily():
    d = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    out = {}
    for s, g in d.groupby("symbol"):
        g = g.sort_values("date").reset_index(drop=True)
        g["is_last"] = False
        out[s] = indicators(g)
    return out


def simulate(sym, d, stop=False, flip=False, intraday=True):
    n = len(d)
    o, h, l, c = (d[k].to_numpy(float) for k in ("open", "high", "low", "close"))
    atr, val, fire = d.atr.to_numpy(float), d.val.to_numpy(float), d.fire.to_numpy(bool)
    dates = d.date.to_numpy()
    is_last = d.is_last.to_numpy(bool)
    trades = []
    pos = None
    pend = None

    def close_pos(i, px, reason):
        nonlocal pos
        dd = pos["dir"]
        r = dd * (px - pos["entry"]) / pos["atr"] - COST * pos["entry"] / pos["atr"]
        trades.append({"symbol": sym, "date": pos["date"], "dir": dd, "entry": pos["entry"],
                       "exit": px, "reason": reason, "atr": pos["atr"], "r": r,
                       "bars": i - pos["i"]})
        pos = None

    for i in range(1, n):
        if pos is not None and pos.get("exit_open"):
            close_pos(i, o[i], pos["why"]); pos = None
        if pend is not None and pos is None:
            dd = pend["dir"]
            pos = {"i": i, "date": dates[i], "dir": dd, "entry": o[i], "atr": atr[i - 1] if np.isfinite(atr[i - 1]) and atr[i - 1] > 0 else np.nan}
            if not np.isfinite(pos["atr"]) or pos["atr"] <= 0:
                pos = None
            else:
                if stop:
                    pos["stop"] = pos["entry"] - dd * 1.5 * pos["atr"]
            pend = None
        if pos is not None:
            dd = pos["dir"]
            if intraday and is_last[i]:
                close_pos(i, c[i], "EOD")
            elif stop and ((dd == 1 and l[i] <= pos["stop"]) or (dd == -1 and h[i] >= pos["stop"])):
                close_pos(i, pos["stop"], "STOP")
            else:
                fade = (dd * val[i] < dd * val[i - 1]) and (dd * val[i - 1] < dd * val[i - 2]) if i >= 2 else False
                flp = flip and dd * val[i] < 0
                if fade or flp:
                    pos["exit_open"] = True
                    pos["why"] = "FLIP" if flp and not fade else "FADE"
        if pos is None and pend is None and fire[i] and np.isfinite(val[i]) and val[i] != 0:
            if intraday and (is_last[i] or i + 1 >= n or dates[i + 1] != dates[i]):
                continue
            if i + 1 >= n:
                continue
            pend = {"dir": 1 if val[i] > 0 else -1}
    if pos is not None:
        close_pos(n - 1, c[n - 1], "END")
    return pd.DataFrame(trades)


def stats(t):
    if len(t) < 2:
        return {"n": len(t), "win": np.nan, "mean": np.nan, "t": np.nan, "tot": np.nan}
    r = t.r.to_numpy(float)
    return {"n": len(r), "win": 100 * (r > 0).mean(), "mean": r.mean(), "tot": r.sum(),
            "t": r.mean() / r.std() * np.sqrt(len(r)) if r.std() > 0 else np.nan}


def main():
    d5 = {s: load5(s) for s in SYMS5}
    dd = load_daily()
    arms = [("TTM_DAILY", "daily", dict(stop=False, flip=False, intraday=False)),
            ("TTM_5M", "5m", dict(stop=False, flip=False, intraday=True)),
            ("TTM_5M_STOP", "5m", dict(stop=True, flip=False, intraday=True)),
            ("TTM_5M_FLIP", "5m", dict(stop=False, flip=True, intraday=True))]
    L = ["# TTM Squeeze — US daily (11 symbols 2015-2026) + 5m (5 symbols 2017-2026), spec strategies/ttm_squeeze_spec.md", ""]
    for name, kind, kw in arms:
        frames = []
        if kind == "daily":
            for s, d in dd.items():
                frames.append(simulate(s, d, **kw))
        else:
            for s in SYMS5:
                frames.append(simulate(s, d5[s], **kw))
        t = pd.concat(frames, ignore_index=True)
        t.to_csv(OUT / f"ttm_{name.lower()}_trades.csv", index=False)
        st = stats(t)
        if len(t):
            dates = np.sort(t.date.unique()); mid = dates[len(dates) // 2]
            h1, h2 = t.loc[t.date <= mid, "r"], t.loc[t.date > mid, "r"]
        else:
            h1 = h2 = pd.Series(dtype=float)
        print(f"{name}: n={st['n']} win%={st['win']:.0f} meanR={st['mean']:+.3f} totR={st['tot']:+.1f} t={st['t']:+.2f} "
              f"| H1 {h1.sum():+.1f} H2 {h2.sum():+.1f} | exits {t.reason.value_counts().to_dict() if len(t) else {}}", flush=True)
        L += ["", f"## {name}", "",
              f"n={st['n']}  win%={st['win']:.0f}  meanR={st['mean']:+.3f}  totalR={st['tot']:+.1f}  t={st['t']:+.2f}  "
              f"H1 {h1.sum():+.1f} / H2 {h2.sum():+.1f}", ""]
        if len(t):
            per = t.groupby("symbol").r.agg(["count", "sum", "mean"])
            L += ["| symbol | n | total R | mean R |", "|---|---:|---:|---:|"]
            for sy, row in per.iterrows():
                L.append(f"| {sy} | {int(row['count'])} | {row['sum']:+.1f} | {row['mean']:+.3f} |")
            t["year"] = t.date.str[:4]
            L += ["", "| year | n | total R |", "|---|---:|---:|"]
            for y, g in t.groupby("year"):
                L.append(f"| {y} | {len(g)} | {g.r.sum():+.1f} |")
    (OUT / "ttm_squeeze_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("wrote", OUT / "ttm_squeeze_report.md")


if __name__ == "__main__":
    main()
