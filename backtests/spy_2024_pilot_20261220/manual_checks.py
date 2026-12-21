"""Manual verification of the SPY 2024 pilot: schema, calendars, expiries, strikes, quote sanity,
five date spot-checks, timestamp/size absence, spot anchors vs actual SPY closes."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import pyarrow.parquet as pq

base = Path(__file__).resolve().parent
import importlib.util
_spec = importlib.util.spec_from_file_location("uscal_mod", r"C:/USA Trading/backtests/local_ai_20261220/collector/calendar.py")
uscal = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(uscal)

# ---- 1. schema / ranges ----
pf = pq.ParquetFile(base / "options_2024.parquet")
print("== schema ==")
print(pf.schema_arrow)
print("rows(pyarrow):", pf.metadata.num_rows)
q = pd.read_parquet(base / "options_2024.parquet")
print("columns:", list(q.columns))
print("dtypes:", {c: str(t) for c, t in q.dtypes.items()})
for c in ("date", "expiration"):
    q[c] = pd.to_datetime(q[c], errors="raise").dt.tz_localize(None).dt.normalize()
q["strike"] = pd.to_numeric(q["strike"], errors="raise")
q["bid"] = pd.to_numeric(q["bid"], errors="coerce")
q["ask"] = pd.to_numeric(q["ask"], errors="coerce")
q["cp"] = q["type"].astype(str).str.lower().map({"c": "Call", "call": "Call", "p": "Put", "put": "Put"})
print("date range:", q.date.min().date(), "->", q.date.max().date(), "| expirations:", q.expiration.min().date(), "->", q.expiration.max().date())
print("symbols:", q.symbol.astype(str).unique().tolist(), "| types:", q.type.astype(str).str.lower().value_counts().to_dict())
print("unique dates:", q.date.nunique(), "| rows/date median/min/max:",
      int(q.groupby("date").size().median()), int(q.groupby("date").size().min()), int(q.groupby("date").size().max()))
print("duplicate (date,expiration,strike,cp):", int(q.duplicated(["date", "expiration", "strike", "cp"]).sum()))

# ---- 2. timestamps / sizes / OI columns present? ----
ts_cols = [c for c in q.columns if any(k in c.lower() for k in ("time", "ts", "stamp", "quote"))]
sz_cols = [c for c in q.columns if any(k in c.lower() for k in ("size", "qty", "quantity", "volume", "oi", "interest"))]
print("== timestamps present:", ts_cols, "| sizes/volume/OI present:", sz_cols)

# ---- 3. calendar checks ----
dates = sorted(q.date.unique())
bad_sess = [d for d in dates if not uscal.is_session(pd.Timestamp(d).date())]
print("quote dates that are NOT NYSE sessions:", len(bad_sess), bad_sess[:5])
print("2024 NYSE sessions in project calendar:", len(uscal.session_days(pd.Timestamp('2024-01-01').date(), pd.Timestamp('2024-12-31').date())))
print("expiration before date:", int((q.expiration < q.date).sum()), "| expirations on weekend:", int(q.expiration.dt.dayofweek.isin([5, 6]).sum()))
print("expiration weekday counts (0=Mon):", q.expiration.dt.dayofweek.value_counts().sort_index().to_dict())
small = q.groupby("date").size(); print("dates with <100 rows:", {str(k.date()): int(v) for k, v in small[small < 100].items()})

# ---- 4. quote quality breakdown ----
ok = (q.bid > 0) & (q.ask >= q.bid) & np.isfinite(q.ask) & ((q.ask - q.bid) <= 0.1 * (q.ask + q.bid) + 1e-10)
print("== quote status: ok", int(ok.sum()), "| bad", int((~ok).sum()))
print("bad reasons -> bid<=0 or NaN:", int((~(q.bid > 0)).sum()), "| ask<bid:", int((q.ask < q.bid).sum()),
      "| ask NaN:", int((~np.isfinite(q.ask)).sum()),
      "| width>20% mid:", int(((q.ask - q.bid) > 0.1 * (q.ask + q.bid) + 1e-10).sum()))
print("== sizes: bid_size>0 on ok quotes:", round(float((q.bid_size[ok] > 0).mean()*100),2), "% | ask_size>0:", round(float((q.ask_size[ok] > 0).mean()*100),2), "% | bid_size median", float(q.bid_size[ok].median()), "| volume>0:", round(float((q.volume[ok] > 0).mean()*100),2), "% | OI>0:", round(float((q.open_interest[ok] > 0).mean()*100),2), "%")

# ---- 5. dates.csv (247 planned windows) ----
days = pd.read_csv(base / "dates.csv", parse_dates=["date", "exit"])
chk_exit = [uscal.next_session] * 1
bad = 0
for r in days.itertuples():
    d0 = r.date.date()
    x = d0
    for _ in range(5):
        x = uscal.next_session(x)
    if x != r.exit.date():
        bad += 1
print("== dates.csv: n", len(days), "| dates not session:", sum(not uscal.is_session(r.date.date()) for r in days.itertuples()),
      "| exit != 5th next session:", bad)
print("dates range:", days.date.min().date(), "->", days.date.max().date())

# spot anchors vs actual SPY closes (underlying_daily_long, raw-close cross-check via dolt for a few)
u = pd.read_parquet(r"C:/USA Trading/data/underlying_daily_long.parquet", columns=["date", "symbol", "close"])
spy = u[u.symbol == "SPY"].set_index(pd.to_datetime(u[u.symbol == "SPY"].date)).close
spy.index = pd.to_datetime(spy.index).normalize()
prev_close = {}
for r in days.itertuples():
    prev_close[r.date] = uscal.prev_session(r.date.date())
pcs = pd.Series({d: spy.get(pd.Timestamp(p)) for d, p in prev_close.items()}, dtype=float)
diff = (pcs.reindex(days.date).values - days.spot.values)
print("spot anchor vs prior-session SPY close (underlying_daily_long): n", int(np.isfinite(diff).sum()),
      "| max abs diff $", round(float(np.nanmax(np.abs(diff))), 4), "| mean abs diff", round(float(np.nanmean(np.abs(diff))), 4))

# ---- 6. original 89 targets: calendar + contract structure ----
orig = pd.read_csv(base / "original.csv", parse_dates=["date", "exit", "front", "back"])
oa = pd.read_csv(base / "original_audit.csv", parse_dates=["date", "exit", "front", "back"])
print("== original.csv: n", len(orig), "| distinct dates", orig.date.nunique(), "| dates range", orig.date.min().date(), "->", orig.date.max().date())
print("   exit==5th next session:", sum(
    (lambda d0: (lambda f: f(f, d0))(lambda f, x, k=0: x if k == 5 else f(f, uscal.next_session(x), k + 1)))(r.date.date()) == r.exit.date()
    for r in orig.itertuples()))
print("   rows per date:", orig.groupby("date").size().value_counts().to_dict(), "| cp:", orig.call_put.value_counts().to_dict())
print("   front DTE days:", orig.eval("(front-date).dt.days").describe()[["min", "50%", "max"]].to_dict(),
      "| back DTE:", orig.eval("(back-date).dt.days").describe()[["min", "50%", "max"]].to_dict())
print("   front weekday:", orig.front.dt.dayofweek.value_counts().sort_index().to_dict(),
      "| back weekday:", orig.back.dt.dayofweek.value_counts().sort_index().to_dict())
print("   strike values gcd/step:", np.gcd.reduce(np.round(orig.strike.values * 2).astype(int)) / 2,
      "| min/max strike:", orig.strike.min(), orig.strike.max())
print("   audit columns check: entry", int(oa.entry.sum()), "priced", int(oa.priced.sum()), "observed", int(oa.observed.sum()),
      "| legs present: date_front", int(oa.date_front.sum()), "date_back", int(oa.date_back.sum()),
      "exit_front", int(oa.exit_front.sum()), "exit_back", int(oa.exit_back.sum()))

# ---- 7. fresh selection checks ----
fa = pd.read_csv(base / "fresh_audit.csv", parse_dates=["date", "front", "back", "exit"])
print("== fresh: rows", len(fa), "| dates", fa.date.nunique(), "| sides/date:", fa.groupby("date").size().value_counts().to_dict())
print("   front DTE:", fa.eval("(front-date).dt.days").min(), "-", fa.eval("(front-date).dt.days").max(),
      "| back DTE:", fa.eval("(back-date).dt.days").min(), "-", fa.eval("(back-date).dt.days").max())
print("   spot range:", fa.spot.min(), "-", fa.spot.max(), "| OTM check (call>spot, put<spot):",
      int((((fa.cp == "Call") & (fa.strike > fa.spot)) | ((fa.cp == "Put") & (fa.strike < fa.spot))).sum()), "/", len(fa))
print("   audited: entry", int(fa.entry.sum()), "priced", int(fa.priced.sum()), "observed", int(fa.observed.sum()))

# ---- 8. five manual date checks ----
days_spot = days.set_index("date").spot.to_dict()
five = [orig.date.min(), orig.date.iloc[len(orig) // 4], orig.date.iloc[len(orig) // 2], orig.date.iloc[3 * len(orig) // 4], orig.date.max()]
print("== five manual dates ==")
for d in five:
    rows = orig[orig.date == d]
    r = rows.iloc[0]
    spot = days_spot.get(d, np.nan)
    print(f"\n{d.date()} -> exit {r.exit.date()} (session? {uscal.is_session(r.exit.date())}); anchor spot {spot}")
    for rr in rows.itertuples():
        f_dte = (rr.front.date() - rr.date.date()).days
        b_dte = (rr.back.date() - rr.date.date()).days
        otm = (rr.strike / spot - 1) * (1 if rr.call_put == "Call" else -1) * 100
        print(f"  {rr.call_put:4} K={rr.strike} front={rr.front.date()} ({rr.front.strftime('%a')}, {f_dte}d) "
              f"back={rr.back.date()} ({rr.back.strftime('%a')}, {b_dte}d) | OTM {otm:+.2f}%")
    # quote evidence for both legs at both dates
    for lbl, dt, ex in [("entry", r.date, "front"), ("entry", r.date, "back"), ("exit", r.exit, "front"), ("exit", r.exit, "back")]:
        for rr in rows.itertuples():
            e = rr.front if ex == "front" else rr.back
            m = q[(q.date == dt) & (q.expiration == e) & (q.strike == rr.strike) & (q.cp == rr.call_put)]
            if len(m) == 0:
                print(f"    {lbl:5} {ex:5} {rr.call_put} K={rr.strike} exp={e.date()}: MISSING ROW")
            else:
                mm = m.iloc[0]
                print(f"    {lbl:5} {ex:5} {rr.call_put} K={rr.strike} exp={e.date()}: bid {mm.bid} ask {mm.ask} ok={bool((mm.bid>0) and (mm.ask>=mm.bid) and ((mm.ask-mm.bid)<=0.1*(mm.ask+mm.bid)+1e-10))}")
