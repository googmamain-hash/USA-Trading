"""Stage 2 — frozen tests (see FROZEN_RULES.md, written before this script was run).

Rule A: PEAD strong + reaction-day volume > prior-20-session median (A_FILTER vs A_ORIG / A_PLACEBO).
Rule B: LAST30 revised timing with 20% per-name cap + cash (B_CAP vs B_ORIG; controls/placebo).
All retrospective; no tuning; costs 2/5/10 bp.
Run:  venv python stage2_frozen_tests.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("C:/USA Trading/data")
OUT = Path(__file__).resolve().parent


def nw_t(x: pd.Series, lag: int = 10) -> float:
    z = (x - x.mean()).to_numpy(float)
    if len(z) < 2 or not np.isfinite(z).all():
        return float("nan")
    v = z @ z
    for j in range(1, lag + 1):
        v += 2 * (1 - j / (lag + 1)) * (z[j:] @ z[:-j])
    return float(x.sum() / np.sqrt(v)) if v > 0 else float("nan")


def maxdd(r: pd.Series) -> float:
    eq = np.r_[1.0, (1 + r.fillna(0)).cumprod().to_numpy()]
    return float(100 * (eq / np.maximum.accumulate(eq) - 1).min())


def pf(x: np.ndarray) -> float:
    neg = x[x < 0]
    return float(x[x > 0].sum() / -neg.sum()) if len(neg) and neg.sum() < 0 else float("nan")


def main():
    spy = pd.read_parquet(ROOT / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].copy()
    spy["date"] = pd.to_datetime(spy.date)
    spy = spy.set_index("date").sort_index()
    cal = spy.index
    d = pd.read_parquet(ROOT / "sp500_daily.parquet", columns=["symbol", "date", "open", "close", "volume"],
                        filters=[("date", ">=", "2015-01-01")])
    d["date"] = pd.to_datetime(d.date)
    op = d.pivot(index="date", columns="symbol", values="open").reindex(cal)
    cl = d.pivot(index="date", columns="symbol", values="close").reindex(cal)
    vol = d.pivot(index="date", columns="symbol", values="volume").reindex(cal).astype(float)

    # ================= Rule A: PEAD =================
    e = pd.read_parquet(ROOT / "earnings_sp500.parquet")
    tt = pd.to_datetime(e["datetime"], utc=True).dt.tz_convert("America/New_York")
    et_date = tt.dt.tz_localize(None).dt.normalize()
    rows = []
    for k in range(len(e)):
        s = e.symbol.iloc[k]
        ts = pd.Timestamp(et_date.iloc[k])
        if not (pd.Timestamp("2015-01-01") <= ts <= pd.Timestamp("2026-11-30")) or s not in cl.columns:
            continue
        i = int(cal.searchsorted(ts, side="right" if tt.dt.hour.iloc[k] >= 16 else "left"))
        if i < 1 or i + 10 >= len(cal):
            continue
        px = cl[s].iloc[i - 1:i + 11].to_numpy(float)
        entry = op[s].iloc[i + 1]
        if not (np.isfinite(px).all() and (px > 0).all() and np.isfinite(entry) and entry > 0):
            continue
        react = px[1] / px[0] - 1
        if react <= 0:
            continue
        ex = px[-1] / entry - spy.close.iloc[i + 10] / spy.open.iloc[i + 1]
        rows.append((cal[i], s, react, ex, i))
    ev = pd.DataFrame(rows, columns=["date", "symbol", "reaction", "ex", "i"]).drop_duplicates(["date", "symbol"])
    strong = ev[ev.reaction >= 0.02].reset_index(drop=True)

    # volume filter
    vpass, vinsuff = [], []
    for r in strong.itertuples():
        s = r.symbol
        hist = vol[s].iloc[int(r.i) - 20:int(r.i)].to_numpy(float)
        vd = vol[s].iloc[int(r.i)]
        if len(hist) < 20 or not np.isfinite(hist).all() or not (hist > 0).all() or not np.isfinite(vd) or vd <= 0:
            vpass.append(False)
            vinsuff.append(True)
        else:
            vpass.append(bool(vd > np.median(hist)))
            vinsuff.append(False)
    strong["vpass"] = vpass
    strong["vinsuff"] = vinsuff
    mid = strong.date.sort_values().iloc[len(strong) // 2]
    arms = {"A_ORIG": strong, "A_FILTER": strong[strong.vpass], "A_PLACEBO": strong[~strong.vpass]}
    print("Rule A events:", {k: len(v) for k, v in arms.items()}, "| volume-data insufficient:",
          int(strong.vinsuff.sum()), "| strong", len(strong), "| mid", mid.date())

    def sim_pead(sub, cost):
        curves = []
        for kk in range(10):
            equity = pd.Series(1.0, index=cal)
            for day, g in sub.groupby("date"):
                i = cal.get_loc(day)
                if i % 10 != kk:
                    continue
                names = g.symbol.tolist()
                nav = cl.iloc[i + 1:i + 11][names].div(op.iloc[i + 1][names]).mean(axis=1).to_numpy(float, copy=True)
                nav[-1] -= cost / 1e4
                equity.iloc[i + 1:i + 11] = nav / np.r_[1.0, nav[:-1]]
            curves.append(equity.cumprod())
        total = pd.concat(curves, axis=1).mean(axis=1)
        return total.pct_change().where(total.pct_change() != 0)

    recs, annual = [], []
    for armname, sub in arms.items():
        for cost in (2, 5, 10):
            z = sub.ex.to_numpy(float) * 1e4 - cost
            mid_mask = (sub.date <= mid).to_numpy()
            bydate = sub.assign(z=z).groupby("date")["z"].mean()
            q = bydate.reindex(cal[cal <= sub.date.max()], fill_value=0.0)
            r = sim_pead(sub, cost)
            recs.append(dict(arm=armname, cost_bp=cost, events=len(sub), dates=int(bydate.size),
                             mean_bp=float(z.mean()), win_pct=float(100 * (z > 0).mean()), pf=pf(z),
                             eqdate_bp=float(bydate.mean()), hac10=nw_t(q),
                             first_bp=float(z[mid_mask].mean()), second_bp=float(z[~mid_mask].mean()),
                             port_active=float(r.dropna().mean() * 1e4), port_dd=maxdd(r)))
            if cost == 5:
                annual.append(sub.assign(z=z).assign(year=sub.date.dt.year).groupby("year").z.agg(["size", "mean"])
                              .reset_index().assign(arm=armname))
    arms_df = pd.DataFrame(recs)
    arms_df.to_csv(OUT / "stage2_earnings_arms.csv", index=False)
    pd.concat(annual).to_csv(OUT / "stage2_earnings_annual.csv", index=False)

    # incremental FILTER - PLACEBO on equal-date series
    inc = []
    for cost in (2, 5, 10):
        f = arms["A_FILTER"].assign(z=arms["A_FILTER"].ex * 1e4 - cost).groupby("date").z.mean()
        p = arms["A_PLACEBO"].assign(z=arms["A_PLACEBO"].ex * 1e4 - cost).groupby("date").z.mean()
        idx = cal[(cal >= strong.date.min()) & (cal <= strong.date.max())]
        fs, ps = f.reindex(idx, fill_value=0.0), p.reindex(idx, fill_value=0.0)
        d5 = (fs - ps)
        h1 = idx <= mid
        inc.append(dict(cost_bp=cost, diff_bp=float(d5.mean()), hac10=nw_t(d5),
                        first_bp=float(d5[h1].mean()), second_bp=float(d5[~h1].mean()),
                        f_first=float(fs[h1].mean()), f_second=float(fs[~h1].mean()),
                        p_first=float(ps[h1].mean()), p_second=float(ps[~h1].mean())))
    inc_df = pd.DataFrame(inc)
    inc_df.to_csv(OUT / "stage2_earnings_incremental.csv", index=False)

    # LOO (event mean at 5 bp)
    loo = []
    for armname in ("A_ORIG", "A_FILTER", "A_PLACEBO"):
        sub = arms[armname]
        z = sub.ex.to_numpy(float) * 1e4 - 5
        base = float(z.mean())
        for s in sorted(sub.symbol.unique()):
            m = (sub.symbol != s).to_numpy()
            loo.append(dict(arm=armname, dropped=s, n=int(m.sum()), mean_bp=float(z[m].mean()), base_bp=base,
                            delta_bp=float(z[m].mean() - base)))
    pd.DataFrame(loo).to_csv(OUT / "stage2_earnings_loo.csv", index=False)

    # buy-hold SPY 2015-01-02..2026-11-30
    bh = spy.close.loc[(spy.index >= "2015-01-02") & (spy.index <= "2026-11-30")]
    bhr = bh.pct_change().dropna()
    buyhold = dict(start=str(bh.index.min().date()), end=str(bh.index.max().date()),
                   total_pct=float((bh.iloc[-1] / bh.iloc[0] - 1) * 100), maxdd_pct=maxdd(bhr))

    # ================= Rule B: LAST30 =================
    panel = pd.read_parquet(ROOT / "last30_12names.parquet")
    symbols = sorted(panel.symbol.unique())
    start, end = pd.to_datetime(panel.date.min()), pd.to_datetime(panel.date.max())
    days = cal[(cal >= start) & (cal <= end)]
    blocks = {}
    for s in symbols:
        a = pd.read_parquet(ROOT / "lse" / f"{s}_1m.parquet", columns=["time", "open", "close"])
        t = a.time.dt.tz_convert("America/New_York")
        m = t.dt.hour * 60 + t.dt.minute
        keep = m.isin([570, 924, 954, 957]) & (t.dt.second == 0)
        z = a.loc[keep].copy()
        z["day"] = t[keep].dt.tz_localize(None).dt.normalize()
        z["minute"] = m[keep].to_numpy()
        p = z.drop_duplicates(["day", "minute"], keep=False).set_index(["day", "minute"]).unstack().reindex(cal)
        blocks[s] = pd.DataFrame(dict(lo=p["close", 924], hi=p["close", 954], entry=p["open", 957],
                                      exit=p["open", 570].shift(-1))).reindex(days)
    tbl = pd.concat(blocks, axis=1)
    valid = tbl.gt(0).all(axis=1) & np.isfinite(tbl).all(axis=1)
    vd = days[valid.to_numpy()]
    h1 = pd.Series(np.arange(len(vd)) < len(vd) // 2, index=vd)
    get = lambda k: tbl.xs(k, level=1, axis=1)[valid]  # noqa: E731
    lo, hi, ent, exi = get("lo"), get("hi"), get("entry"), get("exit")
    signal = hi < lo
    gross = exi / ent - 1
    k = signal.sum(axis=1).astype(float)
    gsig_sum = gross.where(signal).sum(axis=1)
    active = k > 0
    w = np.minimum(1.0 / k.replace(0, np.nan), 0.20)
    cap_cash = (1.0 - k * w).fillna(1.0)
    orig = gsig_sum / k.replace(0, np.nan)
    up = ~signal & gross.notna()
    kup = up.sum(axis=1).astype(float)
    wup = np.minimum(1.0 / kup.replace(0, np.nan), 0.20)

    def arms_last(cost):
        c = cost / 1e4
        s_orig = (orig - c).where(active, 0.0)
        s_cap = (w * gsig_sum - c * k * w).where(active, 0.0)
        ctrl_all = (gross.mean(axis=1) - c).where(active, 0.0)
        ctrl_cash = ((1 - cap_cash) * gross.mean(axis=1) - c * (1 - cap_cash)).where(active, 0.0)
        pl = (wup * gross.where(up).sum(axis=1) - c * kup * wup).where(kup > 0)
        return dict(B_ORIG=s_orig, B_CAP=s_cap, B_CTRL_ALL=ctrl_all, B_CTRL_CASH=ctrl_cash, B_PLACEBO=pl)

    recs_b = []
    for cost in (2, 5, 10):
        A = arms_last(cost)
        for name, r in A.items():
            act = r.dropna()
            if name in ("B_ORIG", "B_CAP", "B_CTRL_ALL", "B_CTRL_CASH"):
                act = act[act != 0] if False else r[active]  # active nights only (zero on no-signal nights excluded)
            x = act.to_numpy(float) * 1e4
            rr = r.reindex(vd).fillna(0.0) if name != "B_PLACEBO" else r
            recs_b.append(dict(arm=name, cost_bp=cost, nights=int(len(x)), mean_bp=float(x.mean()),
                               win_pct=float(100 * (x > 0).mean()), pf=pf(x),
                               first_bp=float((act[h1.reindex(act.index)] * 1e4).mean()),
                               second_bp=float((act[~h1.reindex(act.index)] * 1e4).mean()),
                               maxdd=maxdd(rr)))
    arms_b = pd.DataFrame(recs_b)
    arms_b.to_csv(OUT / "stage2_last30_arms.csv", index=False)

    # paired differences
    paid = []
    for cost in (2, 5, 10):
        A = arms_last(cost)
        for diff_name, a, b in (("CAP-ORIG", "B_CAP", "B_ORIG"), ("CAP-CTRL_CASH", "B_CAP", "B_CTRL_CASH"),
                                ("CAP-CTRL_ALL", "B_CAP", "B_CTRL_ALL"), ("ORIG-CTRL_ALL", "B_ORIG", "B_CTRL_ALL")):
            dd = (A[a] - A[b]).where(active, 0.0).reindex(vd)
            hh = h1
            aa = A[a][active] - A[b][active]
            paid.append(dict(diff=diff_name, cost_bp=cost, mean_active_bp=float(aa.mean() * 1e4),
                             mean_full_bp=float(dd.mean() * 1e4), hac10_full=nw_t(dd),
                             first_bp=float(dd[hh].mean() * 1e4), second_bp=float(dd[~hh].mean() * 1e4)))
    paid_df = pd.DataFrame(paid)
    paid_df.to_csv(OUT / "stage2_last30_paired.csv", index=False)

    # annual (5 bp)
    A5 = arms_last(5)
    ann = {}
    for nm in ("B_ORIG", "B_CAP", "B_CTRL_ALL", "B_CTRL_CASH", "B_PLACEBO"):
        s = A5[nm].dropna()
        s = s[s.index.isin(vd[active.to_numpy()])] if nm != "B_PLACEBO" else s
        ann[nm] = (s.to_frame("r").assign(year=s.index.year).groupby("year").r.mean() * 1e4)
    pd.DataFrame(ann).to_csv(OUT / "stage2_last30_annual.csv")

    # LOO for ORIG & CAP
    loo_b = []
    kvec = k.to_numpy()
    for s in symbols:
        sig_s = signal[s].to_numpy()
        ks = kvec - sig_s.astype(float)
        gs = (gross[s] * signal[s]).fillna(0).to_numpy()
        gsum_s = gsig_sum.fillna(0).to_numpy() - gs
        ws = np.where(ks > 0, np.minimum(1.0 / np.maximum(ks, 1), 0.2), 0.0)
        for cost in (5,):
            c = cost / 1e4
            cap_s = np.where(ks > 0, ws * gsum_s - c * ks * ws, 0.0)
            orig_s = np.where(ks > 0, gsum_s / np.maximum(ks, 1) - c, 0.0)
            m = kvec > 0
            loo_b.append(dict(dropped=s, cost_bp=cost, cap_mean_bp=float(cap_s[m].mean() * 1e4),
                              orig_mean_bp=float(orig_s[m].mean() * 1e4)))
    loo_bdf = pd.DataFrame(loo_b)
    loo_bdf.to_csv(OUT / "stage2_last30_loo.csv", index=False)

    bh2 = spy.close.loc[(spy.index >= start) & (spy.index <= end)]
    buyhold2 = dict(start=str(bh2.index.min().date()), end=str(bh2.index.max().date()),
                    total_pct=float((bh2.iloc[-1] / bh2.iloc[0] - 1) * 100), maxdd_pct=maxdd(bh2.pct_change()))

    # ================= gate evaluation =================
    gateA = {}
    f5 = arms_df[(arms_df.arm == "A_FILTER") & (arms_df.cost_bp == 5)].iloc[0]
    p5 = arms_df[(arms_df.arm == "A_PLACEBO") & (arms_df.cost_bp == 5)].iloc[0]
    o5 = arms_df[(arms_df.arm == "A_ORIG") & (arms_df.cost_bp == 5)].iloc[0]
    i5 = inc_df[inc_df.cost_bp == 5].iloc[0]
    gateA = dict(filter_first_bp=float(f5.first_bp), filter_second_bp=float(f5.second_bp), filter_t=float(f5.hac10),
                 placebo_first=float(p5.first_bp), placebo_second=float(p5.second_bp),
                 orig_first=float(o5.first_bp), orig_second=float(o5.second_bp),
                 inc_diff_bp=float(i5.diff_bp), inc_t=float(i5.hac10),
                 inc_first=float(i5.first_bp), inc_second=float(i5.second_bp),
                 filter_beats_all_both_halves=bool(f5.first_bp > p5.first_bp and f5.second_bp > p5.second_bp and
                                                   f5.first_bp > o5.first_bp and f5.second_bp > o5.second_bp),
                 pass_=bool(f5.first_bp > 0 and f5.second_bp > 0 and f5.hac10 >= 2 and i5.hac10 >= 2 and
                            i5.first_bp > 0 and i5.second_bp > 0))

    b = arms_b
    cap = {c: b[(b.arm == "B_CAP") & (b.cost_bp == c)].iloc[0] for c in (2, 5, 10)}
    org = {c: b[(b.arm == "B_ORIG") & (b.cost_bp == c)].iloc[0] for c in (2, 5, 10)}
    p5b = paid_df[(paid_df["diff"] == "CAP-ORIG") & (paid_df.cost_bp == 5)].iloc[0]
    gateB = dict(cap_mean={str(c): float(cap[c].mean_bp) for c in cap}, orig_mean={str(c): float(org[c].mean_bp) for c in org},
                 cap_dd={str(c): float(cap[c].maxdd) for c in cap}, orig_dd={str(c): float(org[c].maxdd) for c in org},
                 cap_first=float(cap[5].first_bp), cap_second=float(cap[5].second_bp),
                 orig_first=float(org[5].first_bp), orig_second=float(org[5].second_bp),
                 diff_active_bp=float(p5b.mean_active_bp), diff_full_bp=float(p5b.mean_full_bp),
                 diff_hac10=float(p5b.hac10_full), diff_first=float(p5b.first_bp), diff_second=float(p5b.second_bp),
                 dd_lower_all_costs=bool(all(abs(cap[c].maxdd) < abs(org[c].maxdd) for c in (2, 5, 10))),
                 pass_=bool(all(abs(cap[c].maxdd) < abs(org[c].maxdd) for c in (2, 5, 10)) and
                            p5b.first_bp >= 0 and p5b.second_bp >= 0 and p5b.hac10_full >= 2))

    summary = dict(ruleA=dict(events={k: int(len(v)) for k, v in arms.items()},
                              vinsuff=int(strong.vinsuff.sum()), mid=str(mid.date()),
                              arms=arms_df.to_dict("records"), incremental=inc_df.to_dict("records"),
                              gate=gateA, buyhold=buyhold),
                   ruleB=dict(valid_days=int(valid.sum()), sessions=int(len(days)),
                              arms=arms_b.to_dict("records"), paired=paid_df.to_dict("records"),
                              gate=gateB, buyhold=buyhold2,
                              loo_range_cap=[float(loo_bdf.cap_mean_bp.min()), float(loo_bdf.cap_mean_bp.max())],
                              loo_range_orig=[float(loo_bdf.orig_mean_bp.min()), float(loo_bdf.orig_mean_bp.max())]))
    (OUT / "stage2_summary.json").write_text(json.dumps(summary, indent=1, default=str))

    print("\n== RULE A ==")
    print(arms_df.round(3).to_string(index=False))
    print(inc_df.round(3).to_string(index=False))
    print("gateA:", json.dumps(gateA, indent=1))
    print("\n== RULE B ==")
    print(arms_b.round(3).to_string(index=False))
    print(paid_df.round(3).to_string(index=False))
    print("gateB:", json.dumps(gateB, indent=1))
    print("LOO cap range", loo_bdf.cap_mean_bp.min().round(3), loo_bdf.cap_mean_bp.max().round(3),
          "| orig", loo_bdf.orig_mean_bp.min().round(3), loo_bdf.orig_mean_bp.max().round(3))


if __name__ == "__main__":
    main()
