"""Independent recompute of frozen proposal #6 (next-day stock volatility).

Written from freeze.md + LOCAL_AI_PROPOSALS.md #6 only. Does not read study.py
or any bundled ledger. Emits verify6_out.json.

Two earnings windows are evaluated because the frozen text and the archived
script disagree on where the window opens:
  lit    = [prior session close 16:00, execution 15:40]   (frozen wording)
  study  = [session before the signal 16:00, execution 15:40]  (study.py)
"""
import json
import numpy as np
import pandas as pd

DATA = r"C:\USA Trading\data"
OUT = r"C:\USA Trading\backtests\local_ai_phase2_20261220"
CAP = pd.Timestamp("2026-12-16")
SPLIT = 2021
TEN = ["AAPL", "AMD", "AMZN", "AVGO", "GOOGL", "META", "MSFT", "MU", "NVDA", "TSLA"]
GRID = list(range(580, 941, 5))          # 09:40 .. 15:40 ET, 73 five-minute opens
LAGS = 5

half_days = set("""
2017-07-03 2017-11-24 2018-07-03 2018-11-23 2018-12-24 2019-07-03
2019-11-29 2019-12-24 2020-11-27 2020-12-24 2021-11-26 2022-11-25
2023-07-03 2023-11-24 2024-07-03 2024-11-29 2024-12-24 2025-07-03
2025-11-28 2025-12-24 2026-11-27
""".split())

# ---------------- daily panels ---------------------------------------------
daily = pd.read_parquet(DATA + "\\underlying_daily_long.parquet")
daily["date"] = pd.to_datetime(daily["date"])
close = daily.pivot(index="date", columns="symbol", values="close").sort_index().loc[:CAP]
volume = daily.pivot(index="date", columns="symbol", values="volume").reindex(close.index)
ret = close.pct_change(fill_method=None)
idx = close.index
prev = pd.Series(idx, index=idx).shift(1)

# activity filter: volume >= 1.5x the median of the 20 sessions before it
act, shock = {}, {}
for s in TEN:
    act[s] = volume[s] / volume[s].shift(1).rolling(20).median()
    shock[s] = (ret[s] - ret["SPY"]).abs()

# VIX bin on the prior session: <15 / 15-25 / >25
vx = pd.read_parquet(DATA + "\\spx_vix_daily.parquet")
vx.index = pd.to_datetime(vx["date"])
pv = vx["vix"].reindex(idx).shift(1)
band = pd.Series(np.nan, index=idx)
band[pv < 15] = 0.0
band[(pv >= 15) & (pv <= 25)] = 1.0
band[pv > 25] = 2.0

# ---------------- eligibility ----------------------------------------------
split_safe = (prev.dt.year >= 2017) & ((prev.dt.year < SPLIT) == (idx.year < SPLIT))
not_half = ~idx.isin(set(pd.Timestamp(d) for d in half_days))

# ---------------- earnings windows -----------------------------------------
def load_events(path):
    e = pd.read_parquet(path)
    ts = pd.to_datetime(e["datetime"], utc=True, format="mixed")
    ts = ts.dt.tz_convert("America/New_York").dt.tz_localize(None)
    return pd.DataFrame({"symbol": e["symbol"].to_numpy(), "ts": ts.to_numpy()})

events = {p: load_events(DATA + "\\" + p) for p in
          ["earnings_sp500.parquet", "earnings_dates.parquet"]}

hh = np.timedelta64(16, "h")
close_ts = pd.Series(idx.to_numpy() + hh, index=idx)                          # 16:00 ET
stop_ts = pd.Series(idx.to_numpy() + np.timedelta64(15, "h") + np.timedelta64(40, "m"),
                    index=idx)                                                # 15:40 ET
begin_lit = close_ts.shift(1)     # frozen wording: prior session (= signal day) close
begin_study = close_ts.shift(2)   # study.py: one session earlier

def event_flags(sym, src, begin):
    """True when a reported earnings timestamp falls in [begin, execution 15:40]."""
    z = np.sort(events[src].loc[events[src]["symbol"] == sym, "ts"].unique())
    b = begin.to_numpy().astype("datetime64[ns]")
    s = stop_ts.to_numpy().astype("datetime64[ns]")
    n_before_begin = np.searchsorted(z, b, side="left")       # count ts <  begin
    n_before_stop = np.searchsorted(z, s, side="right")       # count ts <= stop
    return pd.Series(n_before_stop > n_before_begin, index=idx)

