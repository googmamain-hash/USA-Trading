#!/usr/bin/env python3
"""Pull MT5 (XM Global) historical bars for key symbols -> data/mt5/{SYM}_{tf}.parquet
Read-only (copy_rates only; no orders). Requires the XM MT5 terminal running + logged in.
Symbols: US index CFDs, EURUSD, gold. M1 (deep as available) + D1 (long)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import MetaTrader5 as mt5
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "mt5"
WANT = ["US500Cash#", "US100Cash#", "US30Cash#", "GER40Cash#", "EURUSD", "GOLD.i#"]
M1_COUNTS = [200_000, 1_000_000, 3_000_000]
D1_COUNT = 5_000
COLS = ["time", "open", "high", "low", "close", "tick_volume", "real_volume", "spread"]


def pull(sym, tf, count):
    r = mt5.copy_rates_from_pos(sym, tf, 0, count)
    if r is None or len(r) == 0:
        return None
    df = pd.DataFrame(r)
    df["date"] = pd.to_datetime(df["time"], unit="s", utc=True)
    return df[["date"] + [c for c in COLS if c in df.columns]]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    if not mt5.initialize():
        raise SystemExit(f"mt5 init failed {mt5.last_error()}")
    have = {s.name for s in mt5.symbols_get()}
    acc = mt5.account_info()
    meta = {"account": None if acc is None else {"login": acc.login, "server": acc.server,
                                                 "currency": acc.currency, "balance": acc.balance,
                                                 "leverage": acc.leverage}}
    try:
        tick = mt5.symbol_info_tick("EURUSD")
        if tick:
            server = datetime.fromtimestamp(tick.time, tz=timezone.utc)
            meta["server_vs_utc_seconds"] = int((server - datetime.now(timezone.utc)).total_seconds())
    except Exception:  # noqa: BLE001
        pass
    for sym in WANT:
        if sym not in have:
            print("missing", sym, flush=True)
            continue
        mt5.symbol_select(sym, True)
        # M1 — grow request until the terminal stops giving more
        last = None
        for cnt in M1_COUNTS:
            df = pull(sym, mt5.TIMEFRAME_M1, cnt)
            if df is None:
                break
            last = df
            print(sym, "M1 rows", len(df), df.date.min().date(), "->", df.date.max().date(), flush=True)
            if len(df) < cnt:
                break
        if last is not None:
            last.to_parquet(OUT / f"{sym.replace('#', '').replace('.', '_')}_m1.parquet", index=False)
        d1 = pull(sym, mt5.TIMEFRAME_D1, D1_COUNT)
        if d1 is not None:
            d1.to_parquet(OUT / f"{sym.replace('#', '').replace('.', '_')}_d1.parquet", index=False)
            print(sym, "D1 rows", len(d1), d1.date.min().date(), "->", d1.date.max().date(), flush=True)
    (OUT / "meta.json").write_text(json.dumps(meta, indent=1))
    print("meta", meta, flush=True)
    mt5.shutdown()


if __name__ == "__main__":
    main()
