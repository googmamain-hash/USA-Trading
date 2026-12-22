from universe import STOCKS,ETFS
"""Offline matched-volume research. Intraday increments are unsigned.
Persistence is idempotent. Scan chronological raw files through scan(root, path)
to rebuild activity.sqlite3. No orders, notifications or external calls.
"""
from datetime import date, datetime
from contextlib import closing
from pathlib import Path
from statistics import median
import math
import json
import sqlite3
from books import close, ET

SIDES = ('call', 'put')


def _stamp(v):
    t = datetime.fromisoformat(v.replace('Z','+00:00'))
    if t.tzinfo is None:
        raise ValueError('timezone required')
    return t.astimezone(ET)


def fresh_spot(stamp, spot_time):
    """Minute labels mark bar starts. Permit at most 90 seconds after bar close."""
    try:
        bar = _stamp(spot_time)
        return (_regular(stamp) and _regular(bar) and stamp.date()==bar.date()
                and not bar.second and not bar.microsecond
                and 60 <= (stamp-bar).total_seconds() <= 150)
    except (ValueError, AttributeError, TypeError, OverflowError):
        return False


def _no_duplicates(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError('duplicate key')
        result[key] = value
    return result


def _load(path):
    x = json.loads(path.read_text(encoding='utf8'), object_pairs_hook=_no_duplicates)
    stamp = _stamp(x['received'])
    expiry = date.fromisoformat(x['expiry'])
    ticker = x['symbol']
    if ticker not in ETFS+STOCKS or not isinstance(x['rows'],dict):
        raise ValueError('invalid instrument')
    if path.name != f'{ticker}_{expiry}_{stamp:%H%M%S%f}.json' or path.parent.name != str(stamp.date()):
        raise ValueError('timestamp mismatch')
    if not math.isfinite(x['spot']) or x['spot'] <= 0:
        raise ValueError('invalid spot')
    if _regular(stamp) and not fresh_spot(stamp,x.get('spot_time')):
        raise ValueError('missing or stale spot reference')
    for code, row in x['rows'].items():
        k, side = row['strike'], row['side']
        if side not in SIDES or k <= 0 or code != row['contractSymbol']:
            raise ValueError('invalid series')
        if code != f'{ticker}{expiry:%y%m%d}{side[0].upper()}{round(k*1000):08d}':
            raise ValueError('series mismatch')
    return x, stamp, expiry


def _regular(t):
    return 570 <= t.hour * 60 + t.minute < close(t.date())


def _reading(row, t):
    if not row:
        return
    v = row.get('volume')
    if type(v) not in (float,int) or not math.isfinite(v) or v < 0 or v != int(v):
        return
    try:
        last = _stamp(row['lastTradeDate'])
        if last.date() == t.date() and _regular(last) and last <= t:
            return int(v), last
    except (ValueError, KeyError, TypeError, AttributeError):
        return


def _empty(state='WAITING'):
    return dict(status=state, matched=0, eligible=0, resets=0, history=0,
                change=None, rate=None, median=None, threshold=None, unusual=None)


def _increments(x, old, t, prev, side, minutes):
    z = _empty('UNKNOWN')
    total = 0
    # Use the same set of strikes for both endpoints, centered on latest spot.
    def near(rows):
        return {k for k,r in rows.items() if r['side']==side and
                abs(r['strike']/x['spot'] - 1) <= .02 + 1e-12}
    pool = near(x['rows']) | near(old['rows'])
    z['eligible'] = len(pool)
    for code in pool:
        a = _reading(old['rows'].get(code), prev)
        b = _reading(x['rows'].get(code), t)
        if not a or not b:
            continue
        if b[0] < a[0] or b[1] < a[1]:
            z['resets'] += 1
            continue
        if b[0] > a[0] and b[1] <= prev:
            continue
        z['matched'] += 1
        total += b[0] - a[0]
    if z['resets'] or z['matched'] < max(3, .6*len(pool)) or total == 0:
        # Unchanged snapshots cannot distinguish stale reports from inactivity.
        return z
    z.update(status='LEARNING', change=total, rate=total/minutes)
    return z


def _compare(db, key, stamp, z):
    if z['rate'] is None:
        return
    rows = db.execute("""SELECT day,rate FROM activity
        WHERE bucket=? AND day<? ORDER BY day DESC""",(key,str(stamp.date())))
    by_day = {}
    for day, rate in rows:
        if len(by_day) == 60 and day not in by_day:
            break
        by_day.setdefault(day, []).append(rate)
    sample = [median(v) for v in by_day.values()]
    z['history'] = len(sample)
    if len(sample) >= 20:
        center = median(sample)
        mad = median(abs(v-center) for v in sample)
        bound = max(10., 3*center, center+4*1.4826*mad)
        high = z['rate'] >= bound
        z.update(median=center, threshold=bound, unusual=high,
                 status='UNUSUAL' if high else 'NORMAL')
    db.execute("INSERT OR IGNORE INTO activity VALUES(?,?,?,?)",
               (key, str(stamp.date()), stamp.isoformat(), z['rate']))


def scan(root, path):
    """Evaluate as of path.received. Caller must check current feed age separately."""
    out = dict(status='WAITING',symbol=None,expiry=None,received=None,
               minutes=None,call=_empty(),put=_empty())
    try:
        path = Path(path)
        x, now, expiry = _load(path)
        sym = x['symbol']
        out.update(symbol=sym,expiry=str(expiry),received=now.isoformat())
        if not _regular(now):
            return dict(out, reason='Outside regular session')
        dte = (expiry-now.date()).days
        if not 1 <= dte <= 7:
            raise ValueError('unsupported expiry')
        earlier = sorted(p for p in path.parent.glob(f'{sym}_{expiry}_*.json')
                         if p.name < path.name)
        if not earlier:
            return dict(out,reason='No earlier snapshot')
        old, prev, _ = _load(earlier[-1])
        minutes = (now-prev).total_seconds()/60
        out['minutes'] = minutes
        if not _regular(prev) or not 3 <= minutes <= 8:
            return dict(out,reason='Need adjacent regular snapshots 3 to 8 minutes apart')
        band = '1' if dte==1 else '2-4' if dte<=4 else '5-7'
        slot = (now.hour*60+now.minute)//15
        with closing(sqlite3.connect(Path(root)/'activity.sqlite3',timeout=2)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS activity (
                bucket TEXT, day TEXT, stamp TEXT, rate REAL,
                PRIMARY KEY(bucket,day,stamp))""")
            for side in SIDES:
                z = _increments(x,old,now,prev,side,minutes)
                key = f'{sym}/{side}/{band}/{slot}'
                _compare(db,key,now,z)
                out[side] = z
        states = {out[s]['status'] for s in SIDES}
        out['status'] = next(v for v in ('UNUSUAL','UNKNOWN','LEARNING','NORMAL') if v in states)
        if 'UNKNOWN' in states:
            out['reason'] = 'Insufficient matching, reset or unchanged volume'
        return out
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error,AttributeError,OverflowError) as exc:
        return dict(out,status='UNKNOWN',reason=type(exc).__name__,
                    call=_empty('UNKNOWN'),put=_empty('UNKNOWN'))
