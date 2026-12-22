"""Run once, --watch this session, or --daily in the foreground across sessions."""
from core import ROOT,NAMES
from source import now,snapshot,bars,evaluate,save,prices,ET
from books import decision,report,settle,close
from collector import market
from health import audit
from volatility import read
from stock_panel import panel
from supervisor import Supervisor,active
from simulator import update
from comparison import compare
from desk import desk
import lab,feed_check
from regime import decide,review
import subprocess,os
from datetime import datetime
import sys,time,json
def wall(t):return t.hour*60+t.minute
def cycle():
 t=now();m=wall(t);end=close(t.date())
 r=dict(state='CLOSED',flag=None)
 if not end or m>=end:return r
 try:g,meta=snapshot(t)
 except Exception as exc:
  g=meta=None;r['error']='OI '+type(exc).__name__
 r.update(oi=meta,state='WAITING' if meta else 'UNKNOWN')
 if meta:r.update(chain_rows=len(g),chain_totals=g.groupby('type').open_interest.sum().to_dict())
 if m<571:return r
 start=now()
 a=bars()
 finish=now()
 if start.date()!=finish.date() or t.date()!=start.date():raise ValueError('date change')
 if wall(finish)>=end:return dict(state='CLOSED',flag=None)
 if 601<=wall(start)<=956 and end==960:
  try:
   f=evaluate(a,start,g)
   r.update(f,bar_day=str(start.date()))
   if wall(start)>=955:
    record=decision(ROOT,start,now(),r)
    if record is None:r.update(state='MISSED',flag=None)
    else:r.update(record)
  except (KeyError,ValueError) as e:r.update(state='UNKNOWN',flag=None,error='Incomplete price minute')
 elif end!=960:r.update(state='EARLY CLOSE')
 elif m>956:r.update(state='WINDOW CLOSED')
 settle(ROOT,a,start)
 return r
_journal_key=None
def publish(r):
 global _journal_key
 from dashboard import render
 t=now()
 data=market(t)
 r.update(time=t.isoformat(),market=data,options=data['SPY'])
 for field,fn in [('books',lambda:report(ROOT)),('vol',lambda:read(t)),('health',lambda:audit(ROOT,t)),('stocks',lambda:panel(t))]:
  try:r[field]=fn()
  except Exception as exc:r[field]=dict(error=type(exc).__name__)
 try:
  stamp=now()
  if stamp.date()!=t.date():raise ValueError('Date rollover')
  choice=decide(ROOT,stamp,r)
 except Exception as exc:choice=dict(status='UNAVAILABLE',reason=type(exc).__name__)
 try:r['simulation']=update(ROOT,t)
 except Exception as exc:r['simulation']=dict(error=type(exc).__name__)
 try:
  from journal import export
  key=(str(t.date()),tuple((i['symbol'],i['status']) for i in r['simulation'].get('rows',[])))
  if key!=_journal_key:
   export(ROOT,t)
   _journal_key=key
 except Exception as exc:r['simulation']['error']='CSV export deferred / '+type(exc).__name__
 try:r['comparison']=compare(ROOT,t,r['simulation'])
 except Exception as exc:r['comparison']={'error':type(exc).__name__}
 try:r['selector']=review(ROOT,t,r,choice)
 except Exception as exc:r['selector']=dict(status='UNAVAILABLE',reason=type(exc).__name__)
 try:r['desk']=desk()
 except Exception:r['desk']={'issues':['Project state unavailable']}
 try:
  stamp=now()
  if stamp.date()!=t.date():raise ValueError('Date rollover')
  r['lab']=lab.run(ROOT,stamp,choice,r['desk'])
 except Exception as exc:r['lab']=dict(status='BLOCKED / '+type(exc).__name__)
 try:r['lab']['review']=lab.research(ROOT,t)
 except Exception as exc:r['lab']['status']='Review unavailable / '+type(exc).__name__
 try:r['feed']=feed_check.status(t,{**data,**market(t,feed_check.STOCKS)},r.get('vol',{}))
 except Exception:r['feed']=dict(state='UNAVAILABLE',received=0,dns=0,volatility=False)
 txt=json.dumps(r,allow_nan=False)
 with (ROOT/'observations.jsonl').open('a',encoding='utf8') as f:f.write(txt+'\n')
 save(ROOT/'latest.json',txt)
 save(ROOT/'board.html',render(r))
 if os.environ.get('WATCH_HEARTBEAT'):(ROOT/'.monitor.beat').touch()
 print(t.isoformat(),r['state'],r.get('error',''),flush=True)
def run():
 mode='daily' if '--daily' in sys.argv else 'watch' if '--watch' in sys.argv else 'once'
 svc=Supervisor(ROOT,mode)
 try:
  while True:
   t=now();end=close(t.date())
   status=svc.check(t,end)
   if mode=='daily' and not active(t,mode,end):
    # Never collect in the closed window. Refresh status for the local page.
    r=dict(state='WAITING' if end and wall(t)<480 else 'CLOSED',flag=None)
   else:
    try:r=cycle()
    except Exception as exc:r=dict(state='UNKNOWN',flag=None,error=type(exc).__name__)
   r['supervision']=status
   if status['state']=='DEGRADED':
    r['error']='Worker recovery pending. Extended cooldown after repeated failures.'
   try:publish(r)
   except Exception as exc:
    print('Dashboard refresh failed',type(exc).__name__,flush=True)
    if mode=='once':raise
   t=now();m=wall(t)
   if mode=='once' or (mode=='watch' and m>=close(t.date())):break
   delay=12 if 953<=m<=956 else 55 if 570<=m<960 else 120
   if mode!='daily':
    time.sleep(delay)
   else:
    for _ in range(delay):
     if (ROOT/'stop.request').exists():
      (ROOT/'stop.request').unlink(missing_ok=True)
      return
     time.sleep(1)
 except KeyboardInterrupt:pass
 finally:
  svc.stop()
if __name__=='__main__':
 if os.name=='nt':
  import msvcrt
  guard=(ROOT/'.running').open('a+b')
  try:msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
  except OSError:raise SystemExit(73)
 if '--daily' in sys.argv and not os.environ.get('WATCH_HEARTBEAT'):(ROOT/'stop.request').unlink(missing_ok=True)
 run()
