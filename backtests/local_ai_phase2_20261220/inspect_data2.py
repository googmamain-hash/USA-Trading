import pandas as pd
D = r"C:\USA Trading\data"
d = pd.read_parquet(D + r"\underlying_daily_long.parquet")
d['date'] = pd.to_datetime(d['date'])
print("rows", len(d), "symbols", d.symbol.nunique())
syms = sorted(d.symbol.unique())
print(syms)
print("date range", d.date.min(), d.date.max())
# earnings coverage
e1 = pd.read_parquet(D + r"\earnings_dates.parquet")
e1['ts'] = pd.to_datetime(e1.datetime, utc=True, format='mixed')
print("earnings_dates rows", len(e1), "symbols", e1.symbol.nunique())
print(e1.groupby('symbol').ts.agg(['min','max','count']))
e2 = pd.read_parquet(D + r"\earnings_sp500.parquet")
e2['ts'] = pd.to_datetime(e2.datetime, utc=True, format='mixed')
print("earnings_sp500 rows", len(e2), "symbols", e2.symbol.nunique())
for s in ['AAPL','AMD','AVGO','MSFT','MU','TSLA','GOOGL','META','AMZN','NVDA']:
    sub = e2[e2.symbol == s]
    print(s, len(sub), sub.ts.min(), sub.ts.max())
