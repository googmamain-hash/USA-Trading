#!/usr/bin/env python3
"""Download QQQ/IWM (and SPY underlying) EOD option files from the MIT Dubach mirror.

Source: https://github.com/anahatsingh-ui/options-dataset-hist (MIT, (c) 2025 Philipp D. Dubach)
Layout: {etf}/options_{year}.parquet + {etf}/underlying_prices.parquet
Keeps existing files; validates PAR1 magic before rename; raw storage write-once.
"""
from __future__ import annotations

import os
import sys
import time
import urllib.request
from pathlib import Path

BASE = "https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/main"
OUT = Path("C:/USA Trading/data/dubach")
UA = {"User-Agent": "USA-Trading-research/1.0"}


def get(url: str, dest: Path, tries: int = 4) -> bool:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 100_000:
        with dest.open("rb") as f:
            if f.read(4) == b"PAR1":
                print("skip exists", dest, dest.stat().st_size)
                return True
    part = dest.with_suffix(dest.suffix + ".part")
    for a in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=180) as r, part.open("wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            with part.open("rb") as f:
                ok = f.read(4) == b"PAR1"
            if not ok:
                raise ValueError("not parquet (PAR1 missing)")
            os.replace(part, dest)
            print("ok", dest, dest.stat().st_size)
            return True
        except Exception as e:  # noqa: BLE001
            print("retry", a, dest.name, repr(e)[:120])
            time.sleep(2 + 2 * a)
    return False


def main():
    ok_all = True
    for etf in ("qqq", "iwm"):
        for yr in range(2020, 2026):
            ok_all &= get(f"{BASE}/{etf}/options_{yr}.parquet", OUT / etf / f"options_{yr}.parquet")
        ok_all &= get(f"{BASE}/{etf}/underlying_prices.parquet", OUT / etf / "underlying_prices.parquet", )
    ok_all &= get(f"{BASE}/spy/underlying_prices.parquet", OUT / "spy" / "underlying_prices.parquet")
    print("ALL_OK" if ok_all else "SOME_FAILED")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
