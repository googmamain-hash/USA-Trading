#!/usr/bin/env python3
"""Weekly tape growth: idempotent, all collectors merge with what's on disk.
Run: python jobs/weekly_collect.py  (also used by the Monday cron job)
Logs to logs/weekly_YYYYMMDD_HHMMSS.log
"""
from __future__ import annotations

import datetime as _dt
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DATA = HERE / "data"
LOGS = HERE / "logs"
LOGS.mkdir(exist_ok=True)

STOCK_SYMS = "AAPL,MSFT,NVDA,TSLA,AMZN,GOOGL,META,AMD,AVGO,MU"

STEPS = [
    (["data/collect.py", "chains"], 300),
    # --symbols REPLACES the default list, so the stock names need their own steps or they
    # silently lag the indices (measured 2026-12-21: stock chains sat at the previous expiry
    # and stock daily rows stopped at 12-14 while SPY/QQQ/IWM/SPX/NDX/VIX were current).
    (["data/collect.py", "chains", "--symbols", STOCK_SYMS], 300),
    (["data/collect.py", "underlying"], 600),
    (["data/collect.py", "underlying", "--symbols", STOCK_SYMS], 600),
    (["data/collect_intraday.py"], 900),
    (["data/collect_spxw_legs.py", "60"], 900),
    (["data/collect_spxw_0dte.py"], 900),          # rolling 20-session SPXW 0DTE tape (was not scheduled at all)
]


def main() -> int:
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    log = LOGS / f"weekly_{stamp}.log"
    lines = [f"weekly_collect {stamp}"]
    rc_all = 0
    for args, timeout in STEPS:
        cmd = [sys.executable, str(HERE / args[0]), *args[1:]]
        lines.append(f"\n$ {' '.join(cmd)} (timeout {timeout}s)")
        try:
            r = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True,
                               timeout=timeout)
            tail = (r.stdout or "")[-1500:]
            lines.append(tail + (("\nSTDERR tail:\n" + (r.stderr or "")[-500:]) if r.returncode else ""))
            lines.append(f"exit={r.returncode}")
            rc_all = rc_all or r.returncode
        except subprocess.TimeoutExpired:
            lines.append("TIMEOUT")
            rc_all = 1
    for f in ["underlying_daily.parquet", "spy_5min.parquet", "qqq_5min.parquet",
              "spx_5min.parquet", "spxw_condor_tape.parquet", "spy_option_tape.parquet",
              "spxw_0dte_tape.parquet"]:
        p = DATA / f
        lines.append(f"{f}: {'MISSING' if not p.exists() else f'{p.stat().st_size//1024} KB'}")
    log.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines[-25:]))
    print(f"logged -> {log}")
    return rc_all


if __name__ == "__main__":
    raise SystemExit(main())
