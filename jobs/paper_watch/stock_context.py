"""Last complete US session stock features and a tentative local event calendar.

Close-only RV20 in annualized volatility points. No lookahead or forward fill.
Earnings file age checks cannot prove freshness per issuer. Never infer an
event-free period. The source file can contain forecast dates.
"""
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
import math

import numpy as np
import pandas as pd

from books import ET, close

DATA = Path("C:/USA Trading/data")
STOCKS = tuple("NVDA AMD AVGO MU MSFT AAPL GOOGL TSLA AMZN META".split())


def _dates(day):
    values = []
    while len(values) < 21:
        day -= timedelta(days=1)
        if close(day):
            values.append(day.isoformat())
    return values[::-1]


@lru_cache(maxsize=6)
def _load(path, stamp, size, cols):
    return pd.read_parquet(path, columns=list(cols))


def _file(name, cols):
    p = DATA / name
    info = p.stat()
    return _load(p, info.st_mtime_ns, info.st_size, cols), datetime.fromtimestamp(info.st_mtime, ET)


def _features(frame, dates):
    result = {}
    raw = frame[frame.date.isin(dates)]
    for sym in STOCKS + ('SPY',):
        q = raw.loc[raw.symbol == sym].set_index('date')
        if q.index.has_duplicates or len(q) != 21:
            continue
        a = pd.to_numeric(q.close.reindex(dates), errors='coerce').to_numpy(dtype=float)
        if not np.isfinite(a).all() or min(a) <= 0:
            continue
        rv = 100 * math.sqrt(252) * float(np.std(np.diff(np.log(a)), ddof=1))
        ret = float(a[-1] / a[-2] - 1)
        if math.isfinite(ret) and math.isfinite(rv):
            result[sym] = (rv, ret)
    return result


def _events(frame, today):
    # Keep today's date until midnight even after the estimated announcement time.
    q = frame[frame.symbol.isin(STOCKS)]
    aware = q.datetime.astype(str).str.contains(r'(?:Z|[+-]\d\d:?\d\d)$', na=False)
    dates = pd.to_datetime(q.datetime.where(aware), utc=True, errors='coerce', format='mixed')
    local = dates.dt.tz_convert(ET).dt.strftime('%Y-%m-%d')
    return local[local >= today].groupby(q.symbol).min().to_dict()


def context(t):
    """JSON-safe, read-only snapshot. t must have a timezone for valid results."""
    out = {s:dict(rv20=None, spy_rv20=None, excess_bp=None, date=None,
                  earnings=None, earnings_status='UNKNOWN', earnings_file_date=None)
           for s in STOCKS}
    if t.tzinfo is None or t.utcoffset() is None:
        return out
    t = t.astimezone(ET)
    try:
        dates = _dates(t.date())
        f, _ = _file('underlying_daily.parquet', ('symbol', 'date', 'close'))
        feat = _features(f, dates)
        for sym, row in out.items():
            if 'SPY' in feat:
                row['spy_rv20'] = feat['SPY'][0]
            if sym in feat:
                row.update(rv20=feat[sym][0], date=dates[-1])
                if 'SPY' in feat:
                    delta = 10000 * (feat[sym][1] - feat['SPY'][1])
                    if math.isfinite(delta):
                        row['excess_bp'] = delta
    except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError, OverflowError):
        pass
    try:
        frame, modified = _file('earnings_sp500.parquet', ('symbol', 'datetime'))
        today = t.date().isoformat()
        events = _events(frame, today)
        stale = not timedelta(0) <= t - modified <= timedelta(days=7)
        for sym, row in out.items():
            row['earnings_file_date'] = modified.date().isoformat()
            event = events.get(sym)
            if stale:
                row['earnings_status'] = 'STALE'
            elif event:
                row.update(earnings=event, earnings_status='TODAY · VERIFY' if event==today else 'UNVERIFIED')
    except (OSError, ValueError, KeyError, TypeError, ImportError, AttributeError, OverflowError):
        pass
    return out
