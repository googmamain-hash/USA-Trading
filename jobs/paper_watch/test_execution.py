import unittest,json,tempfile
from pathlib import Path
from datetime import datetime,timedelta
from simulator import ticket,update,ET
class Execution(unittest.TestCase):
 def setUp(self):
  tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
  self.root=Path(tmp.name)
  self.t=datetime(2026,12,21,10,31,10,tzinfo=ET)
  self.dir=self.root/'options'/str(self.t.date());self.dir.mkdir(parents=True)
 def save(self,minutes,mod=None):
  t=self.t+timedelta(minutes=minutes)
  rows={}
  for strike,bid in [(100,2 if minutes<65 else 2.7),(101,1.5 if minutes<65 else 2),(102,1.2)]:
   code=f'SPY261222C{strike*1000:08d}'
   a=dict(side='call',contractSymbol=code,lastTradeDate=(t-timedelta(seconds=15)).isoformat(),strike=strike,volume=22,bid=bid,ask=bid+.05,contractSize='REGULAR',currency='USD',impliedVolatility=.25)
   if mod and strike==100:a.update(mod)
   rows[code]=a
  file=self.dir/f'SPY_2026-12-22_{t:%H%M%S%f}.json'
  file.write_text(json.dumps(dict(symbol='SPY',spot=100 if minutes==0 else 101,spot_time=(t-timedelta(minutes=1)).replace(second=0).isoformat(),received=t.isoformat(),expiry='2026-12-22',rows=rows)))
  return file
 def get(self,m):return ticket(self.root,'SPY',self.t+timedelta(minutes=m))
 def test_execution(self):
  for m in [0,5,65]:self.save(m)
  self.assertEqual(self.get(-1)['status'],'WAITING')
  self.assertEqual(self.get(0)['status'],'SELECTED')
  r=self.get(5)
  self.assertEqual(r['status'],'OPEN')
  self.assertEqual((r['low'],r['high'],r['debit'],r['max_loss'],r['max_gain']),(100,101,55,60.28,39.72))
  self.assertTrue(r['delta']>0)
  v=self.get(65)
  self.assertEqual((v['net'],v['mid'],v['cost'],v['credit']),(4.72,20,15.28,65))
  self.assertFalse(v['replay'])
  self.save(65,dict(bid=0))
  self.assertEqual(self.get(71),v)
  self.assertEqual(update(self.root,self.t+timedelta(minutes=71))['net'],4.72)
 def test_first_bad(self):
  self.save(0,dict(bid=0));self.save(1)
  self.assertEqual(self.get(1)['status'],'SKIPPED')
 def test_stale(self):
  self.save(0,dict(lastTradeDate=(self.t-timedelta(minutes=6)).isoformat()))
  self.assertEqual(self.get(0)['status'],'SKIPPED')
 def test_no_exit(self):
  self.save(0);self.save(5)
  self.assertEqual(self.get(67)['status'],'OPEN')
  s=update(self.root,self.t+timedelta(minutes=70))
  self.assertEqual((s['net'],s['stress'],s['unpriced']),(None,-60.28,1))
 def test_negative_credit(self):
  self.save(0);self.save(5);self.save(65,dict(bid=1))
  self.assertEqual(self.get(65)['status'],'UNPRICED')
 def test_missing_leg(self):
  self.save(0);p=self.save(5);o=json.loads(p.read_text());o['rows'].pop('SPY261222C00100000');p.write_text(json.dumps(o))
  self.assertEqual(self.get(5)['status'],'SKIPPED')
 def test_skip_missing(self):
  self.assertEqual(self.get(2)['status'],'WAITING')
  self.assertEqual(self.get(3)['status'],'SKIPPED')
 def test_missing_iv(self):
  self.save(0);self.save(5,dict(impliedVolatility=None))
  self.assertIsNone(self.get(6)['gamma'])
 def test_reconstructed(self):
  self.save(0);self.save(5);self.save(65)
  self.assertTrue(self.get(71)['replay'])
 def test_holiday(self):
  self.assertFalse(update(self.root,self.t.replace(day=25))['rows'])

 def test_export(self):
  from journal import export
  import pandas as pd
  t=self.t+timedelta(minutes=70)
  self.assertEqual(export(self.root,t),0)
  for m in [0,5,65]:self.save(m)
  update(self.root,t)
  for _ in range(2):self.assertEqual(export(self.root,t),13)
  a=pd.read_csv(self.root/'execution_summary.csv')
  self.assertEqual(len(a),26)
  self.assertEqual(a.query('symbol=="SPY" and period=="pooled"').total_net.iloc[0],4.72)
  self.assertTrue(a[a.symbol=='QQQ'].total_net.isna().all())
