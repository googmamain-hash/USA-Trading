"""Bounded premarket integration check. No orders, no persistent workers."""
import monitor,sys,time,json
from core import ROOT
from source import now
from unittest.mock import patch
from books import close
if __name__=='__main__':
 t=now()
 if not close(t.date()) or monitor.wall(t)>=565:raise SystemExit('Premarket only')
 sleep=time.sleep
 def stop(_):
  sleep(20)
  assert len(list((ROOT/'.runtime').glob('*.beat')))>=3
  assert len(procs)==3 and all(w.poll() is None for w in procs), "worker exited early"
  assert json.loads((ROOT/'stock_worker.json').read_text())['time']>t.isoformat()
  assert monitor.read(now())["received"]>t.isoformat()
  raise KeyboardInterrupt
 procs=[]
 proc=monitor.subprocess.Popen
 def launch(*args,**kwargs):
  w=proc(*args,**kwargs);procs.append(w);return w
 with patch.object(sys,'argv',['monitor.py','--watch']),patch.object(monitor.subprocess,'Popen',launch),patch.object(monitor.time,'sleep',stop):
  monitor.run()
 assert len(procs)==3 and all(w.poll() is not None for w in procs)
 print("Explicit Windows shutdown exit codes", [w.returncode for w in procs])
 r=json.loads((ROOT/'latest.json').read_text())
 assert r['state']=='WAITING' and len(r['market'])==3 and r['health']['expected']==0
 assert r['vol']['daily']['date']==monitor.read(now())['daily']['date']
 assert len(r['stocks'])==10
 assert r['supervision']['mode']=='watch' and len(r['supervision']['workers'])==3
 assert 'Collection health' in (ROOT/'board.html').read_text(encoding='utf8')
 print('PASS premarket only. Dashboard, three ETF summaries and prior-session reference checked. Three worker processes closed.')
