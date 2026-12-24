#!/usr/bin/env python3
"""Stage 2 — PEAD R14 reproduction, 7759/51/66 volume split, concentration & robustness.

Reads only local data; writes only under this R15 workdir. No tuning: event definition,
strong threshold (+2%), entry D+1 open, exit D+10 close, same-times SPY benchmark, fixed
halves (R14 median strong-event date), and 2/5/10 bp costs are unchanged from R14.
Volume filter is the frozen Rule A from US_R14 (volume_D > median of prior 20 sessions),
now split into PASS / valid FAIL / UNKNOWN (insufficient volume history) instead of
merging all non-passes into one placebo arm.

Run:  python stage2_pead_audit.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("C:/USA Trading/data")
OUT = Path(__file__).resolve().parent
R14 = Path("C:/USA Trading/backtests/US_R14_20261222")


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


def trim_mean(x: np.ndarray, frac: float) -> float:
    x = np.sort(np.asarray(x, float))
    k = int(np.floor(len(x) * frac))
    return float(x[k:len(x) - k].mean()) if len(x) - 2 * k > 0 else float("nan")


def main():
    spy = pd.read_parquet(ROOT / "underlying_daily_long.parquet")
    spy = spy[spy.symbol == "SPY"].copy()
    spy["date"] = pd.to_datetime(spy.date)
    spy = spy.set_index("date").sort_index()
    cal = spy.index

    d = pd.read_parquet(ROOT / "sp500_daily.parquet",
                        columns=["symbol", "date", "open", "close", "volume"],
                        filters=[("date", ">=", "2015-01-01")])
    d["date"] = pd.to_datetime(d.date)
    op = d.pivot(index="date", columns="symbol", values="open").reindex(cal)
    cl = d.pivot(index="date", columns="symbol", values="close").reindex(cal)
    vol = d.pivot(index="date", columns="symbol", values="volume").reindex(cal).astype(float)

    # ---- events exactly as R14 stage1/2 -------------------------------------------
    e = pd.read_parquet(ROOT / "earnings_sp500.parquet")
    tt = pd.to_datetime(e["datetime"], utc=True).dt.tz_convert("America/New_York")
    et_date = tt.dt.tz_localize(None).dt.normalize()
    rows = []
    for k in range(len(e)):
        s = e.symbol.iloc[k]
        tse = pd.Timestamp(et_date.iloc[k])
        if not (pd.Timestamp("2015-01-01") <= tse <= pd.Timestamp("2026-11-30")) or s not in cl.columns:
            continue
        i = int(cal.searchsorted(tse, side="right" if tt.dt.hour.iloc[k] >= 16 else "left"))
        if i < 1 or i + 10 >= len(cal):
            continue
        px = cl[s].iloc[i - 1:i + 11].to_numpy(float)
        entry = op[s].iloc[i + 1]
        if not (np.isfinite(px).all() and (px > 0).all() and np.isfinite(entry) and entry > 0):
            continue
        react = px[1] / px[0] - 1
        if react <= 0:
            continue
        stock_ret = px[-1] / entry
        spy_ret = spy.close.iloc[i + 10] / spy.open.iloc[i + 1]
        rows.append((cal[i], s, react, stock_ret - spy_ret, stock_ret, spy_ret, i, str(tse.date())))
    ev = pd.DataFrame(rows, columns=["date", "symbol", "reaction", "ex", "stock_ret", "spy_ret",
                                     "i", "event_day"])
    ev = ev.drop_duplicates(["date", "symbol"]).reset_index(drop=True)
    strong = ev[ev.reaction >= 0.02].reset_index(drop=True)
    if len(strong) != 7876:
        raise SystemExit(f"strong event count {len(strong)} != 7876")

    # ---- frozen volume filter, now classified PASS / FAIL_VALID / UNKNOWN ---------
    vclass, vpass, vinsuff, vd_list, vmed_list, vratio, vreason = [], [], [], [], [], [], []
    for r in strong.itertuples():
        s = r.symbol
        hist = vol[s].iloc[int(r.i) - 20:int(r.i)].to_numpy(float)
        vd = vol[s].iloc[int(r.i)]
        reason = None
        if len(hist) < 20:
            reason = "short_history_lt20"
        elif not np.isfinite(hist).all():
            reason = "history_nonfinite"
        elif not (hist > 0).all():
            reason = "history_nonpositive"
        elif not np.isfinite(vd) or vd <= 0:
            reason = "reaction_volume_missing_or_nonpositive"
        if reason:
            vclass.append("UNKNOWN")
            vpass.append(False)
            vinsuff.append(True)
            vmed_list.append(float(np.nanmedian(hist)) if len(hist) else np.nan)
            vd_list.append(float(vd) if np.isfinite(vd) else np.nan)
            vratio.append(np.nan)
            vreason.append(reason)
        else:
            med = float(np.median(hist))
            passed = bool(vd > med)
            vclass.append("PASS" if passed else "FAIL_VALID")
            vpass.append(passed)
            vinsuff.append(False)
            vmed_list.append(med)
            vd_list.append(float(vd))
            vratio.append(float(vd / med))
            vreason.append("volume_gt_median20" if passed else "volume_le_median20")
    strong["vclass"] = vclass
    strong["vpass"] = vpass
    strong["vinsuff"] = vinsuff
    strong["vd"] = vd_list
    strong["vmed20"] = vmed_list
    strong["vol_ratio"] = vratio
    strong["vreason"] = vreason

    n_pass = int((strong.vclass == "PASS").sum())
    n_fail = int((strong.vclass == "FAIL_VALID").sum())
    n_unk = int((strong.vclass == "UNKNOWN").sum())
    if (n_pass, n_fail, n_unk) != (7759, 51, 66):
        raise SystemExit(f"volume split {(n_pass, n_fail, n_unk)} != (7759, 51, 66)")

    mid = strong.date.sort_values().iloc[len(strong) // 2]

    funnel = [
        dict(step="strong_events_2015-01-01_to_2026-11-30", rule="reaction>=2%, complete D+1 open..D+10 close, deduped", n=len(strong)),
        dict(step="volume_pass", rule="20 finite positive prior volumes and volume_D > median(prior 20)", n=n_pass),
        dict(step="volume_fail_valid", rule="20 finite positive prior volumes and volume_D <= median(prior 20)", n=n_fail),
        dict(step="volume_unknown", rule="volume history/volume_D insufficient to evaluate filter", n=n_unk),
        dict(step="volume_eligible", rule="PASS + FAIL_VALID (filter computable)", n=n_pass + n_fail),
        dict(step="r14_placebo_all_nonpass", rule="all non-PASS = FAIL_VALID + UNKNOWN; matches R14 117", n=n_fail + n_unk),
    ]
    unknown_reasons = (strong[strong.vclass == "UNKNOWN"].vreason.value_counts()
                       .rename_axis("reason").reset_index(name="n"))
    funnel_df = pd.DataFrame(funnel)
    funnel_df.to_csv(OUT / "stage2_volume_funnel.csv", index=False)
    unknown_reasons.to_csv(OUT / "stage2_volume_unknown_reasons.csv", index=False)

    arms = {
        "ALL_STRONG": strong,
        "VOL_ELIGIBLE": strong[strong.vclass != "UNKNOWN"],
        "VOL_PASS": strong[strong.vclass == "PASS"],
        "VOL_FAIL_VALID": strong[strong.vclass == "FAIL_VALID"],
        "VOL_UNKNOWN": strong[strong.vclass == "UNKNOWN"],
    }

    def precompute_navs(sub):
        """Per-date equal-weight D+1 open -> D+10 close paths (identical to R14's inner loop)."""
        navs = {}
        for day, g in sub.groupby("date"):
            i = cal.get_loc(day)
            names = g.symbol.tolist()
            nav = (cl.iloc[i + 1:i + 11][names].to_numpy(float) /
                   op.iloc[i + 1][names].to_numpy(float)).mean(axis=1)
            navs[day] = (i, nav)
        return navs

    def sim_pead(navs, cost):
        """R14 ten-sleeve long-only daily simulation (one 1/10 sleeve per session)."""
        curves = []
        for kk in range(10):
            eq = np.ones(len(cal))
            for day, (i, base) in navs.items():
                if i % 10 != kk:
                    continue
                nav = base.copy()
                nav[-1] -= cost / 1e4
                eq[i + 1:i + 11] = nav / np.r_[1.0, nav[:-1]]
            curves.append(np.cumprod(eq))
        total = pd.Series(np.mean(curves, axis=0), index=cal)
        r = total.pct_change()
        return r.where(r != 0)

    nav_cache = {armname: precompute_navs(sub) for armname, sub in arms.items()}

    recs, annual = [], []
    for armname, sub in arms.items():
        for cost in (2, 5, 10):
            z = sub.ex.to_numpy(float) * 1e4 - cost
            mid_mask = (sub.date <= mid).to_numpy()
            bydate = sub.assign(z=z).groupby("date")["z"].mean()
            q = bydate.reindex(cal[cal <= sub.date.max()], fill_value=0.0)
            r = sim_pead(nav_cache[armname], cost)
            recs.append(dict(arm=armname, cost_bp=cost, events=len(sub), dates=int(bydate.size),
                             win_pct=float(100 * (z > 0).mean()), pf=pf(z),
                             mean_bp=float(z.mean()), eqdate_bp=float(bydate.mean()),
                             hac10=nw_t(q),
                             first_bp=float(z[mid_mask].mean()) if mid_mask.any() else float("nan"),
                             second_bp=float(z[~mid_mask].mean()) if (~mid_mask).any() else float("nan"),
                             port_active=float(r.dropna().mean() * 1e4), port_dd=maxdd(r),
                             cost_line=f"{cost} bp round-trip deducted from event excess; "
                                       f"SPY same-times leg benchmark at zero hedge cost; no borrow/slippage beyond cost"))
            if cost == 5:
                ann = sub.assign(z=z).assign(year=sub.date.dt.year).groupby("year").z
                for yr, g in ann:
                    annual.append(dict(arm=armname, year=int(yr), events=int(g.size),
                                       dates=int(sub[sub.date.dt.year == yr].date.nunique()),
                                       mean_bp=float(g.mean()), win_pct=float(100 * (g > 0).mean())))
    arms_df = pd.DataFrame(recs)
    arms_df.to_csv(OUT / "stage2_pead_arms.csv", index=False)
    pd.DataFrame(annual).to_csv(OUT / "stage2_pead_annual.csv", index=False)

    # ---- incremental / paired tests -----------------------------------------------
    idx = cal[(cal >= strong.date.min()) & (cal <= strong.date.max())]
    inc_rows = []
    for a, b in (("VOL_PASS", "VOL_ELIGIBLE"), ("VOL_PASS", "VOL_FAIL_VALID"),
                 ("VOL_PASS", "ALL_STRONG"), ("VOL_FAIL_VALID", "ALL_STRONG")):
        for cost in (2, 5, 10):
            sa = arms[a].assign(z=arms[a].ex * 1e4 - cost)
            sb = arms[b].assign(z=arms[b].ex * 1e4 - cost)
            fa, fb = sa.groupby("date").z.mean(), sb.groupby("date").z.mean()
            fsa, fsb = fa.reindex(idx, fill_value=0.0), fb.reindex(idx, fill_value=0.0)
            d5 = fsa - fsb
            h1 = idx <= mid
            common = fa.index.intersection(fb.index)
            pdiff = (fa.loc[common] - fb.loc[common])
            pdiff_full = pdiff.reindex(idx, fill_value=0.0)
            inc_rows.append(dict(
                arm_a=a, arm_b=b, cost_bp=cost,
                events_a=len(sa), events_b=len(sb),
                mean_diff_event_bp=float(sa.z.mean() - sb.z.mean()),
                eqdate_diff_bp=float(d5.mean()), hac10=nw_t(d5),
                first_bp=float(d5[h1].mean()), second_bp=float(d5[~h1].mean()),
                paired_dates=int(len(common)), paired_eqdate_diff_bp=float(pdiff.mean()) if len(common) else float("nan"),
                paired_hac10=nw_t(pdiff_full),
                a_first=float(fsa[h1].mean()), a_second=float(fsa[~h1].mean()),
                b_first=float(fsb[h1].mean()), b_second=float(fsb[~h1].mean())))
    inc_df = pd.DataFrame(inc_rows)
    inc_df.to_csv(OUT / "stage2_pead_incremental.csv", index=False)

    # ---- concentration -------------------------------------------------------------
    conc_rows = []
    for armname, sub in arms.items():
        n = len(sub)
        dc = sub.groupby("date").size().sort_values(ascending=False)
        sc = sub.groupby("symbol").size().sort_values(ascending=False)
        z5 = sub.ex.to_numpy(float) * 1e4 - 5
        # equal-date performance
        dz = sub.assign(z5=z5).groupby("date").z5.mean().sort_values(ascending=False)
        conc_rows.append(dict(
            arm=armname, events=n, dates=int(sub.date.nunique()),
            mean_events_per_date=float(n / max(1, sub.date.nunique())),
            max_events_one_date=int(dc.iloc[0]) if n else 0,
            top1_date_share_pct=float(100 * dc.iloc[0] / n) if n else np.nan,
            top5_date_share_pct=float(100 * dc.head(5).sum() / n) if n else np.nan,
            top10_date_share_pct=float(100 * dc.head(10).sum() / n) if n else np.nan,
            dates_ge2_pct=float(100 * (dc >= 2).mean()) if n else np.nan,
            max_events_one_symbol=int(sc.iloc[0]) if n else 0,
            top1_symbol_share_pct=float(100 * sc.iloc[0] / n) if n else np.nan,
            top5_symbol_share_pct=float(100 * sc.head(5).sum() / n) if n else np.nan,
            symbols=int(sub.symbol.nunique()),
            top1_date=dc.index[0].date().isoformat() if n else None,
            top1_event_date=dc.index[0].date().isoformat() if n else None,
            top1_date_eqmean_bp=float(dz.iloc[0]) if n else np.nan,
            worst1_date_eqmean_bp=float(dz.iloc[-1]) if n else np.nan,
            top1_date_n=int(dc.iloc[0]) if n else 0,
            top1_symbol=sc.index[0] if n else None,
            top1_symbol_mean_bp=float(z5[sub.symbol.to_numpy() == sc.index[0]].mean()) if n else np.nan,
        ))
    conc_df = pd.DataFrame(conc_rows)
    conc_df.to_csv(OUT / "stage2_pead_concentration.csv", index=False)

    # top dates table (by event count)
    date_rows = []
    for day, g in strong.groupby("date"):
        z5 = g.ex.to_numpy(float) * 1e4 - 5
        date_rows.append(dict(date=day.date().isoformat(), events=len(g),
                              pass_n=int((g.vclass == "PASS").sum()),
                              fail_valid_n=int((g.vclass == "FAIL_VALID").sum()),
                              unknown_n=int((g.vclass == "UNKNOWN").sum()),
                              eq_mean_bp_5=float(z5.mean()),
                              pass_eq_mean_bp_5=float((g[g.vclass == "PASS"].ex.to_numpy(float) * 1e4 - 5).mean())
                              if (g.vclass == "PASS").any() else np.nan))
    date_df = pd.DataFrame(date_rows).sort_values(["events", "date"], ascending=[False, True])
    date_df.to_csv(OUT / "stage2_pead_dates.csv", index=False)

    # per symbol
    sym_rows = []
    for armname, sub in arms.items():
        tot_sum = (sub.ex.to_numpy(float) * 1e4 - 5).sum()
        for s, g in sub.groupby("symbol"):
            z = g.ex.to_numpy(float) * 1e4 - 5
            sym_rows.append(dict(arm=armname, symbol=s, events=len(g), dates=int(g.date.nunique()),
                                 mean_bp=float(z.mean()), win_pct=float(100 * (z > 0).mean()),
                                 pf=pf(z), sum_bp=float(z.sum()),
                                 share_of_arm_sum_pct=float(100 * z.sum() / tot_sum) if abs(tot_sum) > 1e-9 else np.nan,
                                 mean_reaction_pct=float(100 * g.reaction.mean())))
    sym_df = pd.DataFrame(sym_rows)
    sym_df.to_csv(OUT / "stage2_pead_symbols.csv", index=False)

    # outliers table
    out_rows = []
    for armname in ("VOL_PASS", "VOL_ELIGIBLE", "ALL_STRONG", "VOL_FAIL_VALID"):
        sub = arms[armname].copy()
        sub["net_bp_5"] = sub.ex * 1e4 - 5
        sub = sub.sort_values("net_bp_5", ascending=False)
        for label, part in (("top", sub.head(15)), ("bottom", sub.tail(15).iloc[::-1])):
            for rank, r in enumerate(part.itertuples(), 1):
                out_rows.append(dict(arm=armname, side=label, rank=rank, date=r.date.date().isoformat(),
                                     symbol=r.symbol, reaction_pct=float(100 * r.reaction),
                                     ex_bp_5=float(r.net_bp_5), vol_ratio=float(r.vol_ratio) if np.isfinite(r.vol_ratio) else np.nan,
                                     vclass=r.vclass))
    out_df = pd.DataFrame(out_rows)
    out_df.to_csv(OUT / "stage2_pead_outliers.csv", index=False)

    # ---- robustness / concentration sensitivity (5 bp) -----------------------------
    rob_rows = []
    for armname, sub in arms.items():
        z = sub.ex.to_numpy(float) * 1e4 - 5
        if len(sub) == 0:
            continue
        zs = np.sort(z)
        eq = sub.assign(z5=z).groupby("date").z5.mean()
        # drop best dates by equal-date net
        drop1 = eq.drop(eq.idxmax()) if len(eq) > 1 else eq.iloc[0:0]
        drop5 = eq.drop(eq.sort_values(ascending=False).head(5).index)
        ev_drop1 = sub[sub.date != eq.idxmax()]
        ev_drop5 = sub[~sub.date.isin(eq.sort_values(ascending=False).head(5).index)]
        # leave-one-symbol-out on event mean
        loo = [float((sub[sub.symbol != s].ex.to_numpy(float) * 1e4 - 5).mean())
               for s in sub.symbol.unique() if (sub.symbol != s).any()]
        # concentration shares
        dc = sub.groupby("date").size()
        sc = sub.groupby("symbol").size()
        rob_rows.append(dict(
            arm=armname, events=len(sub), dates=int(eq.size),
            mean_bp_5=float(z.mean()), median_bp_5=float(np.median(z)),
            mean_trim1_bp=trim_mean(z, 0.01), mean_trim5_bp=trim_mean(z, 0.05),
            mean_winsor1_bp=float(np.clip(z, np.percentile(z, 1), np.percentile(z, 99)).mean()),
            mean_drop_top1_event_bp=float(zs[:-1].mean()) if len(zs) > 1 else np.nan,
            mean_drop_top5_events_bp=float(zs[:-5].mean()) if len(zs) > 5 else np.nan,
            mean_drop_worst1_event_bp=float(zs[1:].mean()) if len(zs) > 1 else np.nan,
            mean_drop_worst5_events_bp=float(zs[5:].mean()) if len(zs) > 5 else np.nan,
            mean_drop_best1_date_bp=float((ev_drop1.ex.to_numpy(float) * 1e4 - 5).mean()) if len(ev_drop1) else np.nan,
            mean_drop_best5_dates_bp=float((ev_drop5.ex.to_numpy(float) * 1e4 - 5).mean()) if len(ev_drop5) else np.nan,
            eqdate_drop_best1_date_bp=float(drop1.mean()) if len(drop1) else np.nan,
            eqdate_drop_best5_dates_bp=float(drop5.mean()) if len(drop5) else np.nan,
            loo_symbol_min_bp=float(min(loo)) if loo else np.nan,
            loo_symbol_max_bp=float(max(loo)) if loo else np.nan,
            top1_date_share_pct=float(100 * dc.max() / len(sub)),
            top10_date_share_pct=float(100 * dc.sort_values(ascending=False).head(10).sum() / len(sub)),
            top1_symbol_share_pct=float(100 * sc.max() / len(sub)),
            top5_symbol_share_pct=float(100 * sc.sort_values(ascending=False).head(5).sum() / len(sub)),
        ))
    rob_df = pd.DataFrame(rob_rows)
    rob_df.to_csv(OUT / "stage2_pead_robustness.csv", index=False)

    # ---- baseline + event-level export ---------------------------------------------
    bh = spy.close.loc[(spy.index >= "2015-01-02") & (spy.index <= "2026-11-30")]
    bhr = bh.pct_change().dropna()
    span0, span1 = strong.date.min(), strong.date.max()
    bh_ev = spy.close.loc[(spy.index >= span0) & (spy.index <= span1)]
    baseline_rows = [
        dict(metric="SPY_buy_hold_2015-01-02_to_2026-11-30_total_pct", value=float((bh.iloc[-1] / bh.iloc[0] - 1) * 100),
             detail=f"sessions={len(bh)}"),
        dict(metric="SPY_buy_hold_2015-01-02_to_2026-11-30_maxdd_pct", value=maxdd(bhr), detail="daily close-to-close"),
        dict(metric="SPY_buy_hold_strong_event_span_total_pct", value=float((bh_ev.iloc[-1] / bh_ev.iloc[0] - 1) * 100),
             detail=f"{span0.date()}..{span1.date()} sessions={len(bh_ev)}"),
        dict(metric="SPY_buy_hold_strong_event_span_maxdd_pct", value=maxdd(bh_ev.pct_change()), detail="daily close-to-close"),
        dict(metric="ALL_STRONG_mean_stock_return_0bp", value=float((strong.stock_ret.mean() - 1.0) * 1e4), detail="D+1 open to D+10 close"),
        dict(metric="ALL_STRONG_mean_spy_same_times_0bp", value=float((strong.spy_ret.mean() - 1.0) * 1e4), detail="SPY open(D+1) to close(D+10)"),
        dict(metric="ALL_STRONG_mean_excess_0bp", value=float(strong.ex.mean() * 1e4), detail="stock minus SPY same times"),
    ]
    pd.DataFrame(baseline_rows).to_csv(OUT / "stage2_pead_baseline.csv", index=False)

    ev_out = strong.copy()
    ev_out["ex_bp_0"] = ev_out.ex * 1e4
    ev_out["net_bp_2"] = ev_out.ex * 1e4 - 2
    ev_out["net_bp_5"] = ev_out.ex * 1e4 - 5
    ev_out["net_bp_10"] = ev_out.ex * 1e4 - 10
    ev_out["reaction_pct"] = ev_out.reaction * 100
    ev_out["date"] = ev_out.date.dt.date.astype(str)
    ev_out = ev_out[["date", "event_day", "symbol", "i", "reaction_pct", "stock_ret", "spy_ret",
                     "ex", "ex_bp_0", "net_bp_2", "net_bp_5", "net_bp_10", "vd", "vmed20",
                     "vol_ratio", "vclass", "vreason"]]
    ev_out.to_csv(OUT / "stage2_pead_events.csv", index=False)

    # ---- R14 reconciliation (read-only reference) -----------------------------------
    recon = {"counts": {"strong": len(strong), "pass": n_pass, "fail_valid": n_fail, "unknown": n_unk,
                        "eligible": n_pass + n_fail, "r14_placebo": n_fail + n_unk,
                        "counts_match_r14": bool(len(strong) == 7876 and n_pass == 7759 and n_fail + n_unk == 117)},
             "metrics": []}
    ref_path = R14 / "stage2_earnings_arms.csv"
    if ref_path.exists():
        ref = pd.read_csv(ref_path)
        for armname, refarm in (("ALL_STRONG", "A_ORIG"), ("VOL_PASS", "A_FILTER")):
            for cost in (2, 5, 10):
                mine = arms_df[(arms_df.arm == armname) & (arms_df.cost_bp == cost)].iloc[0]
                rr = ref[(ref.arm == refarm) & (ref.cost_bp == cost)]
                if len(rr):
                    rr = rr.iloc[0]
                    recon["metrics"].append(dict(arm=armname, ref_arm=refarm, cost_bp=cost,
                                                 my_mean_bp=float(mine.mean_bp), r14_mean_bp=float(rr.mean_bp),
                                                 diff=float(mine.mean_bp - rr.mean_bp),
                                                 my_events=int(mine.events), r14_events=int(rr.events),
                                                 exact=bool(int(mine.events) == int(rr.events) and abs(mine.mean_bp - rr.mean_bp) < 1e-6)))
        # placebo 117 = valid fails 51 + unknowns 66
        for cost in (2, 5, 10):
            mf = arms_df[(arms_df.arm == "VOL_FAIL_VALID") & (arms_df.cost_bp == cost)].iloc[0]
            mu = arms_df[(arms_df.arm == "VOL_UNKNOWN") & (arms_df.cost_bp == cost)].iloc[0]
            combo = (mf.mean_bp * mf.events + mu.mean_bp * mu.events) / (mf.events + mu.events)
            rr = ref[(ref.arm == "A_PLACEBO") & (ref.cost_bp == cost)]
            if len(rr):
                rr = rr.iloc[0]
                recon["metrics"].append(dict(arm="VOL_FAIL_VALID+VOL_UNKNOWN", ref_arm="A_PLACEBO", cost_bp=cost,
                                             my_mean_bp=float(combo), r14_mean_bp=float(rr.mean_bp),
                                             diff=float(combo - rr.mean_bp),
                                             my_events=int(mf.events + mu.events), r14_events=int(rr.events),
                                             exact=bool(abs(combo - rr.mean_bp) < 1e-6)))
    else:
        recon["note"] = "R14 reference CSV not found (read-only check skipped)"
    recon["mid_date"] = str(mid.date())
    (OUT / "stage2_r14_reconciliation.json").write_text(json.dumps(recon, indent=1), encoding="utf-8")

    # ---- summary -------------------------------------------------------------------
    summary = dict(
        counts=recon["counts"],
        volume_split=dict(pass_=n_pass, fail_valid=n_fail, unknown=n_unk,
                          unknown_reasons=unknown_reasons.to_dict("records"),
                          mean_vol_ratio_pass=float(strong[strong.vclass == "PASS"].vol_ratio.mean()),
                          median_vol_ratio_pass=float(strong[strong.vclass == "PASS"].vol_ratio.median()),
                          mean_vol_ratio_fail=float(strong[strong.vclass == "FAIL_VALID"].vol_ratio.mean()) if n_fail else None),
        mid_date=str(mid.date()),
        costs_bp=[2, 5, 10],
        arms=arms_df.to_dict("records"),
        incremental=inc_df.to_dict("records"),
        concentration=conc_df.to_dict("records"),
        robustness=rob_df.to_dict("records"),
        baseline=baseline_rows,
        r14_reconciliation=recon,
        notes=[
            "Retrospective only; no forward evidence and no tuning.",
            "Strong = reaction >= +2% at close(D), entry D+1 open, exit D+10 close, excess vs SPY open(D+1)->close(D+10).",
            "VOL_ELIGIBLE = 7,810 events where the 20-session volume history and reaction-day volume are complete.",
            "VOL_FAIL_VALID = 51 valid filter failures; VOL_UNKNOWN = 66 events with insufficient volume data.",
            "R14 merged all 117 non-passes (51+66) into A_PLACEBO; this batch separates them.",
            "Ten-sleeve portfolio: one 1/10 sleeve per session, equal weight across names in that sleeve.",
        ],
    )
    (OUT / "stage2_summary.json").write_text(json.dumps(summary, indent=1, default=str), encoding="utf-8")

    # ---- console -------------------------------------------------------------------
    pd.set_option("display.width", 220)
    print("R15 Stage 2 — PEAD reproduction / volume split")
    print("counts:", recon["counts"])
    print("unknown reasons:", unknown_reasons.to_dict("records"))
    print("\nR14 reconciliation:", "OK" if all(m.get("exact") for m in recon["metrics"]) else "MISMATCH")
    for m in recon["metrics"]:
        print(" ", m)
    print("\nFunnel:")
    print(funnel_df.to_string(index=False))
    print("\nArms (all costs):")
    print(arms_df.round(3).to_string(index=False))
    print("\nIncremental:")
    print(inc_df.round(3).to_string(index=False))
    print("\nConcentration:")
    print(conc_df.round(2).to_string(index=False))
    print("\nRobustness (5bp):")
    print(rob_df.round(2).to_string(index=False))
    print("\nBaseline:")
    for b in baseline_rows:
        print(" ", b)
    # compact verdicts per project rules
    print("\nHalves (5bp), all arms:")
    for a in ("ALL_STRONG", "VOL_ELIGIBLE", "VOL_PASS", "VOL_FAIL_VALID", "VOL_UNKNOWN"):
        row = arms_df[(arms_df.arm == a) & (arms_df.cost_bp == 5)].iloc[0]
        print(f"  {a:14s} n={int(row.events):4d} mean={row.mean_bp:8.3f} win={row.win_pct:5.2f}% "
              f"PF={row.pf:5.3f} H1={row.first_bp:8.3f} H2={row.second_bp:8.3f} "
              f"HAC10={row.hac10:6.3f} eqdate={row.eqdate_bp:8.3f} portDD={row.port_dd:7.2f}%")


if __name__ == "__main__":
    main()
