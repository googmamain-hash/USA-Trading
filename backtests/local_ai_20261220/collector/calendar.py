#!/usr/bin/env python3
"""Official US equity market sessions, 2026-2033, in America/New_York.

Read-only helper for the local_ai_20261220 quote collector.

Contents
--------
* NYSE / Nasdaq weekday holiday calendar (New Year, MLK, Presidents Day,
  Good Friday via the Anonymous Gregorian easter algorithm, Memorial Day,
  Juneteenth, Independence Day, Labor Day, Thanksgiving, Christmas) with
  Saturday -> Friday and Sunday -> Monday observation.
* Half-day (early close 13:00 ET) flags:
    - the Friday after Thanksgiving,
    - Christmas Eve when it falls on a weekday and is not itself observed
      away (i.e. December 25 on a Saturday makes December 24 a full holiday),
    - July 3 when July 4 falls on a Saturday (see DEVIATION note below).
* is_session(), session_open(), session_close(), prev_session(),
  next_session(), session_days().
* ET <-> UTC conversion helpers (PEP 495 aware datetimes, zoneinfo).

DEVIATION NOTE (flagged for review before live activation)
----------------------------------------------------------
When July 4 falls on a Saturday the build spec for this collector lists
July 3 as a 13:00 early close, and that is what is implemented here.
Recent NYSE practice (2015, 2020, 2026) has instead OBSERVED the holiday
on Friday July 3 and stayed shut.  The only date affected inside the
2026-2033 range is 2026-07-03 (already in the past as of this build).
Nothing else in this module deviates from published NYSE schedules.

No network access; no state changes; pure functions only.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UTC = timezone.utc

EARLY_CLOSE = time(13, 0, 0)
REGULAR_OPEN = time(9, 30, 0)
REGULAR_CLOSE = time(16, 0, 0)

# Weekday numbers (Mon=0 ... Sun=6)
MON, TUE, WED, THU, FRI, SAT, SUN = range(7)

YEAR_MIN, YEAR_MAX = 2026, 2033


# ---------------------------------------------------------------------------
# holiday arithmetic
# ---------------------------------------------------------------------------
def easter(year: int) -> date:
    """Anonymous Gregorian computus (Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-th (1-based) weekday of month (Mon=0 ... Sun=6)."""
    first = date(year, month, 1)
    shift = (weekday - first.weekday()) % 7
    return first + timedelta(days=shift + 7 * (n - 1))


def last_weekday(year: int, month: int, weekday: int) -> date:
    """Last weekday of month."""
    if month == 12:
        nxt = date(year + 1, 1, 1)
    else:
        nxt = date(year, month + 1, 1)
    last = nxt - timedelta(days=1)
    shift = (last.weekday() - weekday) % 7
    return last - timedelta(days=shift)


def observed(d: date) -> date:
    """NYSE observation: Saturday -> Friday, Sunday -> Monday."""
    if d.weekday() == SAT:
        return d - timedelta(days=1)
    if d.weekday() == SUN:
        return d + timedelta(days=1)
    return d


def holidays(year: int) -> set[date]:
    """Weekday-equivalent observed holidays whose *observation* is in `year`
    plus the raw holiday dates that land in `year`."""
    h: set[date] = set()
    # New Year's Day (Jan 1 observed -> the observation can land on
    # December 31 of the PREVIOUS year, so it is kept unconditionally and
    # is_holiday() scans the neighbouring year sets to find it)
    ny = observed(date(year, 1, 1))
    h.add(ny)
    # MLK: third Monday of January
    h.add(nth_weekday(year, 1, MON, 3))
    # Presidents Day: third Monday of February
    h.add(nth_weekday(year, 2, MON, 3))
    # Good Friday: two days before Easter (never a weekend day)
    h.add(easter(year) - timedelta(days=2))
    # Memorial Day: last Monday of May
    h.add(last_weekday(year, 5, MON))
    # Juneteenth: June 19 observed
    h.add(observed(date(year, 6, 19)))
    # Independence Day: July 4 observed.  When July 4 falls on a SATURDAY the
    # build spec keeps Friday July 3 as a 13:00 early-close session instead of
    # observing the holiday there (see DEVIATION NOTE), so nothing is added;
    # when it falls on a Sunday the holiday moves to Monday July 5.
    if date(year, 7, 4).weekday() != SAT:
        ind = observed(date(year, 7, 4))
        if ind.year == year:
            h.add(ind)
    # Labor Day: first Monday of September
    h.add(nth_weekday(year, 9, MON, 1))
    # Thanksgiving: fourth Thursday of November
    h.add(nth_weekday(year, 11, THU, 4))
    # Christmas: December 25 observed (Sat -> Dec 24; Sun -> Dec 26)
    xmas = observed(date(year, 12, 25))
    if xmas.year == year:
        h.add(xmas)
    # drop weekend strays defensively (weekday() Mon=0 ... Sun=6)
    return {d for d in h if d.weekday() <= FRI}


def thanksgiving(year: int) -> date:
    return nth_weekday(year, 11, THU, 4)


def is_holiday(d: date) -> bool:
    """True when d is an observed US equity holiday.

    Checks y-1/y/y+1 because New Year's observation can fall in the
    previous December and Christmas observation can move within the year.
    """
    for y in (d.year - 1, d.year, d.year + 1):
        if d in holidays(y):
            return True
    return False


# ---------------------------------------------------------------------------
# half days
# ---------------------------------------------------------------------------
def is_early_close(d: date) -> bool:
    """True for scheduled 13:00 ET early-close sessions (see module doc)."""
    if d.weekday() >= SAT:
        return False
    if is_holiday(d):
        return False
    # day after Thanksgiving
    if d == thanksgiving(d.year) + timedelta(days=1):
        return True
    # Christmas Eve on a weekday (and not observed away -> not a holiday)
    if d.month == 12 and d.day == 24:
        return True
    # July 3 when July 4 is a Saturday (per build spec; see DEVIATION NOTE)
    if d.month == 7 and d.day == 3 and date(d.year, 7, 4).weekday() == SAT:
        return True
    return False


def is_session(d: date) -> bool:
    """True for a regular or shortened US equity trading session."""
    if d.weekday() >= SAT:
        return False
    return not is_holiday(d)


def session_open(d: date) -> datetime:
    """09:30 ET (aware, America/New_York)."""
    if not is_session(d):
        raise ValueError(f"{d.isoformat()} is not a trading session")
    return datetime.combine(d, REGULAR_OPEN, tzinfo=NY)


def session_close(d: date) -> datetime:
    """16:00 ET, or 13:00 ET on early-close days (aware)."""
    if not is_session(d):
        raise ValueError(f"{d.isoformat()} is not a trading session")
    return datetime.combine(d, EARLY_CLOSE if is_early_close(d) else REGULAR_CLOSE,
                            tzinfo=NY)


def prev_session(d: date) -> date:
    """Latest session strictly before d."""
    cur = d - timedelta(days=1)
    while not is_session(cur):
        cur -= timedelta(days=1)
    return cur


def next_session(d: date) -> date:
    """Earliest session strictly after d."""
    cur = d + timedelta(days=1)
    while not is_session(cur):
        cur += timedelta(days=1)
    return cur


def prior_sessions(d: date, n: int) -> list[date]:
    """The n sessions strictly before d, ascending."""
    out: list[date] = []
    cur = d
    for _ in range(n):
        cur = prev_session(cur)
        out.append(cur)
    return list(reversed(out))


def session_days(start: date, end: date) -> list[date]:
    """All sessions in [start, end], ascending."""
    out: list[date] = []
    cur = start
    while cur <= end:
        if is_session(cur):
            out.append(cur)
        cur += timedelta(days=1)
    return out


# ---------------------------------------------------------------------------
# ET <-> UTC
# ---------------------------------------------------------------------------
def et(y: int, m: int, d: int, hh: int = 0, mm: int = 0, ss: int = 0) -> datetime:
    """Build a ZoneInfo-aware ET datetime."""
    return datetime(y, m, d, hh, mm, ss, tzinfo=NY)


def to_utc(dt_et: datetime) -> datetime:
    """ET (or any aware datetime) -> UTC-aware datetime."""
    if dt_et.tzinfo is None:
        raise naive_datetime_error(dt_et)
    return dt_et.astimezone(UTC)


def from_utc(dt_utc: datetime) -> datetime:
    """UTC-aware datetime -> ET-aware datetime."""
    if dt_utc.tzinfo is None:
        raise naive_datetime_error(dt_utc)
    return dt_utc.astimezone(NY)


def naive_datetime_error(dt: datetime) -> ValueError:
    return ValueError(f"naive datetime {dt!r} is ambiguous; pass an aware datetime")


def iso_z(dt: datetime) -> str:
    """UTC-aware datetime -> 'YYYY-MM-DDTHH:MM:SS.mmmZ' (stable, sortable)."""
    if dt.tzinfo is None:
        raise naive_datetime_error(dt)
    u = dt.astimezone(UTC)
    ms = u.microsecond // 1000
    return f"{u.strftime('%Y-%m-%dT%H:%M:%S')}.{ms:03d}Z"


def parse_z(s: str) -> datetime:
    """Parse an iso_z string (or plain ISO) back to a UTC-aware datetime."""
    body = s.strip()
    if body.endswith("Z"):
        body = body[:-1] + "+00:00"
    dt = datetime.fromisoformat(body)
    if dt.tzinfo is None:
        raise naive_datetime_error(dt)
    return dt.astimezone(UTC)


if __name__ == "__main__":  # pragma: no cover - manual inspection aid
    for y in range(YEAR_MIN, YEAR_MAX + 1):
        hs = sorted(holidays(y))
        print(y, len(hs), ", ".join(d.isoformat() for d in hs))
