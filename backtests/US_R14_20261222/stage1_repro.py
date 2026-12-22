"""Stage 1 — independent reproduction of TimingReview (PEAD strong + LAST30 revised timing).

Reads only local data; writes new CSVs under this folder. Does not import or copy Codex code.
Run:  venv python stage1_repro.py
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path("C:/USA Trading/data")
OUT = Path(__file__).resolve().parent
REF = Path("C:/Users/HOME/Documents/Codex/2026-12-21/new-chat-3/TimingReview")


def read(name: str) -> pd.DataFrame:
    return pd.read_parquet(ROOT / f"{name}.parquet")


def nw_t(x: pd.Series, lag: int = 10) -> float:
    z = (x - x.mean()).to_numpy(float)
    if len(z) < 2 or not np.isfinite(z).all():
        return float("nan")
    v = z @ z
    for j in range(1, lag + 1):
        v += 2 * (1 - j / (lag + 1)) * (z[j:] @ z[:-j])
    return float(x.sum() / np.sqrt(v)) if v > 0 else float("nan")


def perf_row(name, cost, r: pd.Series, trades):
    """Same statistics as the review's report(): active-day mean, halves split on full index, PF, DD."""
    active = r.dropna()
    eq = np.r_[1.0, (1 + r.fillna(0)).cumprod().to_numpy()]
    halves = np.array_split(np.arange(len(r)), 2)
    avg = lambda a: a.mean() * 1e4  # noqa: E731
    neg = active[active < 0]
    return dict(test=name, cost_bp=cost, trades=int(trades), active_days=int(len(active)),
                mean_bp=avg(active), first_bp=avg(r.iloc[halves[0]]), second_bp=avg(r.iloc[halves[1]]),
                win_pct=100 * (active > 0).mean(),
                profit_factor=active[active > 0].sum() / -neg.sum() if len(neg) and neg.sum() < 0 else np.nan,
                max_drawdown_pct=100 * (eq / np.maximum.accumulate(eq) - 1).min())


