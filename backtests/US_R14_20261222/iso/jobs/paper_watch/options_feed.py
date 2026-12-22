from universe import STOCKS,ETFS
"""ETF option observations for paper research. No order or alert functions.

Model conventions: European Black-Scholes, constant vendor IV, zero rates and
dividends. Theta per calendar day and vega per volatility point, per share.
https://www.optionseducation.org/advancedconcepts/black-scholes-formula
"""
from datetime import datetime, date, time, timedelta
import json
import math
from pathlib import Path
from statistics import median
from time import monotonic
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf

ET = ZoneInfo("America/New_York")
WARNING = ("Yahoo data may be delayed or stale. Last trade is not a quote timestamp. "
           "Volume covers dated trades only. No inference about buyer direction. "
           "Greeks are European estimates with zero rates and dividends, ignoring early "
           "exercise. Theta per day, vega per IV point, per share. No fill guarantee.")


def number(v):
    try:
        v = float(v)
        return v if math.isfinite(v) else None
    except (ValueError, TypeError):
        return None


def greeks(spot, strike, iv, years, side):
    empty = dict.fromkeys(['delta', 'gamma', 'theta', 'vega'])
    if years <= 0 or iv is None or not 0.0001 < iv < 10:
        return empty
    root = math.sqrt(years)
    d1 = (math.log(spot/strike) + .5*iv*iv*years)/(iv*root)
    pdf = math.exp(-.5*d1*d1)/math.sqrt(2*math.pi)
    cdf = .5*(1 + math.erf(d1/math.sqrt(2)))
    return dict(delta=cdf if side == "call" else cdf-1,
                gamma=pdf/(spot*iv*root), theta=-spot*pdf*iv/(2*root*365),
                vega=spot*pdf*root/100)


def _rows(chain, expiry, symbol="SPY"):
    rows = {}
    for side, frame in [('call', chain.calls), ('put', chain.puts)]:
        if frame is None or frame.empty:
            raise ValueError('incomplete chain')
        # Preserve Yahoo fields, with missing observations stored as JSON null.
        for row in json.loads(frame.to_json(orient='records', date_format='iso', double_precision=15)):
            code, strike = row['contractSymbol'], number(row['strike'])
            if not strike or strike <= 0:
                raise ValueError('invalid strike')
            expected = f"{symbol}{expiry:%y%m%d}{side[0].upper()}{round(strike*1000):08d}"
            if code != expected or code in rows:
                raise ValueError('contract mismatch')
            rows[code] = dict(row, side=side)
    return rows


def _volume(row, stamp):
    vol = number(row.get('volume'))
    if vol is None or vol < 0 or not vol.is_integer():
        return None
    try:
        last = pd.Timestamp(row.get('lastTradeDate')).tz_convert(ET)
        if (last.date() == stamp.date() and time(9,30) <= last.time() <= time(16)
                and last <= stamp and stamp.weekday() < 5):
            return int(vol)
    except (TypeError, ValueError, AttributeError):
        pass
    return None


def _summary(rows, stamp, expiry, spot, prior):
    years = (datetime.combine(expiry, time(16), ET).timestamp()-stamp.timestamp())/(365*86400)
    spreads = []
    result = dict(rows=len(rows), matched=0, resets=0, liquid=0, median_spread=None)
    prev = prior.get('rows', {})
    since = datetime.fromisoformat(prior['received']) if prior else None
    result['previous'] = prior.get('received')
    for side in ('call', 'put'):
        vol, changes, options = [], [], []
        for code, row in rows.items():
            if row['side'] != side:
                continue
            strike = float(row['strike'])
            b, a = number(row.get('bid')), number(row.get('ask'))
            spread = 2*(a-b)/(a+b) if b and a and a >= b > 0 else None
            if spread is not None:
                spreads.append(spread)
                result['liquid'] += int(spread <= .20)
            v, change = _volume(row, stamp), None
            if v is not None:
                vol.append(v)
                old = _volume(prev[code], since) if code in prev else None
                if old is not None:
                    if old <= v:
                        change = v-old
                        changes.append(change)
                        result['matched'] += 1
                    else:
                        result['resets'] += 1
            iv = number(row.get('impliedVolatility'))
            if iv is None or not .0001 < iv < 10:
                iv = None
            options.append(dict(strike=strike, bid=b, ask=a, spread=spread, iv=iv,
                                volume=v, change=change, last_trade=row.get('lastTradeDate'),
                                contract=code))
        atm = min(options, key=lambda x: (abs(x['strike']-spot), x['strike']))
        model_iv = atm['iv'] if atm['spread'] is not None and atm['volume'] is not None else None
        atm.update(greeks(spot, atm['strike'], model_iv, years, side))
        result.update({'atm_'+side: atm, side+'_volume': sum(vol) if vol else None,
                       side+'_change': sum(changes) if changes else None,
                       side+'_dated': len(vol), side+'_matched': len(changes)})
    result['median_spread'] = median(spreads) if spreads else None
    result['valid_quotes'] = len(spreads)
    return result


def collect(root, expiry, now, spot, symbol="SPY", spot_time=None):
    """Save the requested exact chain. OK only confirms collection, never freshness."""
    out = dict(status='UNKNOWN', expiry=str(expiry), received=None, spot=number(spot),
               rows=0, matched=0, resets=0, call_volume=None, put_volume=None,
               call_change=None, put_change=None, liquid=0, median_spread=None,
               atm_call=None, atm_put=None, warning=WARNING)
    try:
        if symbol not in ETFS+STOCKS:raise ValueError('symbol')
        if not now.tzinfo or not out['spot'] or out['spot'] <= 0:
            raise ValueError('spot or clock')
        start = now.astimezone(ET)
        day = date.fromisoformat(expiry)
        if expiry != day.isoformat() or day < start.date():
            raise ValueError('expiry')
        clock = monotonic()
        chain = yf.Ticker(symbol).option_chain(expiry)
        stamp = start + timedelta(seconds=monotonic()-clock)
        if stamp.date() != start.date() or datetime.combine(day,time(16),ET) <= stamp:
            raise ValueError('expired')
        out['received'] = stamp.isoformat()
        rows = _rows(chain, day, symbol)
        directory = Path(root)/'options'/start.date().isoformat()
        directory.mkdir(parents=True, exist_ok=True)
        files = sorted(directory.glob(f'{symbol}_{expiry}_*.json'))
        prior = json.loads(files[-1].read_text(encoding='utf8')) if files else {}
        if prior:
            previous = datetime.fromisoformat(prior['received'])
            if previous >= stamp or previous.date() != stamp.date() or prior['expiry'] != expiry:
                raise ValueError('snapshot chronology')
        summary = _summary(rows, stamp, day, out['spot'], prior)
        payload = dict(symbol=symbol, spot_time=spot_time, expiry=expiry, received=stamp.isoformat(),
                       spot=out['spot'], rows=rows, summary=summary)
        path = directory/f'{symbol}_{expiry}_{stamp:%H%M%S%f}.json'
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(payload, allow_nan=False), encoding='utf8')
        tmp.replace(path)
        out.update(summary, status='OK',symbol=symbol,spot_time=spot_time,filename=path.name)
    except Exception as exc:
        out['reason'] = type(exc).__name__
    return out
