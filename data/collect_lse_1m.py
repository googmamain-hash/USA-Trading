#!/usr/bin/env python3
"""Pull LSE 1-minute candles (10y) for US symbols -> data/lse/{SYM}_1m.parquet
Resumable: half-range parts are kept; merged at the end. Respects the daily row budget
(stops before a part when the day's remaining rows are too low). No args = 7 remaining names.
"""
from __future__ import annotations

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


import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "data").exists():
    ROOT = Path("C:/USA Trading")           # when run from HERMES_HOME/scripts
sys.path.insert(0, str(ROOT / "data"))
from lse_client import export_to_file, usage  # noqa: E402

OUT = ROOT / "data" / "lse"
REMAIN = ["TSLA", "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
RANGES = [("2016-12-19", "2021-12-31"), ("2022-01-01", "2026-12-16")]
PART_NEED = 1_250_000


def main(syms=None):
    syms = syms or REMAIN
    for sym in syms:
        out = OUT / f"{sym}_1m.parquet"
        if out.exists():
            print(sym, "exists, skip", flush=True)
            continue
        parts = []
        for i, (a, b) in enumerate(RANGES):
            p = OUT / f"_{sym}_1m_{i}.parquet"
            if not p.exists():
                u = usage()["rows"]
                left = u["per_day"] - u["used_today"]
                if left < PART_NEED:
                    print(f"budget left {left:,} < {PART_NEED:,} — stop before {sym} part {i}; "
                          f"resets in {u['resets_in_seconds']}s", flush=True)
                    return 2
                export_to_file("us_stocks", sym, "1m", a, b, p)
            parts.append(p)
        d = pd.concat([pd.read_parquet(p) for p in parts]).drop_duplicates("time").sort_values("time")
        d.to_parquet(out, index=False)
        print(sym, "merged", d.shape, "->", out, flush=True)
    u = usage()["rows"]
    print("usage rows", u, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or None)
