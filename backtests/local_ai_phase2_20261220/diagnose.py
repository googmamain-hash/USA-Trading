"""Diagnostic only: compare my independently computed panel against the
archived study ledger (paths.csv) column by column, to locate any difference.
The reported verification numbers come from verify6.py / verify7.py, not from
this comparison.
"""
import numpy as np
import pandas as pd

BASE = r"C:\USA Trading\backtests\local_ai_phase2_20261220"
mine = pd.read_csv(BASE + "\\my_panel.csv", parse_dates=["date"]).set_index(["date", "symbol"])
theirs = pd.read_csv(BASE + "\\original_ledgers\\paths.csv", parse_dates=["date"]).set_index(
    ["date", "symbol"])
print("mine rows", len(mine), "theirs rows", len(theirs))
print("index equal:", mine.index.equals(theirs.index))
collide = set(mine.columns) & set(theirs.columns)
j = mine.join(theirs, lsuffix="_m", rsuffix="_t", how="inner")
print("joined", len(j), "colliding", sorted(collide))

def col(name, side):
    return name + ("_" + side if name in collide else "")

pairs = [("high", "high"), ("low", "low"), ("earn_study_sp500", "earn"),
         ("act", "volume"), ("shock", "shock"), ("hv", "hv"), ("band", "band"),
         ("rv", "rv"), ("earn_lit_sp500", "earn")]
for mc, tc in pairs:
    a, b = j[col(mc, "m")], j[col(tc, "t")]
    if a.dtype == bool or b.dtype == bool:
        d = a.astype(bool) != b.astype(bool)
    else:
        d = ~np.isclose(a.astype(float), b.astype(float), rtol=1e-9, atol=1e-9,
                        equal_nan=True)
    print(f"mine.{mc} vs theirs.{tc}: differing rows = {int(d.sum())}")
    if d.sum():
        print(j.loc[d, [col(mc, "m"), col(tc, "t")]].head(8))
