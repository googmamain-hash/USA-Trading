#!/usr/bin/env python3
"""SPXW condor-leg tape: collect ONLY the contracts the backtest needs.

Per 0DTE expiry: short strikes at open +/- n*sigma (n = 0.7/1.0/1.3 for the
25/16/10-delta proxies, 5-pt grid) plus 5-wide wings. 12 contracts/expiry.
Writes data/spxw_condor_tape.parquet + data/spxw_condor_legs.json.
All reads. Discards every interpolated bar.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp_client import RobinhoodMCP  # noqa: E402

DATA = Path(__file__).resolve().parent
CHAIN_ID = "7a7fa2b1-b65e-4c75-a0b3-7f62749bee0a"  # SPXW daily PM-settled
STEP = 5
WING = 5
NSIG = {"C25": 0.7, "C16": 1.0, "C10": 1.3}


def fetch_hist(c: RobinhoodMCP, args: dict, attempts: int = 3):
    for i in range(attempts):
        try:
            return c.call("get_option_historicals", args)["data"]["results"]
        except Exception:
            if i == attempts - 1:
                raise
            time.sleep(1 + i)


def main(days: int = 20, end: str | None = None) -> None:
    c = RobinhoodMCP()
    daily = pd.read_parquet(DATA / "underlying_daily.parquet")
    spx = daily[daily.symbol == "SPX"].set_index("date").sort_index()
    vix = daily[daily.symbol == "VIX"].set_index("date")["close"]
    sessions = sorted(spx.index.tolist())
    if end:
        sessions = [d for d in sessions if d <= end]
    sessions = sessions[-days:]
    # merge with existing collection instead of overwriting
    tape_path = DATA / "spxw_condor_tape.parquet"
    legs_path = DATA / "spxw_condor_legs.json"
    summ_path = DATA / "spxw_condor_summary.json"
    old_legs: dict = json.loads(legs_path.read_text()) if legs_path.exists() else {}
    old_rows = pd.read_parquet(tape_path) if tape_path.exists() else None
    old_summ: dict = json.loads(summ_path.read_text()) if summ_path.exists() else {}
    sessions = [d for d in sessions if d not in old_legs]
    if not sessions:
        print("nothing new to collect")
        return

    legs_map: dict[str, dict] = {}
    want: dict[str, list[tuple]] = {}  # expiry -> [(strike, type, leg_key)]
    for expiry in sessions:
        ed = dt.date.fromisoformat(expiry)
        try:
            ref = float(spx.loc[expiry]["open"])
            vx = float(vix.get(expiry, float("nan")))
        except KeyError:
            continue
        if not np.isfinite(vx):
            prev = [d for d in vix.index if d < expiry]
            if not prev:
                continue
            vx = float(vix.loc[max(prev)])
        sig = ref * (vx / 100.0) * math.sqrt(1.0 / 365.0)
        arms = {}
        contracts: dict[tuple, str] = {}
        for arm, n in NSIG.items():
            sc = round((ref + n * sig) / STEP) * STEP
            sp_ = round((ref - n * sig) / STEP) * STEP
            arms[arm] = {"SC": sc, "LC": sc + WING, "SP": sp_, "LP": sp_ - WING,
                         "ref": round(ref, 2), "vix": round(vx, 2), "sigma": round(sig, 1)}
            for k, t in [(sc, "call"), (sc + WING, "call"),
                         (sp_, "put"), (sp_ - WING, "put")]:
                contracts[(k, t)] = f"{arm}"
        legs_map[expiry] = arms
        want[expiry] = [(k, t, contracts[(k, t)]) for k, t in sorted(contracts)]
        print(f"{expiry} ref={ref:.0f} vix={vx:.1f} sig={sig:.0f} contracts={len(contracts)}")

    rows: list[dict] = []
    summary = {"expiries": {}, "real": 0, "interpolated": 0, "errors": []}
    for expiry, items in want.items():
        ed = dt.date.fromisoformat(expiry)
        state = "expired" if ed < dt.date.today() else "active"
        ids, meta = [], []
        for k, t, _ in items:
            try:
                r = c.call("get_option_instruments", {
                    "chain_id": CHAIN_ID, "expiration_dates": expiry,
                    "strike_price": f"{float(k):.4f}", "type": t, "state": state,
                })["data"]["instruments"]
                if r:
                    ids.append(r[0]["id"])
                    meta.append((k, t))
                else:
                    summary["errors"].append(f"{expiry} {k} {t}: no instrument")
            except Exception as e:
                summary["errors"].append(f"{expiry} {k} {t}: {str(e)[:100]}")
        if not ids:
            print(f"{expiry}: NO CONTRACTS resolved"); continue
        ws, we = expiry, (ed + dt.timedelta(days=1)).isoformat()
        interval = "5minute"
        try:
            probe = fetch_hist(c, {"instrument_ids": [ids[0]], "start_time": ws,
                                   "end_time": we, "interval": "5minute",
                                   "bounds": "regular"}, attempts=1)
            bars = probe[0]["bars"] if probe else []
            real = sum(1 for b in bars if not b.get("interpolated"))
            if not bars or real / max(len(bars), 1) < 0.5:
                interval = "10minute"
        except Exception:
            interval = "10minute"
        n_bars = 0
        for ci in range(0, len(ids), 10):
            chunk, m = ids[ci:ci + 10], meta[ci:ci + 10]
            try:
                res = fetch_hist(c, {"instrument_ids": chunk, "start_time": ws,
                                     "end_time": we, "interval": interval,
                                     "bounds": "regular"})
            except Exception as e:
                summary["errors"].append(f"{expiry} chunk{ci}: {str(e)[:120]}")
                continue
            for r in res:
                idx = ids.index(r["instrument_id"])
                k, t = meta[idx]
                for b in r["bars"]:
                    if b.get("interpolated"):
                        summary["interpolated"] += 1
                        continue
                    summary["real"] += 1
                    n_bars += 1
                    rows.append({
                        "ts_utc": b["begins_at"], "date": b["begins_at"][:10],
                        "symbol": "SPXW", "expiry": expiry, "strike": k, "type": t,
                        "instrument_id": r["instrument_id"], "interval": interval,
                        "open": float(b["open_price"]), "high": float(b["high_price"]),
                        "low": float(b["low_price"]), "close": float(b["close_price"]),
                    })
        summary["expiries"][expiry] = {"contracts": len(ids), "interval": interval, "bars": n_bars}
        print(f"  {expiry}: {len(ids)} contracts, {interval}, {n_bars} bars")

    df = pd.DataFrame(rows)
    if old_rows is not None and not old_rows.empty:
        df = pd.concat([old_rows, df], ignore_index=True)
    if not df.empty:
        df = df.drop_duplicates(["ts_utc", "instrument_id"]).sort_values(
            ["date", "ts_utc", "strike", "type"])
        df.to_parquet(DATA / "spxw_condor_tape.parquet", index=False)
        print(f"spxw_condor_tape.parquet: {len(df)} bars, {df.instrument_id.nunique()} contracts, "
              f"{df.expiry.nunique()} expiries")
    legs_map = {**old_legs, **legs_map}
    (DATA / "spxw_condor_legs.json").write_text(json.dumps(legs_map, indent=1))
    merged_summ = {"expiries": {**old_summ.get("expiries", {}), **summary["expiries"]},
                   "real": old_summ.get("real", 0) + summary["real"],
                   "interpolated": old_summ.get("interpolated", 0) + summary["interpolated"],
                   "errors": old_summ.get("errors", []) + summary["errors"]}
    (DATA / "spxw_condor_summary.json").write_text(json.dumps(merged_summ, indent=1))
    print(f"real={summary['real']} interp={summary['interpolated']} errors={len(summary['errors'])}")


if __name__ == "__main__":
    import sys as _s
    days = int(_s.argv[1]) if len(_s.argv) > 1 else 20
    end = _s.argv[2] if len(_s.argv) > 2 else None
    main(days, end)
