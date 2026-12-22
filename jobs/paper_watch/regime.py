"""Frozen SPY paper selector. Never orders or modifies the comparison arms."""
from datetime import datetime
from html import escape
from math import isfinite
import json
from books import ET, close, lock
from core import NAMES
from audit_selector import summarize

def minute(t):
    return t.hour*60+t.minute

def number(x):
    return type(x) in (int,float) and isfinite(x)

def classify(t, obs):
    ret = obs.get('returns_bp',{})
    if not isinstance(ret,dict) or set(ret)!=set(NAMES) or not all(map(number,ret.values())):
        return dict(regime='UNKNOWN',route='CASH',reason='Incomplete breadth')
    try:
        bar = datetime.strptime(obs['asof'],'%H:%M')
        label = t.replace(hour=bar.hour,minute=bar.minute,second=0,microsecond=0)
        if obs['bar_day']!=str(t.date()) or not 60 <= (t-label).total_seconds() <= 150:
            raise ValueError()
        v=obs['vol']['intraday']
        stamp=datetime.fromisoformat(v['bar']).astimezone(ET) if datetime.fromisoformat(v['bar']).tzinfo else None
        if not stamp or stamp.date()!=t.date() or not 60 <= (t-stamp).total_seconds() <= 240:
            raise ValueError()
        if any(not number(v[k]) or v[k]<=0 for k in ('vix','vix3m')):
            raise ValueError()
    except (ValueError,TypeError,KeyError,OverflowError):
        return dict(regime='UNKNOWN',route='CASH',reason='Missing or stale price or volatility bar')
    up=sum(x>0 for x in ret.values())
    down=sum(x<0 for x in ret.values())
    info=dict(up=up,down=down,returns_bp=ret,price_bar=label.isoformat(),vol_bar=stamp.isoformat(),
              vix=v['vix'],vix3m=v['vix3m'],oi_ratio=obs.get('ratio') if number(obs.get('ratio')) else None)
    if v['vix']>=v['vix3m']:
        return dict(info,regime='INVERTED',route='CASH',reason='Volatility curve flat or inverted')
    if up>=8 and min(ret['SPY'],ret['QQQ'])>=20:
        return dict(info,regime='UP',route='CALL',reason='Broad rise')
    if down>=8 and max(ret['SPY'],ret['QQQ'])<=-20:
        return dict(info,regime='DOWN',route='PUT',reason='Broad decline')
    return dict(info,regime='MIXED',route='CASH',reason='No broad trend')

def decide(root,t,obs):
    if t.tzinfo is None:raise ValueError('aware timestamp required')
    t=t.astimezone(ET)
    if close(t.date())!=960:return dict(status='NO FULL SESSION')
    if minute(t)<631:return dict(status='WAITING')
    path=root/f'regime_{t.date()}.json'
    if path.exists():
        record=json.loads(path.read_text())
    elif minute(t)>=634:
        record=lock(path,dict(status='MISSED',route='CASH',regime='UNKNOWN',reason='Window missed',at=t.isoformat()))
    else:
        record=lock(path,dict(classify(t,obs),status='LOCKED',at=t.isoformat()))
    stamp=datetime.fromisoformat(record['at'])
    if stamp.tzinfo is None or stamp>t or stamp.astimezone(ET).date()!=t.date():
        raise ValueError('invalid decision date')
    if record['status']=='LOCKED' and not 631<=minute(stamp.astimezone(ET))<634:
        raise ValueError('outside decision window')
    return record

def score(record, ticket, paired):
    if record.get('status')!='LOCKED':return dict(state='NO DECISION')
    route=record['route']
    if route=='CASH':
        if record['regime']=='UNKNOWN':return dict(state='INPUT GAP')
        return dict(state='CASH',net=0)
    if route not in ('CALL','PUT') or ticket.get('symbol')!='SPY':
        return dict(state='INVALID')
    if ticket.get('side')!=route.lower():return dict(state='INVALID')
    if ticket.get('replay'):return dict(state='REPLAY EXCLUDED')
    if ticket.get('status')!='CLOSED':return dict(state=ticket.get('status','UNKNOWN'))
    at=datetime.fromisoformat(record['at'])
    entry=datetime.fromisoformat(ticket['entry']).astimezone(ET)
    if entry<=at or entry.date()!=at.astimezone(ET).date() or not 636<=minute(entry)<639:
        return dict(state='INVALID ENTRY')
    result=dict(state='CLOSED',net=ticket['net'],cost=ticket['cost'])
    if paired.get('sample')=='Forward' and paired.get('symbol')=='SPY':
        other=paired['bear' if route=='CALL' else 'bull']
        result.update(opposite=other,lift=round(ticket['net']-other,6))
    return result

def review(root,t,obs,record):
    from simulator import ticket
    route=record.get('route')
    picked={}
    if route in ('CALL','PUT'):
        picked=ticket(root,'SPY',t,route.lower())
    pair=next((x for x in obs.get('comparison',{}).get('rows',[]) if x['symbol']=='SPY'),{})
    outcome=score(record,picked,pair)
    if outcome['state'] in ('CLOSED','CASH','SKIPPED','UNPRICED','REPLAY EXCLUDED','INPUT GAP'):
        outcome=lock(root/f'regime_result_{t.date()}.json',outcome)
    return dict(record,outcome=outcome,history=summarize(root))

def panel(data):
    if not data:return ''
    def val(x):return escape(str(x if x is not None else '—'))
    outcome=data.get('outcome',{})
    h=data.get('history',{})
    return f"""<section><h2>SPY · Paper strategy selection</h2>
    <p>10:31 ET decision · {val(data.get('status'))} · {val(data.get('regime'))} · {val(data.get('route'))}</p>
    <p>{val(data.get('reason'))} · Rising {val(data.get('up'))} · Falling {val(data.get('down'))} · OI ratio (context only) {val(data.get('oi_ratio'))}</p>
    <p>{val(outcome.get('state'))} · Net USD {val(outcome.get('net'))} · Matched opposite USD {val(outcome.get('opposite'))}</p>
    <p>Forward history · {val(h.get('days'))} dates · {val(h.get('closed'))} closed · {val(h.get('matched'))} matched · Mean advantage vs opposite USD {val(h.get('average_lift'))}</p>
    <p>{val(' · '.join(str(k)+' '+str(v) for k,v in h.get('counts',{}).items()) or 'No outcomes yet')}</p></section>"""
