#!/usr/bin/env python3
"""Exploratory DNA pass on the LSE 10-year 5-min data (5 symbols) + earnings option files.
NOT a strategy test — describes where money/volume/volatility is, surfaces leads.
Writes docs/explore_lse_10y.md (and prints a condensed view).
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "docs"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA"]
BUCKETS = ["09:30", "10:00", "10:30", "11:00", "11:30", "12:00", "12:30",
           "13:00", "13:30", "14:00", "14:30", "15:00", "15:30"]


def load(sym: str) -> pd.DataFrame:
    f = pd.read_parquet(DATA / "lse" / f"{sym}_5m.parquet").copy()
    f["et"] = pd.to_datetime(f["time"]).dt.tz_convert("America/New_York")
    f["date"] = f["et"].dt.strftime("%Y-%m-%d")
    f["hm"] = f["et"].dt.strftime("%H:%M")
    f = f[(f.hm >= "09:30") & (f.hm < "16:00")].sort_values("time").reset_index(drop=True)
    f["bucket"] = f["et"].dt.floor("30min").dt.strftime("%H:%M")
    return f


def tstat(x):
    x = pd.Series(x).dropna()
    return x.mean() / x.std() * np.sqrt(len(x)) if len(x) > 1 and x.std() > 0 else np.nan


def main():
    L = ["# LSE 10-year exploration — where the money/volume/vol is (2026-12-17)", "",
         "Exploratory only (5 symbols, 2512 RTH sessions each, 2016-12-19 → 2026-12-16; "
         "5-min bars). Multiple testing — anything here is a LEAD, not a result.", ""]
    day_rows, bucket_rows, ret_rows = [], [], []

    for sym in SYMS:
        f = load(sym)
        f["dollar"] = f["close"] * f["volume"]
        # per-day aggregates
        g = f.groupby("date")
        d = pd.DataFrame({
            "open": g["open"].first(), "close": g["close"].last(),
            "high": g["high"].max(), "low": g["low"].min(),
            "vol": g["volume"].sum(), "dollar": g["dollar"].sum(),
            "p0930_close": f[f.hm == "09:30"].set_index("date")["close"],
            "p0955_close": f[f.hm == "09:55"].set_index("date")["close"],
            "p1525_close": f[f.hm == "15:25"].set_index("date")["close"],
            "first30_vol": f[f.hm < "10:00"].groupby("date")["volume"].sum(),
            "last30_vol": f[f.hm >= "15:30"].groupby("date")["volume"].sum(),
            "low_first30": f[f.hm < "10:00"].groupby("date")["low"].min(),
            "high_first30": f[f.hm < "10:00"].groupby("date")["high"].max(),
        })
        d["prev_close"] = d["close"].shift(1)
        d["gap"] = d["open"] / d["prev_close"] - 1
        d["r30"] = d["p0955_close"] / d["p0930_close"] - 1
        d["rest"] = d["close"] / d["p0955_close"] - 1
        d["r_last30"] = d["close"] / d["p1525_close"] - 1
        d["next_gap"] = d["open"].shift(-1) / d["close"] - 1
        d["ret"] = d["close"] / d["prev_close"] - 1
        d["intraday"] = d["close"] / d["open"] - 1
        d["eff"] = (d["close"] - d["open"]).abs() / (d["high"] - d["low"]).replace(0, np.nan)
        d["clv"] = (d["close"] - d["low"]) / (d["high"] - d["low"]).replace(0, np.nan)
        d["sym"] = sym
        # gap fill
        up = d["gap"] > 0
        d["fill_30"] = np.where(up, d["low_first30"] <= d["prev_close"], d["high_first30"] >= d["prev_close"])
        d["fill_day"] = np.where(up, d["low"] <= d["prev_close"], d["high"] >= d["prev_close"])
        d["gapreg"] = pd.cut(d["gap"].abs(), [0, 0.0025, 0.0075, 1], labels=["<0.25%", "0.25-0.75%", ">0.75%"])
        day_rows.append(d.reset_index())

        # bucket returns/volume
        b = f.groupby(["date", "bucket"]).agg(o=("open", "first"), c=("close", "last"),
                                              v=("volume", "sum"), dl=("dollar", "sum"),
                                              tr=("trades", "sum")).reset_index()
        b["ret"] = b["c"] / b["o"] - 1
        b["sym"] = sym
        bucket_rows.append(b)

        # 5-min return vol by bucket (absolute return mean)
        f2 = f.copy()
        f2["r5"] = f2.groupby("date")["close"].pct_change()
        ret_rows.append(f2.groupby("bucket")["r5"].agg(lambda x: x.abs().mean() * 1e4).rename("abs_bp").reset_index().assign(sym=sym))

    day = pd.concat(day_rows, ignore_index=True)
    buck = pd.concat(bucket_rows, ignore_index=True)
    r5 = pd.concat(ret_rows, ignore_index=True)

    # ---- 1. intraday volume/money profile (pooled)
    L += ["## 1. Intraday money-flow map — share of daily dollar volume by 30-min bucket", "",
          "| bucket | " + " | ".join(SYMS) + " |", "|---|" + "---:|" * len(SYMS)]
    sh = buck.groupby(["sym", "bucket"])["dl"].sum().groupby(level=0).transform(lambda x: x / x.sum())
    sh = sh.reset_index()
    pv = sh.pivot(index="bucket", columns="sym", values="dl")
    for bkt in BUCKETS:
        if bkt in pv.index:
            L.append("| " + bkt + " | " + " | ".join(f"{pv.loc[bkt, s]*100:.1f}%" for s in SYMS) + " |")
    L.append("")

    # ---- 2. bucket return pattern pooled (mean bps, t, % positive)
    L += ["## 2. 30-min return pattern (mean bps, t-stat, % up) — pooled 5 symbols", "",
          "| bucket | mean bps | t | % up |", "|---|---:|---:|---:|"]
    bb = buck.groupby(["sym", "date", "bucket"])["ret"].mean().groupby("bucket").agg(["mean", "count"])
    for bkt in BUCKETS:
        if bkt in bb.index:
            m = bb.loc[bkt, "mean"] * 1e4
            t = tstat(buck[buck.bucket == bkt].groupby(["sym", "date"])["ret"].first())
            up = (buck[buck.bucket == bkt]["ret"].dropna() > 0).mean() * 100
            L.append(f"| {bkt} | {m:+.2f} | {t:+.1f} | {up:.0f}% |")
    L.append("")

    # ---- 3. volatility by bucket (mean abs 5m return bp)
    L += ["## 3. Volatility by bucket — mean |5-min return| (bp), pooled", "",
          "| bucket | abs 5m bp |", "|---|---:|"]
    for bkt in BUCKETS:
        v = r5[r5.bucket == bkt]["abs_bp"].mean()
        L.append(f"| {bkt} | {v:.2f} |")
    L.append("")

    # ---- 4. overnight gap
    L += ["## 4. Overnight gap — fill rate and continuation", "",
          "| sym | n | mean gap bp | gap sd bp | % up | fill by 10:00 | fill by close | after gap>0: open→close bp | after gap<0: open→close bp |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for sym in SYMS:
        s = day[(day.sym == sym)].dropna(subset=["gap", "prev_close"])
        upg = s[s.gap > 0]; dng = s[s.gap < 0]
        L.append(f"| {sym} | {len(s)} | {s.gap.mean()*1e4:+.1f} | {s.gap.std()*1e4:.0f} | {100*(s.gap>0).mean():.0f}% | "
                 f"{100*s.fill_30.mean():.0f}% | {100*s.fill_day.mean():.0f}% | "
                 f"{(upg.close/upg.open-1).mean()*1e4:+.1f} | {(dng.close/dng.open-1).mean()*1e4:+.1f} |")
    L.append("")
    L += ["Gap fill by magnitude (all symbols):", "",
          "| |gap| bucket | n | fill by 10:00 | fill by close | gap-day open→close mean |", "|---|---:|---:|---:|---:|"]
    for reg in ["<0.25%", "0.25-0.75%", ">0.75%"]:
        s = day[day.gapreg == reg]
        L.append(f"| {reg} | {len(s)} | {100*s.fill_30.mean():.0f}% | {100*s.fill_day.mean():.0f}% | "
                 f"{(s.close/s.open-1).mean()*1e4:+.1f} |")
    L.append("")

    # ---- 5. first 30m -> rest of day (momentum vs reversal), quintiles pooled
    L += ["## 5. First-30m return → rest of day (pooled quintiles)", "",
          "| r30 quintile | n | mean r30 bp | mean rest bp | % rest up |", "|---|---:|---:|---:|---:|"]
    x = day.dropna(subset=["r30", "rest"])
    xq = pd.qcut(x["r30"], 5, labels=False)
    for q in range(5):
        s = x[xq == q]
        L.append(f"| Q{q+1} | {len(s)} | {s.r30.mean()*1e4:+.1f} | {s.rest.mean()*1e4:+.1f} | {100*(s.rest>0).mean():.0f}% |")
    L += ["", f"corr(r30, rest) = {x.r30.corr(x.rest):+.3f}", ""]

    # ---- 6. last 30m -> next open gap
    L += ["## 6. Last-30m return → next day gap", "",
          "| r_last30 quintile | n | mean last30 bp | mean next gap bp | % gap same sign |", "|---|---:|---:|---:|---:|"]
    y = day.dropna(subset=["r_last30", "next_gap"])
    yq = pd.qcut(y["r_last30"], 5, labels=False)
    for q in range(5):
        s = y[yq == q]
        L.append(f"| Q{q+1} | {len(s)} | {s.r_last30.mean()*1e4:+.1f} | {s.next_gap.mean()*1e4:+.1f} | {100*((s.next_gap>0)==(s.r_last30>0)).mean():.0f}% |")
    L += ["", f"corr(r_last30, next_gap) = {y.r_last30.corr(y.next_gap):+.3f}", ""]

    # ---- 7. relative volume first 30m -> rest of day
    L += ["## 7. First-30m relative volume → rest of day (quintiles)", "",
          "| relvol quintile | n | mean rest bp | % rest up |", "|---|---:|---:|---:|"]
    rv = day.copy()
    rv["relvol"] = rv.groupby("sym")["first30_vol"].transform(lambda s: s / s.shift(1).rolling(20).mean())
    z = rv.dropna(subset=["relvol", "rest"])
    zq = pd.qcut(z["relvol"], 5, labels=False)
    for q in range(5):
        s = z[zq == q]
        L.append(f"| Q{q+1} | {len(s)} | {s.rest.mean()*1e4:+.1f} | {100*(s.rest>0).mean():.0f}% |")
    L.append("")

    # ---- 8. day of week
    L += ["## 8. Day-of-week (pooled)", "",
          "| DOW | n | mean day ret bp | t | mean volume (rel) |", "|---|---:|---:|---:|---:|"]
    day["dow"] = pd.to_datetime(day["date"]).dt.day_name().str[:3]
    day["vol_rel"] = day.groupby("sym")["vol"].transform(lambda s: s / s.rolling(20).mean())
    for dow in ["Mon", "Tue", "Wed", "Thu", "Fri"]:
        s = day[day.dow == dow]
        L.append(f"| {dow} | {len(s)} | {s.ret.mean()*1e4:+.2f} | {tstat(s.ret):+.1f} | {s.vol_rel.mean():.2f} |")
    L.append("")

    # ---- 9. trend-day anatomy
    L += ["## 9. Day anatomy — efficiency ratio and close location", "",
          "| sym | mean eff | eff>0.5 share | mean CLV (0=low,1=high) | % days close in top/bottom 10% of range |",
          "|---|---:|---:|---:|---:|"]
    for sym in SYMS:
        s = day[day.sym == sym]
        L.append(f"| {sym} | {s.eff.mean():.2f} | {100*(s.eff>0.5).mean():.0f}% | {s.clv.mean():.2f} | "
                 f"{100*((s.clv>0.9)|(s.clv<0.1)).mean():.0f}% |")
    L.append("")

    # ---- 10. lead-lag (5-min returns cross-symbol)
    L += ["## 10. Lead-lag at 5-min (corr of 5m returns at lag; positive lag = row symbol leads column)", "",
          "| pair | lag0 | best lag | corr |", "|---|---:|---:|---:|"]
    piv = {}
    for sym in SYMS:
        f = load(sym)
        f["r"] = f.groupby("date")["close"].pct_change()
        piv[sym] = f.set_index(["date", "hm"])["r"]
    R = pd.DataFrame(piv).dropna()
    for a in ["NVDA", "AAPL", "MSFT", "QQQ"]:
        for b in ["SPY", "QQQ"]:
            if a == b: continue
            best = (0, 0.0)
            c0 = R[a].corr(R[b])
            for lag in range(-3, 4):
                c = R[a].corr(R[b].shift(-lag))
                if abs(c) > abs(best[1]): best = (lag, c)
            L.append(f"| {a} vs {b} | {c0:.3f} | {best[0]:+d} | {best[1]:.3f} |")
    L.append("")

    # ---- 11. Option "flow" quick look: call share & option volume around earnings
    try:
        man = json.loads((DATA / "lse" / "earn" / "manifest.json").read_text())
        ev = pd.DataFrame([v for v in man.values() if v.get("status") == "ok"])
        rows = []
        for _, e in ev.iterrows():
            f = pd.read_parquet(ROOT / e["file"])
            f["date"] = f["date"].astype(str)
            dd = f[f.date == e["date"]]
            if dd.empty: continue
            t = dd["symbol"].str.strip().str[-15:].str[6]
            cv = dd.loc[t == "C", "volume"].sum(); pv_ = dd.loc[t == "P", "volume"].sum()
            rows.append({"sym": e["symbol"], "date": e["date"], "call_vol": cv, "put_vol": pv_,
                         "pc": pv_ / cv if cv else np.nan, "tot": cv + pv_})
        o = pd.DataFrame(rows).merge(day[["sym", "date", "ret", "gap"]], left_on=["sym", "date"], right_on=["sym", "date"], how="left")
        o["next_ret"] = None
        # next session return from day table
        nxt = day.sort_values(["sym", "date"]).groupby("sym")["ret"].shift(-1)
        day["next_ret"] = nxt
        o = o.drop(columns=["next_ret"]).merge(day[["sym", "date", "next_ret"]], on=["sym", "date"], how="left")
        L += ["## 11. Earnings option volume (put/call) → next-day return (180 events)", "",
              f"n={len(o)}. corr(put/call volume on D, next-day return) = {o.pc.corr(o.next_ret):+.3f}; "
              f"corr(log total option volume, |next-day return|) = {np.log1p(o.tot).corr(o.next_ret.abs()):+.3f}", ""]
    except Exception as err:
        L += ["## 11. Options flow — skipped", str(err)]

    # ---- 12. ideas from the map
    L += ["## 12. Raw leads from this map (untested; each needs a frozen spec)",
          "1. **Intraday volume/money-flow map** — see section 1: the U-shape (open/close concentration). "
          "Lead: fade the 11:30–13:30 lunch lull / trade the close? Only if conditional stats beat costs.",
          "2. **Gap fill by magnitude** — fill rates in section 4; gaps <0.25% fill intraday ~?%; test a gap-fill "
          "fade only on the small-gap bucket with the stop = gap extreme.",
          "3. **First-30m → rest** (sec 5) — if the top/bottom quintile spread is monotone, it's an intraday "
          "momentum/reversal signal (we know ORB30 died, but this is the *first-30m return* not a range break).",
          "4. **Last-30m → next gap** (sec 6) — close-hour flow predicting the open; check monotonicity.",
          "5. **Relative volume first 30m → rest** (sec 7) — volume as flow proxy; prior on break-volume was negative.",
          "6. **Day-of-week** (sec 8) — any day-of-week effect after 10y.",
          "7. **Close location (CLV) extremes** (sec 9) — days closing at range extremes → next-day behaviour.",
          "8. **Lead-lag** (sec 10) — any |lag| ≥ 1 correlation worth a tradable lead (5m is usually arbitraged).",
          "9. **Options flow** (sec 11) — put/call ratio or option volume as a next-day predictor (tiny n)."]
    (OUT / "explore_lse_10y.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
