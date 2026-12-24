#!/usr/bin/env python3
"""Stage 3 — build a newly dated LOCAL input snapshot for the forward shadow evaluator.

Read-only on C:/USA Trading/data; writes only into R15/shadow_input_2026-12-18/.
Snapshot = stocks from data/sp500_daily.parquet (2026-09-01..2026-12-21) + SPY from
data/underlying_daily_long.parquet (through 2026-12-18) + earnings_sp500 events with
ET date 2026-11-25..2026-12-21 (new dates after R14's 2026-11-30 event cutoff).

The snapshot deliberately retains stock rows dated 2026-12-21 while as_of=2026-12-18,
so the evaluator's look-ahead filter is exercised on real data: 2026-12-21 is the next
session after D=2026-12-18 and must NOT be used to fill an entry at as_of 2026-12-18.
No network, no broker, no state changes outside this folder.

Run:  python stage3_prepare_input.py
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

DATA = Path("C:/USA Trading/data")
OUT = Path(__file__).resolve().parent / "shadow_input_2026-12-18"
AS_OF = "2026-12-18"
FORWARD_START = "2026-12-18"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    st = pd.read_parquet(DATA / "sp500_daily.parquet",
                         columns=["symbol", "date", "open", "close", "volume"],
                         filters=[("date", ">=", "2026-09-01")])
    st["date"] = pd.to_datetime(st["date"]).dt.strftime("%Y-%m-%d")
    st = st[st.symbol != "SPY"]
    spy = pd.read_parquet(DATA / "underlying_daily_long.parquet",
                          columns=["symbol", "date", "open", "close", "volume"])
    spy = spy[(spy.symbol == "SPY") & (spy.date >= "2026-09-01")].copy()
    spy["date"] = pd.to_datetime(spy["date"]).dt.strftime("%Y-%m-%d")
    bars = pd.concat([st, spy], ignore_index=True)
    bars = bars[["symbol", "date", "open", "close", "volume"]]
    bars = bars.sort_values(["date", "symbol"]).reset_index(drop=True)
    bars.to_csv(OUT / "bars.csv", index=False)

    e = pd.read_parquet(DATA / "earnings_sp500.parquet")
    tt = pd.to_datetime(e["datetime"], utc=True).dt.tz_convert("America/New_York")
    keep = (tt.dt.strftime("%Y-%m-%d") >= "2026-11-25") & (tt.dt.strftime("%Y-%m-%d") <= "2026-12-21")
    ev = e.loc[keep, ["symbol", "datetime"]].sort_values(["datetime", "symbol"]).reset_index(drop=True)
    ev.to_csv(OUT / "events.csv", index=False)

    manifest = dict(
        as_of=AS_OF, forward_start=FORWARD_START,
        bars="bars.csv", events="events.csv",
        source="local snapshot: data/sp500_daily.parquet + data/underlying_daily_long.parquet(SPY) + data/earnings_sp500.parquet",
        prepared="2026-12-22", mode="forward shadow input snapshot; read-only source",
        notes=[
            "bars include stock rows dated 2026-12-21 although as_of=2026-12-18; those rows must be ignored as future",
            "SPY local daily ends 2026-12-18",
            "events are ET releases dated 2026-11-25..2026-12-21 (new dates after R14's 2026-11-30 cutoff)",
            "forward_start=2026-12-18: events with reaction session D before 2026-12-18 are historical and not traded",
            "not scheduled or deployed; paper shadow only",
        ],
        row_counts=dict(bars=len(bars), spy_rows=int((bars.symbol == "SPY").sum()),
                        rows_after_asof=int((bars.date > AS_OF).sum()),
                        events=len(ev),
                        events_after_asof=int((tt.dt.strftime("%Y-%m-%d") > AS_OF)[keep].sum())))
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()
