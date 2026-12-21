import pandas as pd, numpy as np
DATA = r"C:\USA Trading\data"
a = pd.read_parquet(DATA + r"\lse\SPY_1m.parquet", columns=["time", "open"])
t = a["time"].dt.tz_convert("America/New_York").dt.tz_localize(None)
m = t.dt.hour * 60 + t.dt.minute
day = t.dt.normalize()
g = pd.DataFrame({"day": day, "m": m})
last = g.groupby("day").m.max()
first = g.groupby("day").m.min()
print("last-bar minute distribution (top):")
print(last.value_counts().head(15))
print("first-bar distribution:")
print(first.value_counts().head(10))
halfdays = "2017-07-03 2017-11-24 2018-07-03 2018-11-23 2018-12-24 2019-07-03 2019-11-29 2019-12-24 2020-11-27 2020-12-24 2021-11-26 2022-11-25 2023-07-03 2023-11-24 2024-07-03 2024-11-29 2024-12-24 2025-07-03 2025-11-28 2025-12-24 2026-11-27".split()
for h in halfdays:
    d = pd.Timestamp(h)
    sub = g[g.day == d]
    print(h, "bars", len(sub), "first", sub.m.min() if len(sub) else None, "last", sub.m.max() if len(sub) else None,
          "has575", (sub.m == 575).any() if len(sub) else None, "has955", (sub.m == 955).any() if len(sub) else None)
# sessions with 15:55 bar
has955 = g[g.m == 955].day.unique()
has575 = g[g.m == 575].day.unique()
print("days with 09:35 bar", len(has575), "days with 15:55 bar", len(has955))
# 2020-03-09 / 03-16
for h in ["2020-03-09", "2020-03-16"]:
    sub = g[g.day == pd.Timestamp(h)]
    print(h, "bars", len(sub), "first", sub.m.min(), "last", sub.m.max(), "has575", (sub.m==575).any(), "has955", (sub.m==955).any())
