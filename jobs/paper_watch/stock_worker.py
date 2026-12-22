"""Standalone paper-only stock data worker."""
import time,sys,json
from collector import pull,market,minute,now,close,ROOT,save
from universe import STOCKS
def due(t,prev):
 m=minute(t)
 if m==570 or m>=close(t.date()):return prev,()
 key=(t.date(),(m-571)//5 if m>570 else ('ref',m//5))
 if key==prev:return key,()
 if m<570:return key,tuple(s for s,v in market(t,STOCKS).items() if v['status']=='UNKNOWN')
 return key,STOCKS
def run():
 prev=None
 while True:
  beat()
  t=now()
  if minute(t)>=close(t.date()):break
  prev,symbols=due(t,prev)
  for s in symbols:
   beat()
   stamp=now()
   if stamp.date()!=t.date() or minute(stamp)>=close(t.date()) or (minute(stamp)<570)!=(minute(t)<570):break
   pull((s,))
  save(ROOT/'stock_worker.json',json.dumps({'time':now().isoformat(),'requested':list(symbols)}))
  if '--watch' not in sys.argv:break
  time.sleep(12 if minute(t)>=569 else 45)
from supervisor import child_guard,beat
if __name__=='__main__':
 child_guard()
 run()
