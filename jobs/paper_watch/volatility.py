"""Daily volatility context and matched-minute checks. Independent of the price and chain workers."""
from books import close,ET
from core import ROOT
from source import save,now
from datetime import timedelta,datetime
import json,sys,time,math
import pandas as pd,numpy as np,yfinance as yf

def state(v,m,r):
 if v>=m:return 'Inverted / RV above' if r>v else 'Inverted / RV below or equal'
 return 'Upward / RV above' if r>v else 'Upward / RV below or equal'
def history_dates(t):
 d=t.date();dates=[]
 while len(dates)<21:
  d-=timedelta(days=1)
  if close(d):dates.append(str(d))
 return dates[::-1]
def daily(data,dates):
 p=data['SPY'].reindex(dates)
 v=float(data['^VIX'].loc[dates[-1]]);m=float(data['^VIX3M'].loc[dates[-1]])
 if len(p)!=21 or not np.isfinite([*p,v,m]).all() or min(*p,v,m)<=0:raise ValueError('invalid close')
 returns=np.diff(np.log(p))
 rv=float(returns.std(ddof=1)*np.sqrt(252)*100)
 return dict(date=dates[-1],vix=v,vix3m=m,ratio=v/m,rv20=rv,rv5=float(returns[-5:].std(ddof=1)*np.sqrt(252)*100),gap=v-rv,state=state(v,m,rv))
def sync(a,b,t):
 if a.index.tz is None or b.index.tz is None or a.index.has_duplicates or b.index.has_duplicates:return {}
 idx=a.index.tz_convert(ET).intersection(b.index.tz_convert(ET))
 floor=t.replace(second=0,microsecond=0)
 idx=idx[(idx<floor)&(idx>=t.replace(hour=9,minute=30,second=0,microsecond=0))]
 if not len(idx) or not 570<=t.hour*60+t.minute<close(t.date()):return {}
 d=idx.max()
 if d.second or d.microsecond or (t-d).total_seconds()>240:return {}
 v=float(a.loc[d]);m=float(b.loc[d])
 if not np.isfinite([v,m]).all() or min(v,m)<=0:return {}
 return dict(bar=d.isoformat(),vix=v,vix3m=m,ratio=v/m)
def fetch(t):
 dates=history_dates(t)
 cache=ROOT/('daily_'+dates[-1]+'.json')
 o=dict(requested=t.isoformat(),daily={},intraday={},issues=[])
 try:
  if cache.exists():o['daily']=json.loads(cache.read_text())
  else:
   data={}
   for k in ['SPY','^VIX','^VIX3M']:
    p=yf.Ticker(k).history(period='3mo',auto_adjust=False,timeout=9).Close
    p.index=p.index.strftime('%Y-%m-%d')
    data[k]=p
   o['daily']=daily(data,dates)
   save(cache,json.dumps(o['daily'],allow_nan=False))
 except Exception as e:o['issues'].append('Daily '+type(e).__name__)
 start=now()
 if 571<=start.hour*60+start.minute<close(start.date()):
  try:
   pair=[yf.Ticker(k).history(period='1d',interval='1m',auto_adjust=False,timeout=8).Close for k in ['^VIX','^VIX3M']]
   o['intraday']=sync(*pair,start)
   if not o['intraday']:o['issues'].append('No aligned fresh minute')
  except Exception as e:o['issues'].append('Minute '+type(e).__name__)
 o['received']=now().isoformat()
 return o
def read(t):
 try:
  o=json.loads((ROOT/'vol_latest.json').read_text())
  if o['daily'].get('date')!=history_dates(t)[-1]:o['daily']={}
  if o['intraday']:
   age=(t-datetime.fromisoformat(o['intraday']['bar'])).total_seconds()
   if not 60<=age<=240 or t.hour*60+t.minute>=close(t.date()):o['intraday']={}
  return o
 except (OSError,ValueError,KeyError,TypeError):return {}
from supervisor import child_guard,beat
if __name__=='__main__':
 child_guard()
 while True:
  beat()
  t=now()
  if not close(t.date()) or t.hour*60+t.minute>=close(t.date()):break
  o=fetch(t);s=json.dumps(o,allow_nan=False)
  save(ROOT/'vol_latest.json',s)
  with (ROOT/f'vol_{t.date()}.jsonl').open('a',encoding='utf8') as f:f.write(s+'\n')
  print(s,flush=True)
  if '--watch' not in sys.argv:break
  time.sleep(90 if t.hour*60+t.minute>=570 or not o['daily'] else 300)
