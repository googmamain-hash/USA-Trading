"""Unconditional spread execution diagnostic. Local raw snapshots only."""
from datetime import datetime,timedelta
from pathlib import Path
import json,math
from books import ET,close,lock
from universe import STOCKS,ETFS
from scanner import _load,_reading
from options_feed import greeks
NAMES=ETFS+STOCKS
STAGES=(('signal',631),('entry',636),('exit',696))
FEE=2*(2+0.64)
class Reject(Exception):pass
def require(cond,msg):
 if not cond:raise Reject(msg)
def price(v):
 return type(v) in (int,float) and math.isfinite(v) and v>0
def quote(row,t,stage):
 require(row.get('contractSize')=='REGULAR' and row.get('currency')=='USD','unsupported multiplier or currency')
 b,a=row.get('bid'),row.get('ask')
 require(price(b) and price(a) and a>=b,'missing or crossed market')
 read=_reading(row,t)
 require(read and read[0]>0 and (t-read[1]).total_seconds()<=300,'stale or undated trade')
 require(stage=='exit' or a-b<=.1*(a+b)+1e-9,'spread too wide')
 return dict(bid=b,ask=a,mid=(a+b)/2,trade=row['lastTradeDate'],iv=row.get('impliedVolatility'))
def select(raw,side='call'):
 k=raw['spot']
 calls=[(r['strike'],code) for code,r in raw['rows'].items() if r['side']==side]
 require(len(calls)>=2,'insufficient strikes')
 a,b=[min(calls,key=lambda item:(round(abs(item[0]-k*f),9),item[0])) for f in (1,1.01 if side=='call' else .99)]
 if side=='put':a,b=b,a
 require(b[0]>a[0],'strikes coincide')
 return dict(low=a[0],high=b[0],buy=a[1] if side=='call' else b[1],sell=b[1] if side=='call' else a[1],expiry=raw['expiry'])
def evaluate(raw,t,expiry,stage,r):
 require(1<=(expiry-t.date()).days<=7 and raw['symbol']==r['symbol'],'wrong expiry or ticker')
 side=r.get('side','call')
 keys=['low','high'] if side=='call' else ['high','low']
 fixed=select(raw,side) if stage=='signal' else r
 require(raw['expiry']==fixed['expiry'],'expiry changed')
 legs=[]
 for leg,k in zip(['buy','sell'],keys):
  row=raw['rows'].get(fixed[leg])
  require(row and row['side']==side and row['strike']==fixed[k],'exact contract absent')
  legs.append(quote(row,t,stage))
 a,b=legs
 mid=100*(a['mid']-b['mid']);width=round((fixed['high']-fixed['low'])*100,6)
 extra={stage:t.isoformat(),stage+'_quotes':legs,stage+'_spot':raw['spot']}
 if stage=='signal':return dict(extra,**fixed,status='SELECTED')
 if stage=='entry':
  debit=round(100*(a['ask']-b['bid']),6)
  require(0<debit and debit+FEE<width,'invalid net debit')
  loss=round(debit+FEE,6)
  years=(datetime.combine(expiry,datetime.min.time(),ET).replace(hour=close(expiry)//60).timestamp()-t.timestamp())/(365*86400)
  model=[greeks(raw['spot'],fixed[k],q['iv'] if price(q['iv']) else None,years,side) for k,q in zip(keys,legs)]
  for name in ('delta','gamma','vega','theta'):
   l,h=[g[name] for g in model]
   extra[name]=None if l is None or h is None else round((l-h)*100,6)
  return dict(extra,status='OPEN',debit=debit,max_loss=loss,max_gain=round(width-loss,6),breakeven=fixed['low']+loss/100 if side=='call' else fixed['high']-loss/100,entry_mid=mid)
 credit=round(100*(a['bid']-b['ask']),6)
 require(0<=credit<=width,'invalid liquidation credit')
 gross=round(mid-r['entry_mid'],6)
 net=round(credit-r['max_loss'],6)
 return dict(extra,status='CLOSED',credit=credit,net=net,mid=gross,cost=round(gross-net,6),fees=FEE)
def step(folder,sym,stage,start,asof,r):
 stop=start+timedelta(minutes=3)
 files=sorted(p for p in folder.glob(sym+'_*.json') if start.strftime('%H%M%S%f')<=p.stem.split('_')[-1]<stop.strftime('%H%M%S%f') and p.stem.split('_')[-1]<=asof.strftime('%H%M%S%f'))
 files.sort(key=lambda p:p.stem.split('_')[-1])
 result={'recorded':asof.isoformat(),'reconstructed':asof>=stop}
 try:
  if not files and asof<stop:return None
  require(files,'missing snapshot')
  result['source']=files[0].name
  raw,t,exp=_load(files[0])
  require(start<=t<stop and t<=asof,'timestamp mismatch')
  require(close(exp)>0,'non-session expiry')
  result.update(evaluate(raw,t,exp,stage,r))
 except (Reject,ValueError,KeyError,OSError,TypeError,AttributeError,OverflowError) as e:
  result.update(status='UNPRICED' if stage=='exit' else 'SKIPPED',reason=stage+' / '+(str(e) if isinstance(e,Reject) else 'invalid snapshot'))
 return result
def ticket(root,sym,t,side='call'):
 if side not in ('call','put'):raise ValueError('side')
 day=str(t.date())
 folder=root/'options'/day
 dest=root/('paper' if side=='call' else 'paper_put')/day
 r=dict(symbol=sym,side=side,status='WAITING',replay=False)
 for stage,minute in STAGES:
  start=t.replace(hour=minute//60,minute=minute%60,second=0,microsecond=0)
  if t<start:break
  file=dest/f'{sym}_{stage}.json'
  if file.exists():event=json.loads(file.read_text())
  else:
   event=step(folder,sym,stage,start,t,r)
   if event is None:break
   dest.mkdir(exist_ok=True,parents=True)
   event=lock(file,event)
  if datetime.fromisoformat(event['recorded'])>t:break
  r.update(event);r['replay']|=event['reconstructed']
  if r['status'] in ('UNPRICED','SKIPPED'):break
 return r
def update(root,t):
 if t.utcoffset() is None:raise ValueError('Eastern or aware time required')
 t=t.astimezone(ET);rows=[]
 if close(t.date()):
  for s in NAMES:
   try:rows.append(ticket(Path(root),s,t))
   except (KeyError,ValueError,TypeError,OSError) as e:rows.append(dict(symbol=s,status='ERROR',reason=type(e).__name__))
 counts={k.lower():sum(r['status']==k for r in rows) for k in ['OPEN','CLOSED','UNPRICED','SKIPPED','ERROR','SELECTED','WAITING']}
 net=sum(r['net'] for r in rows if r['status']=='CLOSED')
 loss=sum(r['max_loss'] for r in rows if r['status']=='UNPRICED')
 status='CLOSED SESSION' if not rows else 'ERROR' if counts['error'] else 'WAITING' if counts['waiting']==len(rows) else 'TRACKING' if counts['waiting']+counts['open']+counts['selected'] else 'COMPLETE'
 return dict(date=str(t.date()),status=status,rows=rows,net=round(net,6) if counts['closed'] else None,stress=round(net-loss,6) if counts['closed']+counts['unpriced'] else None,**counts)