# ---------------- minute grids ---------------------------------------------
def minute_grid(sym):
    a = pd.read_parquet(DATA + f"\\lse\\{sym}_1m.parquet", columns=["time", "open"])
    t = a["time"].dt.tz_convert("America/New_York").dt.tz_localize(None)
    m = t.dt.hour * 60 + t.dt.minute
    day = t.dt.normalize()
    sel = m.isin(GRID)
    piv = (pd.DataFrame({"day": day[sel].to_numpy(),
                         "m": m[sel].to_numpy(),
                         "px": a["open"].to_numpy()[sel.to_numpy()]})
           .pivot(index="day", columns="m", values="px"))
    return piv.reindex(idx, columns=GRID)

def realized_vol(px):
    """10000 * sqrt(sum of squared 5-minute log returns); NaN unless all 73 opens."""
    good = (px > 0).all(axis=1)
    lg = np.log(px.to_numpy(dtype=float))
    ss = np.nansum(np.diff(lg, axis=1) ** 2, axis=1)
    return pd.Series(np.where(good, 10000.0 * np.sqrt(ss), np.nan), index=idx), good

# ---------------- build the panel ------------------------------------------
panel_parts, per_symbol = [], {}
for sym in TEN:
    px = minute_grid(sym)
    rv, full = realized_vol(px)
    ok = split_safe & not_half & shock[sym].shift(1).notna() & act[sym].shift(1).notna()
    high_sig = ((shock[sym] >= 0.04) & (act[sym] >= 1.5)).shift(1).fillna(False).astype(bool)
    low_sig = ((shock[sym] <= 0.01) & (act[sym] >= 1.5)).shift(1).fillna(False).astype(bool)
    rows_ok = ok & full
    per_symbol[sym] = {"ok": ok, "full": full, "high_sig": high_sig}
    d = pd.DataFrame({
        "symbol": sym,
        "high": high_sig,                                   # signal day, at exec row
        "low": low_sig,
        "act": act[sym].shift(1),                            # signal-day activity ratio
        "shock": shock[sym].shift(1),
        "hv": ret[sym].rolling(20).std().shift(1),           # through signal day
        "band": band,
        "rv": rv,
        "earn_lit_sp500": event_flags(sym, "earnings_sp500.parquet", begin_lit),
        "earn_study_sp500": event_flags(sym, "earnings_sp500.parquet", begin_study),
        "earn_lit_dates": event_flags(sym, "earnings_dates.parquet", begin_lit),
    })[rows_ok]
    panel_parts.append(d)

panel = pd.concat(panel_parts).sort_index()

def halves(df):
    return [df[df.index.year < SPLIT], df[df.index.year >= SPLIT], df]

# ---------------- statistics ------------------------------------------------
def influence(x):
    x = x.dropna()
    if len(x) == 0:
        return np.nan, pd.Series(0.0, index=idx)
    mu = float(x.mean())
    z = (x - mu).groupby(level=0).sum().reindex(idx, fill_value=0.0) / len(x)
    return mu, z

def nw_t(x, ref=None):
    mu, z = influence(x)
    if ref is not None:
        bmu, bz = influence(ref)
        mu, z = mu - bmu, z - bz
    v = float(z.dot(z))
    for lag in range(1, LAGS + 1):
        v += 2 * (1 - lag / 6) * float(z.dot(z.shift(lag, fill_value=0.0)))
    return mu, (mu / np.sqrt(v) if v > 0 else None)

def block(df, earn_col):
    base = df[~df[earn_col]]
    res = {}
    for label, part in zip(["H1", "H2", "pooled"], halves(base)):
        seg = {}
        for k, mask in [("base", None), ("active", part["act"] >= 1.5),
                        ("low", part["low"]), ("high", part["high"])]:
            vals = part["rv"] if mask is None else part["rv"][mask]
            mu, t = nw_t(vals, part["rv"] if k != "base" else None)
            raw, _ = nw_t(vals)
            seg[k] = {"n": int(vals.notna().sum()), "raw_mean": raw,
                      "lift_vs_base": mu, "lift_t": t}
        res[label] = seg
    return res

out = {}

# ---------------- counts / reconciliation -----------------------------------
sig_ok = panel[panel["high"]]                       # signal rows with a complete path
out["reconciliation"] = {
    "eligible_split_safe_signal_rows_before_path_filter": int(
        sum((per_symbol[s]["ok"] & per_symbol[s]["high_sig"]).sum() for s in TEN)),
    "signal_rows_with_incomplete_path": int(
        sum((per_symbol[s]["ok"] & per_symbol[s]["high_sig"] & ~per_symbol[s]["full"]).sum()
            for s in TEN)),
    "signal_rows_with_complete_path": int(len(sig_ok)),
    "signal_dates_with_complete_path": int(sig_ok.index.nunique()),
}
for col in ["earn_lit_sp500", "earn_study_sp500", "earn_lit_dates"]:
    out["reconciliation"]["earnings_removed_" + col] = int(sig_ok[col].sum())
    out["reconciliation"]["signal_rows_after_" + col] = int((~sig_ok[col]).sum())
    out["reconciliation"]["signal_dates_after_" + col] = int(sig_ok.index[~sig_ok[col]].nunique())
