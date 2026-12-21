"""Independent verification of the four priority options proposals (signals/evidence only
-- none can be P&L-tested without synchronized quotes Q). Local research, no network.
Conventions frozen in docs/LOCAL_AI_PROPOSALS.md: D=underlying_daily_long, V=spx_vix x vix3m,
Ten=10 growth names, A split 2015-20/2021-Dec16-2026 (H1 = date<2021), next move in bp =
10000*(SPY close/open - 1) next session, short net = -signed move - 2bp.
"""
from pathlib import Path
import pandas as pd, numpy as np

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent

def rd(n, **kw):
    return pd.read_parquet(ROOT / "data" / (n + ".parquet"), **kw)

d = rd("underlying_daily_long")
c = d.pivot(index="date", columns="symbol", values="close").sort_index()
o = d.query("symbol=='SPY'").set_index("date").open.sort_index()
spy = d.query("symbol=='SPY'").set_index("date").close.sort_index()
c.index = pd.to_datetime(c.index); o.index = pd.to_datetime(o.index); spy.index = pd.to_datetime(spy.index)
TEN = ["AAPL","AMD","AMZN","AVGO","GOOGL","META","MSFT","MU","NVDA","TSLA"]
x = c[TEN].pct_change(fill_method=None)
r = c.pct_change(fill_method=None)

# mean of 45 pairwise correlations, trailing 20 sessions
corr = x.rolling(20).corr()
a = corr.groupby(level=0).sum().sum(axis=1).sub(10) / 90.0     # = mean of 45 pairs

v = rd("spx_vix_daily").merge(rd("vix3m_daily"), on="date").set_index("date")
v.index = pd.to_datetime(v.index)
q = (v.vix / v.vix3m).reindex(c.index)

b_up = (x > 0).sum(axis=1)                       # names up that session
u = r.SPY < 0
y = ((c.SPY / o - 1) * 10000).shift(-1)          # next session close/open bp
ok = x.rolling(20).count().min(axis=1).eq(20) & q.notna() & y.notna()
h1 = pd.Series(c.index < "2021-01-01", index=c.index)

def cell(mask, z):
    w = y[ok & z & mask & (h1 == h1.shift(-1))]
    return len(w), w.abs().mean(), (-w - 2).mean()

lines = []
def P(s=""):
    print(s); lines.append(str(s))

P("=== A) correlation shock convexity (#2) + VIX/VIX3M inversion (#3): move-size evidence ===")
P(f"eligible days: H1 {int((ok&h1).sum())}  H2 {int((ok&~h1).sum())}")
P("state | H1 n/abs bp/net short bp | H2 n/abs bp/net short bp | pooled short t")
states = {"all": pd.Series(True, index=c.index), "inverted>=1.00": q >= 1, "steep<=0.85": q <= .85,
          "SPY down": u, "highCorr>=0.60": a >= .60, "lowCorr<=0.20": a <= .20}
rows = {}
for name, k in states.items():
    r1, r2 = cell(k, h1), cell(k, ~h1)
    allw = y[ok & k & (h1 == h1.shift(-1))]
    t = (-allw - 2).mean() / (-allw - 2).std() * np.sqrt(len(allw)) if len(allw) > 2 else np.nan
    rows[name] = (r1, r2, t)
    P(f"{name:16s} | {r1[0]:5d} / {r1[1]:6.2f} / {r1[2]:6.2f} | {r2[0]:5d} / {r2[1]:6.2f} / {r2[2]:6.2f} | {t:+.2f}")

P("")
P("P(|move|>=100bp) by state (high-state vs baseline):")
for name, k in states.items():
    w = y[ok & k & (h1 == h1.shift(-1))]
    P(f"  {name:16s} H1 {100*(w[h1.reindex(w.index)].abs()>=100).mean():5.1f}%  "
      f"H2 {100*(w[~h1.reindex(w.index)].abs()>=100).mean():5.1f}%  median abs {w.abs().median():6.1f}")

P("")
P("=== incremental information of correlation vs VIX (Codex: test before spending on #2) ===")
P("high-corr days split by PRIOR VIX band, mean abs next move bp (H1/H2):")
band = pd.cut(v.vix.reindex(c.index), [0, 15, 25, 100], labels=["VIX<15", "15-25", ">25"])
for lab in ["VIX<15", "15-25", ">25"]:
    k = (a >= .60) & (band == lab)
    r1, r2 = cell(k, h1), cell(k, ~h1)
    kb = (band == lab)
    b1, b2 = cell(kb, h1), cell(kb, ~h1)
    P(f"  {lab:8s} highcorr H1 n={r1[0]:4d} abs={r1[1]:6.2f} | H2 n={r2[0]:4d} abs={r2[1]:6.2f} "
      f"|| all-days H1 abs={b1[1]:6.2f} | H2 abs={b2[1]:6.2f}")

P("")
P("=== B) pre-earnings (#4): availability of required 15:40 C/P bars (from research.py audit) ===")
P("see rerun.txt lines: event False 0/115, True 0/65  (0 events have any identical strike C&P bar)")

P("")
P("=== C) delta-hedged stock options (#6): signal census on A ===")
med = c[TEN].rolling(20).median() if False else None
dd = rd("sp500_daily", columns=["symbol", "date", "close", "volume"],
        filters=[("date", ">=", "2014-11-01"), ("date", "<=", "2026-12-16")])
dd.date = pd.to_datetime(dd.date)
cc = dd.pivot(index="date", columns="symbol", values="close").reindex(c.index)
vv = dd.pivot(index="date", columns="symbol", values="volume").reindex(c.index)
rr = cc[TEN].pct_change(fill_method=None)
rel_vol = vv[TEN] / vv[TEN].shift().rolling(20).median()
rrspy = r.SPY
dev = rr.sub(rrspy, axis=0).abs()   # NOTE: df - series aligns on COLUMNS (all-NaN); must use axis=0
elig = c[TEN].ge(10) & rel_vol.ge(1.5)
sig = (dev >= 0.04) & elig
low = (dev <= 0.01) & elig
n_h1, n_h2 = int(sig[h1].sum().sum()), int(sig[~h1].sum().sum())
P(f"|r_stock - r_SPY| >= 4% with vol >= 1.5x20d-median: H1 {n_h1} name-days, H2 {n_h2} name-days "
  f"(total {int(sig.sum().sum())} of {int(elig.sum().sum())} eligible)")
l_h1, l_h2 = int(low[h1].sum().sum()), int(low[~h1].sum().sum())
P(f"low tail <= 1% (same activity filter): H1 {l_h1}, H2 {l_h2}")
per_year = sig.sum(axis=1).groupby(sig.index.year).sum()
P("per-year qualifying name-days: " + str(per_year.to_dict()))

(OUT / "verify_signals.txt").write_text("\n".join(lines), encoding="utf-8")
print("\nwrote", OUT / "verify_signals.txt")
