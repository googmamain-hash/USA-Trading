import pandas as pd, pyarrow.parquet as pq
D = r"C:\USA Trading\data"
for f in ["earnings_dates.parquet", "earnings_sp500.parquet", "underlying_daily_long.parquet", "spx_vix_daily.parquet"]:
    print("==", f)
    print(pq.read_schema(D + "\\" + f))
e1 = pd.read_parquet(D + r"\earnings_dates.parquet")
print(e1.head(10)); print(e1.dtypes); print("rows", len(e1))
e2 = pd.read_parquet(D + r"\earnings_sp500.parquet")
print(e2.head(5)); print(e2.dtypes); print("rows", len(e2))
for f in ["QQQ_1m", "SPY_1m", "AAPL_1m"]:
    p = D + r"\lse" + "\\" + f + ".parquet"
    print("==", f, pq.read_schema(p))
a = pd.read_parquet(D + r"\lse\QQQ_1m.parquet")
print(a.head(3)); print(a.tail(3)); print(len(a), a.time.min(), a.time.max())
