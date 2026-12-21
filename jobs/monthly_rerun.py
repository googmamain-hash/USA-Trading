#!/usr/bin/env python3
"""Monthly re-run: every live harness on the grown tape, one log file.
Run: python jobs/monthly_rerun.py  (also used by the 1st-of-month cron job)
Skips FADE-V2 (trigger falsified — rerun only if its spec changes).
Writes logs/monthly_YYYY-MM-DD.md
"""
from __future__ import annotations

import datetime as _dt
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
LOGS = HERE / "logs"
LOGS.mkdir(exist_ok=True)

STEPS = [
    (["backtests/dna_suite.py"], 600),
    (["backtests/index_anatomy.py"], 600),
    (["backtests/micro_dna.py"], 600),
    (["backtests/orb_atr_backtest.py", "SPY"], 600),
    (["backtests/orb_atr_backtest.py", "QQQ"], 600),
    (["backtests/orb_exits_backtest.py", "SPY"], 600),
    (["backtests/orb_exits_backtest.py", "QQQ"], 600),
    (["backtests/spxw_condor_backtest.py"], 600),
]


def main() -> int:
    stamp = _dt.date.today().isoformat()
    out = [f"# Monthly re-run {stamp}", ""]
    rc_all = 0
    for args, timeout in STEPS:
        cmd = [sys.executable, str(HERE / args[0]), *args[1:]]
        out.append(f"## {' '.join(args)}")
        try:
            r = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True,
                               timeout=timeout)
            body = (r.stdout or "").strip().splitlines()
            out.append(f"exit={r.returncode}, lines={len(body)}")
            out.append("```")
            out.extend(body[-40:])
            out.append("```")
            if r.returncode:
                out.append("STDERR tail:")
                out.append("```")
                out.extend((r.stderr or "").strip().splitlines()[-15:])
                out.append("```")
                rc_all = r.returncode
        except subprocess.TimeoutExpired:
            out.append("TIMEOUT")
            rc_all = 1
        out.append("")
    # inventory
    out.append("## inventory")
    for f in sorted((HERE / "data").glob("*.parquet")):
        out.append(f"- {f.name}: {f.stat().st_size//1024} KB")
    log = LOGS / f"monthly_{stamp}.md"
    log.write_text("\n".join(out), encoding="utf-8")
    print(f"wrote {log} (rc={rc_all})")
    return rc_all


if __name__ == "__main__":
    raise SystemExit(main())
