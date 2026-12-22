"""Reconcile three real premarket snapshots and verify suppression on stale observations."""
import json,unittest
from datetime import datetime,timedelta
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from collector import reference,bands,market,SYMBOLS,ET
import pandas as pd
from scanner import scan
from dashboard import render
class Safety(unittest.TestCase):
 def test_due(self):
  from collector import due
  t=datetime(2026,12,21,8,0,tzinfo=ET)
  with patch('collector.market',return_value={'SPY':{'status':'UNKNOWN'},'QQQ':{'status':'REFERENCE ONLY'}}):
   slot,names=due(t,None)
   self.assertEqual(names,('SPY',))
   self.assertFalse(due(t+timedelta(minutes=1),slot)[1])
   self.assertEqual(due(t+timedelta(minutes=5),slot)[1],names)
   self.assertEqual(due(t.replace(hour=9,minute=31),slot)[1],SYMBOLS)
 def test_spot_guard(self):
  from scanner import fresh_spot
  t=datetime(2026,12,21,9,31,tzinfo=ET)
  self.assertTrue(fresh_spot(t,t.replace(minute=30).isoformat()))
  self.assertFalse(fresh_spot(t,t.replace(minute=29).isoformat()))
  self.assertFalse(fresh_spot(t,t.isoformat()))
  self.assertFalse(fresh_spot(t,t.replace(day=18,hour=15,minute=59).isoformat()))
 def test_ref(self):
  t=datetime(2026,12,21,9,32,tzinfo=ET)
  m=pd.DataFrame({'Close':[105.,106.]},index=[t-timedelta(minutes=1),t])
  self.assertEqual(reference(m,t)[0],105)
  with self.assertRaises(KeyError):reference(m.iloc[1:],t)
 def test_three_real(self):
  root=Path(__file__).resolve().parent
  with TemporaryDirectory() as tmp:
   for sym in SYMBOLS:
    p=sorted((root/'fixtures'/'2026-12-21').glob(sym+'_2026-12-22_03*.json'))[0]
    raw=json.loads(p.read_text())
    self.assertEqual(raw['symbol'],sym)
    self.assertEqual(scan(Path(tmp),p)['status'],'WAITING')
    self.assertEqual(len(bands(raw)),7)
    self.assertTrue(all(k.startswith(sym+'261222') for k in raw['rows']))
    self.assertTrue(all(x['side'] in ('call','put') for x in raw['rows'].values()))
 def test_stale(self):
  t=datetime(2026,12,21,12,0,tzinfo=ET)
  with TemporaryDirectory() as tmp, patch('collector.ROOT',Path(tmp)):
   p=Path(tmp)/'QQQ_latest.json'
   p.write_text(json.dumps(dict(received=(t-timedelta(minutes=12)).isoformat(),status='OK',scan={'status':'UNUSUAL'})))
   d=market(t)
   self.assertEqual(d['QQQ']['status'],'STALE')
   self.assertEqual(d['QQQ']['scan']['status'],'UNKNOWN')
   self.assertEqual(d['SPY']['status'],'UNKNOWN')
 def test_holiday(self):
  t=datetime(2026,12,28,8,0,tzinfo=ET)
  m=pd.DataFrame({'Close':[100.]},index=[datetime(2026,12,24,12,59,tzinfo=ET)])
  self.assertEqual(reference(m,t)[0],100)
if __name__=='__main__':unittest.main()

