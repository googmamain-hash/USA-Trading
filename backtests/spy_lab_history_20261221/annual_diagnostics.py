"""Combine Codex's per-year history.py summaries and produce diagnostics per year."""
from pathlib import Path
import pandas as pd, numpy as np

base = Path(__file__).resolve().parent
years = [2020, 2021, 2022, 2023, 2024, 2025]
sums = {}
for y in years:
    p = base / f"coverage_{y}_summary.csv"
    if not p.exists():
        p = base / "coverage_2021_2022_2023_2025_summary.csv"
        d = pd.read_csv(p); d = d[d.year == y]
    else:
        d = pd.read_csv(p)
    sums[y] = d
allsum = pd.concat([sums[y] for y in years], ignore_index=True)
allsum.to_csv(base / "coverage_annual_summary.csv", index=False)
print("== ANNUAL SUMMARY ==")
print(allsum[["year", "rows", "windows", "both_sides", "entry", "priced", "observed", "missing_anchor", "entry_and_prior"]].to_string(index=False))

win = pd.read_csv(base / "windows.csv", parse_dates=["date", "exit", "prev"])
print("\n== WINDOWS ==")
for y in years:
    d = win[win.date.dt.year == y]
    print(f"{y}: n={len(d)} date {d.date.min().date()}..{d.date.max().date()} | spot NaN:", int(d.spot.isna().sum()),
          "| prev!=same-year:", int((d.prev.dt.year != y).sum()) + int(d.prev.isna().sum()))

print("\n== PER-YEAR COVERAGE DIAGNOSTICS ==")
diag = []
for y in years:
    c = pd.read_csv(base / f"coverage_{y}.csv", parse_dates=["date", "exit", "front", "back", "prev"])
    w = win[win.date.dt.year == y]
    wd = set(w.date)
    cd = set(c.date)
    selmissing = sorted(wd - cd)             # windows with NO selection rows at all
    obs_bad = c[~c.observed]
    # which marks missing on observed-bad rows
    def na(term_col):
        return int(c[term_col].isna().sum())
    d = dict(year=y, cov_dates=len(cd), windows=len(wd), no_selection_dates=len(selmissing),
             sel_dates_missing=selmissing[:6],
             observed_false_rows=len(obs_bad), obs_false_dates=obs_bad.date.nunique(),
             na_dates=dict(c=na("date_front"), c2=na("date_back"), x=na("exit_front"), x2=na("exit_back")),
             prev_valid_dates=int(c.groupby("date").previous_valid.all().sum()),
             prev_valid_legs=int(c.previous_valid.sum()),
             sizeok_entry=int((c[["front_date_sizeok","back_date_sizeok"]].fillna(False).all(axis=1)).sum()), entry_legs=len(c),
             sizeok_all8=int((c[["front_date_sizeok","back_date_sizeok","front_exit_sizeok","back_exit_sizeok"]].fillna(False).all(axis=1)).sum()),
             cp_counts=c.cp.value_counts().to_dict())
    diag.append(d)
    print(y, d)
pd.DataFrame(diag).to_csv(base / "coverage_diagnostics.csv", index=False)

print("\n== QUOTE QUALITY PER FILE ==")
qq = []
for y in years:
    f = base / f"options_{y}.parquet"
    if not f.exists():
        f = Path(r"C:/USA Trading/backtests/spy_2024_pilot_20261220/options_2024.parquet")
    x = pd.read_parquet(f, columns=["date", "symbol", "expiration", "strike", "type", "bid", "ask", "bid_size", "ask_size", "volume", "open_interest", "last", "mark"])
    x["date"] = pd.to_datetime(x.date); x["expiration"] = pd.to_datetime(x.expiration)
    x["cp"] = x.type.str.lower().map({"c": "Call", "call": "Call", "p": "Put", "put": "Put"})
    ok = (x.bid > 0) & (x.ask >= x.bid) & np.isfinite(x.ask) & ((x.ask - x.bid) <= 0.1 * (x.ask + x.bid) + 1e-10)
    dups = int(x.duplicated(["date", "expiration", "strike", "cp"]).sum())
    days = x.groupby("date").size()
    qq.append(dict(year=y, rows=len(x), dates=x.date.nunique(), first=x.date.min().date(), last=x.date.max().date(),
                   ok_pct=round(100 * ok.mean(), 1), bid_le0_pct=round(100 * (x.bid <= 0).mean(), 1),
                   askltbid=int((x.ask < x.bid).sum()), wide_pct=round(100 * ((x.ask - x.bid) > 0.1 * (x.ask + x.bid) + 1e-10).mean(), 1),
                   sizes_ok_pct=round(100 * ((x.bid_size >= 1) & (x.ask_size >= 1))[ok].mean(), 1),
                   size_med=float(x.bid_size[ok].median()),
                   vol_pos_pct=round(100 * (x.volume > 0)[ok].mean(), 1), oi_pos_pct=round(100 * (x.open_interest > 0)[ok].mean(), 1),
                   dups=dups, rows_per_day_med=int(days.median()), rows_per_day_min=int(days.min()),
                   expir_before_date=int((x.expiration < x.date).sum()), expir_max=x.expiration.max().date(),
                   last_nan=int(x.last.isna().sum()), mark_nan=int(x.mark.isna().sum())))
    del x
print(pd.DataFrame(qq).to_string(index=False))
pd.DataFrame(qq).to_csv(base / "quote_quality_annual.csv", index=False)

print("\n== HOLIDAY-DATED ROWS (dates not NYSE sessions) ==")
import importlib.util
spec = importlib.util.spec_from_file_location("uscal_mod", r"C:/USA Trading/backtests/local_ai_20261220/collector/calendar.py")
us = importlib.util.module_from_spec(spec); spec.loader.exec_module(us)
for y in years:
    f = base / f"options_{y}.parquet"
    if not f.exists():
        f = Path(r"C:/USA Trading/backtests/spy_2024_pilot_20261220/options_2024.parquet")
    dates = pd.to_datetime(pd.read_parquet(f, columns=["date"]).date).unique()
    bad = [d for d in dates if not us.is_session(pd.Timestamp(d).date())]
    print(y, "non-session dates:", [(str(pd.Timestamp(d).date()), ) for d in bad])
