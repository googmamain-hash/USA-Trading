"""US flow-proxy board + frozen rule test — strategies/us_flow_proxy_spec.md.

One pre-registered rule; no tuning. Writes raw outputs to backtests/us_flow_proxy_out/.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path("C:/USA Trading")
OUT = BASE / "backtests" / "us_flow_proxy_out"
OUT.mkdir(parents=True, exist_ok=True)

COST = 0.0005          # 5 bp round-trip per leg
TH_RET = 0.01          # |ret| >= 1%
TH_RVOL = 1.5
TOPN = 5

# ---------- data ----------
px = pd.read_parquet(BASE / "data/sp500_daily.parquet",
                     columns=["symbol", "date", "open", "high", "low", "close", "volume"])
px["date"] = pd.to_datetime(px.date)
fin = pd.read_parquet(BASE / "data/finra_shortvol.parquet")
fin["date"] = pd.to_datetime(fin.Date.astype(str))
universe = sorted(s for s in fin.Symbol.unique() if s not in ("SPY", "QQQ"))
print("universe:", len(universe))
px = px[px.symbol.isin(universe)].sort_values(["symbol", "date"]).copy()

g = px.groupby("symbol", sort=False)
px["ret"] = g["close"].pct_change()
px["vol_ma20"] = g["volume"].transform(lambda v: v.shift(1).rolling(20, min_periods=20).mean())
px["rvol"] = px["volume"] / px["vol_ma20"]

fin = fin[fin.Symbol.isin(universe)].sort_values(["Symbol", "date"]).copy()
fin["svr"] = fin.ShortVolume / fin.TotalVolume
fin["svr_ma20"] = fin.groupby("Symbol")["svr"].transform(
    lambda s: s.shift(1).rolling(20, min_periods=20).mean())

m = px.merge(fin[["date", "Symbol", "svr", "svr_ma20"]],
             left_on=["date", "symbol"], right_on=["date", "Symbol"], how="inner")

# ---------- next-session execution ----------
sessions = np.array(sorted(px.date.unique()))
nxt = pd.Series(sessions[1:], index=sessions[:-1])
px_next = px[["date", "symbol", "open", "close"]].rename(
    columns={"date": "nxt", "open": "nxt_open", "close": "nxt_close"})
m["nxt"] = m.date.map(nxt)
m = m.merge(px_next, on=["nxt", "symbol"], how="left")
m["nxt_gross"] = m.nxt_close / m.nxt_open - 1.0
print("signal-day rows:", len(m), "| dates:", m.date.nunique(), m.date.min().date(), "→", m.date.max().date())

# ---------- signal (frozen) ----------
sig = m[(m.date >= "2019-01-01") & m.ret.notna() & m.rvol.notna() & m.svr_ma20.notna()].copy()
sig["d"] = np.sign(sig.ret.where(sig.ret.abs() >= TH_RET, 0.0))
sig = sig[sig.d.ne(0) & sig.rvol.ge(TH_RVOL)]
sig["side"] = np.where((sig.d > 0) & (sig.svr < sig.svr_ma20), "bull",
                       np.where((sig.d < 0) & (sig.svr > sig.svr_ma20), "bear", None))
sig = sig[sig.side.notna()].copy()
print("passing candidates:", len(sig), "| dates with candidates:", sig.date.nunique())

sig = sig.sort_values(["date", "side", "rvol", "symbol"], ascending=[True, True, False, True])
top = sig.groupby(["date", "side"]).head(TOPN).copy()
top["leg_net"] = np.where(top.side == "bull", top.nxt_gross - COST, -top.nxt_gross - COST)
cand_counts = sig.groupby(["date", "side"]).size().unstack(fill_value=0)

# ---------- daily portfolio ----------
def agg(gr):
    b = gr[gr.side == "bull"]
    s = gr[gr.side == "bear"]
    lb = b.nxt_gross.dropna() - COST if len(b) else pd.Series(dtype=float)
    ls = -s.nxt_gross.dropna() - COST if len(s) else pd.Series(dtype=float)
    lng = float(lb.mean()) if len(lb) else np.nan
    sht = float(ls.mean()) if len(ls) else np.nan
    comb = 0.5 * (lng if np.isfinite(lng) else 0.0) + 0.5 * (sht if np.isfinite(sht) else 0.0)
    opp = 0.5 * (-(float((b.nxt_gross.dropna() - COST).mean())) if len(b.nxt_gross.dropna()) else 0.0) \
        + 0.5 * ((float((s.nxt_gross.dropna() - COST).mean())) if len(s.nxt_gross.dropna()) else 0.0)
    return pd.Series(dict(n_long=len(lb), n_short=len(ls), long_net=lng, short_net=sht,
                          combined=comb, opposite=opp))

daily = top.groupby("nxt").apply(agg, include_groups=False).sort_index()
daily["active"] = (daily.n_long + daily.n_short) > 0

# market baseline: universe equal-weight t+1 open→close on the same entry dates
mk = px_next.copy()
mk = mk[mk.nxt.isin(daily.index)]
market = mk.groupby("nxt").apply(lambda d: (d.nxt_close / d.nxt_open - 1).mean(), include_groups=False)
daily["market"] = market.reindex(daily.index)

# fill the all-session series (no-signal days = 0)
all_sess = pd.DatetimeIndex([d for d in sessions if daily.index.min() <= d <= daily.index.max()])
full = pd.DataFrame(index=all_sess)
full["combined"] = daily["combined"].reindex(all_sess).fillna(0.0)
full["opposite"] = daily["opposite"].reindex(all_sess).fillna(0.0)
full["long_net"] = daily["long_net"].reindex(all_sess)
full["short_net"] = daily["short_net"].reindex(all_sess)
full["market"] = market.reindex(all_sess)
full["active"] = daily["active"].reindex(all_sess).fillna(False).astype(bool)
full.index.name = "entry_date"


def nw_t(x, lags=5):
    x = np.asarray(x, float)
    n = len(x)
    if n < 10:
        return float("nan")
    mu = x.mean()
    e = x - mu
    s = (e @ e) / n
    for l in range(1, lags + 1):
        s += 2 * (1 - l / (lags + 1)) * ((e[l:] @ e[:-l]) / n)
    return float(mu / np.sqrt(s / n)) if s > 0 else float("nan")


def stats(series, mask=None):
    x = series if mask is None else series[mask]
    x = x.dropna()
    return dict(n=len(x), mean_bps=float(x.mean() * 1e4), t_nw5=nw_t(x.values),
                win=float((x > 0).mean()) if len(x) else float("nan"))


h1 = full.index < "2023-01-01"
res = {
    "rows": int(len(m)), "signal_days": int(m.date.nunique()),
    "candidates": int(len(sig)), "cand_dates": int(sig.date.nunique()),
    "topN_legs": int(len(top)),
    "cand_per_day": {k: float(v) for k, v in cand_counts.mean().items()},
    "active_days": int(full.active.sum()), "sessions": int(len(full)),
    "first_entry": str(full.index.min().date()), "last_entry": str(full.index.max().date()),
    "combined_all": stats(full.combined),
    "combined_active": stats(full.combined, full.active),
    "combined_H1": stats(full.combined, h1), "combined_H2": stats(full.combined, ~h1),
    "combined_H1_active": stats(full.combined, h1 & full.active),
    "combined_H2_active": stats(full.combined, ~h1 & full.active),
    "long_leg_active": stats(full.long_net, full.active),
    "short_leg_active": stats(full.short_net, full.active),
    "opposite_all": stats(full.opposite), "opposite_active": stats(full.opposite, full.active),
    "market_active_days": stats(full.market, full.active),
    "market_all": stats(full.market),
}
Path(OUT / "summary.json").write_text(json.dumps(res, indent=2, default=str))
full.to_csv(OUT / "daily.csv")
top.to_csv(OUT / "events_topn.csv", index=False)
sig.to_csv(OUT / "events_all_candidates.csv", index=False)

print(json.dumps(res, indent=1, default=str))

# ---------- latest board (most recent FINRA date, all passing candidates with ranking) ----------
last = m.date.max()
b = m[m.date == last].copy()
b = b[b.ret.notna() & b.rvol.notna() & b.svr_ma20.notna()].copy()
b["direction"] = np.where(b.ret >= TH_RET, 1, np.where(b.ret <= -TH_RET, -1, 0))
b = b[b.direction.ne(0) & b.rvol.ge(TH_RVOL)].copy()
b["flow"] = np.where((b.direction > 0) & (b.svr < b.svr_ma20), "BULLISH",
                     np.where((b.direction < 0) & (b.svr > b.svr_ma20), "BEARISH", "UNCONFIRMED"))
b["nxt_date"] = b.nxt
b = b.sort_values(["flow", "rvol"], ascending=[True, False])
cols = ["date", "symbol", "close", "ret", "volume", "rvol", "svr", "svr_ma20", "direction", "flow", "nxt_date"]
b[cols].to_csv(OUT / "board_latest.csv", index=False)
print("board date:", last, "| rows:", len(b), "| flows:", b.flow.value_counts().to_dict())
print(b[cols].head(30).to_string(index=False))