out["reconciliation"]["per_symbol_signal_rows"] = {
    s: int((panel["symbol"] == s).sum() and (panel[(panel["symbol"] == s) & panel["high"]]).shape[0])
    for s in TEN}

# all-inclusive (before earnings removal)
inc = {}
for label, part in zip(["H1", "H2", "pooled"], halves(panel)):
    inc[label] = {"n": int(len(part)), "high": int(part["high"].sum()),
                  "mean_rv": float(part["rv"].mean()),
                  "high_mean_rv": float(part["rv"][part["high"]].mean()),
                  "high_earn_mean_rv": float(part["rv"][part["high"] & part["earn_lit_sp500"]].mean())}
out["all_inclusive"] = inc

for col in ["earn_lit_sp500", "earn_study_sp500", "earn_lit_dates"]:
    out["headline_" + col] = block(panel, col)

# flag agreement between the two earnings sources
out["earn_source_agreement"] = {
    "lit_sp500_vs_lit_dates": int((panel["earn_lit_sp500"] != panel["earn_lit_dates"]).sum()),
    "lit_vs_study_window": int((panel["earn_lit_sp500"] != panel["earn_study_sp500"]).sum()),
}

# ---------------- matched controls (same stock / year / VIX bin, closest hv) --
def matched_controls(df, earn_col):
    a = df[~df[earn_col]]
    pairs = []
    for _, g in a.groupby(["symbol", a.index.year, "band"], dropna=True):
        pool = g[~g["high"]]
        if pool.empty:
            continue
        for dt, row in g[g["high"]].iterrows():
            j = (pool["hv"] - row["hv"]).abs().idxmin()
            pairs.append((dt, row["symbol"], j, row["hv"], pool.loc[j, "hv"],
                          row["rv"], pool.loc[j, "rv"]))
    m = pd.DataFrame(pairs, columns=["date", "symbol", "control", "hv", "hv0", "rv", "rv0"])
    m = m.set_index("date")
    res = {}
    for label, part in zip(["H1", "H2", "pooled"], halves(m)):
        mu, t = nw_t(part["rv"], part["rv0"])
        res[label] = {"n": int(len(part)), "rv0_mean": float(part["rv0"].mean()),
                      "lift": mu, "t": t}
    return res

out["matched_first"] = matched_controls(panel, "earn_lit_sp500")
out["matched_first_study"] = matched_controls(panel, "earn_study_sp500")

# ---------------- strict match: prior non-signal, preceding 252 sessions -----
rv_panel = pd.DataFrame({s: panel[panel["symbol"] == s]["rv"] for s in TEN})
prior_rv = rv_panel.reindex(idx).shift(1)      # rv on the session before execution

def strict_matches(df, earn_col):
    a = df[~df[earn_col]]
    rows = []
    for sym, g in a.groupby("symbol"):
        g = g.copy()
        g["prior"] = prior_rv[sym].reindex(g.index)
        for dt, row in g[g["high"] & g["prior"].notna()].iterrows():
            i = idx.get_loc(dt)
            lo = idx[max(i - 252, 0)]
            pool = g[(~g["high"]) & (g.index < dt) & (g.index >= lo)
                     & (g["band"] == row["band"]) & g["prior"].notna()]
            if pool.empty:
                continue
            j = (pool["prior"] - row["prior"]).abs().idxmin()
            rows.append((dt, sym, j, row["prior"], pool.loc[j, "prior"],
                         row["rv"], pool.loc[j, "rv"]))
    m = pd.DataFrame(rows, columns=["date", "symbol", "control", "prior", "prior0", "rv", "rv0"])
    m = m.set_index("date")
    strict = m[(m["prior0"] / m["prior"] - 1).abs() <= 0.10]
    res = {"all_matched": {lab: int(len(p)) for lab, p in zip(["H1", "H2", "pooled"], halves(m))}}
    for label, part in zip(["H1", "H2", "pooled"], halves(strict)):
        mu, t = nw_t(part["rv"], part["rv0"])
        res[label] = {"n": int(len(part)), "lift": mu, "t": t,
                      "prior_mean": float(part["prior"].mean()),
                      "prior0_mean": float(part["prior0"].mean()),
                      "rv_mean": float(part["rv"].mean()),
                      "rv0_mean": float(part["rv0"].mean())}
    return res

out["strict"] = strict_matches(panel, "earn_lit_sp500")
out["strict_study"] = strict_matches(panel, "earn_study_sp500")

panel.to_csv(OUT + "\\my_panel.csv")

with open(OUT + "\\verify6_out.json", "w") as fh:
    json.dump(out, fh, indent=1, default=str)
print(json.dumps(out, indent=1, default=str))
