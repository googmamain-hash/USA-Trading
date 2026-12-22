from core import *
import yfinance as yf
from datetime import datetime,timedelta
from zoneinfo import ZoneInfo
import json,time,sys,html,os
ET=ZoneInfo('America/New_York')
def now():return datetime.now(ET)
def save(p,data):
 tmp=p.with_suffix('.tmp')
 tmp.write_text(data,encoding='utf8')
 os.replace(tmp,p)
def snapshot(t):
 p=ROOT/f'oi_{t.date()}.json'
 if not p.exists():
  if (t.hour,t.minute)>=(9,30):return None,None
  ticker=yf.Ticker('SPY')
  dates=sorted(d for d in ticker.options if str(t.date())<d<=str(t.date()+timedelta(days=7)))
  if not dates:return None,None
  chain=ticker.option_chain(dates[0])
  g=pd.concat([chain.calls.assign(type='call'),chain.puts.assign(type='put')])[['type','strike','openInterest']].rename(columns={'openInterest':'open_interest'})
  stamp=now()
  if stamp.date()!=t.date() or (stamp.hour,stamp.minute)>=(9,30) or g.groupby('type').open_interest.sum().reindex(['call','put']).fillna(0).min()<=0:return None,None
  save(p,json.dumps(dict(expiry=dates[0],received=stamp.isoformat(),rows=json.loads(g.to_json(orient='records')))))
 obj=json.loads(p.read_text())
 stamp=datetime.fromisoformat(obj['received']).astimezone(ET)
 if stamp.date()!=t.date() or stamp>now() or (stamp.hour,stamp.minute)>=(9,30) or not str(t.date())<obj['expiry']<=str(t.date()+timedelta(days=7)):return None,None
 g=pd.DataFrame(obj.pop('rows'))
 vals=g.open_interest.dropna()
 if not (np.isfinite(vals).all() and (vals>=0).all() and (vals%1==0).all() and np.isfinite(g.strike).all() and (g.strike>0).all()) or g.duplicated(['type','strike']).any():return None,None
 return g,obj
def bars():
 a=yf.download(NAMES,period='5d',interval='1m',prepost=False,auto_adjust=False,progress=False,threads=True,timeout=8)
 if a.empty or a.index.tz is None:raise ValueError('no timestamped feed')
 for sym in NAMES:
  if ('Close',sym) not in a or a['Close',sym].isna().all():
   fix=yf.Ticker(sym).history(period='5d',interval='1m',auto_adjust=False,prepost=False,timeout=8)
   if fix.empty:raise ValueError('missing symbol '+sym)
   for k in ['Open','Close']:a[k,sym]=fix[k].reindex(a.index)
 a.index=a.index.tz_convert(ET)
 return a
def prices(a,t,m):
 d=t.replace(hour=m//60,minute=m%60,second=0,microsecond=0)
 b=a['Close'].loc[d,NAMES]
 if b.ndim!=1 or not np.isfinite(b).all() or (b<=0).any():raise ValueError('incomplete minute')
 return b
def evaluate(a,t,g):
 m=t.hour*60+t.minute
 if not 601<=m<=956 or t.weekday()>4:raise ValueError('outside decision window')
 end=min(m-1,954)
 last=prices(a,t,end);old=prices(a,t,end-30)
 ret=last/old-1
 r=assess(ret.to_dict(),g,last.SPY)
 r.update(asof='%02d:%02d'%divmod(end,60),spot=float(last.SPY),returns_bp=(ret*10000).round(2).to_dict())
 r['state']='UNKNOWN' if r['flag'] is None else ('PREVIEW' if end<954 else 'SHADOW')
 return r
