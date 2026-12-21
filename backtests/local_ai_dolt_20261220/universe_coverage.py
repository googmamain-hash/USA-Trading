"""Task 3 universe coverage: overlap of options / ohlcv / earnings calendar / statements."""
import subprocess, csv, io, pandas as pd
D = r"C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe"
OPT = "C:/USA Trading/data/dolt/options"
STK = "C:/USA Trading/data/dolt/stocks"
ERN = "C:/USA Trading/data/dolt/earnings"
OUT = "C:/USA Trading/backtests/local_ai_dolt_20261220/"


def q(sql, cwd, t=300):
    r = subprocess.run([D, "sql", "-r", "csv", "-q", sql], capture_output=True, text=True, cwd=cwd, timeout=t)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-400:])
    return pd.read_csv(io.StringIO(r.stdout))


opt = q("select year(date) y, act_symbol, count(*) n from option_chain group by y, act_symbol", OPT)
ohl = q("select year(date) y, act_symbol, count(*) n from ohlcv group by y, act_symbol", STK)
cal = q("select year(date) y, act_symbol, count(*) n from earnings_calendar group by y, act_symbol", ERN)
inc = q("select year(date) y, act_symbol, count(*) n from income_statement group by y, act_symbol", ERN)
ehist = q("select year(period_end_date) y, act_symbol, count(*) n from eps_history group by y, act_symbol", ERN)
sym = q("select act_symbol, is_etf, listing_exchange from symbol", STK)
for d, name in [(opt, "opt"), (ohl, "ohl"), (cal, "cal"), (inc, "inc"), (ehist, "ehist")]:
    d.to_csv(OUT + f"universe_{name}.csv", index=False)
sym.to_csv(OUT + "universe_symbol.csv", index=False)

opt_syms = set(opt.act_symbol)
opt_syms &= set(d.act_symbol for d in [opt]) if False else opt_syms
has = dict(
    opt=len(opt_syms),
    ohl=len(opt_syms.intersection(set(ohl.act_symbol))),
    cal=len(opt_syms.intersection(set(cal.act_symbol))),
    inc=len(opt_syms.intersection(set(inc.act_symbol))),
    ehist=len(opt_syms.intersection(set(ehist.act_symbol))),
)
print("option symbols:", has)
full = opt_syms.intersection(set(ohl.act_symbol)).intersection(set(cal.act_symbol)).intersection(set(inc.act_symbol))
print("overlap ALL FOUR:", len(full))

roll = q("select act_symbol, count(*) c from income_statement where period='Quarter' group by act_symbol", ERN)
roll.to_csv(OUT + "universe_inc_qtr_counts.csv", index=False)
r2 = dict(zip(roll.act_symbol, roll.c))
for k in (4, 8, 12, 20, 40):
    print(f"ALL FOUR with >={k} quarters:", sum(1 for s in full if r2.get(s, 0) >= k))
ets = dict(zip(sym.act_symbol, sym.is_etf))
print("of ALL FOUR: etfs:", sum(1 for s in full if ets.get(s, 0) == 1),
      "| stocks:", sum(1 for s in full if ets.get(s, 0) == 0))

# per-year coverage
yrs = sorted(set(opt.y))
rows = []
for y in yrs:
    o = set(opt[opt.y == y].act_symbol)
    h = set(ohl[ohl.y == y].act_symbol)
    c = set(cal[cal.y == y].act_symbol)
    i = set(inc[inc.y == y].act_symbol)
    e = set(ehist[ehist.y == y].act_symbol)
    rows.append(dict(year=y, opt=len(o),
                     opt_ohl=len(o.intersection(h)),
                     opt_cal=len(o.intersection(c)),
                     opt_inc=len(o.intersection(i)),
                     opt_ehist=len(o.intersection(e)),
                     all4_year=len(o.intersection(h).intersection(c).intersection(i)),
                     core4_anyyear=len(o.intersection(full))))
df = pd.DataFrame(rows)
print(df.to_string(index=False))
df.to_csv(OUT + "universe_by_year.csv", index=False)
