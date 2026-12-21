#!/usr/bin/env python3
"""SPXW 0DTE tape: same-day expiry bars for the most recent trading sessions.

Usage:
    python data/collect_spxw_0dte.py --days 20 --strikes 9 --step 10

Output: data/spxw_0dte_tape.parquet + data/spxw_0dte_summary.json
All reads. Discards every interpolated bar.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp_client import RobinhoodMCP  # noqa: E402

DATA = Path(__file__).resolve().parent
CHAIN_ID = "7a7fa2b1-b65e-4c75-a0b3-7f62749bee0a"  # SPXW daily PM-settled


def fetch_hist(c: RobinhoodMCP, args: dict, attempts: int = 3):
    for i in range(attempts):
        try:
            return c.call("get_option_historicals", args)["data"]["results"]
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(1 + i)


def main(days: int, n_strikes: int, step: int) -> None:
    c = RobinhoodMCP()
    daily = pd.read_parquet(DATA / "underlying_daily.parquet")
    spx = daily[daily.symbol == "SPX"].set_index("date")["close"].sort_index()
    sessions = sorted(spx.index.tolist())
    # last N sessions with data, excluding today if market still open
    targets = sessions[-days:]
    print(f"target expiries ({len(targets)}): {targets[0]} -> {targets[-1]}")

    rows: list[dict] = []
    summary = {"expiries": {}, "real": 0, "interpolated": 0, "errors": []}
    for expiry in targets:
        ed = dt.date.fromisoformat(expiry)
        # ATM from prior session close
        prior = [d for d in sessions if d < expiry]
        if not prior:
            continue
        atm = round(float(spx.loc[prior[-1]]) / step) * step
        half = n_strikes // 2
        strikes = [atm + i * step for i in range(-half, half + 1)]
        contracts = []
        for k in strikes:
            for typ in ("call", "put"):
                try:
                    r = c.call("get_option_instruments", {
                        "chain_id": CHAIN_ID, "expiration_dates": expiry,
                        "strike_price": f"{float(k):.4f}", "type": typ,
                        "state": "expired" if ed < dt.date.today() else "active",
                    })["data"]["instruments"]
                    if r:
                        contracts.append((k, typ, r[0]["id"]))
                except Exception as e:
                    summary["errors"].append(f"{expiry} {k} {typ}: {str(e)[:100]}")
        if not contracts:
            print(f"{expiry} atm={atm:.0f} NO CONTRACTS")
            continue
        # 0DTE: expiry-day window only
        ws, we = expiry, (ed + dt.timedelta(days=1)).isoformat()
        interval = "5minute"
        # probe: 5m real? else fall back
        try:
            probe = fetch_hist(c, {
                "instrument_ids": [contracts[0][2]], "start_time": ws,
                "end_time": we, "interval": "5minute", "bounds": "regular",
            }, attempts=1)
            bars = probe[0]["bars"] if probe else []
            real = sum(1 for b in bars if not b.get("interpolated"))
            if not bars or real / max(len(bars), 1) < 0.5:
                interval = "10minute"
        except Exception:
            interval = "10minute"
        n_bars = 0
        ids = [x[2] for x in contracts]
        for ci in range(0, len(ids), 10):
            chunk, meta = ids[ci:ci + 10], contracts[ci:ci + 10]
            try:
                res = fetch_hist(c, {
                    "instrument_ids": chunk, "start_time": ws, "end_time": we,
                    "interval": interval, "bounds": "regular",
                })
            except Exception as e:
                summary["errors"].append(f"{expiry} chunk{ci}: {str(e)[:120]}")
                continue
            for r in res:
                m = next((x for x in meta if x[2] == r["instrument_id"]), None)
                if not m:
                    continue
                k, typ, _ = m
                for b in r["bars"]:
                    if b.get("interpolated"):
                        summary["interpolated"] += 1
                        continue
                    summary["real"] += 1
                    n_bars += 1
                    rows.append({
                        "ts_utc": b["begins_at"], "date": b["begins_at"][:10],
                        "symbol": "SPXW", "expiry": expiry, "strike": k, "type": typ,
                        "instrument_id": r["instrument_id"], "interval": interval,
                        "open": float(b["open_price"]), "high": float(b["high_price"]),
                        "low": float(b["low_price"]), "close": float(b["close_price"]),
                    })
        summary["expiries"][expiry] = {
            "atm": atm, "strikes": strikes, "contracts": len(contracts),
            "interval": interval, "bars": n_bars,
        }
        print(f"{expiry} atm={atm:.0f} contracts={len(contracts)} interval={interval} bars={n_bars}")

    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.drop_duplicates(["ts_utc", "instrument_id"]).sort_values(
            ["date", "ts_utc", "strike", "type"])
        df.to_parquet(DATA / "spxw_0dte_tape.parquet", index=False)
        print(f"spxw_0dte_tape.parquet: {len(df)} bars, "
              f"{df.date.min()} -> {df.date.max()}, {df.instrument_id.nunique()} contracts")
    (DATA / "spxw_0dte_summary.json").write_text(json.dumps(summary, indent=2))
    print(f"real={summary['real']} interp_discarded={summary['interpolated']} errors={len(summary['errors'])}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=20)
    ap.add_argument("--strikes", type=int, default=9)
    ap.add_argument("--step", type=int, default=10)
    a = ap.parse_args()
    main(a.days, a.strikes, a.step)
