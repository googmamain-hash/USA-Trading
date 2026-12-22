#!/usr/bin/env python3
"""Pull LSE 1-minute bars for S&P 100 names not yet present, newest-first window
(3 years: 2023-12-18 -> 2026-12-16) within the daily row budget (12.5M).
Writes data/lse/{SYM}_1m_3y.parquet (parts _{SYM}_3y_{i}.parquet merged).
Stops cleanly when budget < 2M rows left (reserve for evening US jobs). Resumable."""
from __future__ import annotations

import json
import sys
from pathlib import Path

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
if not (ROOT / "data").exists():
    ROOT = Path("C:/USA Trading")
sys.path.insert(0, str(ROOT / "data"))
from lse_client import export_to_file, usage  # noqa: E402

OUT = ROOT / "data" / "lse"
RANGES = [("2023-12-18", "2025-06-30"), ("2025-07-01", "2026-12-16")]
NEED = 2_000_000  # reserve for the evening US jobs (pre-close + LAST30 need ~80k rows/day); was 800k and a low-leftover day starved them on 2026-12-21


def main():
    uni = json.loads((ROOT / "data" / "edgar" / "sp100_universe.json").read_text())
    order = sorted(uni)
    pulled = 0
    for sym in order:
        if (OUT / f"{sym}_1m_3y.parquet").exists():
            continue
        parts = []
        ok = True
        for i, (a, b) in enumerate(RANGES):
            p = OUT / f"_{sym}_3y_{i}.parquet"
            if not p.exists():
                u = usage()["rows"]
                left = u["per_day"] - u["used_today"]
                if left < NEED:
                    print(f"budget left {left:,} — stop; resets in {u['resets_in_seconds']}s", flush=True)
                    return 2
                try:
                    export_to_file("us_stocks", sym, "1m", a, b, p)
                except Exception as e:  # noqa: BLE001
                    print("ERR", sym, repr(e)[:150], flush=True)
                    ok = False
                    break
            parts.append(p)
        if not ok or not parts:
            continue
        d = pd.concat([pd.read_parquet(p) for p in parts]).drop_duplicates("time").sort_values("time")
        d.to_parquet(OUT / f"{sym}_1m_3y.parquet", index=False)
        pulled += 1
        print(sym, "merged", d.shape, "| names done", pulled, flush=True)
    u = usage()["rows"]
    print("usage", u, flush=True)


if __name__ == "__main__":
    main()
