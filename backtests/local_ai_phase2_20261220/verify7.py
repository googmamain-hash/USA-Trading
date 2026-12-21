"""Independent recompute of frozen proposal #7 (long QQQ / short SPY).

Written from freeze.md + LOCAL_AI_PROPOSALS.md #7 only. Does not read study.py
or any bundled ledger.
"""
import json
import numpy as np
import pandas as pd

DATA = r"C:\USA Trading\data"
CAP = pd.Timestamp("2026-12-16")
SPLIT = 2022
TEN = ["AAPL", "AMD", "AMZN", "AVGO", "GOOGL", "META", "MSFT", "MU", "NVDA", "TSLA"]
LAGS = 5

daily = pd.read_parquet(DATA + "\\underlying_daily_long.parquet")
daily["date"] = pd.to_datetime(daily["date"])
close = daily.pivot(index="date", columns="symbol", values="close").sort_index().loc[:CAP]
ret = close.pct_change(fill_method=None)
idx = close.index
prev = pd.Series(idx, index=idx).shift(1)          # prior session date

# ---- half days (frozen: skip shortened sessions for timed trades) ----------
# Derived independently from the NYSE early-close calendar: the tape itself
# cannot be used because it carries post-market prints on early-close days.
# NYSE closes at 13:00 on the day after Thanksgiving, on Christmas Eve when it
# is a weekday, and on 3 July when 4 July falls Tue-Fri (otherwise 3 July is
# the observed holiday and the exchange is shut).
half_days = set("""
2017-07-03 2017-11-24 2018-07-03 2018-11-23 2018-12-24 2019-07-03
2019-11-29 2019-12-24 2020-11-27 2020-12-24 2021-11-26 2022-11-25
2023-07-03 2023-11-24 2024-07-03 2024-11-29 2024-12-24 2025-07-03
2025-11-28 2025-12-24 2026-11-27
""".split())
early = sorted(pd.Timestamp(d) for d in half_days)

# ---- 09:35 / 15:55 open prints --------------------------------------------
def opens_at(sym, minute):
    a = pd.read_parquet(DATA + f"\\lse\\{sym}_1m.parquet", columns=["time", "open"])
    t = a["time"].dt.tz_convert("America/New_York").dt.tz_localize(None)
    m = t.dt.hour * 60 + t.dt.minute
    sel = (m == minute).to_numpy()
    s = pd.Series(a["open"].to_numpy()[sel], index=pd.DatetimeIndex(t.to_numpy()[sel]).normalize())
    assert not s.index.duplicated().any(), (sym, minute)
    return s

def session_return(sym):
    e = opens_at(sym, 575)   # 09:35 ET bar open
    x = opens_at(sym, 955)   # 15:55 ET bar open
    both = pd.concat([e.rename("e"), x.rename("x")], axis=1).reindex(idx)
    return both["x"] / both["e"] - 1

r_qqq = session_return("QQQ")
r_spy_bars = session_return("SPY")
pair = (r_qqq - r_spy_bars) / 2          # half of the long-short return = $5k legs

# ---- signal (prior close) --------------------------------------------------
spy_down_prior = ret["SPY"].shift(1) < 0
ten_up_prior = (ret[TEN] > 0).sum(axis=1).shift(1)

split_ok = (prev.dt.year >= 2017) & ((prev.dt.year < SPLIT) == (idx.year < SPLIT))
not_half = ~idx.isin(early)
all_returns_known = ret.shift(1).notna().all(axis=1)
ok = split_ok & not_half & all_returns_known

pair_ok = pair.where(ok)
net = pair_ok * 10000 - 2                # $10k gross, 2 bp round trip = $2

sig = spy_down_prior & (ten_up_prior <= 2)
opp = spy_down_prior & (ten_up_prior >= 5)

frame = pd.DataFrame({
    "base": net,
    "down": net.where(spy_down_prior),
    "signal": net.where(sig),
    "opposite": net.where(opp),
    "pair": pair_ok,
    "spy": ret["SPY"],
    "up": ten_up_prior,
})[ok]

# ---- rolling 60-session beta (freeze: "beta vs SPY using 60 prior available
# intraday paired returns" -> beta of the paired spread on the SPY intraday
# return, last 60 valid paired sessions, lagged one session) ---------------
pa = pd.DataFrame({"pair": pair_ok, "spy": r_spy_bars}).dropna()
beta_ser = (pa["pair"].rolling(60).cov(pa["spy"]) / pa["spy"].rolling(60).var()).shift()
beta_ser = beta_ser.reindex(idx)

# ---- statistics: mean + 5-lag Newey-West t, session grid clustered by date --
grid = idx

def influence(x):
    x = x.dropna()
    if len(x) == 0:
        return np.nan, pd.Series(0.0, index=grid)
    mu = float(x.mean())
    z = (x - mu).groupby(level=0).sum().reindex(grid, fill_value=0.0) / len(x)
    return mu, z

def nw_var(z):
    v = float(z.dot(z))
    for lag in range(1, LAGS + 1):
        v += 2 * (1 - lag / 6) * float(z.dot(z.shift(lag, fill_value=0.0)))
    return v

def stat(sub, key, ref=None):
    mu, z = influence(sub[key])
    if ref is not None:
        bmu, bz = influence(sub[ref])
        mu = mu - bmu
        z = z - bz
    v = nw_var(z)
    t = mu / np.sqrt(v) if v > 0 else None
    return {"n": int(sub[key].notna().sum()), "mean": mu, "t": t}

def halves(df):
    return [df[df.index.year < SPLIT], df[df.index.year >= SPLIT], df]

out = {"early_sessions_detected": [str(d.date()) for d in early],
       "rows_ok": int(ok.sum()),
       "missing_pair_dates": [str(d.date()) for d in frame.index[frame["base"].isna()]]}

for label, part in zip(["H1", "H2", "pooled"], halves(frame)):
    res = {"base": stat(part, "base"),
           "down": stat(part, "down"),
           "opposite": stat(part, "opposite"),
           "signal": stat(part, "signal"),
           "lift_vs_unconditional": stat(part, "signal", "base"),
           "lift_vs_down": stat(part, "signal", "down")}
    w = part["signal"].dropna()
    res["win"] = float((w > 0).mean())
    cum = w.cumsum()
    res["max_drawdown"] = float((cum.cummax().clip(lower=0) - cum).max())
    res["mean_beta"] = float(beta_ser.reindex(w.index).mean())
    res["annual_net"] = {int(k): round(float(v), 1)
                         for k, v in part["signal"].groupby(part.index.year).sum().items()}
    out[label] = res

print(json.dumps(out, indent=1, default=str))
with open(r"C:\USA Trading\backtests\local_ai_phase2_20261220\verify7_out.json", "w") as fh:
    json.dump(out, fh, indent=1, default=str)
