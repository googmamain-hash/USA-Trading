#!/usr/bin/env python3
"""Probe how far back Robinhood option historicals carry REAL (non-interpolated) bars."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp_client import RobinhoodMCP  # noqa: E402

DATES = ["2024-08-30"]


def main() -> None:
    c = RobinhoodMCP()
    for day in DATES:
        try:
            bars = c.call("get_equity_historicals", {
                "symbols": ["SPY"], "start_time": day, "end_time": day,
                "interval": "day", "bounds": "regular",
            })["data"]["results"][0]["bars"]
            spot = float(bars[0]["close_price"]) if bars else 0.0
            strike = str(round(spot / 5) * 5)
            state = "expired" if day < "2026-12-16" else "active"
            inst = c.call("get_option_instruments", {
                "chain_symbol": "SPY", "expiration_dates": day,
                "strike_price": f"{float(strike):.4f}", "type": "call", "state": state,
            })["data"]["instruments"]
            if not inst:
                print(f"{day} spot={spot:.0f} strike={strike} NO CONTRACT")
                continue
            hist = c.call("get_option_historicals", {
                "instrument_ids": [inst[0]["id"]], "start_time": day,
                "end_time": day, "interval": "hour", "bounds": "regular",
            })["data"]["results"][0]["bars"]
            real = sum(1 for b in hist if not b.get("interpolated"))
            interp = len(hist) - real
            print(f"{day} spot={spot:.0f} K={strike} bars={len(hist)} real={real} interpolated={interp}")
        except Exception as e:
            print(f"{day} ERROR {str(e)[:160]}")


if __name__ == "__main__":
    main()
