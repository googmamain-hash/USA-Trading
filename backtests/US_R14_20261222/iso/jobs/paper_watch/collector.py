from universe import STOCKS,ETFS
"""Public-data collector, independent of paper decision loop."""
import json,sys,time
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
from pathlib import Path
import math
import yfinance as yf
import pandas as pd
from books import close
from scanner import fresh_spot
from options_feed import collect
from source import save,now,ET
from core import ROOT
SYMBOLS=('SPY','QQQ','IWM')
def minute(t):return t.hour*60+t.minute
def reference(frame,start):
 if frame.empty or frame.index.tz is None:raise ValueError('no dated spot')
 series=frame.Close.copy()
 series.index=series.index.tz_convert(ET)
 if series.index.has_duplicates:raise ValueError('duplicate spot')
 ref=start.replace(second=0,microsecond=0)-timedelta(minutes=1)
 if minute(start)<570:
  d=start.date()-timedelta(days=1)
  while not close(d):d-=timedelta(days=1)
  ref=datetime(d.year,d.month,d.day,tzinfo=ET)+timedelta(minutes=close(d)-1)
 elif minute(start)<571:raise ValueError('opening minute incomplete')
 value=float(series.loc[ref])
 if not math.isfinite(value) or value<=0:raise ValueError('bad spot')
 return value,ref.isoformat()
def bands(raw):
 spot=raw['spot']; strikes={}
 for row in raw['rows'].values():
  k=row['strike'];oi=row.get('openInterest')
  item=strikes.setdefault(k,dict(strike=k,call=None,put=None))
  if isinstance(oi,(int,float)) and oi>=0 and float(oi).is_integer():item[row['side']]=int(oi)
 return [strikes[k] for k in sorted(sorted(strikes,key=lambda k:(abs(k-spot),k))[:7])]
def fetch(sym):
 t=now(); end=close(t.date())
 if not end or minute(t)>=end:raise ValueError('closed')
 client=yf.Ticker(sym)
 exps=sorted(e for e in client.options if str(t.date())<e<=str(t.date()+timedelta(days=7)))
 if not exps:raise ValueError('no expiry')
 start=now()
 price,stamp=reference(client.history(period='5d',interval='1m',auto_adjust=False,prepost=False,timeout=10),start)
 out=collect(ROOT,exps[0],now(),price,sym,stamp)
 if out['status']!='OK':return out
 received=datetime.fromisoformat(out['received']).astimezone(ET)
 if received.date()!=start.date() or minute(received)>=end or (minute(start)<570)!=(minute(received)<570):
  return dict(status='UNKNOWN',reason='Session boundary crossed')
 if minute(start)>=570 and not fresh_spot(received,stamp):
  return dict(status='UNKNOWN',reason='Spot and chain timestamps do not match')
 p=ROOT/'options'/str(start.date())/out['filename']
 raw=json.loads(p.read_text())
 out['oi_bands']=bands(raw)
 if minute(start)<570:
  out.update(status='REFERENCE ONLY',scan={'status':'WAITING'})
 else:
  from scanner import scan
  out['scan']=scan(ROOT,p)
 return out
def pull(symbols=SYMBOLS):
 for s in symbols:
  try:o=fetch(s)
  except Exception as exc:o=dict(status='UNKNOWN',reason=type(exc).__name__)
  o['checked']=now().isoformat()
  save(ROOT/f'{s}_latest.json',json.dumps(o,allow_nan=False))
  print(s,o['status'],o.get('rows'),o.get('reason',''),flush=True)
def market(t,symbols=SYMBOLS):
 out={}
 for s in symbols:
  p=ROOT/f'{s}_latest.json'
  try:
   o=json.loads(p.read_text())
   dt=datetime.fromisoformat(o.get('received') or o['checked'])
   if dt.date()!=t.date() or dt>t+timedelta(seconds=5):raise ValueError
   if minute(t)>=570 and ((t-dt).total_seconds()>600 or minute(dt)<570 or minute(t)>=close(t.date())):
    o.update(status='STALE',scan={'status':'UNKNOWN'})
   if o.get('status')=='OK' and not fresh_spot(dt,o.get('spot_time')):
    o.update(status='STALE',scan={'status':'UNKNOWN'})
   for k in ('atm_call','atm_put'):
    leg=o.get(k)
    if leg and (o['status']!='OK' or leg['spread'] is None or leg['volume'] is None):
     for field in ('iv','delta','gamma','theta','vega'):leg[field]=None
   out[s]=o
  except (OSError,ValueError,KeyError,TypeError):out[s]=dict(status='UNKNOWN')
 return out
def due(t,last):
 m=minute(t)
 if m<570:
  # Retry missing premarket chains at most once per 5-minute bucket.
  slot=('ref',m//5)
  if slot==last:return last,()
  return slot,tuple(s for s,o in market(t).items() if o['status']=='UNKNOWN')
 if m==570:return last,()
 slot=('regular',(m-571)//5)
 return slot,() if slot==last else SYMBOLS

from supervisor import child_guard,beat
if __name__=='__main__':
 child_guard()
 last=None
 while True:
  beat()
  t=now();m=minute(t);end=close(t.date())
  if not end or m>=end:break
  last,symbols=due(t,last)
  if symbols:pull(symbols)
  if '--watch' not in sys.argv:break
  time.sleep(10 if m>=569 else 45)
