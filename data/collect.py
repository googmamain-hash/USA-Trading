#!/usr/bin/env python3
"""Phase-1 data collection for USA Trading (all reads, no order tools).

Usage:
    python data/collect.py chains
    python data/collect.py underlying
    python data/collect.py options --expiries 2026-10-16,2026-11-20,2026-12-18 \
        --strikes 5 --step 5 --days 35

Outputs (in data/): chains.json, underlying_daily.parquet,
spy_option_tape_5min.parquet, collection_summary.json.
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
TODAY = dt.date.today().isoformat()


def save_json(name: str, obj: dict) -> None:
    (DATA / name).write_text(json.dumps(obj, indent=2), encoding="utf-8")
    print(f"wrote {name}")


def collect_chains(c: RobinhoodMCP, syms: list[str] | None = None) -> None:
    out = {}
    for sym in syms or ["SPY", "QQQ", "IWM", "SPX", "NDX", "VIX"]:
        try:
            d = c.call("get_option_chains", {"underlying_symbol": sym})["data"]["chains"]
            out[sym] = [{
                "id": ch["id"], "symbol": ch["symbol"],
                "settle_on_open": ch.get("settle_on_open"),
                "multiplier": ch.get("trade_value_multiplier"),
                "expiration_dates": ch["expiration_dates"],
                "extended_hours": ch.get("extended_hours_state"),
            } for ch in d]
            print(f"{sym}: {len(out[sym])} chain(s), {sum(len(x['expiration_dates']) for x in out[sym])} expiries")
        except Exception as e:
            print(f"{sym}: ERROR {str(e)[:120]}")
    old_ch = DATA / "chains.json"
    if old_ch.exists():
        prev = json.loads(old_ch.read_text())["chains"]
        prev.update(out)
        out = prev
    save_json("chains.json", {"as_of": TODAY, "chains": out})


def collect_underlying(c: RobinhoodMCP, syms: list[str] | None = None,
                       indices: list[str] | None = None) -> None:
    start = "2024-08-01"
    rows = []
    for sym in syms if syms is not None else ["SPY", "QQQ", "IWM"]:
        d = c.call("get_equity_historicals", {
            "symbols": [sym], "start_time": start, "end_time": TODAY,
            "interval": "day", "bounds": "regular", "adjustment_type": "split",
        })["data"]["results"][0]
        for b in d["bars"]:
            if b.get("interpolated"):
                continue
            rows.append({
                "date": b["begins_at"][:10], "symbol": sym,
                "open": float(b["open_price"]), "high": float(b["high_price"]),
                "low": float(b["low_price"]), "close": float(b["close_price"]),
                "volume": b.get("volume"),
            })
        print(f"{sym}: {len(d['bars'])} daily bars")
    idx = {}
    for sym in indices if indices is not None else ["SPX", "VIX", "NDX"]:
        try:
            r = c.call("search", {"query": sym, "asset_type": "market_index", "limit": 5})["data"]["market_indexes"]
            hit = next((x for x in r if x["symbol"] == sym), None)
            if not hit:
                print(f"{sym}: no index id")
                continue
            idx[sym] = hit["id"]
            d = c.call("get_index_historicals", {
                "instrument_ids": [hit["id"]], "start_time": start,
                "end_time": TODAY, "interval": "day",
            })["data"]["results"][0]
            for b in d["bars"]:
                if b.get("interpolated"):
                    continue
                rows.append({
                    "date": b["begins_at"][:10], "symbol": sym,
                    "open": float(b["open_value"]), "high": float(b["high_value"]),
                    "low": float(b["low_value"]), "close": float(b["close_value"]),
                    "volume": None,
                })
            print(f"{sym}: {len(d['bars'])} daily bars")
        except Exception as e:
            print(f"{sym}: ERROR {str(e)[:120]}")
    df = pd.DataFrame(rows).sort_values(["date", "symbol"])
    old_u = DATA / "underlying_daily.parquet"
    if old_u.exists() and not df.empty:
        df = pd.concat([pd.read_parquet(old_u), df], ignore_index=True)
        df = df.drop_duplicates(["date", "symbol"], keep="last").sort_values(["date", "symbol"])
    df.to_parquet(old_u, index=False)
    old_idx = DATA / "index_ids.json"
    if old_idx.exists():
        idx = {**json.loads(old_idx.read_text()), **idx}
    save_json("index_ids.json", idx)
    print(f"underlying_daily.parquet: {len(df)} rows, {df['date'].min()} -> {df['date'].max()}")


def fetch_hist(c: RobinhoodMCP, args: dict, attempts: int = 3) -> dict:
    for i in range(attempts):
        try:
            return c.call("get_option_historicals", args)["data"]["results"]
        except Exception as e:
            if i == attempts - 1:
                raise
            time.sleep(1 + i)


def probe_interval(c: RobinhoodMCP, contract_id: str, start: str, end: str) -> str:
    """Finest interval with real (non-interpolated) bars for this contract/window."""
    for interval in ["5minute", "10minute", "30minute", "hour", "4hour"]:
        try:
            res = fetch_hist(c, {
                "instrument_ids": [contract_id], "start_time": start, "end_time": end,
                "interval": interval, "bounds": "regular",
            }, attempts=1)
            bars = res[0]["bars"] if res else []
            real = sum(1 for b in bars if not b.get("interpolated"))
            if bars and real / len(bars) >= 0.5:
                return interval
        except Exception:
            continue
    return "hour"


def collect_options(c: RobinhoodMCP, expiries: list[str], n_strikes: int, step: int, days: int) -> None:
    chains = json.loads((DATA / "chains.json").read_text(encoding="utf-8"))["chains"]
    chain_id = next(x["id"] for x in chains["SPY"] if x["symbol"] == "SPY")
    daily = pd.read_parquet(DATA / "underlying_daily.parquet")
    spy = daily[daily["symbol"] == "SPY"].set_index("date")["close"]
    rows: list[dict] = []
    summary = {"expiries": {}, "real": 0, "interpolated": 0, "errors": []}
    today = dt.date.today()

    for expiry in expiries:
        ed = dt.date.fromisoformat(expiry)
        start = ed - dt.timedelta(days=days)
        # ATM at the first session in the window
        prior = spy[spy.index <= start.isoformat()]
        if prior.empty:
            print(f"{expiry}: no underlying price for {start}")
            continue
        atm = round(float(prior.iloc[-1]) / step) * step
        strikes = [atm + i * step for i in range(-(n_strikes // 2), n_strikes // 2 + 1)]
        state = "expired" if ed < today else "active"
        contracts = []
        for k in strikes:
            for typ in ("call", "put"):
                try:
                    r = c.call("get_option_instruments", {
                        "chain_id": chain_id, "expiration_dates": expiry,
                        "strike_price": f"{float(k):.4f}", "type": typ, "state": state,
                    })["data"]["instruments"]
                    if r:
                        contracts.append((k, typ, r[0]["id"]))
                except Exception as e:
                    summary["errors"].append(f"{expiry} {k} {typ}: {str(e)[:100]}")
        print(f"{expiry} atm={atm:.0f} strikes={strikes} contracts={len(contracts)}")
        probe_day = min(ed - dt.timedelta(days=2), today - dt.timedelta(days=1))
        interval = probe_interval(
            c, contracts[0][2], probe_day.isoformat(),
            (probe_day + dt.timedelta(days=1)).isoformat(),
        ) if contracts else "hour"
        print(f"  finest real interval: {interval}")

        for win_start in pd.date_range(start=start, end=ed + dt.timedelta(days=1), freq="5D"):
            ws = win_start.date().isoformat()
            cap = pd.Timestamp(ed + dt.timedelta(days=1))
            we = min(win_start + dt.timedelta(days=5), cap).date().isoformat()
            ids = [x[2] for x in contracts]
            for chunk_i in range(0, len(ids), 10):
                chunk = ids[chunk_i:chunk_i + 10]
                meta = contracts[chunk_i:chunk_i + 10]
                try:
                    res = fetch_hist(c, {
                        "instrument_ids": chunk, "start_time": ws, "end_time": we,
                        "interval": interval, "bounds": "regular",
                    })
                except Exception as e:
                    summary["errors"].append(f"{expiry} {ws} chunk{chunk_i}: {str(e)[:120]}")
                    continue
                for r in res:
                    match = next((m for m in meta if m[2] == r["instrument_id"]), None)
                    if not match:
                        continue
                    k, typ, _ = match
                    for b in r["bars"]:
                        interp = bool(b.get("interpolated"))
                        summary["interpolated" if interp else "real"] += 1
                        if interp:
                            continue
                        rows.append({
                            "ts_utc": b["begins_at"], "date": b["begins_at"][:10],
                            "symbol": "SPY", "expiry": expiry, "strike": k, "type": typ,
                            "instrument_id": r["instrument_id"], "interval": interval,
                            "open": float(b["open_price"]), "high": float(b["high_price"]),
                            "low": float(b["low_price"]), "close": float(b["close_price"]),
                        })
        summary["expiries"][expiry] = {
            "atm": atm, "strikes": strikes, "contracts": len(contracts),
            "window": [start.isoformat(), ed.isoformat()], "interval": interval,
        }

    df = pd.DataFrame(rows)
    old_path = DATA / "spy_option_tape.parquet"
    if old_path.exists() and not df.empty:
        old = pd.read_parquet(old_path)
        df = pd.concat([old, df], ignore_index=True)
    if not df.empty:
        df = df.drop_duplicates(["ts_utc", "instrument_id"]).sort_values(["date", "ts_utc", "strike", "type"])
        df.to_parquet(old_path, index=False)
        print(f"spy_option_tape.parquet: {len(df)} real bars, "
              f"{df['date'].min()} -> {df['date'].max()}, {df['instrument_id'].nunique()} contracts")
    save_json("collection_summary.json", summary)
    print(f"real={summary['real']} interpolated_discarded={summary['interpolated']} errors={len(summary['errors'])}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["chains", "underlying", "options"])
    ap.add_argument("--expiries", default="2026-10-16,2026-11-20,2026-12-18")
    ap.add_argument("--strikes", type=int, default=5)
    ap.add_argument("--step", type=int, default=5)
    ap.add_argument("--days", type=int, default=35)
    ap.add_argument("--symbols", default="")
    a = ap.parse_args()
    c = RobinhoodMCP()
    syms = [s.strip() for s in a.symbols.split(",") if s.strip()] or None
    if a.what == "chains":
        collect_chains(c, syms)
    elif a.what == "underlying":
        if syms and all(s not in ("SPX", "VIX", "NDX") for s in syms):
            collect_underlying(c, syms, [])
        elif syms:
            collect_underlying(c, None, syms)
        else:
            collect_underlying(c)
    else:
        collect_options(c, [x.strip() for x in a.expiries.split(",")], a.strikes, a.step, a.days)
