"""Task 3 core universe inventory CSV: per-symbol coverage across the four data lanes."""
import pandas as pd

OUT = "C:/USA Trading/backtests/local_ai_dolt_20261220/"
opt = pd.read_csv(OUT + "universe_opt.csv")
ohl = pd.read_csv(OUT + "universe_ohl.csv")
cal = pd.read_csv(OUT + "universe_cal.csv")
inc = pd.read_csv(OUT + "universe_inc.csv")
ehist = pd.read_csv(OUT + "universe_ehist.csv")
sym = pd.read_csv(OUT + "universe_symbol.csv")
roll = pd.read_csv(OUT + "universe_inc_qtr_counts.csv")

core = sorted(set(opt.act_symbol) & set(ohl.act_symbol) & set(cal.act_symbol) & set(inc.act_symbol))


def agg(df, prefix):
    g = df[df.act_symbol.isin(core) & df.y.notna()].groupby("act_symbol")
    return pd.DataFrame({
        f"{prefix}_years": g.y.nunique(),
        f"{prefix}_first": g.y.min(),
        f"{prefix}_last": g.y.max(),
        f"{prefix}_rows": g.n.sum(),
    })


out = pd.DataFrame(index=pd.Index(core, name="act_symbol"))
out = out.join(agg(opt, "opt")).join(agg(ohl, "ohlcv")).join(agg(cal, "cal")).join(agg(inc, "inc")).join(agg(ehist, "ehist"))
out = out.join(roll.set_index("act_symbol").rename(columns={"c": "inc_quarters"}))
out = out.join(sym.set_index("act_symbol")[["is_etf", "listing_exchange"]])
out = out.reset_index()
out.to_csv(OUT + "universe_core_inventory.csv", index=False)
print("core symbols:", len(out))
print(out.describe().T.to_string())
print("etfs:", int(out.is_etf.fillna(0).sum()))
print("with >=8 quarters:", int((out.inc_quarters >= 8).sum()),
      "| >=20:", int((out.inc_quarters >= 20).sum()),
      "| >=40:", int((out.inc_quarters >= 40).sum()))
print("first option year distribution:", out.opt_first.value_counts().sort_index().to_dict())
print("last option year distribution:", out.opt_last.value_counts().sort_index().to_dict())
