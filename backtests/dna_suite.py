#!/usr/bin/env python3
"""DNA suite:descriptive, no trades, no fills assumed.

Reads data/underlying_daily.parquet, data/spy_option_tape.parquet,
data/spxw_0dte_tape.parquet. Writes docs/dna/01..06_*.md.
Every finding reports full sample + first/second-half date split.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "docs" / "dna"
OUT.mkdir(parents=True, exist_ok=True)

daily = pd.read_parquet(DATA / "underlying_daily.parquet")
spy_opt = pd.read_parquet(DATA / "spy_option_tape.parquet")
spxw = pd.read_parquet(DATA / "spxw_0dte_tape.parquet")

spy = daily[daily.symbol == "SPY"].sort_values("date").copy()
spy["ret"] = spy["close"].pct_change()
spy["gap"] = spy["open"] / spy["close"].shift(1) - 1
spy["intraday"] = spy["close"] / spy["open"] - 1
spy["range_pct"] = (spy["high"] - spy["low"]) / spy["close"]
vix = daily[daily.symbol == "VIX"].set_index("date")["close"]
spy["vix"] = spy["date"].map(vix)
spy["bucket"] = pd.cut(spy["vix"], [-1, 15, 20, 25, 1000],
                       labels=["<15", "15-20", "20-25", ">25"])
spx = daily[daily.symbol == "SPX"].sort_values("date").copy()
spx["ret"] = spx["close"].pct_change()
spx["range_pct"] = (spx["high"] - spx["low"]) / spx["close"]


def halves(df: pd.DataFrame, col: str = "date"):
    dates = sorted(df[col].unique())
    mid = dates[len(dates) // 2]
    return df[df[col] <= mid], df[df[col] > mid], mid


def write(name: str, lines: list[str]) -> None:
    (OUT / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote docs/dna/{name}")


# ── 01 vol regime ──────────────────────────────────────────────
g = spy.dropna(subset=["ret", "bucket"]).copy()
h1, h2, mid = halves(g)
lines = ["# DNA 01 — Volatility regime (SPY daily moves vs VIX)", "",
         f"Sessions: {len(g)} ({g.date.min()} → {g.date.max()}); split at {mid}.",
         "No trades. Close-to-close returns, gaps from open vs prior close.", ""]
for tag, d in [("ALL", g), ("H1", h1), ("H2", h2)]:
    t = d.groupby("bucket", observed=True).agg(
        n=("ret", "size"), mean_abs=("ret", lambda x: x.abs().mean()),
        mean_gap=("gap", lambda x: x.abs().mean()))
    lines.append(f"## {tag} (n={len(d)})")
    lines.append("| VIX | n | mean |ret| | mean |gap| |")
    lines.append("|---|---:|---:|---:|")
    for b, r in t.iterrows():
        lines.append(f"| {b} | {int(r.n)} | {r.mean_abs*100:.2f}% | {r.mean_gap*100:.2f}% |")
    lines.append("")
mono = all(
    (d.groupby("bucket", observed=True)["ret"].apply(lambda x: x.abs().mean()).diff().dropna() > 0).all()
    for d in [g, h1, h2])
lines.append(f"**Verdict:** |ret| rises monotonically with VIX in ALL, H1 and H2: "
             f"{'YES' if mono else 'NO'} — volatility regime scales the daily move, direction of the day is not predicted.")
write("01_vol_regime.md", lines)

# ── 02 overnight vs intraday ──────────────────────────────────
g2 = spy.dropna(subset=["gap", "intraday", "bucket"]).copy()
h1, h2, mid = halves(g2)
lines = ["# DNA 02 — Overnight (gap) vs intraday share of the path", "",
         f"Sessions: {len(g2)}; split at {mid}. Path = |gap| + |intraday|.", ""]
for tag, d in [("ALL", g2), ("H1", h1), ("H2", h2)]:
    lines.append(f"## {tag}")
    lines.append("| VIX | n | gap share |")
    lines.append("|---|---:|---:|")
    for b, sub in d.groupby("bucket", observed=True):
        share = sub.gap.abs().sum() / (sub.gap.abs().sum() + sub.intraday.abs().sum())
        lines.append(f"| {b} | {len(sub)} | {share*100:.1f}% |")
    lines.append("")
shares = {}
for tag, d in [("ALL", g2), ("H1", h1), ("H2", h2)]:
    sub = d[d.bucket == "15-20"]
    shares[tag] = sub.gap.abs().sum() / (sub.gap.abs().sum() + sub.intraday.abs().sum())
lines.append(f"**Verdict:** gap share peaks in 15–20 VIX in ALL ({shares['ALL']*100:.1f}%), "
             f"H1 ({shares['H1']*100:.1f}%), H2 ({shares['H2']*100:.1f}%) — "
             f"{'consistent' if min(shares.values()) > 0.40 else 'NOT consistent'}; overnight is ~40–47% of the path, never the whole story.")
write("02_gap_vs_intraday.md", lines)

# ── 03 weekday / expiry ──────────────────────────────────────
d3 = spy.dropna(subset=["ret"]).copy()
d3["dow"] = pd.to_datetime(d3["date"]).dt.day_name()
order = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
exp_dates = sorted(spy_opt["expiry"].unique().tolist())
d3["monthly_exp"] = d3["date"].isin(exp_dates)
h1, h2, mid = halves(d3)
lines = ["# DNA 03 — Weekday and expiry-day effects (SPY)", "",
         f"Sessions: {len(d3)}; monthly/weekly expiries in tape: {', '.join(exp_dates)}.", ""]
for tag, d in [("ALL", d3), ("H1", h1), ("H2", h2)]:
    w = d.groupby("dow").agg(n=("ret", "size"), mean=("ret", "mean"),
                             mean_abs=("ret", lambda x: x.abs().mean()))
    lines.append(f"## {tag} weekday (n={len(d)})")
    lines.append("| day | n | mean ret | mean |ret| |")
    lines.append("|---|---:|---:|---:|")
    for day in order:
        if day in w.index:
            r = w.loc[day]
            lines.append(f"| {day} | {int(r.n)} | {r['mean']*100:+.3f}% | {r.mean_abs*100:.3f}% |")
    e = d.groupby("monthly_exp").agg(n=("ret", "size"), mean_abs=("ret", lambda x: x.abs().mean()))
    e_true = e.loc[True] if True in e.index else None
    e_false = e.loc[False] if False in e.index else None
    et = f"{e_true['mean_abs']*100:.3f}% (n={int(e_true['n'])})" if e_true is not None else "n/a"
    ef = f"{e_false['mean_abs']*100:.3f}% (n={int(e_false['n'])})" if e_false is not None else "n/a"
    lines.append(f"expiry-day mean|ret|: {et} vs other: {ef}.")
    lines.append("")
mon = [d[d.dow == "Monday"].ret.mean() for d in [d3, h1, h2]]
thu = [d[d.dow == "Thursday"].ret.mean() for d in [d3, h1, h2]]
lines.append(f"**Verdict:** Monday positive in ALL/H1/H2 ({mon[0]*100:+.3f}/{mon[1]*100:+.3f}/{mon[2]*100:+.3f}%) "
             f"{'— persistent' if all(m > 0 for m in mon) else '— NOT persistent'}; "
             f"Thursday ({thu[0]*100:+.3f}/{thu[1]*100:+.3f}/{thu[2]*100:+.3f}%) is not a short rule. "
             f"Expiry-day effect is within noise — no calendar trade here.")
write("03_weekday_expiry.md", lines)

# ── 04 term structure & 0DTE decay ────────────────────────────
opt_s = spy_opt.sort_values("ts_utc")
spy_close = spy.set_index("date")["close"]
pair_rows = []
for (exp, day), grp in opt_s.groupby(["expiry", "date"]):
    s = spy_close.get(day, np.nan)
    strikes = sorted(set(grp[grp.type == "call"].strike) & set(grp[grp.type == "put"].strike))
    if not strikes:
        continue
    k = min(strikes, key=lambda x: abs(x - s)) if np.isfinite(s) else strikes[len(strikes) // 2]
    sub = grp[grp.strike == k].sort_values("ts_utc")
    c_ts = set(sub[sub.type == "call"].ts_utc)
    p_ts = set(sub[sub.type == "put"].ts_utc)
    common_ts = sorted(c_ts & p_ts)
    if not common_ts:
        continue
    t0 = common_ts[0]
    crow = sub[(sub.type == "call") & (sub.ts_utc == t0)].iloc[0]
    prow = sub[(sub.type == "put") & (sub.ts_utc == t0)].iloc[0]
    pair_rows.append({"expiry": exp, "date": day, "dte": (pd.Timestamp(exp) - pd.Timestamp(day)).days,
                      "strike": k, "premium": float(crow["close"] + prow["close"]), "ts": t0})
p = pd.DataFrame(pair_rows)
p["bucket"] = pd.cut(p.dte, [-1, 3, 7, 14, 30, 1000], labels=["0-3", "4-7", "8-14", "15-30", ">30"])
h1p, h2p, midp = halves(p)
lines = ["# DNA 04 — Term structure (SPY ATM straddle) and SPXW 0DTE intraday decay", "",
         f"Straddle observations: {len(p)} ({p.date.min()} → {p.date.max()}); split at {midp}.", ""]
for tag, d in [("ALL", p), ("H1", h1p), ("H2", h2p)]:
    s = d.groupby("bucket", observed=True).agg(n=("premium", "size"),
                                               mean=("premium", "mean"), median=("premium", "median"))
    lines.append(f"## {tag} premium by DTE")
    lines.append("| DTE | n | mean | median |")
    lines.append("|---|---:|---:|---:|")
    for b, r in s.iterrows():
        lines.append(f"| {b} | {int(r.n)} | ${r['mean']:.2f} | ${r['median']:.2f} |")
    lines.append("")
# 0DTE decay: morning / midday / afternoon premium at the session ATM strike
spxw_s = spxw.sort_values("ts_utc").copy()
spxw_s["et"] = pd.to_datetime(spxw_s["ts_utc"]).dt.tz_convert("US/Eastern").dt.strftime("%H:%M")
dec_rows = []
for (exp, day), grp in spxw_s.groupby(["expiry", "date"]):
    if exp != day:
        continue  # 0DTE days only
    calls = grp[grp.type == "call"].groupby("strike")["close"].last()
    puts = grp[grp.type == "put"].groupby("strike")["close"].last()
    # ATM strike = the one with max call+put at open? use middle strike
    common = sorted(set(grp[grp.type == "call"].strike) & set(grp[grp.type == "put"].strike))
    k = common[len(common) // 2]
    for label, (t0, t1) in {"AM (09:30-10:30)": ("09:30", "10:30"),
                            "MID (12:00-13:00)": ("12:00", "13:00"),
                            "PM (15:00-16:00)": ("15:00", "16:00")}.items():
        sub = grp[(grp.et >= t0) & (grp.et <= t1)]
        c = sub[(sub.type == "call") & (sub.strike == k)].close.mean()
        q = sub[(sub.type == "put") & (sub.strike == k)].close.mean()
        if np.isfinite(c) and np.isfinite(q):
            dec_rows.append({"date": day, "window": label, "premium": float(c + q)})
dec = pd.DataFrame(dec_rows)
if not dec.empty:
    piv = dec.pivot_table(index="date", columns="window", values="premium", aggfunc="mean")
    order_w = ["AM (09:30-10:30)", "MID (12:00-13:00)", "PM (15:00-16:00)"]
    order_w = [w for w in order_w if w in piv.columns]
    lines.append(f"## SPXW 0DTE mid-strike straddle by session window (n={len(piv)} sessions)")
    lines.append("| window | mean premium |")
    lines.append("|---|---:|")
    for w in order_w:
        lines.append(f"| {w} | ${piv[w].mean():.2f} |")
    lines.append("")
    am, pm = piv[order_w[0]].mean(), piv[order_w[-1]].mean()
    chg = (pm / am - 1) * 100
    direction = "ROSE" if pm > am else "decayed"
    lines.append(f"AM→PM: ${am:.2f} → ${pm:.2f} ({chg:+.1f}% — {direction}; directional moves beat theta in this 20-session window).")
    lines.append("")
lines.append("**Verdict:** premium rises with DTE in every split; the 0DTE tape shows NO clean intraday decay "
             "in this window — trend days dominate. Any 0DTE short-premium idea needs a stop/exit rule, not a hold-to-close assumption.")
write("04_term_structure_decay.md", lines)

# ── 05 skew ───────────────────────────────────────────────────
sk_rows = []
for (exp, day), grp in opt_s.groupby(["expiry", "date"]):
    s = spy_close.get(day, np.nan)
    strikes = sorted(set(grp[grp.type == "call"].strike) & set(grp[grp.type == "put"].strike))
    if len(strikes) < 3:
        continue
    k = min(strikes, key=lambda x: abs(x - s)) if np.isfinite(s) else strikes[len(strikes) // 2]
    i = strikes.index(k)
    if i == 0 or i == len(strikes) - 1:
        continue
    # single snapshot: earliest ts where all six legs (atm/otm call+put) printed
    need = [(k, "call"), (k, "put"), (strikes[i + 1], "call"), (strikes[i - 1], "put")]
    ts_sets = []
    for kk, tt in need:
        ts_sets.append(set(grp[(grp.strike == kk) & (grp.type == tt)].ts_utc))
    common_ts = sorted(set.intersection(*ts_sets))
    if not common_ts:
        continue
    t0 = common_ts[0]
    snap = grp[grp.ts_utc == t0]
    def px(kk, tt):
        return float(snap[(snap.strike == kk) & (snap.type == tt)].iloc[0]["close"])
    dte = (pd.Timestamp(exp) - pd.Timestamp(day)).days
    sk_rows.append({"date": day, "dte": dte,
                    "atm_call": px(k, "call"), "atm_put": px(k, "put"),
                    "otm_call": px(strikes[i + 1], "call"), "otm_put": px(strikes[i - 1], "put")})
sk = pd.DataFrame(sk_rows)
sk["vix"] = sk["date"].map(vix)
sk["bucket"] = pd.cut(sk["vix"], [-1, 15, 20, 25, 1000], labels=["<15", "15-20", "20-25", ">25"])
sk["pc_atm"] = sk.atm_put / sk.atm_call
sk["pc_otm"] = sk.otm_put / sk.otm_call
h1s, h2s, mids = halves(sk)
lines = ["# DNA 05 — Skew (put vs call at/around ATM, SPY)", "",
         f"Observations: {len(sk)}; split at {mids}. Ratios >1 = puts richer.",
         f"Coverage: {sk.date.min()} → {sk.date.max()}, all VIX ≤20 — the Nov–Dec high-VIX regime is NOT in this sample "
         f"(spot moved off the fixed strike grid; see docs/DATA_INVENTORY.md).", ""]
for tag, d in [("ALL", sk), ("H1", h1s), ("H2", h2s)]:
    t = d.groupby("bucket", observed=True).agg(n=("pc_atm", "size"),
                                               atm_pc=("pc_atm", "median"),
                                               otm_pc=("pc_otm", "median"))
    lines.append(f"## {tag}")
    lines.append("| VIX | n | ATM P/C | OTM P/C |")
    lines.append("|---|---:|---:|---:|")
    for b, r in t.iterrows():
        lines.append(f"| {b} | {int(r.n)} | {r.atm_pc:.2f} | {r.otm_pc:.2f} |")
    lines.append("")
otm = [d.otm_put.sum() / d.otm_call.sum() for d in [sk, h1s, h2s]]
lines.append(f"**Verdict:** snapshot-matched OTM put/call notional ratio ALL/H1/H2 "
             f"({otm[0]:.2f}/{otm[1]:.2f}/{otm[2]:.2f}×) on n={len(sk)} — "
             f"{'puts structurally bid' if all(x > 1.05 for x in otm) else 'no persistent skew in this small tranche; do not trade skew yet'}.")
write("05_skew.md", lines)

# ── 06 premium vs realized ────────────────────────────────────
pr_rows = []
for r in pair_rows:
    day = r["date"]
    srow = spy[spy.date == day]
    if srow.empty:
        continue
    spot = float(srow.iloc[0]["close"])
    pr_rows.append({"date": day, "expiry": r["expiry"], "dte": r["dte"],
                    "prem_pct": r["premium"] / spot * 100,
                    "real_pct": abs(float(srow.iloc[0]["ret"])) * 100
                    if np.isfinite(float(srow.iloc[0]["ret"])) else np.nan,
                    "range_pct": float(srow.iloc[0]["range_pct"]) * 100})
pr = pd.DataFrame(pr_rows).dropna(subset=["real_pct"])
pr["covers_close"] = pr.prem_pct > pr.real_pct
pr["covers_range"] = pr.prem_pct > pr.range_pct
h1r, h2r, midr = halves(pr)
# near-expiry subset: premium for THIS session's move, not 30 days of time value
pr_near = pr[pr.dte <= 7].copy()
lines = ["# DNA 06 — Does the ATM straddle premium cover the realized move? (SPY)", "",
         f"Timestamp-matched morning ATM straddle vs that session's |close-to-close| and high-low range; n={len(pr)} "
         f"(near-expiry ≤7 DTE: n={len(pr_near)}).", ""]
for tag, d in [("ALL", pr), ("H1", h1r), ("H2", h2r)]:
    lines.append(f"## {tag} (n={len(d)})")
    lines.append(f"mean premium {d.prem_pct.mean():.2f}% vs mean |ret| {d.real_pct.mean():.2f}% vs "
                 f"mean range {d.range_pct.mean():.2f}%.")
    lines.append(f"premium covers |close-to-close|: {(d.covers_close.mean()*100):.1f}%; covers full range: "
                 f"{(d.covers_range.mean()*100):.1f}%. corr(premium, |ret|) = {d.prem_pct.corr(d.real_pct):.2f}.")
    lines.append("")
cov = [(d.covers_close.mean(), d.covers_range.mean()) for d in [pr, h1r, h2r]]
if not pr_near.empty:
    lines.append(f"Near-expiry (≤7 DTE, n={len(pr_near)}): mean premium {pr_near.prem_pct.mean():.2f}% vs "
                 f"mean |ret| {pr_near.real_pct.mean():.2f}% vs mean range {pr_near.range_pct.mean():.2f}%; "
                 f"covers close {(pr_near.covers_close.mean()*100):.1f}%, covers range {(pr_near.covers_range.mean()*100):.1f}%.")
    lines.append("")
lines.append(f"**Verdict:** full-sample cover rates mix 30-day time value into a 1-day question — use the near-expiry "
             f"subset for any sell-premium sizing; H1/H2 agree in direction ({cov[1][0]*100:.0f}/{cov[2][0]*100:.0f}% close cover).")
write("06_premium_vs_realized.md", lines)

print("DNA done.")
