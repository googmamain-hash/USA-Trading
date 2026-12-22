#!/usr/bin/env python3
"""LAST30 PRE-CLOSE signal job — the execution-timing fix.
Runs before the US close (15:5x ET) so a market-on-close order can actually be placed.
Time gate: only acts when ET clock is 15:45-16:05 (the 01:25/02:25 IST fires cover
both EDT and EST regimes; the wrong-season fire exits silently).

R30 estimate uses the latest completed bars (close <=15:54 vs <=15:24) because the
15:59 bar only exists after the closing auction. Final confirmation comes from the
post-close paper log at 03:00 IST.

Sources: LSE 1m (today) first, yfinance 1m fallback. Posts to Discord only when
signals exist. --test DATE forces the window + dry (no Discord).
"""
from __future__ import annotations

import io
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import os as _os
import sys as _sys
try:
    import pandas  # noqa: F401
except Exception:
    _py = r"C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
    if _os.path.exists(_py):
        import subprocess as _sp
        raise SystemExit(_sp.run([_py, _os.path.abspath(__file__)] + _sys.argv[1:]).returncode)
    raise
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "data").exists() and not (ROOT / "jobs").exists():
    ROOT = Path("C:/USA Trading")
if str(ROOT / "data") not in sys.path:
    sys.path.insert(0, str(ROOT / "data"))
if str(ROOT / "jobs") not in sys.path:
    sys.path.insert(0, str(ROOT / "jobs"))

SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO"]  # aligned to validated 11 (was 12 incl MU)
ET = ZoneInfo("America/New_York")


def bars_for(sym: str, day: str) -> pd.DataFrame | None:
    # LSE first
    try:
        from lse_client import export  # noqa: PLC0415
        b, _ = export("us_stocks", sym, "1m", day, day, fmt="parquet")
        d = pd.read_parquet(io.BytesIO(b))
        if len(d) >= 300:
            d["et"] = pd.to_datetime(d["time"]).dt.tz_convert(ET)
            return d
    except Exception:  # noqa: BLE001
        pass
    try:
        import yfinance as yf  # noqa: PLC0415
        raw = yf.download(sym, period="1d", interval="1m", progress=False, auto_adjust=False)
        if raw is None or len(raw) < 300:
            return None
        if isinstance(raw.columns, pd.MultiIndex):
            raw = raw.copy()
            raw.columns = raw.columns.get_level_values(0)
        raw = raw.reset_index()
        tcol = "Datetime" if "Datetime" in raw.columns else ("Date" if "Date" in raw.columns else raw.columns[0])
        et = pd.to_datetime(raw[tcol])
        et = et.dt.tz_localize(ET) if et.dt.tz is None else et.dt.tz_convert(ET)
        return pd.DataFrame({"et": et, "close": pd.to_numeric(raw["Close"], errors="coerce")})
    except Exception:  # noqa: BLE001
        return None


def estimate(d: pd.DataFrame) -> float | None:
    hm = d.et.dt.strftime("%H:%M")
    hi = d.loc[hm <= "15:54", "close"]
    lo = d.loc[hm <= "15:24", "close"]
    if hi.empty or lo.empty:
        return None
    return float(hi.iloc[-1]) / float(lo.iloc[-1]) - 1


def main():
    test = None
    if "--test" in sys.argv:
        test = sys.argv[sys.argv.index("--test") + 1]
    now_et = datetime.now(ET)
    if test:
        day = test
        dry = "--post" not in sys.argv
    else:
        if not (now_et.hour == 15 and now_et.minute >= 45) and not (now_et.hour == 16 and now_et.minute <= 5):
            return 0
        day = now_et.strftime("%Y-%m-%d")
        dry = False

    sig = []
    for s in SYMS:
        try:
            d = bars_for(s, day)
            if d is None:
                continue
            r = estimate(d)
            if r is None:
                continue
            if r < 0:
                sig.append((s, r * 100))
        except Exception as e:  # noqa: BLE001
            print("ERR", s, repr(e)[:100])
        time.sleep(0.2)

    if not sig:
        if "--verbose" in sys.argv:
            print(f"no pre-close signals {day} (checked {len(SYMS)} names)")
        return 0
        return 0
    sig.sort(key=lambda x: x[1])
    lines = [f"**LAST30 PRE-CLOSE** {day} {now_et.strftime('%H:%M')} ET — place **market-on-close** buy",
             "est. R30 (15:54/15:24):"]
    for s, r in sig:
        lines.append(f"- **{s}** {r:+.3f}%")
    lines.append("verdict: dip in last hour -> overnight long; final confirm after close (03:00 IST log)")
    msg = "\n".join(lines)
    if dry:
        print("DRY — would post:\n" + msg)
        return 0
    from discord_send import post  # noqa: PLC0415
    ok = post(msg)
    print(f"posted={ok} signals={len(sig)} day={day}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
