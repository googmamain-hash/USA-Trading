"""Stage 1 audit — timestamps, corporate actions, missing bars, overlaps, survivorship, lookahead, benchmark.

Read-only on existing data. Writes new diagnostics under this folder only.
Run:  venv python stage1_audit.py
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("C:/USA Trading/data")
OUT = Path(__file__).resolve().parent
DOLT = Path("C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe")
STOCKS_DB = Path("C:/USA Trading/data/dolt/stocks")
COLS = ["date", "symbol", "open", "close", "volume"]


def q(sql: str) -> pd.DataFrame:
    try:
        r = subprocess.run([str(DOLT), "sql", "-r", "csv", "-q", sql], cwd=str(STOCKS_DB),
                           capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            return pd.DataFrame()
        import io
        return pd.read_csv(io.StringIO(r.stdout))
    except Exception:  # noqa: BLE001
        return pd.DataFrame()


def main():
    L: list[str] = []
    P = lambda *a: (L.append(" ".join(str(x) for x in a)), print(*a))  # noqa: E731

    spy = pd.read_parquet(ROOT / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].copy()
    spy["date"] = pd.to_datetime(spy.date)
    spy = spy.set_index("date").sort_index()
    cal = spy.index
    daily_open = spy["open"]

    panel = pd.read_parquet(ROOT / "last30_12names.parquet")
    panel["date"] = pd.to_datetime(panel.date)
    symbols = sorted(panel.symbol.unique())
    start, end = panel.date.min(), panel.date.max()
    days = cal[(cal >= start) & (cal <= end)]
    P(f"universe {symbols}; sessions {len(days)} {days.min().date()}..{days.max().date()}")

    # ---------- build the mark table (same definitions as stage1) ----------
    blocks, blocks_raw, ts_issues, dups_all = {}, {}, {}, {}
    for s in symbols:
        a = pd.read_parquet(ROOT / "lse" / f"{s}_1m.parquet", columns=["time", "open", "close"])
        t = a.time.dt.tz_convert("America/New_York")
        m = t.dt.hour * 60 + t.dt.minute
        ts_issues[s] = int((t.dt.second != 0).sum())
        sess = (m >= 570) & (m < 960)
        dups_all[s] = int(a[sess].assign(day=t[sess].dt.strftime("%Y-%m-%d").values, minute=m[sess].values)
                          .duplicated(["day", "minute"]).sum())
        keep = m.isin([570, 924, 954, 957]) & (t.dt.second == 0)
        z = a.loc[keep].copy()
        z["day"] = t[keep].dt.tz_localize(None).dt.normalize()
        z["minute"] = m[keep].to_numpy()
        p = z.drop_duplicates(["day", "minute"], keep=False).set_index(["day", "minute"]).unstack().reindex(cal)
        blk = pd.DataFrame(dict(lo=p["close", 924], hi=p["close", 954], entry=p["open", 957],
                                exit=p["open", 570].shift(-1))).reindex(days)
        blocks[s] = blk
        # whole RTH coverage per day (for early-close classification)
        rth = a.loc[(m >= 570) & (m < 960)].assign(day=t[(m >= 570) & (m < 960)].dt.tz_localize(None).dt.normalize(),
                                                   mm=m[(m >= 570) & (m < 960)].to_numpy())
        blocks_raw[s] = rth.groupby("day")["mm"].agg(["min", "max", "count"])
    tbl = pd.concat(blocks, axis=1)
    valid = tbl.gt(0).all(axis=1) & np.isfinite(tbl).all(axis=1)
    P(f"valid sessions {int(valid.sum())} of {len(days)} (invalid {int((~valid).sum())})")
    P("nonzero-second rows in 1m files:", ts_issues)
    P("duplicate (day,minute) rows within RTH (all minutes):", dups_all)

    # half-day detection (data-driven): SPY afternoon RTH volume vs morning RTH volume
    av = pd.read_parquet(ROOT / "lse" / "SPY_1m.parquet", columns=["time", "volume"])
    tv = av.time.dt.tz_convert("America/New_York")
    mv = tv.dt.hour * 60 + tv.dt.minute
    dv = tv.dt.tz_localize(None).dt.normalize()
    vmorn = av.volume.where((mv >= 570) & (mv < 780), 0).groupby(dv).sum()
    vaft = av.volume.where((mv >= 780) & (mv < 960), 0).groupby(dv).sum()
    ratio = vaft / vmorn.replace(0, np.nan)
    dvn = pd.DatetimeIndex(sorted(dv.unique()))
    official = ((dvn.month == 7) & (dvn.day == 3)) | ((dvn.month == 12) & (dvn.day == 24)) |                ((dvn.month == 11) & (dvn.dayofweek == 4) & (dvn.day >= 23) & (dvn.day <= 29))
    halfday = set(d for d in dvn[np.asarray(official, dtype=bool)] if d in set(days))
    P("official NYSE early-close dates in sample:", len(halfday),
      "| SPY afternoon/morning volume ratio:", {str(x.date()): round(float(ratio.get(x, np.nan)), 2) for x in sorted(halfday)})
    P("  early-close dates in the valid mark mask:", int(sum(1 for x in halfday if x in valid.index and valid.loc[x])),
      "| invalid:", int(sum(1 for x in halfday if x in valid.index and not valid.loc[x])))
    quiet = [str(x.date()) for x in ratio[ratio < 0.5].index if x in days and x not in halfday]
    P("  non-early-close days with ratio<0.5 (kept in mask if complete):", quiet)

    # ---------- invalid day classification ----------
    inv = days[~valid]
    recs = []
    for d in inv:
        miss = [f"{s}.{f}" for s in symbols for f in ("lo", "hi", "entry", "exit")
                if not (np.isfinite(tbl.loc[d, (s, f)]) and tbl.loc[d, (s, f)] > 0)]
        syms_missing = sorted({x.split(".")[0] for x in miss})
        lastmin = int(blocks_raw["SPY"].loc[d, "max"]) if d in blocks_raw["SPY"].index else -1
        early = bool(d in halfday)
        recs.append(dict(date=d.date(), n_missing_marks=len(miss), n_missing_symbols=len(syms_missing),
                         missing_symbols=",".join(syms_missing), last_rth_minute=lastmin,
                         last_rth_hhmm=f"{lastmin//60:02d}:{lastmin%60:02d}" if lastmin >= 0 else "none",
                         early_close=early, missing_fields=",".join(miss[:6]) + ("..." if len(miss) > 6 else "")))
    iv = pd.DataFrame(recs)
    iv.to_csv(OUT / "stage1_invalid_days.csv", index=False)
    P("\nINVALID DAYS:", len(iv), "| early-close (last RTH bar <15:54):", int(iv.early_close.sum()),
      "| whole-day missing (0 marks present):", int((iv.n_missing_marks == 44).sum()))
    P(iv.groupby(["early_close", "n_missing_symbols"]).size().to_string())
    P(iv[~iv.early_close].to_string(index=False))
    P(iv.loc[iv.early_close, "date"].astype(str).tolist())

    # ---------- timestamp convention: which 1m bar matches official daily open? ----------
    a = pd.read_parquet(ROOT / "lse" / "SPY_1m.parquet", columns=["time", "open", "close"])
    t = a.time.dt.tz_convert("America/New_York")
    m = t.dt.hour * 60 + t.dt.minute
    s = (t.dt.second == 0)
    a = a.loc[s].assign(day=t[s].dt.tz_localize(None).dt.normalize(), minute=m[s].to_numpy())
    cand = {}
    for mm, fld in [(569, "open"), (570, "open"), (570, "close"), (571, "open"), (570, "high")]:
        if "high" not in a.columns and fld == "high":
            continue
        z = a[a.minute == mm].set_index("day")[fld].reindex(days)
        diff = (z / daily_open.reindex(days) - 1).abs()
        cand[f"{mm//60:02d}:{mm%60:02d} {fld}"] = dict(median_abs_bps=float(diff.median() * 1e4),
                                                      p90_abs_bps=float(diff.quantile(.9) * 1e4),
                                                      share_exact=float((diff < 1e-9).mean()))
    P("\nSPY official daily open match by minute bar:")
    for k, v in cand.items():
        P(f"  {k}: median|diff| {v['median_abs_bps']:.2f} bp, p90 {v['p90_abs_bps']:.2f} bp, exact {100*v['share_exact']:.1f}%")
    # does 1m exist at 15:59? and what happens at the close
    z = a[a.minute == 959].set_index("day")["close"].reindex(days)
    zc = spy["close"].reindex(days)
    P(f"SPY 15:59 1m close vs daily close: median|diff| {float(((z/zc-1).abs()).median()*1e4):.2f} bp")

    # ---------- splits / corporate actions ----------
    P("\nCORPORATE ACTIONS")
    sp = q("select act_symbol, ex_date, to_factor, for_factor from split where ex_date between '2016-01-01' and '2026-12-31' "
           f"and act_symbol in ({','.join(repr(s) for s in symbols)}) order by ex_date")
    P("dolt splits rows for universe:", len(sp))
    if len(sp):
        P(sp.to_string(index=False))
    get = lambda k: tbl.xs(k, level=1, axis=1)[valid]  # noqa: E731
    gross = get("exit") / get("entry") - 1
    split_dates = set(pd.to_datetime(sp.ex_date).dt.strftime("%Y-%m-%d")) if len(sp) else set()
    if split_dates:
        prev = pd.Series(days, index=days).shift(1)
        for d in sorted(split_dates):
            ts = pd.Timestamp(d)
            if ts not in valid.index:
                P(f"  split {d}: session not in valid days")
                continue
            pr = prev.loc[ts]
            row = (gross.loc[ts]).dropna()
            P(f"  split {d}: prior session {pr.date()}; overnight gross per name (signal-agnostic): "
              f"min {row.min()*100:.2f}%, median {row.median()*100:.2f}%, max {row.max()*100:.2f}%")
    # extreme nights
    gm = gross.stack().rename("gross").reset_index()
    gm["abs"] = gm.gross.abs()
    top = gm.sort_values("abs", ascending=False).head(12)
    top.to_csv(OUT / "stage1_extreme_overnights.csv", index=False)
    P("  extreme |overnight gross|>20%:", int((gm["abs"] > 0.2).sum()), "of", len(gm))
    P(top.to_string(index=False))
    # price-level consistency 1m vs daily around a split (TSLA 2020-08-31)
    for s, d in (("TSLA", "2020-08-31"), ("NVDA", "2024-06-10"), ("AAPL", "2020-08-31")):
        try:
            v1 = blocks[s].loc[pd.Timestamp(d), "lo"]
            dd = pd.read_parquet(ROOT / "sp500_daily.parquet", columns=["symbol", "date", "close"],
                                 filters=[("date", "==", d)]) if False else None
            sp5 = pd.read_parquet(ROOT / "sp500_daily.parquet", columns=["symbol", "date", "close"])
            sp5["date"] = pd.to_datetime(sp5.date)
            v2 = float(sp5[(sp5.symbol == s) & (sp5.date == pd.Timestamp(d))].close.iloc[0])
            P(f"  price level {s} {d}: 1m close15:54 {v1:.2f} vs sp500_daily close {v2:.2f}")
        except Exception as e:  # noqa: BLE001
            P("  level check skip", s, d, repr(e)[:80])

    # ---------- PEAD funnel & lookahead ----------
    e = pd.read_parquet(ROOT / "earnings_sp500.parquet")
    tt = pd.to_datetime(e["datetime"], utc=True).dt.tz_convert("America/New_York")
    et_date = tt.dt.tz_localize(None).dt.normalize()
    win = (et_date >= "2015-01-01") & (et_date <= "2026-11-30")
    d = pd.read_parquet(ROOT / "sp500_daily.parquet", columns=COLS, filters=[("date", ">=", "2015-01-01")])
    d["date"] = pd.to_datetime(d["date"])
    op = d.pivot(index="date", columns="symbol", values="open").reindex(cal)
    cl = d.pivot(index="date", columns="symbol", values="close").reindex(cal)
    funnel = dict(earnings_rows_total=len(e), rows_in_window=int(win.sum()),
                  syms_in_earnings=e.symbol.nunique(), syms_sp500=d.symbol.nunique(),
                  sym_set_equal=bool(set(e.symbol) == set(d.symbol)))
    P("\nPEAD funnel:", funnel)
    # hour distribution
    hh = tt[win].dt.hour.value_counts().sort_index()
    P("ET hour counts (in-window):", hh.to_dict())
    P("after-16:00 share:", round(float((tt[win].dt.hour >= 16).mean()) * 100, 1), "%")
    P("weekend announcements:", int((tt[win].dt.dayofweek >= 5).sum()))
    hraw = tt[win].dt.strftime("%H:%M")
    P("latest 6 clock times:", hraw.value_counts().head(6).to_dict())

    # funnel loop
    n_sym_missing = n_edge = n_px = n_nonpos = n_ok = 0
    rows = []
    for idx in range(len(e)):
        s = e.symbol.iloc[idx]
        ts = pd.Timestamp(et_date.iloc[idx])
        if not (pd.Timestamp("2015-01-01") <= ts <= pd.Timestamp("2026-11-30")):
            continue
        if s not in cl.columns:
            n_sym_missing += 1
            continue
        i = int(cal.searchsorted(ts, side="right" if tt.dt.hour.iloc[idx] >= 16 else "left"))
        if i < 1 or i + 10 >= len(cal):
            n_edge += 1
            continue
        px = cl[s].iloc[i - 1:i + 11].to_numpy(float)
        en = op[s].iloc[i + 1]
        if not (np.isfinite(px).all() and (px > 0).all() and np.isfinite(en) and en > 0):
            n_px += 1
            continue
        if px[1] / px[0] - 1 <= 0:
            n_nonpos += 1
            continue
        rows.append((cal[i], s))
        n_ok += 1
    P(f"funnel: symbol-not-in-universe {n_sym_missing}, edge {n_edge}, price-missing {n_px}, reaction<=0 {n_nonpos}, kept(rows) {n_ok}")
    ev = pd.DataFrame(rows, columns=["date", "symbol"])
    ded = ev.drop_duplicates(["date", "symbol"])
    P("kept rows", len(ev), "unique (date,symbol)", len(ded), "dupes removed", len(ev) - len(ded))
    P("event-date span", ev.date.min().date(), "→", ev.date.max().date(), "| n dates", ev.date.nunique())
    P("events per date: mean %.2f max %d" % (len(ded) / ded.date.nunique(), ded.groupby("date").size().max()))
    # overlap: concurrent open positions (D+1..D+10)
    cnt = pd.Series(0, index=cal, dtype=int)
    for dte, g in ded.groupby("date"):
        i = cal.get_loc(dte)
        cnt.iloc[i + 1:i + 11] += len(g)
    P("concurrent open events: mean %.1f max %d over occupied sessions; share of sessions with any event %.1f%%" % (
        cnt[cnt > 0].mean(), int(cnt.max()), 100 * (cnt > 0).mean()))
    n_ov = 0
    for dte, g in ded.groupby("date"):
        i = cal.get_loc(dte)
        if cnt.iloc[i + 1:i + 11].max() > len(g):
            n_ov += 1
    P("event dates whose D+1..D+10 window overlaps another event's window: %d of %d (%.1f%%)" % (
        n_ov, ded.date.nunique(), 100 * n_ov / ded.date.nunique()))

    # ---------- survivorship ----------
    d_all = pd.read_parquet(ROOT / "sp500_daily.parquet", columns=["symbol", "date"])
    d_all["date"] = pd.to_datetime(d_all["date"])
    first = d_all.groupby("symbol")["date"].min()
    P("SURVIVORSHIP: n symbols", d_all.symbol.nunique(), "| first-data dates: min", first.min().date(),
      "median", first.median().date(), "max", first.max().date(),
      "| symbols with history before 1990:", int((first < "1990-01-01").sum()),
      "| starting after 2015-01-01:", int((first > "2015-01-01").sum()))
    removed = ["FRC", "SIVB", "SBNY", "DWDP", "UTX", "ETFC", "CELG", "CTXS", "VIAB", "TWX", "MON", "BBT", "STI",
               "XLNX", "ATVI", "DISCA", "WLTW", "FLIR", "MXIM", "ALXN", "ABMD", "ANTM", "NLSN", "PXD", "HES",
               "MRO", "WBA", "PARA", "DISH", "VMW", "KSU", "SEDG", "ENPH", "MHK", "CE", "FMC", "WU"]
    present = [x for x in removed if x in set(d_all.symbol)]
    P("known removed/acquired S&P500 tickers present in this universe:", present, "of", len(removed))
    P("symbols in sp500_daily:", len(set(d_all.symbol)), "| earnings_sp500 symbols:", e.symbol.nunique(),
      "| equal:", set(e.symbol) == set(d_all.symbol))

    # ---------- lookahead / benchmark mismatch ----------
    P("\nBENCHMARK: old mismatched vs same-times (strong, from stage1):")
    try:
        er = pd.read_csv(OUT / "stage1_earnings.csv")
        s5 = er[(er.test == "strong") & (er.cost_bp == 5)].iloc[0]
        P(f"  strong 5bp: same-close {s5.close_bp:.3f} | mismatched(SPY close D->D+10) {s5.old_unmatched_bp:.3f} | "
          f"same-times(SPY open D+1->close D+10) {s5.next_open_bp:.3f} | implicit overnight SPY drift in mismatch "
          f"{s5.next_open_bp - s5.old_unmatched_bp:.3f} bp")
    except Exception as ex:  # noqa: BLE001
        P("  (stage1_earnings.csv missing)", repr(ex))

    # ---------- old panel stats ----------
    old_rows = panel[panel.r30 < 0]
    old_net = (old_rows.gap - 0.0002) * 1e4
    new_counts = json.loads((OUT / "stage1_key.json").read_text())
    P("\nOLD panel (15:59/15:29, frozen close entry): n", len(old_rows), "mean net bps", round(float(old_net.mean()), 3),
      "| dates", old_rows.date.nunique(), "| span", old_rows.date.min().date(), old_rows.date.max().date())
    P("NEW delayed timing: nights", new_counts["last30"]["active_nights"], "signals", new_counts["last30"]["signals"],
      "| signals old", len(old_rows), "| diff", new_counts["last30"]["signals"] - len(old_rows))

    (OUT / "stage1_audit.txt").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\nwrote stage1_audit.txt")


if __name__ == "__main__":
    main()
