"""Task 1 residual checks on the earnings/stocks clones."""
import subprocess, csv, io
import pandas as pd

D = r"C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe"
ERN = "C:/USA Trading/data/dolt/earnings"
STK = "C:/USA Trading/data/dolt/stocks"
OUT = "C:/USA Trading/backtests/local_ai_dolt_20261220/"


def q(sql, cwd=ERN, t=240):
    r = subprocess.run([D, "sql", "-r", "csv", "-q", sql], capture_output=True, text=True, cwd=cwd, timeout=t)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-300:])
    return pd.read_csv(io.StringIO(r.stdout))


print("both sales+opinc non-null:", q("select count(*) n from income_statement where sales is not null and income_after_depreciation_and_amortization is not null").iloc[0, 0])
print("both cfo+capex non-null:", q("select count(*) n from cash_flow_statement where net_cash_from_operating_activities is not null and property_and_equipment is not null").iloc[0, 0])
print("symbols where cash_flow net_income all null:", q("select count(*) n from (select act_symbol from cash_flow_statement group by act_symbol having sum(net_income is not null)=0) t").iloc[0, 0])
# delisted coverage: earnings symbols vs stocks.symbol.last_seen
sym = pd.read_csv(OUT + "universe_symbol.csv").drop_duplicates("act_symbol").set_index("act_symbol")
cal = pd.read_csv(OUT + "universe_cal.csv")
csyms = sorted(set(cal.act_symbol))
sub = sym.reindex(csyms)
print("earnings_cal symbols:", len(csyms), "| found in stocks.symbol:", int(sub.last_seen.notna().sum()))
ls = pd.to_datetime(sub.last_seen)
print("last_seen < 2024:", int((ls < "2024-01-01").sum()), "| < 2026:", int((ls < "2026-01-01").sum()))

# duplicate statement rows: same symbol+period+date vs fiscal-year duplicates
dup = q("select act_symbol, period, date, count(*) c from income_statement group by act_symbol, period, date having count(*)>1 limit 5")
print("exact dup (symbol,period,date) sample:", dup.to_dict("records")[:3])
# how many symbols have >1 distinct 'date' within same period end? approximate: Year rows count per symbol > quarters/4? skip
# filing-like columns
cc = q("select table_name, column_name from information_schema.columns where table_schema='earnings'")
print("total columns in earnings schema:", len(cc))
