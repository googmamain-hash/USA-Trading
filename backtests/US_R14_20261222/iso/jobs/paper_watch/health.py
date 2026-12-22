from universe import STOCKS,ETFS
from scanner import fresh_spot
"""Read-only receipt audit. All schedules and bucket labels use New York time."""
from functools import lru_cache
from pathlib import Path
import math
from books import close, ET
from scanner import _load, _stamp

SYMBOLS = ("SPY", "QQQ", "IWM")
FIRST, STEP, GRACE = 571, 5, 3
PRIORITY = ("CLOSED", "WAITING", "OK", "DEGRADED", "STALE", "MISSING")


def _positive(n):
    return type(n) in (int, float) and math.isfinite(n) and n > 0


@lru_cache(maxsize=1024)
def _check(path, size, modified):
    # Cache only small validation results. A change to file size or mtime invalidates them.
    raw, received, expiry = _load(path)
    if not 1 <= (expiry - received.date()).days <= 7:
        raise ValueError("Unexpected expiry")
    if not _positive(raw["spot"]):
        raise ValueError("Invalid reference")
    rows = raw["rows"]
    if {r["side"] for r in rows.values()} != {"put", "call"}:
        raise ValueError("Incomplete chain")
    count = 0
    sides = set()
    for row in rows.values():
        if not _positive(row["strike"]):
            raise ValueError("Invalid strike")
        b, a = row.get("bid"), row.get("ask")
        if _positive(b) and _positive(a) and b <= a:
            count += 1
            sides.add(row["side"])
    m = received.hour * 60 + received.minute
    if m >= FIRST and m < close(received.date()):
        stamp = _stamp(raw["spot_time"])
        if (stamp.date() != received.date() or stamp.hour * 60 + stamp.minute < 570
                or not fresh_spot(received,raw["spot_time"])):
            raise ValueError("Missing, stale or incomplete underlying minute")
    return received, len(rows), count, len(sides)


def _one(folder, symbol, now, end, due):
    invalid = duplicates = premarket = 0
    regular = {}
    stamp_set = set()
    for p in folder.glob(symbol + "_*.json"):
        try:
            stat = p.stat()
            stamp, rows, valid, sides = _check(p, stat.st_size, stat.st_mtime_ns)
        except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError, RecursionError):
            invalid += 1
            continue
        if stamp > now:
            continue
        m = stamp.hour * 60 + stamp.minute
        if m < 570:
            premarket += 1
            continue
        if m < FIRST or m >= end:
            continue
        slot = FIRST + STEP * ((m - FIRST) // STEP)
        if slot in regular:
            duplicates += 1
        stamp_set.add(stamp)
        # Retain the latest sample in a slot. Extra samples earn no additional coverage.
        if slot not in regular or regular[slot][0] < stamp:
            regular[slot] = (stamp, rows, valid, sides)
    missing = [f"{s//60:02d}:{s%60:02d}" for s in due if s not in regular]
    n = len(due) - len(missing)
    latest, rows, valid, sides = regular[max(regular)] if regular else (None, 0, 0, 0)
    age = (now - latest).total_seconds() / 60 if latest else None
    status = "OK"
    if not end or now.hour * 60 + now.minute >= end:
        status = "CLOSED"
    elif not latest:
        status = "MISSING" if due else ("DEGRADED" if invalid else "WAITING")
    elif age > 10:
        status = "STALE"
    elif missing or invalid or duplicates or sides < 2:
        status = "DEGRADED"
    return dict(status=status, expected=len(due), completed=n, missing=len(missing),
                coverage=round(n / len(due), 5) if due else None,
                duplicates=duplicates, duplicate_timestamps=len(regular)+duplicates-len(stamp_set),
                invalid=invalid, latest=latest.isoformat() if latest else None,
                age_minutes=round(age, 2) if age is not None else None,
                valid_quotes=valid, rows=rows, premarket=premarket, missing_slots=missing)


def audit(root, now, symbols=SYMBOLS):
    """Only due slots count toward coverage. Quotes reflect receipt, not verified freshness."""
    if now.utcoffset() is None:
        raise ValueError("Timezone-aware time required")
    now = now.astimezone(ET)
    folder = Path(root) / "options" / str(now.date())
    end = close(now.date())
    scheduled = range(FIRST, end, STEP)
    due = [m for m in scheduled if m + GRACE <= now.hour * 60 + now.minute]
    by_symbol = {s: _one(folder, s, now, end, due) for s in symbols}
    status = max((v["status"] for v in by_symbol.values()), key=PRIORITY.index)
    return dict(date=str(now.date()), checked=now.isoformat(), status=status,
                expected=len(due), scheduled=len(scheduled), grace_minutes=GRACE, symbols=by_symbol)
