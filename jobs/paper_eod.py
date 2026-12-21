#!/usr/bin/env python3
"""Paper book EOD (US close): resolve open positions at last print, post daily summary.
Run after 16:00 ET (cron 02:40 IST Tue-Sat = 16:10 ET Mon-Fri).
Usage: python jobs/paper_eod.py [--date YYYY-MM-DD] [--dry]
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "jobs"))
from discord_send import post  # noqa: E402
import paper_book  # noqa: E402

ET = _dt.timezone(_dt.timedelta(hours=-5))

_spec = importlib.util.spec_from_file_location("scan_universe", str(HERE / "jobs" / "scan_universe.py"))
_scan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_scan)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    et_today = _dt.datetime.now(_dt.timezone.utc).astimezone(ET).strftime("%Y-%m-%d")
    day = a.date or et_today
    if day != et_today and not a.dry:
        print(f"replay date {day} != ET today {et_today}: forcing --dry")
        a.dry = True
    c = _scan.RobinhoodMCP()
    daily = _scan.pd.read_parquet(_scan.DATA / "underlying_daily.parquet")
    results = [_scan.scan_day(c, s, day, daily) for s in _scan.SYMS]
    msg = paper_book.eod(results, day, dry=a.dry)
    print(msg)
    if a.dry:
        print("(dry: not posted)")
        return 0
    ok = post(msg)
    print("posted" if ok else "POST FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
