#!/usr/bin/env python3
"""Scan + alert: runs today's scan, posts trade-lifecycle alerts to Discord.
Dedup: one ENTRY per (ET date, symbol, direction); one TARGET-zone and one
STOPPED each. WATCH/LATE/SKIP/NO_DATA/STALE never post (cron log only).
State: jobs/scan_alerted.json (ET-date scoped, auto-resets).
Usage: python jobs/scan_and_alert.py [--date YYYY-MM-DD] [--dry]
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
from discord_send import post  # noqa: E402  (jobs/discord_send.py)
import paper_book  # noqa: E402  (jobs/paper_book.py)

ET = _dt.timezone(_dt.timedelta(hours=-5))
STATE = HERE / "jobs" / "scan_alerted.json"

_spec = importlib.util.spec_from_file_location("scan_universe", str(HERE / "jobs" / "scan_universe.py"))
_scan = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_scan)

FRESH_BARS = 18  # entry alert only while the break is fresh


def load_state(et_day: str) -> dict:
    if STATE.exists():
        try:
            st = json.loads(STATE.read_text())
            if st.get("date") == et_day:
                return st
        except ValueError:
            pass
    return {"date": et_day, "ids": []}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    c = _scan.RobinhoodMCP()
    daily = _scan.pd.read_parquet(_scan.DATA / "underlying_daily.parquet")
    et_today = _dt.datetime.now(_dt.timezone.utc).astimezone(ET).strftime("%Y-%m-%d")
    day = a.date or et_today   # ET session date — late scans (after IST midnight) must not roll forward
    if day != et_today and not a.dry:
        print(f"replay date {day} != ET today {et_today}: forcing --dry (no posts, no state write)")
        a.dry = True
    results = [_scan.scan_day(c, s, day, daily) for s in _scan.SYMS]
    stamp = _dt.datetime.now(_scan.IST).strftime("%Y%m%d_%H%M%S")
    (_scan.LOGS / f"scan_{day}_{stamp}.json").write_text(json.dumps(results, indent=1))
    st = load_state(day if day <= et_today else et_today)
    fired, skipped = [], {"watch": 0, "late": 0, "stale": 0, "skip": 0, "nodata": 0, "dup": 0}
    for s in results:
        if s.get("status") != "BREAK":
            k = {"WATCH_NO_BREAK": "watch", "SKIP_TIGHT": "skip", "STALE": "stale",
                 "NO_DATA": "nodata", "FETCH_ERROR": "nodata"}.get(s.get("status"), "watch")
            skipped[k] += 1
            continue
        sym, dd = s["symbol"], s["dir"]
        live = s.get("live_R")
        events = []
        if live is not None and live <= -1.0:
            events.append(("STOPPED", f"{sym} ORB30 {dd} STOPPED {day} @ {s['live_px']} "
                                      f"(entry {s['entry']}, stop {s['stop']}). Flat, do not chase."))
        else:
            if s.get("late_break"):
                skipped["late"] += 1
                continue
            fresh = (s.get("bars_since_break") or 999) <= FRESH_BARS
            if fresh and live is not None and -0.25 <= live <= 0.75:
                events.append(("ENTRY", None))  # body = alert_block
            if live is not None and live >= 1.0:
                events.append(("TARGET", f"{sym} ORB30 {dd} +1R zone {day} @ {s['live_px']} "
                                         f"(entry {s['entry']}). TP1R {s['target1R']}."))
        for kind, text in events:
            key = f"{day}|{sym}|{dd}|{kind}"
            if key in st["ids"]:
                skipped["dup"] += 1
                continue
            body = _scan.alert_block(s) if kind == "ENTRY" else text
            if a.dry:
                print(f"would send [{kind}]: {body.splitlines()[0]}")
                fired.append(key)
                continue
            if post(body):
                st["ids"].append(key)
                fired.append(key)
            else:
                print(f"FAILED to post {key} — will retry next tick (key unclaimed)")
    if not a.dry:
        STATE.write_text(json.dumps(st, indent=1))
    # paper book: manage opens, close on target/stop, open fresh breaks
    paper_msgs = paper_book.tick(results, day, dry=a.dry)
    for pm in paper_msgs:
        if a.dry:
            print("would send [PAPER]: " + pm.splitlines()[0])
            continue
        if not post(pm):
            print("FAILED paper post: " + pm.splitlines()[0])
    print(f"[{day}] posted={len(fired)} paper={len(paper_msgs)} skipped={skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