def main():
    spy = read("underlying_daily_long").query("symbol == 'SPY'").set_index("date").sort_index()
    spy.index = pd.DatetimeIndex(pd.to_datetime(spy.index))
    assert spy.index.is_unique
    cal = spy.index

    # ---------------- PEAD ----------------
    d = pd.read_parquet(ROOT / "sp500_daily.parquet", columns=["symbol", "date", "open", "close"],
                        filters=[("date", ">=", "2015-01-01")])
    d["date"] = pd.to_datetime(d["date"])
    op = d.pivot(index="date", columns="symbol", values="open").reindex(cal)
    cl = d.pivot(index="date", columns="symbol", values="close").reindex(cal)
    e = read("earnings_sp500")
    tt = pd.to_datetime(e["datetime"], utc=True).dt.tz_convert("America/New_York")
    day = tt.dt.tz_localize(None).dt.normalize()
    hour = tt.dt.hour.to_numpy()
    rows = []
    maxday = pd.Timestamp("2026-11-30")
    days_str = day.dt.strftime("%Y-%m-%d").to_numpy()
    for s, dts, h in zip(e["symbol"].to_numpy(), day.to_numpy(), hour):
        if s not in cl.columns or not ("2015-01-01" <= str(dts)[:10] <= "2026-11-30"):
            continue
        i = int(cal.searchsorted(pd.Timestamp(dts), side="right" if h >= 16 else "left"))
        if i < 1 or i + 10 >= len(cal):
            continue
        px = cl[s].iloc[i - 1:i + 11].to_numpy(float)      # close D-1 .. close D+10
        entry = op[s].iloc[i + 1]
        if not (np.isfinite(px).all() and (px > 0).all() and np.isfinite(entry) and entry > 0):
            continue
        react = px[1] / px[0] - 1
        if react <= 0:
            continue
        stock = px[-1] / entry                              # D+1 open -> D+10 close
        sc = px[-1] / px[1] - spy.close.iloc[i + 10] / spy.close.iloc[i]      # D close -> D+10 close
        ex = stock - spy.close.iloc[i + 10] / spy.open.iloc[i + 1]            # same-times SPY
        mm = stock - spy.close.iloc[i + 10] / spy.close.iloc[i]              # old mismatched SPY window
        rows.append((cal[i], s, react, sc, ex, mm, i))
    ev = pd.DataFrame(rows, columns=["date", "symbol", "reaction", "same_close", "next_open", "mismatched", "i"])
    ev = ev.drop_duplicates(["date", "symbol"]).reset_index(drop=True)

    summ = []
    for title, sub in (("positive", ev), ("strong", ev[ev.reaction >= 0.02]), ("mild", ev[ev.reaction < 0.02])):
        mid = sub.date.sort_values().iloc[len(sub) // 2]
        for cost in (2, 5, 10):
            z = sub.next_open - cost / 1e4
            bydate = sub.assign(z=z).groupby("date")["z"].mean()
            q = bydate.reindex(cal[cal <= sub.date.max()], fill_value=0.0)
            first = z[sub.date <= mid]
            second = z[sub.date > mid]
            neg = z[z < 0]
            summ.append(dict(test=title, cost_bp=cost, events=len(sub), dates=bydate.size,
                             close_bp=(sub.same_close.mean() * 1e4 - cost),
                             old_unmatched_bp=(sub.mismatched.mean() * 1e4 - cost),
                             next_open_bp=z.mean() * 1e4,
                             first_bp=first.mean() * 1e4, second_bp=second.mean() * 1e4,
                             win_pct=100 * (z > 0).mean(),
                             profit_factor=z[z > 0].sum() / -neg.sum() if neg.sum() < 0 else np.nan,
                             equal_date_bp=bydate.mean() * 1e4,
                             hac10_date=nw_t(q)))
    earn = pd.DataFrame(summ).round(3)
    earn.to_csv(OUT / "stage1_earnings.csv", index=False)

    # 10-sleeve long-only daily simulation (strong events)
    strong = ev[ev.reaction >= 0.02]
    port_rows = []
    for cost in (2, 5, 10):
        curves = []
        for k in range(10):
            equity = pd.Series(1.0, index=cal)
            for day, g in strong.groupby("date"):
                i = cal.get_loc(day)
                if i % 10 != k:
                    continue
                names = g.symbol.tolist()
                nav = cl.iloc[i + 1:i + 11][names].div(op.iloc[i + 1][names]).mean(axis=1).to_numpy(float, copy=True)
                nav[-1] -= cost / 1e4
                equity.iloc[i + 1:i + 11] = nav / np.r_[1.0, nav[:-1]]
            curves.append(equity.cumprod())
        total = pd.concat(curves, axis=1).mean(axis=1)
        r = total.pct_change().where(total.pct_change() != 0)
        port_rows.append(perf_row("PEAD strong long only daily", cost, r, len(strong)))
    # SPY close-to-close over PEAD span
    port_rows.append(perf_row("SPY close to close over PEAD span", 0, spy.close.pct_change(), 1))

    # ---------------- LAST30 ----------------
    panel = read("last30_12names")
    symbols = sorted(panel.symbol.unique())
    start, end = pd.to_datetime(panel.date.min()), pd.to_datetime(panel.date.max())
    days = cal[(cal >= start) & (cal <= end)]
    blocks = {}
    dup_counts = {}
    for s in symbols:
        a = pd.read_parquet(ROOT / "lse" / f"{s}_1m.parquet", columns=["time", "open", "close"])
        t = a.time.dt.tz_convert("America/New_York")
        m = t.dt.hour * 60 + t.dt.minute
        keep = m.isin([570, 924, 954, 957]) & (t.dt.second == 0)
        a = a.loc[keep].copy()
        a["day"] = t[keep].dt.tz_localize(None).dt.normalize()
        a["minute"] = m[keep].to_numpy()
        dup_counts[s] = int(a.duplicated(["day", "minute"]).sum())
        p = a.drop_duplicates(["day", "minute"], keep=False).set_index(["day", "minute"]).unstack().reindex(cal)
        blk = pd.DataFrame(dict(lo=p["close", 924], hi=p["close", 954], entry=p["open", 957],
                                exit=p["open", 570].shift(-1))).reindex(days)
        blocks[s] = blk
    tbl = pd.concat(blocks, axis=1)
    valid = tbl.gt(0).all(axis=1) & np.isfinite(tbl).all(axis=1)
    get = lambda k: tbl.xs(k, level=1, axis=1)[valid]  # noqa: E731
    signal = get("hi") < get("lo")
    gross = get("exit") / get("entry") - 1
    base = gross.where(signal).mean(axis=1)
    ctrl = gross.mean(axis=1).where(base.notna())
    diff = (base - ctrl).dropna()

    over = pd.DataFrame(dict(raw_basket=base, all_names=ctrl, count=signal.sum(axis=1)))
    over.to_csv(OUT / "stage1_overnights.csv")
    b = pd.DataFrame({"count": signal.sum(axis=1)}).join(
        pd.DataFrame({"net_bp": base * 1e4 - 5, "paired_bp": (base - ctrl) * 1e4})).dropna()
    br = b.groupby("count").agg(nights=("net_bp", "size"), avg_net_bp=("net_bp", "mean"),
                                worst_net_bp=("net_bp", "min"), vs_all_bp=("paired_bp", "mean")).round(3)
    br.to_csv(OUT / "stage1_breadth.csv")

    for cost in (2, 5, 10):
        port_rows.append(perf_row("LAST30 delayed", cost, base - cost / 1e4, int(signal.sum().sum())))
        port_rows.append(perf_row("All names on active nights", cost, ctrl - cost / 1e4,
                                  int(ctrl.count() * len(symbols))))
        port_rows.append(perf_row("Opposite names common nights", cost,
                                  gross.where(~signal).mean(axis=1).where(base.notna()) - cost / 1e4,
                                  int((~signal[base.notna()]).sum().sum())))
    port_rows.append(perf_row("SPY close to close over LAST30 span", 0,
                              spy.close.pct_change().shift(-1).loc[days], 1))
    port = pd.DataFrame(port_rows).round(3)
    port.to_csv(OUT / "stage1_portfolio.csv", index=False)

    key = dict(pead=dict(events=len(ev), strong=int((ev.reaction >= 0.02).sum()),
                         mild=int((ev.reaction < 0.02).sum()),
                         dates=int(ev.date.nunique()),
                         strong_dates=int(strong.date.nunique()),
                         first_event=str(ev.date.min().date()), last_event=str(ev.date.max().date()),
                         missing_price_dropped=None),
               last30=dict(sessions=len(days), valid_days=int(valid.sum()),
                           invalid_days=int((~valid).sum()),
                           signals=int(signal.sum().sum()), active_nights=int(base.notna().sum()),
                           nights=int(len(base)), per_name_trades=int((~signal[base.notna()]).sum().sum() + signal.sum().sum()),
                           first=str(days.min().date()), last=str(days.max().date()),
                           paired_bp=float(diff.mean() * 1e4), paired_hac10=nw_t(diff),
                           worst_day=str(base.idxmin().date()), worst_bp=float(base.min() * 1e4),
                           duplicates_dropped=dup_counts),
               metrics=dict(earn=earn.to_dict("records"), port=port.to_dict("records")))
    (OUT / "stage1_key.json").write_text(json.dumps(key, indent=1, default=str))
    print("PEAD events", len(ev), "strong", key["pead"]["strong"], "mild", key["pead"]["mild"])
    print(earn.to_string(index=False))
    print("\nLAST30 sessions", len(days), "valid", int(valid.sum()), "signals", int(signal.sum().sum()),
          "active nights", int(base.notna().sum()))
    print("paired edge bp", round(diff.mean() * 1e4, 3), "HAC10 t", round(nw_t(diff), 3),
          "worst day", base.idxmin().date(), round(base.min() * 1e4, 1))
    print(port.to_string(index=False))
    print("dups dropped per symbol:", sum(dup_counts.values()))


if __name__ == "__main__":
    main()
