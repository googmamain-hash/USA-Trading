"""US ETF options OI build-up test — frozen rule: strategies/us_etf_oi_buildup_spec.md.

One run, no tuning. Writes raw outputs to backtests/us_etf_oi_buildup_out/.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path("C:/USA Trading")
OUT = BASE / "backtests" / "us_etf_oi_buildup_out"
OUT.mkdir(parents=True, exist_ok=True)

COST = 0.0002        # 2 bp round-trip per leg
RET_TH = 0.0025      # |ret| >= 0.25%
G_TH = 0.01          # matched-contract OI growth >= +1%

OPTFILES = {
    "SPY": [BASE / "backtests/spy_lab_history_20261221" / f"options_{y}.parquet" for y in (2020, 2021, 2022, 2023)] +
           [BASE / "backtests/spy_2024_pilot_20261220/options_2024.parquet"] +
           [BASE / "backtests/spy_lab_history_20261221/options_2025.parquet"],
    "QQQ": [BASE / f"data/dubach/qqq/options_{y}.parquet" for y in range(2020, 2026)],
    "IWM": [BASE / f"data/dubach/iwm/options_{y}.parquet" for y in range(2020, 2026)],
}


def etf_oi_growth(etf: str) -> pd.DataFrame:
    parts = []
    for f in OPTFILES[etf]:
        x = pd.read_parquet(f, columns=["date", "expiration", "strike", "type", "open_interest"])
        parts.append(x)
    df = pd.concat(parts, ignore_index=True)
    del parts
    df["date"] = pd.to_datetime(df["date"])
    exp = pd.to_datetime(df["expiration"]).values.astype("datetime64[D]").astype(np.int64)
    strike_m = np.round(df["strike"].to_numpy(float) * 1000).astype(np.int64)
    is_call = df["type"].astype(str).str.lower().str.startswith("c").to_numpy()
    key = exp * 10_000_000 + strike_m * 2 + (~is_call).astype(np.int64)
    df["key"] = key
    df["is_call"] = is_call
    df["oi"] = df["open_interest"].astype(float)
    df = df[["date", "key", "is_call", "oi"]].sort_values(["key", "date"]).reset_index(drop=True)

    dates = np.array(sorted(df["date"].unique()))
    prev = pd.Series(dates[:-1], index=dates[1:])   # date -> previous available EOD date
    g = df.groupby("key", sort=False)
    df["prev_date"] = g["date"].shift(1)
    df["prev_oi"] = g["oi"].shift(1)
    df["prev_avail"] = df["date"].map(prev)
    m = df[(df["prev_date"] == df["prev_avail"]) & df["prev_oi"].notna() & df["oi"].notna()].copy()
    m["d_oi"] = m["oi"] - m["prev_oi"]
    del df

    out = m.groupby("date").agg(oi_prev=("prev_oi", "sum"), d_oi=("d_oi", "sum"), n=("key", "size"))
    call = m[m.is_call].groupby("date").agg(oi_prev_c=("prev_oi", "sum"), d_c=("d_oi", "sum"))
    put = m[~m.is_call].groupby("date").agg(oi_prev_p=("prev_oi", "sum"), d_p=("d_oi", "sum"))
    out = out.join(call).join(put)
    out["g"] = out.d_oi / out.oi_prev
    out["g_call"] = out.d_c / out.oi_prev_c
    out["g_put"] = out.d_p / out.oi_prev_p
    out["etf"] = etf
    return out.reset_index()


def underlying(etf: str) -> pd.DataFrame:
    u = pd.read_parquet(BASE / f"data/dubach/{etf.lower()}/underlying_prices.parquet",
                        columns=["date", "open", "close"])
    u["date"] = pd.to_datetime(u["date"])
    u = u.sort_values("date").drop_duplicates("date").reset_index(drop=True)
    u["ret"] = u["close"] / u["close"].shift(1) - 1
    u["nxt_date"] = u["date"].shift(-1)
    u["nxt_open"] = u["open"].shift(-1)
    u["nxt_close"] = u["close"].shift(-1)
    u["oc"] = u["close"] / u["open"] - 1          # same-day open->close (baseline)
    u["etf"] = etf
    return u


def nw_t(x, lags=5):
    x = np.asarray(x, float)
    n = len(x)
    if n < 20:
        return float("nan")
    mu = x.mean()
    e = x - mu
    s = (e @ e) / n
    for l in range(1, lags + 1):
        s += 2 * (1 - l / (lags + 1)) * ((e[l:] @ e[:-l]) / n)
    return float(mu / np.sqrt(s / n)) if s > 0 else float("nan")


def stats(v, mask=None):
    x = v if mask is None else v[mask]
    x = x.dropna()
    if len(x) == 0:
        return dict(n=0, mean_bps=float("nan"), t_nw5=float("nan"), win=float("nan"))
    return dict(n=int(len(x)), mean_bps=float(x.mean() * 1e4), t_nw5=nw_t(x.values),
                win=float((x > 0).mean()))


def main():
    pieces = []
    for etf in ("SPY", "QQQ", "IWM"):
        g = etf_oi_growth(etf)
        u = underlying(etf)
        m = g.merge(u[["date", "ret", "nxt_date", "nxt_open", "nxt_close", "oc"]], on="date", how="left")
        print(etf, "dates", len(m), m.date.min().date(), "->", m.date.max().date(),
              "| matched prev OI mean", f"{m.oi_prev.mean():.0f}", "| g null", int(m.g.isna().sum()))
        pieces.append(m)
    a = pd.concat(pieces, ignore_index=True)
    a["nxt_gross"] = a.nxt_close / a.nxt_open - 1
    a["bull"] = (a.ret >= RET_TH) & (a.g >= G_TH) & (a.g_call > a.g_put)
    a["bear"] = (a.ret <= -RET_TH) & (a.g >= G_TH) & (a.g_put > a.g_call)
    a.to_csv(OUT / "oi_daily_by_etf.csv", index=False)

    ev = []
    for side, col in (("bull", "bull"), ("bear", "bear")):
        e = a[a[col]].copy()
        e["side"] = side
        e["leg_net"] = np.where(side == "bull", e.nxt_gross - COST, -e.nxt_gross - COST)
        ev.append(e)
    ev = pd.concat(ev, ignore_index=True)
    ev = ev[ev.nxt_gross.notna()].copy()
    ev.to_csv(OUT / "events.csv", index=False)

    daily = pd.DataFrame(index=sorted(a.nxt_date.dropna().unique()))
    daily.index = pd.to_datetime(daily.index)
    daily.index.name = "entry_date"
    for side in ("bull", "bear"):
        grp = ev[ev.side == side].groupby("nxt_date").leg_net.mean()
        daily[side] = grp
        daily[f"n_{side}"] = ev[ev.side == side].groupby("nxt_date").size()
    daily["long_net"] = daily.bull
    daily["short_net"] = daily.bear
    daily["combined"] = 0.5 * daily.long_net.fillna(0) + 0.5 * daily.short_net.fillna(0)
    opp_long = -(ev[ev.side == "bull"].groupby("nxt_date").nxt_gross.mean() - COST)   # short the bullish basket
    opp_short = (ev[ev.side == "bear"].groupby("nxt_date").nxt_gross.mean() - COST)  # long the bearish basket
    daily["opposite"] = 0.5 * opp_long.reindex(daily.index).fillna(0) + 0.5 * opp_short.reindex(daily.index).fillna(0)
    daily["active"] = (daily.n_bull.fillna(0) + daily.n_bear.fillna(0)) > 0

    # baseline: equal-weight ETF open->close on entry date (same-day market series)
    bm = a.pivot_table(index="date", columns="etf", values="oc", aggfunc="first") if False else None
    oc = a[["date", "etf", "oc"]].drop_duplicates(["date", "etf"]).pivot(index="date", columns="etf", values="oc")
    oc = oc.reindex(pd.to_datetime(daily.index)).mean(axis=1)
    daily["baseline"] = oc

    full = daily.reset_index()
    full.to_csv(OUT / "daily.csv", index=False)

    idx0 = full.entry_date.min()
    h1 = full.entry_date <= "2022-12-31"
    res = {
        "events": int(len(ev)), "bull_events": int((ev.side == "bull").sum()), "bear_events": int((ev.side == "bear").sum()),
        "by_etf": {f"{k[0]}|{k[1]}": int(v) for k, v in ev.groupby(["etf", "side"]).size().items()},
        "by_year": ev.assign(y=ev.nxt_date.dt.year).groupby("y").size().to_dict(),
        "series_start": str(full.entry_date.min().date()), "series_end": str(full.entry_date.max().date()),
        "sessions": int(len(full)), "active_days": int(full.active.sum()),
        "combined_all": stats(full.combined), "combined_active": stats(full.combined, full.active),
        "combined_H1": stats(full.combined, h1), "combined_H2": stats(full.combined, ~h1),
        "combined_H1_active": stats(full.combined, h1 & full.active),
        "combined_H2_active": stats(full.combined, ~h1 & full.active),
        "long_active": stats(full.long_net, full.active), "short_active": stats(full.short_net, full.active),
        "opposite_all": stats(full.opposite), "opposite_active": stats(full.opposite, full.active),
        "baseline_active": stats(full.baseline, full.active), "baseline_all": stats(full.baseline),
        "per_etf_leg": {f"{etf}_{side}": dict(n=int(len(x)),
                                               mean_bps=float((x.nxt_gross - COST).mean() * 1e4) if side == "bull"
                                                              else float((-x.nxt_gross - COST).mean() * 1e4))
                        for (etf, side), x in ev.groupby(["etf", "side"])},
    }
    res = json.loads(json.dumps(res, default=str))
    (OUT / "summary.json").write_text(json.dumps(res, indent=2, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    main()
