#!/usr/bin/env python3
"""Combined portfolio risk reconstruction: LAST30 overnight (11 names) + PEAD S&P500.

READ-ONLY analysis.  No orders, no config/state changes, no network, no new fills.
Signals are rebuilt from raw data under the FROZEN rules; nothing is re-tuned.

Frozen rules used
-----------------
LAST30 overnight (11 names)
  Source: strategies/last30_overnight_spec.md + backtests/last30_overnight_12names.py
          (SYMS line 16, COST line 18, one() lines 22-36, signal line 57-58)
          report: backtests/last30_12names_report.md (n=13,393, +0.139%, t 9.94)
  Universe : SPY QQQ AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO, RTH 1-min bars,
             2016-12-19 -> 2026-12-15 (data/lse/{SYM}_1m.parquet)
  Signal   : R30 = close(15:59)/close(15:29) - 1 computed at 15:59 ET; R30 < 0
  Trade    : buy at the 15:59 close (D), sell at the next session's first RTH open (D+1)
  Cost     : 2 bp round-trip of notional (net = gap - 0.0002)

PEAD — S&P500 post-earnings reaction drift, active arm P10_STRONG
  Source: strategies/pead_us_spec.md + backtests/pead_sp500.py (event build lines 20-60,
          arm table lines 66-73) report: backtests/pead_sp500_report.md
          active forward log: jobs/pead500_paper.py (THRESH=0.02, HOLD=10, entry close(D))
          validated: P10_STRONG react>=2%: n=7,884, +0.223% excess / 10 sessions, t 3.38
  Universe : S&P 500 daily closes/opens (data/sp500_daily.parquet), earnings releases
             data/earnings_sp500.parquet, 2015-01-01 -> 2026-11-30 release window
  Event    : D = first session strictly after a >=16:00 ET release (or the session on/after
             an earlier release); reaction R = close(D)/close(D-1) - 1
  Trade    : R >= +2%  ->  long at close(D), exit at close(D+10)  (10 sessions)
  Cost     : 2 bp round-trip of notional, charged at entry
  (Market-adjusted excess vs SPY is the validation statistic; the traded P&L is the raw
   long-stock return.  Both are reported; the equity curve uses the raw traded return.)

Allocation (fixed, stated, NOT optimised)
  Primary: $1,000,000 split 50/50 -> $500,000 LAST30 sleeve + $500,000 PEAD sleeve.
  Alternative sensitivity: 70/30.  Each sleeve's signal weights are scale-invariant.
  LAST30: every night with N signals splits 100% of the sleeve equally across the N signals
          (weight 1/N each, as in backtests/last30_portfolio_risk.py); no signal -> cash.
  PEAD  : all open positions are equal-weighted (1/N of the sleeve at each close; positions
          are rebalanced to equal weight at every close, fully invested while N>0).
          This keeps gross exposure <= 100% of the sleeve at all times (no leverage, no
          cash shortfall); no position cap is needed.  Max concurrency observed is printed.
  No cross-sleeve rebalancing: each sleeve compounds from its own initial allocation.

Daily P&L convention
  LAST30 P&L is booked on the settlement morning (next_date): the first session on which the
  trade's P&L is realised (at the open).  PEAD P&L is marked daily close-to-close for every
  open position, entry cost charged on the entry close (D).  Missing price days are never
  filled: a trade exists only if the frozen script's data window has the required prices.

Outputs (backtests/combined_portfolio_out/)
  daily_pnl.csv, monthly_returns_LAST30.csv, monthly_returns_PEAD.csv,
  monthly_returns_COMBINED.csv, summary.json, summary.txt, risk_events.txt

Run:  python backtests/combined_portfolio.py            (rebuilds LAST30 from raw 1m, ~3 min)
      python backtests/combined_portfolio.py --fast     (uses data/last30_12names.parquet)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "backtests" / "combined_portfolio_out"

COST = 0.0002                 # frozen 2 bp round-trip of notional (both systems)
TOTAL_CAPITAL = 1_000_000.0
SPLITS = {
    "primary_50_50": {"LAST30": 0.50, "PEAD": 0.50},
    "alt_70_30": {"LAST30": 0.70, "PEAD": 0.30},
}
PEAD_ARM = {"name": "P10_STRONG", "rule": "react >= 0.02", "hold": 10, "react_min": 0.02}
PEAD_ARM_ALT = {"name": "P10", "rule": "react > 0", "hold": 10, "react_min": 0.0}
LAST30_NAME_CAP = 0.25        # sensitivity only: max 25% of the sleeve in any one name

REPORTED_LAST30 = {"n": 13393, "mean_pct": 0.139, "t": 9.94,
                   "source": "backtests/last30_12names_report.md (ALL 11)"}
REPORTED_PEAD = {
    "P5 close": {"n": 11856, "mean_pct": 0.074, "t": 1.93},
    "P10 close": {"n": 11856, "mean_pct": 0.123, "t": 2.42},
    "P10 open": {"n": 11856, "mean_pct": 0.056, "t": 1.11},
    "P20 close": {"n": 11843, "mean_pct": 0.318, "t": 4.53},
    "P10_STRONG react>=2%": {"n": 7884, "mean_pct": 0.223, "t": 3.38},
    "N10 react<0 (short)": {"n": 10918, "mean_pct": -0.035, "t": -0.63},
}


# --------------------------------------------------------------------------------------
# signal / trade reconstruction
# --------------------------------------------------------------------------------------
def build_last30_signals(fast: bool = False):
    """Rebuild the frozen LAST30 11-name trade list from the raw 1-minute bars.

    The signal/trade code is the frozen function one() of
    backtests/last30_overnight_12names.py (lines 22-36), imported verbatim; the signal
    filter / net return is its lines 57-58 (r30 < 0 -> gap - COST).
    """
    stored = ROOT / "data" / "last30_12names.parquet"
    raw_src = True
    if fast and stored.exists():
        df = pd.read_parquet(stored)
        raw_src = False
    else:
        spec = importlib.util.spec_from_file_location(
            "last30_overnight_12names", ROOT / "backtests" / "last30_overnight_12names.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        frames = []
        for s in mod.SYMS:
            frames.append(mod.one(s))
        df = pd.concat(frames, ignore_index=True)
    df["net"] = np.where(df.r30 < 0, df.gap - COST, np.nan)
    sig = df.dropna(subset=["net"]).copy()
    sig["net"] = sig["net"].astype(float)
    # cross-check the rebuild against the stored panel (which the frozen report was made on)
    check = {}
    if stored.exists():
        old = pd.read_parquet(stored)
        m = df.merge(old, on=["date", "symbol"], how="outer", suffixes=("_new", "_old"),
                     indicator=True)
        both = m[m["_merge"] == "both"]
        check = {
            "rows_rebuilt": int(len(df)), "rows_stored": int(len(old)),
            "matched_rows": int(len(both)),
            "only_rebuilt": int((m["_merge"] == "left_only").sum()),
            "only_stored": int((m["_merge"] == "right_only").sum()),
            "max_abs_diff_r30": float((both.r30_new - both.r30_old).abs().max()) if len(both) else None,
            "max_abs_diff_gap": float((both.gap_new - both.gap_old).abs().max()) if len(both) else None,
            "rebuilt_from_raw_1m": bool(raw_src),
        }
    return sig, check


def build_pead_events():
    """Event table, copied verbatim from backtests/pead_sp500.py lines 20-60.

    Only additions: store the per-symbol session index ``i`` and the exit date
    ``exitD = dates[i+10]`` so the daily marks can reuse the same frozen event set.
    The frozen filters (release window, D rule, dropna c10/spy10/spyD) are unchanged.
    """
    e = pd.read_parquet(ROOT / "data" / "earnings_sp500.parquet")
    e["dt"] = pd.to_datetime(e.datetime, utc=True).dt.tz_convert("America/New_York")
    e["edate"] = e.dt.dt.strftime("%Y-%m-%d")
    e["hour"] = e.dt.dt.hour
    e = e[(e.edate >= "2015-01-01") & (e.edate <= "2026-11-30")]
    n_earn = len(e)
    n_sym = e.symbol.nunique()

    d = pd.read_parquet(ROOT / "data" / "sp500_daily.parquet")[["symbol", "date", "open", "close"]]
    d = d.sort_values(["symbol", "date"]).reset_index(drop=True)
    spy = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].set_index("date")["close"]

    by_sym = {}
    for s, g in d.groupby("symbol"):
        dates = g.date.tolist()
        by_sym[s] = (dates, g.open.to_numpy(float), g.close.to_numpy(float),
                     {x: i for i, x in enumerate(dates)})

    rows = []
    for s, ev in e.groupby("symbol"):
        if s not in by_sym:
            continue
        dates, op, cl, _ = by_sym[s]
        darr = np.asarray(dates, dtype="U10")
        for _, r in ev.iterrows():
            i = int(np.searchsorted(darr, r.edate))
            if r.hour >= 16:  # release after 16:00 ET -> first session strictly after
                while i < len(darr) and darr[i] == r.edate:
                    i += 1
            if i < 1 or i >= len(darr):
                continue
            D = str(darr[i])
            rows.append({"symbol": s, "D": D, "i": i, "react": cl[i] / cl[i - 1] - 1,
                         "closeD": cl[i], "openD1": op[i + 1] if i + 1 < len(dates) else np.nan,
                         "c5": cl[i + 5] if i + 5 < len(dates) else np.nan,
                         "c10": cl[i + 10] if i + 10 < len(dates) else np.nan,
                         "c20": cl[i + 20] if i + 20 < len(dates) else np.nan,
                         "spyD": spy.get(D, np.nan),
                         "spy5": spy.get(dates[i + 5], np.nan) if i + 5 < len(dates) else np.nan,
                         "spy10": spy.get(dates[i + 10], np.nan) if i + 10 < len(dates) else np.nan,
                         "spy20": spy.get(dates[i + 20], np.nan) if i + 20 < len(dates) else np.nan})
    ev = pd.DataFrame(rows).dropna(subset=["c10", "spy10", "spyD"])
    ev["exitD"] = [by_sym[s][0][int(i) + 10] for s, i in zip(ev.symbol, ev.i)]
    meta = {"earnings_rows": int(n_earn), "earnings_symbols": int(n_sym),
            "events": int(len(ev)), "react_gt_0": int((ev.react > 0).sum())}
    return ev, by_sym, spy, meta


def pead_arm_table(ev: pd.DataFrame):
    """Reproduction of the pead_sp500.py arm table (lines 66-86)."""
    out = []
    for arm, mask, h, entry in [("P5 close", ev.react > 0, 5, "closeD"),
                                ("P10 close", ev.react > 0, 10, "closeD"),
                                ("P10 open", ev.react > 0, 10, "openD1"),
                                ("P20 close", ev.react > 0, 20, "closeD"),
                                ("P10_STRONG react>=2%", ev.react >= 0.02, 10, "closeD"),
                                ("N10 react<0 (short)", ev.react < 0, 10, "closeD")]:
        x = ev[mask].dropna(subset=[f"c{h}", f"spy{h}", "spyD", entry])
        ex = ((x[f"c{h}"] / x[entry] - 1) - (x[f"spy{h}"] / x["spyD"] - 1) - COST) * 100
        if arm.startswith("N10"):
            ex = -ex
        if len(ex) < 30:
            continue
        t = ex.mean() / ex.std() * np.sqrt(len(ex))
        raw = (x[f"c{h}"] / x[entry] - 1) * 100
        t_raw = raw.mean() / raw.std() * np.sqrt(len(raw))
        out.append({"arm": arm, "n": int(len(ex)), "excess_mean_pct": float(ex.mean()),
                    "t": float(t), "win_pct": float(100 * (ex > 0).mean()),
                    "raw_mean_pct": float(raw.mean()), "raw_t": float(t_raw)})
    return pd.DataFrame(out)


# --------------------------------------------------------------------------------------
# daily P&L arrays on the SPY trading calendar
# --------------------------------------------------------------------------------------
def last30_daily_arrays(sig: pd.DataFrame, cal_index: dict, n: int):
    L_ret = np.zeros(n)          # realised on next_date (settlement morning), net of cost
    L_gap = np.zeros(n)          # gross overnight close(D)->open(D+1), keyed on entry date D
    L_n_enter = np.zeros(n, dtype=int)   # entered at close(D): overnight exposure from D
    L_n_settle = np.zeros(n, dtype=int)  # settled at open(t): P&L booked on t
    dropped = 0
    for nd, grp in sig.groupby("next_date"):
        k = cal_index.get(nd)
        if k is None:
            dropped += len(grp); continue
        L_ret[k] = float(grp.net.mean())
        L_n_settle[k] = len(grp)
    for d, grp in sig.groupby("date"):
        k = cal_index.get(d)
        if k is None:
            continue
        L_gap[k] = float(grp.gap.mean())
        L_n_enter[k] = len(grp)
    return dict(ret=L_ret, gap=L_gap, n_enter=L_n_enter, n_settle=L_n_settle,
                dropped=int(dropped))


def pead_daily_arrays(ev_arm: pd.DataFrame, by_sym: dict, cal_index: dict, n: int,
                      hold: int = 10):
    """Daily marked-to-market sleeve arrays for one PEAD arm (equal-weight, rebalanced at
    every close to 1/N of the sleeve; entry cost 2bp charged at close(D))."""
    s_gross = np.zeros(n)
    c_held = np.zeros(n, dtype=int)      # positions held during session t (entered before t)
    o_sum = np.zeros(n)
    o_cnt = np.zeros(n, dtype=int)       # positions open at close(t): overnight gap sums
    n_new = np.zeros(n, dtype=int)       # entries at close(t)
    n_after = np.zeros(n, dtype=int)     # positions open at close(t) (after entries/exits)
    miss = 0
    for s, i, D in zip(ev_arm.symbol.to_numpy(), ev_arm.i.to_numpy(int), ev_arm.D.to_numpy()):
        dates, op, cl, _ = by_sym[s]
        kD = cal_index.get(D)
        if kD is None:
            miss += 1; continue
        n_new[kD] += 1
        for k in range(1, hold + 1):
            g = cal_index.get(dates[i + k])
            if g is None:
                miss += 1; continue
            s_gross[g] += cl[i + k] / cl[i + k - 1] - 1.0
            c_held[g] += 1
        for k in range(0, hold):
            g = cal_index.get(dates[i + k])
            if g is None:
                miss += 1; continue
            o_sum[g] += op[i + k + 1] / cl[i + k] - 1.0
            o_cnt[g] += 1
            n_after[g] += 1
    gross = np.where(c_held > 0, s_gross / np.maximum(c_held, 1), 0.0)
    cost = np.where(n_after > 0, COST * n_new / np.maximum(n_after, 1), 0.0)
    ret = (1.0 + gross) * (1.0 - cost) - 1.0
    gap = np.where(o_cnt > 0, o_sum / np.maximum(o_cnt, 1), 0.0)
    return dict(ret=ret, gap=gap, gross=gross, cost=cost, n_new=n_new, n_after=n_after,
                n_held=c_held, o_cnt=o_cnt, miss=int(miss))


# --------------------------------------------------------------------------------------
# metrics
# --------------------------------------------------------------------------------------
def drawdown_episodes(eq: pd.Series):
    v = eq.to_numpy(float)
    idx = list(eq.index)
    eps = []
    peak_val, peak_i = v[0], 0
    in_dd = False
    tr_val, tr_i, ep_peak_val, ep_peak_i = v[0], 0, v[0], 0
    for i in range(1, len(v)):
        if not in_dd:
            if v[i] >= peak_val:
                peak_val, peak_i = v[i], i
            else:
                in_dd = True
                ep_peak_val, ep_peak_i = peak_val, peak_i
                tr_val, tr_i = v[i], i
        else:
            if v[i] < tr_val:
                tr_val, tr_i = v[i], i
            if v[i] >= ep_peak_val:
                eps.append({"peak_date": idx[ep_peak_i], "peak_eq": ep_peak_val,
                            "trough_date": idx[tr_i], "trough_eq": tr_val,
                            "recovery_date": idx[i], "dd_pct": tr_val / ep_peak_val - 1,
                            "dd_usd": tr_val - ep_peak_val,
                            "trough_to_recovery_td": int(i - tr_i),
                            "underwater_td": int(i - ep_peak_i), "open": False})
                in_dd = False
                peak_val, peak_i = v[i], i
    if in_dd:
        eps.append({"peak_date": idx[ep_peak_i], "peak_eq": ep_peak_val,
                    "trough_date": idx[tr_i], "trough_eq": tr_val, "recovery_date": None,
                    "dd_pct": tr_val / ep_peak_val - 1, "dd_usd": tr_val - ep_peak_val,
                    "trough_to_recovery_td": None,
                    "underwater_td": int(len(v) - 1 - ep_peak_i), "open": True})
    return pd.DataFrame(eps)


def monthly_table(ret: pd.Series) -> pd.DataFrame:
    """Calendar-month compounded returns in %, years as rows."""
    idx = pd.to_datetime(pd.Index(ret.index))
    r = pd.Series(ret.to_numpy(float), index=idx)
    m = (1 + r).groupby([idx.year, idx.month]).prod() - 1
    tab = (m.unstack() * 100).reindex(columns=range(1, 13))
    tab.columns = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
                   "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    yr = ((1 + r).groupby(idx.year).prod() - 1) * 100
    tab["Year"] = yr.reindex(tab.index).to_numpy()
    tot = ((1 + r).prod() - 1) * 100
    tab.loc["ALL"] = [np.nan] * 12 + [tot]
    tab.index = tab.index.astype(str)
    return tab


def series_metrics(ret: np.ndarray, dates: list, cap: float, label: str):
    """ret[0] must be 0 (anchor row at initial capital)."""
    ret = np.asarray(ret, float)
    eq = cap * np.cumprod(1 + ret)
    prev = np.concatenate([[cap], eq[:-1]])
    pnl = eq - prev
    eqs = pd.Series(eq, index=dates)
    pnl_s = pd.Series(pnl, index=dates)
    ret_s = pd.Series(ret, index=dates)
    dd = eq / np.maximum.accumulate(eq) - 1
    mdd = float(dd.min())
    tr_i = int(np.argmin(dd))
    pk_val = eq[:tr_i + 1].max()
    pk_i = int(np.max(np.where(eq[:tr_i + 1] == pk_val)[0]))
    eps = drawdown_episodes(eqs)
    rec = eps[~eps.open]
    days = (pd.Timestamp(dates[-1]) - pd.Timestamp(dates[0])).days
    years = days / 365.25
    r1 = ret[1:]
    sd = float(np.std(r1, ddof=1)) if len(r1) > 1 else 0.0
    ann_vol = sd * np.sqrt(252)
    sharpe = float(np.mean(r1) / sd * np.sqrt(252)) if sd > 0 else None
    cagr = float((eq[-1] / cap) ** (1 / years) - 1) if years > 0 and eq[-1] > 0 else None
    mtab = monthly_table(ret_s.iloc[1:])
    idx_m = pd.to_datetime(pd.Index(dates[1:]))
    mser = (1 + pd.Series(ret[1:], index=idx_m)).groupby([idx_m.year, idx_m.month]).prod() - 1
    res = {
        "label": label,
        "start": dates[0], "end": dates[-1], "days": int(len(dates)),
        "trading_days_with_activity": int((np.abs(pnl) > 0).sum()),
        "starting_capital": round(float(cap), 2),
        "ending_equity": round(float(eq[-1]), 2),
        "total_pnl_usd": round(float(eq[-1] - cap), 2),
        "total_return_pct": round(float((eq[-1] / cap - 1) * 100), 3),
        "cagr_pct": round(cagr * 100, 3) if cagr is not None else None,
        "ann_vol_pct": round(ann_vol * 100, 3),
        "sharpe": round(sharpe, 3) if sharpe is not None else None,
        "max_dd_pct": round(mdd * 100, 3),
        "max_dd_usd": round(float(eq[tr_i] - eq[pk_i]), 2),
        "max_dd_peak_date": dates[pk_i], "max_dd_peak_equity": round(float(eq[pk_i]), 2),
        "max_dd_trough_date": dates[tr_i], "max_dd_trough_equity": round(float(eq[tr_i]), 2),
        "worst_day_usd": round(float(pnl.min()), 2),
        "worst_day_date": dates[int(np.argmin(pnl))],
        "worst_day_ret_pct": round(float(ret[int(np.argmin(pnl))] * 100), 3),
        "best_day_usd": round(float(pnl.max()), 2),
        "best_day_date": dates[int(np.argmax(pnl))],
        "pct_positive_days": round(float(100 * (r1 > 0).mean()), 2),
        "drawdown_episodes": int(len(eps)),
        "recovered_episodes": int(len(rec)),
        "open_episodes": int(eps.open.sum()),
        "max_trough_to_recovery_td": int(rec.trough_to_recovery_td.max()) if len(rec) else None,
        "median_trough_to_recovery_td": float(rec.trough_to_recovery_td.median()) if len(rec) else None,
        "max_underwater_td": int(eps.underwater_td.max()) if len(eps) else None,
        "pct_positive_months": round(float(100 * (mser > 0).mean()), 1) if len(mser) else None,
    }
    return res, dict(eq=eqs, pnl=pnl_s, ret=ret_s, dd=pd.Series(dd, index=dates),
                     episodes=eps, monthly=mtab)


# --------------------------------------------------------------------------------------
# output helpers
# --------------------------------------------------------------------------------------
def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        v = float(o)
        return None if not np.isfinite(v) else v
    if isinstance(o, float):
        return None if not np.isfinite(o) else o
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, pd.Timestamp):
        return str(o)[:10]
    return o


def safe(x, nd=4):
    if x is None:
        return None
    try:
        x = float(x)
    except Exception:
        return x
    if not np.isfinite(x):
        return None
    return round(x, nd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="reuse data/last30_12names.parquet")
    args = ap.parse_args()
    t_start = time.time()
    OUT.mkdir(parents=True, exist_ok=True)

    print("=" * 96)
    print("COMBINED PORTFOLIO RISK — LAST30 overnight (11 names) + PEAD S&P500 (P10_STRONG)")
    print("=" * 96)

    # ---------------- 1. signals / reproduction ----------------
    t0 = time.time()
    sig, l30_check = build_last30_signals(fast=args.fast)
    x = sig.net * 100
    l30_n, l30_mean = len(x), float(x.mean())
    l30_t = float(x.mean() / x.std() * np.sqrt(len(x)))
    l30_win = float(100 * (x > 0).mean())
    print(f"\n[1] LAST30 rebuilt from {'stored 12-name panel' if args.fast else 'raw 1m bars'} "
          f"in {time.time() - t0:.1f}s")
    print(f"    n={l30_n}  mean net {l30_mean:+.4f}%  t {l30_t:+.2f}  win {l30_win:.0f}%  "
          f"| REPORTED {REPORTED_LAST30['source']}: n={REPORTED_LAST30['n']} "
          f"mean {REPORTED_LAST30['mean_pct']:+.3f}%  t {REPORTED_LAST30['t']:+.2f}")
    print(f"    signals {l30_n} / nights {sig.next_date.nunique()} ; "
          f"dates {sig.date.min()} -> {sig.date.max()} ; next_date max {sig.next_date.max()}")
    if l30_check:
        print(f"    vs stored data/last30_12names.parquet: {l30_check}")

    t0 = time.time()
    ev, by_sym, spy_close, pead_meta = build_pead_events()
    print(f"\n[2] PEAD events rebuilt in {time.time() - t0:.1f}s: {pead_meta}")
    arms = pead_arm_table(ev)
    print("    arm reproduction (excess vs SPY, 2bp cost) vs backtests/pead_sp500_report.md:")
    for _, r in arms.iterrows():
        rep = REPORTED_PEAD.get(r.arm)
        rep_s = (f"REPORTED n={rep['n']} mean {rep['mean_pct']:+.3f}% t {rep['t']:+.2f}"
                 if rep else "no report row")
        print(f"      {r.arm:24s} n={r.n:6d} mean {r.excess_mean_pct:+.4f}% t {r.t:+.2f} "
              f"win {r.win_pct:.0f}% | raw mean {r.raw_mean_pct:+.4f}% t {r.raw_t:+.2f} | {rep_s}")

    # ---------------- 2. calendar & daily sleeve arrays ----------------
    l30 = pd.read_parquet(ROOT / "data" / "underlying_daily_long.parquet")
    spy = l30[l30.symbol == "SPY"].sort_values("date").reset_index(drop=True)
    cal = spy.date.tolist()
    n = len(cal)
    cal_index = {d: i for i, d in enumerate(cal)}
    spy_close_s = spy.set_index("date")["close"]
    spy_open_s = spy.set_index("date")["open"]
    spy_ret = (spy_close_s / spy_close_s.shift(1) - 1).to_numpy(float)      # close(t-1)->close(t)
    spy_on = (spy_open_s / spy_close_s.shift(1) - 1).to_numpy(float)        # close(t-1)->open(t)

    L = last30_daily_arrays(sig, cal_index, n)
    assert L["n_settle"].sum() == l30_n, (L["n_settle"].sum(), l30_n)
    assert L["n_enter"].sum() == l30_n

    arm_ev = ev[ev.react >= PEAD_ARM["react_min"]].copy()
    P = pead_daily_arrays(arm_ev, by_sym, cal_index, n, hold=PEAD_ARM["hold"])
    # consistency: positions held during t must equal positions open at close(t-1)
    diff_held = int(np.abs(P["n_held"][1:] - P["n_after"][:-1]).max())
    print(f"\n[3] calendar {cal[0]} -> {cal[-1]} ({n} sessions)")
    print(f"    LAST30: {l30_n} trades, {int(L['n_enter'].sum())} entries, "
          f"{int(L['n_settle'].sum())} settlements, dropped {L['dropped']}")
    print(f"    PEAD {PEAD_ARM['name']}: {len(arm_ev)} trades, {int(P['n_new'].sum())} entries, "
          f"holding-day mismatches {P['miss']}, max |n_held - n_after(t-1)| = {diff_held}; "
          f"concurrency mean {P['n_after'][P['n_after'] > 0].mean():.1f} "
          f"median {np.median(P['n_after']):.0f} p95 {np.percentile(P['n_after'], 95):.0f} "
          f"max {int(P['n_after'].max())}")
    if P["miss"] or diff_held:
        print("    WARNING: PEAD calendar mismatch — see above")

    # ---------------- 3. windows ----------------
    i_start = int(np.flatnonzero(L["n_enter"] > 0)[0])                 # first LAST30 entry day
    last_act = np.flatnonzero((L["n_settle"] + L["n_enter"] + P["n_held"] + P["n_after"]) > 0)
    i_end = int(last_act[-1])
    pead_first = int(np.flatnonzero(P["n_new"] > 0)[0])
    p_start = pead_first
    print(f"    combined window: anchor {cal[i_start - 1]} | first active {cal[i_start]} | "
          f"last active {cal[i_end]}")
    print(f"    PEAD standalone window: anchor {cal[p_start - 1]} | first active {cal[p_start]} | "
          f"last active {cal[i_end]}")

    # slice helper: returns (dates, anchor+returns, sliced arrays)
    def window(i_first, i_last):
        i0 = i_first - 1
        dates = cal[i0:i_last + 1]
        return dates

    dates_c = window(i_start, i_end)                 # combined
    L_ret_w = np.concatenate([[0.0], L["ret"][i_start:i_end + 1]])
    P_ret_w = np.concatenate([[0.0], P["ret"][i_start:i_end + 1]])
    dates_p = window(p_start, i_end)                 # PEAD standalone full history
    P_ret_full = np.concatenate([[0.0], P["ret"][p_start:i_end + 1]])
    L_ret_full = np.concatenate([[0.0], L["ret"][i_start:i_end + 1]])

    # ---------------- 4. sleeves & primary allocation ----------------
    capL = TOTAL_CAPITAL * SPLITS["primary_50_50"]["LAST30"]
    capP = TOTAL_CAPITAL * SPLITS["primary_50_50"]["PEAD"]
    mL, auxL = series_metrics(L_ret_full, dates_c, capL, "LAST30")
    mP, auxP = series_metrics(P_ret_w, dates_c, capP, "PEAD (combined window)")
    mPfull, auxPfull = series_metrics(P_ret_full, dates_p, capP, "PEAD (full history)")

    eqC = auxL["eq"] + auxP["eq"]
    pnlC = auxL["pnl"] + auxP["pnl"]
    prevC = np.concatenate([[capL + capP], eqC.to_numpy(float)[:-1]])
    retC = pnlC.to_numpy(float) / prevC
    mC, auxC = series_metrics(retC, dates_c, capL + capP, "COMBINED 50/50")
    # SPY buy-and-hold benchmark on the same window (close(t-1)->close(t), same capital base)
    spy_px = spy_close_s.reindex(dates_c).to_numpy(float)
    spy_ret_w = np.concatenate([[0.0], spy_px[1:] / spy_px[:-1] - 1.0])
    mS, auxS = series_metrics(spy_ret_w, dates_c, capL + capP, "SPY buy-and-hold")

    # ---------------- 5. alt split 70/30 (sleeve returns are scale-invariant) ----------------
    capL2 = TOTAL_CAPITAL * SPLITS["alt_70_30"]["LAST30"]
    capP2 = TOTAL_CAPITAL * SPLITS["alt_70_30"]["PEAD"]
    eqL2 = capL2 * (1 + auxL["ret"]).cumprod()
    eqP2 = capP2 * (1 + auxP["ret"]).cumprod()
    eqC2 = eqL2 + eqP2
    pnlC2 = eqC2.diff().fillna(eqC2.iloc[0] - (capL2 + capP2))
    prevC2 = np.concatenate([[capL2 + capP2], eqC2.to_numpy(float)[:-1]])
    retC2 = pnlC2.to_numpy(float) / prevC2
    mC2, auxC2 = series_metrics(retC2, dates_c, capL2 + capP2, "COMBINED 70/30")

    # ---------------- 6. PEAD alternative arm (P10 react>0) sensitivity ----------------
    ev_alt = ev[ev.react > 0].copy()
    P_alt = pead_daily_arrays(ev_alt, by_sym, cal_index, n, hold=10)
    P_alt_w = np.concatenate([[0.0], P_alt["ret"][i_start:i_end + 1]])
    eqL_alt = capL * (1 + auxL["ret"]).cumprod()
    eqP_alt = capP * (1 + pd.Series(P_alt_w)).cumprod()
    eqC3 = eqL_alt.to_numpy() + eqP_alt.to_numpy()
    pnlC3 = np.diff(np.concatenate([[capL + capP], eqC3]))
    retC3 = pnlC3 / np.concatenate([[capL + capP], eqC3[:-1]])
    mC3, auxC3 = series_metrics(retC3, dates_c, capL + capP,
                                 "COMBINED 50/50 with PEAD P10 react>0 arm")

    # ---------------- 7. LAST30 per-name cap sensitivity (25% max per name) ----------------
    n_enter = L["n_enter"][i_start:i_end + 1].astype(float)
    factor = np.where(n_enter > 0, np.minimum(1.0, LAST30_NAME_CAP * n_enter), 0.0)
    L_ret_cap = L_ret_w.copy()
    L_ret_cap[1:] = L_ret_w[1:] * factor
    eqL_cap = capL * (1 + pd.Series(L_ret_cap)).cumprod()
    eqC4 = eqL_cap.to_numpy() + auxP["eq"].to_numpy()
    pnlC4 = np.diff(np.concatenate([[capL + capP], eqC4]))
    retC4 = pnlC4 / np.concatenate([[capL + capP], eqC4[:-1]])
    mC4, auxC4 = series_metrics(retC4, dates_c, capL + capP,
                                 "COMBINED 50/50 with LAST30 25%-per-name cap")

    # ---------------- 8. daily frame (primary 50/50) ----------------
    anchor = np.zeros(len(dates_c), dtype=bool)
    anchor[0] = True
    idx0 = i_start - 1                       # index in full arrays of the anchor date
    sl = slice(idx0, i_end + 1)

    def w0(arr):
        """slice full array to the combined window, zeroing the anchor row"""
        a = np.asarray(arr[sl]).copy()
        a[0] = 0
        return a

    P_ret_cw = P["ret"][sl].copy(); P_ret_cw[0] = 0.0
    L_ret_cw = L["ret"][sl].copy(); L_ret_cw[0] = 0.0
    L_gap_cw = L["gap"][sl].copy(); L_gap_cw[0] = 0.0
    P_gap_cw = P["gap"][sl].copy(); P_gap_cw[0] = 0.0
    eqL = auxL["eq"].to_numpy(float)
    eqP = auxP["eq"].to_numpy(float)
    prevL = np.concatenate([[capL], eqL[:-1]])
    prevP = np.concatenate([[capP], eqP[:-1]])
    prevC_ = np.concatenate([[capL + capP], eqC.to_numpy(float)[:-1]])

    df = pd.DataFrame({
        "date": dates_c,
        "is_anchor": anchor,
        "last30_ret": L_ret_cw,
        "pead_ret": P_ret_cw,
        "combined_ret": retC,
        "last30_pnl_usd": auxL["pnl"].to_numpy(float),
        "pead_pnl_usd": auxP["pnl"].to_numpy(float),
        "combined_pnl_usd": pnlC.to_numpy(float),
        "last30_equity": eqL,
        "pead_equity": eqP,
        "combined_equity": eqC.to_numpy(float),
        "last30_dd_pct": auxL["dd"].to_numpy(float) * 100,
        "pead_dd_pct": auxP["dd"].to_numpy(float) * 100,
        "combined_dd_pct": auxC["dd"].to_numpy(float) * 100,
        "last30_n_enter": w0(L["n_enter"]),            # entered at close(t), held overnight
        "last30_n_settle": w0(L["n_settle"]),          # settled at open(t), P&L booked on t
        "pead_n_new": w0(P["n_new"]),                  # entries at close(t)
        "pead_n_open": w0(P["n_after"]),               # positions open at close(t)
        "pead_n_held": w0(P["n_held"]),                # positions at risk during session t
        "last30_notional_usd": np.where(w0(L["n_enter"]) > 0, eqL, 0.0),
        "pead_notional_usd": np.where(w0(P["n_after"]) > 0, eqP, 0.0),
        "both_active_overnight": (w0(L["n_enter"]) > 0) & (w0(P["n_after"]) > 0),
        "both_pnl": (w0(L["n_settle"]) > 0) & (w0(P["n_held"]) > 0),
        "spy_ret": np.where(anchor, 0.0, spy_ret[sl]),
        "spy_overnight_ret": np.where(anchor, 0.0, spy_on[sl]),
        "last30_overnight_gross_next": L_gap_cw,       # close(t) -> open(t+1), basket gap (gross)
        "pead_overnight_gross_next": P_gap_cw,         # close(t) -> open(t+1), positions open at close(t)
    })
    df["combined_gross_usd"] = df["last30_notional_usd"] + df["pead_notional_usd"]
    df["combined_gross_pct_equity"] = df["combined_gross_usd"] / df["combined_equity"]
    # overnight gap from close(t-1) to open(t), settled on date t
    gap_usd = np.zeros(len(dates_c))
    gap_usd[1:] = (prevL[1:] * L_gap_cw[:-1] + prevP[1:] * P_gap_cw[:-1])
    df["overnight_gap_usd"] = gap_usd
    df["overnight_gap_pct"] = gap_usd / prevC_
    df["combined_pnl_70_30_usd"] = pnlC2.to_numpy(float)
    df["combined_equity_70_30"] = eqC2.to_numpy(float)

    df.to_csv(OUT / "daily_pnl.csv", index=False)
    auxL["monthly"].to_csv(OUT / "monthly_returns_LAST30.csv", float_format="%.4f")
    auxPfull["monthly"].to_csv(OUT / "monthly_returns_PEAD.csv", float_format="%.4f")
    auxC["monthly"].to_csv(OUT / "monthly_returns_COMBINED.csv", float_format="%.4f")

    # ---------------- 9. risk tables ----------------
    # worst days
    def worst_days(pnl_s: pd.Series, ret_s: pd.Series, k: int, extra=None):
        t = pd.DataFrame({"date": pnl_s.index, "pnl_usd": pnl_s.to_numpy(float),
                          "ret_pct": ret_s.to_numpy(float) * 100})
        if extra is not None:
            for c in extra:
                t[c] = extra[c]
        t = t.sort_values("pnl_usd").head(k).reset_index(drop=True)
        t.index = t.index + 1
        return t

    wd_C = worst_days(pnlC, pd.Series(retC, index=dates_c), 20,
                      extra={"last30_pnl_usd": auxL["pnl"].to_numpy(float),
                             "pead_pnl_usd": auxP["pnl"].to_numpy(float),
                             "last30_n_settle": df.last30_n_settle.to_numpy(int),
                             "pead_n_held": df.pead_n_held.to_numpy(int),
                             "overnight_gap_pct": df.overnight_gap_pct.to_numpy(float) * 100})
    wd_L = worst_days(auxL["pnl"], auxL["ret"], 20)
    wd_P = worst_days(auxP["pnl"], auxP["ret"], 20)

    # worst overnight gaps (gap is keyed on the night closing on date t = row t)
    og = df[["date", "overnight_gap_usd", "overnight_gap_pct", "combined_pnl_usd",
             "combined_ret", "last30_n_settle", "pead_n_held"]].copy()
    og["last30_gap_component_usd"] = np.concatenate([[0.0], prevL[1:] * L_gap_cw[:-1]])
    og["pead_gap_component_usd"] = np.concatenate([[0.0], prevP[1:] * P_gap_cw[:-1]])
    og["overnight_gap_pct"] = og["overnight_gap_pct"] * 100
    og["combined_ret"] = og["combined_ret"] * 100
    og = og.rename(columns={"combined_ret": "combined_ret_pct"})
    og = og[~anchor].sort_values("overnight_gap_usd").head(15).reset_index(drop=True)
    og.index = og.index + 1

    # exposure / capital
    expo = {
        "max_concurrent_names_close": int((df.last30_n_enter + df.pead_n_open).max()),
        "max_concurrent_names_close_date": df.loc[(df.last30_n_enter + df.pead_n_open).idxmax(), "date"],
        "mean_concurrent_names_close": round(float((df.last30_n_enter + df.pead_n_open).mean()), 2),
        "max_last30_names": int(df.last30_n_enter.max()),
        "max_pead_names": int(df.pead_n_open.max()),
        "max_pead_names_date": df.loc[df.pead_n_open.idxmax(), "date"],
        "days_both_active_overnight": int(df.both_active_overnight.sum()),
        "days_both_pnl": int(df.both_pnl.sum()),
        "days_last30_only_overnight": int(((df.last30_n_enter > 0) & (df.pead_n_open == 0)).sum()),
        "days_pead_only_overnight": int(((df.last30_n_enter == 0) & (df.pead_n_open > 0)).sum()),
        "days_neither": int(((df.last30_n_enter == 0) & (df.pead_n_open == 0)).sum()),
        "days_total": int(len(df)),
        "peak_gross_usd": round(float(df.combined_gross_usd.max()), 2),
        "peak_gross_date": df.loc[df.combined_gross_usd.idxmax(), "date"],
        "peak_gross_pct_equity": round(float(df.combined_gross_pct_equity.max() * 100), 3),
        "max_last30_notional_usd": round(float(df.last30_notional_usd.max()), 2),
        "max_pead_notional_usd": round(float(df.pead_notional_usd.max()), 2),
        "max_single_name_last30_usd": round(float((df.last30_equity / df.last30_n_enter.replace(0, np.nan)).max()), 2),
        "max_single_name_pead_usd": round(float((df.pead_equity / df.pead_n_open.replace(0, np.nan)).max()), 2),
        "max_single_name_share_of_combined": round(float((
            (df.last30_equity / df.last30_n_enter.replace(0, np.nan)).fillna(0)
            / df.combined_equity).max() * 100), 2),
        "nights_last30_n_eq_1": int((df.last30_n_enter == 1).sum()),
        "nights_last30_n_le_2": int((df.last30_n_enter.between(1, 2)).sum()),
        "nights_last30_active": int((df.last30_n_enter > 0).sum()),
        "days_pead_n_eq_1": int((df.pead_n_open == 1).sum()),
        "days_pead_n_le_3": int((df.pead_n_open.between(1, 3)).sum()),
        "min_pead_names_when_active": int(df.loc[df.pead_n_open > 0, "pead_n_open"].min()),
        "days_both_sleeves_negative": int(((df.last30_pnl_usd < 0) & (df.pead_pnl_usd < 0)).sum()),
        "days_both_sleeves_positive": int(((df.last30_pnl_usd > 0) & (df.pead_pnl_usd > 0)).sum()),
        "mean_last30_notional_usd_when_active": round(float(df.loc[df.last30_n_enter > 0, "last30_notional_usd"].mean()), 2),
        "mean_pead_notional_usd_when_active": round(float(df.loc[df.pead_n_open > 0, "pead_notional_usd"].mean()), 2),
        "mean_pead_names_when_active": round(float(df.loc[df.pead_n_open > 0, "pead_n_open"].mean()), 1),
        "median_pead_names_when_active": float(df.loc[df.pead_n_open > 0, "pead_n_open"].median()),
        "p95_pead_names_when_active": float(df.loc[df.pead_n_open > 0, "pead_n_open"].quantile(0.95)),
    }

    # ---------------- 10. correlation ----------------
    d_ret = pd.DataFrame({"l": auxL["ret"], "p": auxP["ret"], "c": pd.Series(retC, index=dates_c),
                          "spy": df.spy_ret.to_numpy(float),
                          "spy_on": df.spy_overnight_ret.to_numpy(float),
                          "l_pnl": auxL["pnl"], "p_pnl": auxP["pnl"]}).iloc[1:]
    both = (df.both_pnl.to_numpy()[1:])
    corr = {
        "pearson_pnl_last30_vs_pead": round(float(d_ret.l_pnl.corr(d_ret.p_pnl)), 4),
        "spearman_pnl_last30_vs_pead": round(float(d_ret.l_pnl.corr(d_ret.p_pnl, method="spearman")), 4),
        "pearson_ret_last30_vs_pead": round(float(d_ret.l.corr(d_ret.p)), 4),
        "spearman_ret_last30_vs_pead": round(float(d_ret.l.corr(d_ret.p, method="spearman")), 4),
        "both_pnl_days": int(both.sum()),
        "pearson_pnl_both_active": round(float(d_ret.l_pnl[both].corr(d_ret.p_pnl[both])), 4),
        "spearman_pnl_both_active": round(float(d_ret.l_pnl[both].corr(d_ret.p_pnl[both], method="spearman")), 4),
        "pearson_ret_both_active": round(float(d_ret.l[both].corr(d_ret.p[both])), 4),
        "pearson_last30_vs_spy_close": round(float(d_ret.l.corr(d_ret.spy)), 4),
        "spearman_last30_vs_spy_close": round(float(d_ret.l.corr(d_ret.spy, method="spearman")), 4),
        "pearson_pead_vs_spy_close": round(float(d_ret.p.corr(d_ret.spy)), 4),
        "spearman_pead_vs_spy_close": round(float(d_ret.p.corr(d_ret.spy, method="spearman")), 4),
        "pearson_combined_vs_spy_close": round(float(d_ret.c.corr(d_ret.spy)), 4),
        "pearson_last30_vs_spy_overnight": round(float(d_ret.l.corr(d_ret.spy_on)), 4),
        "pearson_pead_vs_spy_overnight": round(float(d_ret.p.corr(d_ret.spy_on)), 4),
        "pearson_combined_vs_spy_overnight": round(float(d_ret.c.corr(d_ret.spy_on)), 4),
        "last30_beta_to_spy_close": round(float(np.polyfit(d_ret.spy, d_ret.l, 1)[0]), 3),
        "pead_beta_to_spy_close": round(float(np.polyfit(d_ret.spy, d_ret.p, 1)[0]), 3),
        "combined_beta_to_spy_close": round(float(np.polyfit(d_ret.spy, d_ret.c, 1)[0]), 3),
    }

    # ---------------- 11. PEAD alpha diagnostic ----------------
    p_mean = float(d_ret.p.mean()); spy_mean = float(d_ret.spy.mean())
    alpha = {
        "pead_mean_daily_ret_pct": round(p_mean * 100, 4),
        "spy_mean_daily_ret_pct_same_window": round(spy_mean * 100, 4),
        "pead_minus_spy_daily_pct": round((p_mean - spy_mean) * 100, 4),
        "pead_ann_excess_vs_spy_pct": round((p_mean - spy_mean) * 252 * 100, 2),
        "last30_mean_daily_ret_pct": round(float(d_ret.l.mean()) * 100, 4),
        "last30_ann_excess_naive_pct": round((float(d_ret.l.mean()) - spy_mean) * 252 * 100, 2),
    }

    # ---------------- 12. summary.json ----------------
    summary = {
        "generated_utc": datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"),
        "meta": {
            "script": "backtests/combined_portfolio.py",
            "last30_source_run": "fast (stored 12-name panel)" if args.fast else "rebuilt from raw 1m bars",
            "calendar": {"first": cal[0], "last": cal[-1], "sessions": n},
            "combined_window": {"anchor": dates_c[0], "first_active": dates_c[1], "last_active": dates_c[-1],
                                "trading_days": len(dates_c)},
            "pead_full_window": {"anchor": dates_p[0], "first_active": dates_p[1], "last_active": dates_p[-1],
                                 "trading_days": len(dates_p)},
            "inputs": {str(ROOT / "data" / f): {"bytes": int((ROOT / "data" / f).stat().st_size),
                                                "mtime": datetime.utcfromtimestamp((ROOT / "data" / f).stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")}
                       for f in ["last30_12names.parquet", "underlying_daily_long.parquet",
                                 "earnings_sp500.parquet", "sp500_daily.parquet"]},
        },
        "assumptions": {
            "total_capital_usd": TOTAL_CAPITAL,
            "primary_split": {"LAST30": 0.50, "PEAD": 0.50},
            "alt_split": {"LAST30": 0.70, "PEAD": 0.30},
            "cost_bp_round_trip": COST * 1e4,
            "last30_sizing": "1/N of the LAST30 sleeve per signal each night (equal split, no cap)",
            "pead_sizing": "equal weight 1/N of the PEAD sleeve across all open positions, rebalanced at every close; fully invested while N>0; no cap",
            "cross_sleeve_rebalancing": "none; each sleeve compounds from its own initial allocation",
            "last30_pnl_booking": "realised on the settlement morning (next session open)",
            "pead_pnl_booking": "daily close-to-close mark of open positions; 2bp cost charged on the entry close",
            "pead_arm": PEAD_ARM,
            "missing_data": "none filled; trades exist only where frozen scripts had prices",
        },
        "reproduction": {
            "last30": {"rebuilt": {"n": l30_n, "mean_pct": safe(l30_mean, 4), "t": safe(l30_t, 2),
                                     "win_pct": safe(l30_win, 1)},
                       "reported": REPORTED_LAST30, "check": l30_check},
            "pead_events": pead_meta,
            "pead_arms": arms.to_dict(orient="records"),
            "pead_reported": REPORTED_PEAD,
        },
        "metrics": {
            "LAST30": mL,
            "PEAD_full_history": mPfull,
            "PEAD_combined_window": mP,
            "COMBINED_primary_50_50": mC,
            "COMBINED_alt_70_30": mC2,
            "COMBINED_pead_arm_react_gt_0": mC3,
            "COMBINED_last30_25pct_name_cap": mC4,
            "SPY_buy_hold_same_window": mS,
        },
        "exposure": expo,
        "correlation": corr,
        "alpha_diagnostic": alpha,
        "worst_days": {
            "combined_top20": wd_C.to_dict(orient="records"),
            "last30_top20": wd_L.to_dict(orient="records"),
            "pead_top20": wd_P.to_dict(orient="records"),
        },
        "worst_overnight_gaps_top15": og.to_dict(orient="records"),
        "worst_months": {},
        "drawdown_episodes_top": {},
        "files": {
            "daily_pnl": "backtests/combined_portfolio_out/daily_pnl.csv",
            "monthly_LAST30": "backtests/combined_portfolio_out/monthly_returns_LAST30.csv",
            "monthly_PEAD": "backtests/combined_portfolio_out/monthly_returns_PEAD.csv",
            "monthly_COMBINED": "backtests/combined_portfolio_out/monthly_returns_COMBINED.csv",
        },
    }
    for lbl, aux in [("LAST30", auxL), ("PEAD", auxPfull), ("COMBINED", auxC),
                     ("COMBINED_70_30", auxC2), ("SPY_BH", auxS)]:
        mt = aux["monthly"].drop(index="ALL").drop(columns=["Year"])
        st = mt.stack().sort_values()
        summary["worst_months"][lbl] = [{"month": f"{y}-{c}", "ret_pct": round(float(v), 2)}
                                        for (y, c), v in st.head(10).items()]
        ep = aux["episodes"].sort_values("dd_pct").head(12).copy()
        ep["dd_pct"] = (ep["dd_pct"] * 100).round(2)
        ep["dd_usd"] = ep["dd_usd"].round(2)
        ep["peak_eq"] = ep["peak_eq"].round(0)
        ep["trough_eq"] = ep["trough_eq"].round(0)
        summary["drawdown_episodes_top"][lbl] = ep.to_dict(orient="records")

    (OUT / "summary.json").write_text(json.dumps(_clean(summary), indent=1), encoding="utf-8")

    # ---------------- 13. text outputs ----------------
    L_txt = []
    A = L_txt.append
    A("COMBINED PORTFOLIO RISK — TEXT SUMMARY")
    A(f"generated (UTC): {summary['generated_utc']}")
    A(f"combined window: {dates_c[0]} (anchor) .. {dates_c[-1]}   |   PEAD full window: {dates_p[0]} .. {dates_p[-1]}")
    A("allocation: $1,000,000 = $500,000 LAST30 + $500,000 PEAD (primary); alt 70/30 sensitivity")
    A("")
    A("== REPRODUCTION ==")
    A(f"LAST30  rebuilt n={l30_n} mean {l30_mean:+.4f}% t {l30_t:+.2f} | reported n=13393 mean +0.139% t 9.94")
    for _, r in arms.iterrows():
        A(f"PEAD {r.arm:24s} n={r.n:6d} excess {r.excess_mean_pct:+.3f}% t {r.t:+.2f} | "
          f"raw {r.raw_mean_pct:+.3f}% t {r.raw_t:+.2f}")
    A("")
    A("== METRICS ==")
    hdr = f"{'metric':34s}" + "".join(f"{k:>24s}" for k in ["LAST30", "PEAD(full)", "PEAD(window)", "COMBINED 50/50", "SPY B&H"])
    A(hdr)
    rows = [("start / end", lambda m: f"{m['start']}..{m['end']}"),
            ("starting capital $", lambda m: f"{m['starting_capital']:,.0f}"),
            ("ending equity $", lambda m: f"{m['ending_equity']:,.0f}"),
            ("total P&L $", lambda m: f"{m['total_pnl_usd']:,.0f}"),
            ("total return %", lambda m: f"{m['total_return_pct']:+.2f}"),
            ("CAGR %", lambda m: f"{m['cagr_pct']:+.2f}"),
            ("ann vol %", lambda m: f"{m['ann_vol_pct']:.2f}"),
            ("Sharpe", lambda m: f"{m['sharpe']:+.2f}"),
            ("max DD %", lambda m: f"{m['max_dd_pct']:.2f}"),
            ("max DD $", lambda m: f"{m['max_dd_usd']:,.0f}"),
            ("max DD peak date", lambda m: str(m['max_dd_peak_date'])),
            ("max DD trough date", lambda m: str(m['max_dd_trough_date'])),
            ("worst day $", lambda m: f"{m['worst_day_usd']:,.0f}"),
            ("worst day date", lambda m: str(m['worst_day_date'])),
            ("worst day %", lambda m: f"{m['worst_day_ret_pct']:+.2f}"),
            ("% positive days", lambda m: f"{m['pct_positive_days']:.1f}"),
            ("DD episodes", lambda m: f"{m['drawdown_episodes']} (recovered {m['recovered_episodes']}, open {m['open_episodes']})"),
            ("median trough->recovery td", lambda m: f"{m['median_trough_to_recovery_td']}"),
            ("max trough->recovery td", lambda m: f"{m['max_trough_to_recovery_td']}"),
            ("max underwater td", lambda m: f"{m['max_underwater_td']}"),
            ("% positive months", lambda m: f"{m['pct_positive_months']}")]
    for name, fn in rows:
        A(f"{name:34s}" + "".join(f"{fn(m):>24s}" for m in [mL, mPfull, mP, mC, mS]))
    A("")
    A("== SENSITIVITIES (combined, same window) ==")
    for m in [mC, mC2, mC3, mC4]:
        A(f"{m['label']:52s} total {m['total_return_pct']:+.2f}%  CAGR {m['cagr_pct']:+.2f}%  "
          f"vol {m['ann_vol_pct']:.2f}%  Sharpe {m['sharpe']:+.2f}  maxDD {m['max_dd_pct']:.2f}% ($ {m['max_dd_usd']:,.0f})"
          f"  worst day {m['worst_day_ret_pct']:+.2f}% on {m['worst_day_date']}  worst $ {m['worst_day_usd']:,.0f}")
    A("")
    A("== EXPOSURE / CAPITAL ==")
    for k, v in expo.items():
        A(f"{k:42s} {v}")
    A("")
    A("== CORRELATION ==")
    for k, v in corr.items():
        A(f"{k:42s} {v}")
    A("")
    A("== ALPHA DIAGNOSTIC (combined window) ==")
    for k, v in alpha.items():
        A(f"{k:42s} {v}")
    A("")
    A("== MONTHLY RETURNS — COMBINED 50/50 (%) ==")
    A(auxC["monthly"].round(2).to_string())
    A("")
    A("== MONTHLY RETURNS — LAST30 (%) ==")
    A(auxL["monthly"].round(2).to_string())
    A("")
    A("== MONTHLY RETURNS — PEAD full history (%) ==")
    A(auxPfull["monthly"].round(2).to_string())
    (OUT / "summary.txt").write_text("\n".join(L_txt) + "\n", encoding="utf-8")

    # risk_events.txt
    R = []
    B = R.append
    B("COMBINED PORTFOLIO RISK — WORST EVENTS TEXT SUMMARY")
    B(f"generated (UTC): {summary['generated_utc']}")
    B("")
    B("== WORST 20 COMBINED TRADING DAYS (by $ P&L) ==")
    B(wd_C.round(2).to_string())
    B("")
    B("== WORST 20 LAST30 TRADING DAYS ==")
    B(wd_L.round(2).to_string())
    B("")
    B("== WORST 20 PEAD TRADING DAYS ==")
    B(wd_P.round(2).to_string())
    B("")
    B("== WORST 15 OVERNIGHT GAPS OF THE COMBINED BOOK (close(t-1)->open(t), gross, $ and % of equity) ==")
    B("  (gap components: LAST30 sleeve equity at close * basket gap; PEAD sleeve equity at close * open-position gap)")
    B(og.round(3).to_string())
    B("")
    for lbl, aux in [("LAST30", auxL), ("PEAD", auxPfull), ("COMBINED", auxC), ("COMBINED 70/30", auxC2),
                     ("SPY buy&hold", auxS)]:
        B(f"== DRAWDOWN EPISODES — {lbl} (12 deepest) ==")
        ep = aux["episodes"].sort_values("dd_pct").head(12).copy()
        ep["dd_pct"] = (ep["dd_pct"] * 100).round(2)
        ep["dd_usd"] = ep["dd_usd"].round(0)
        B(ep.round(3).to_string())
        B("")
    (OUT / "risk_events.txt").write_text("\n".join(R) + "\n", encoding="utf-8")

    # ---------------- 14. console report ----------------
    print("\n" + "\n".join(L_txt[:70]))
    print("\n--- worst 20 combined days ---")
    print(wd_C.round(2).to_string())
    print("\n--- worst 15 overnight gaps ---")
    print(og.round(3).to_string())
    print("\n--- drawdown episodes (combined, 12 deepest) ---")
    ep = auxC["episodes"].sort_values("dd_pct").head(12).copy()
    ep["dd_pct"] = (ep["dd_pct"] * 100).round(2)
    print(ep.round(2).to_string())
    print(f"\nwrote {OUT}/ daily_pnl.csv monthly_returns_*.csv summary.json summary.txt risk_events.txt")
    print(f"done in {time.time() - t_start:.1f}s")


if __name__ == "__main__":
    main()
