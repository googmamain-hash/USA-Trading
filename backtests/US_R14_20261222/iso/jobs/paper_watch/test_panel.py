import unittest,copy
from datetime import datetime,timedelta
from stock_panel import enrich
from stock_worker import due
from universe import STOCKS
from books import ET
class Panel(unittest.TestCase):
 def setUp(self):
  a=dict(strike=100,bid=1,ask=1.10,spread=.095,volume=4,iv=.30)
  self.o=dict(symbol='AMD',status='OK',rows=100,valid_quotes=80,liquid=60,median_spread=.15,atm_put=a,atm_call=dict(a,iv=.4))
 def evaluate(self):
  return enrich({'AMD':self.o},{'AMD':{'rv20':20}}, {})['AMD']
 def test_live(self):
  r=self.evaluate()
  self.assertEqual((r['atm_iv'],r['iv_gap'],r['rank']),(35,15,1))
 def test_quality(self):
  for why in ['STALE','REFERENCE ONLY','UNKNOWN']:
   self.o['status']=why
   self.assertIsNone(self.evaluate()['rank'])
  self.o['status']='OK'
  for k,bad in [('volume',0),('strike',90),('bid',0),('spread',.21),('iv',None)]:
   old=self.o['atm_put'][k];self.o['atm_put'][k]=bad
   self.assertIsNone(self.evaluate()['atm_iv'])
   self.o['atm_put'][k]=old
  self.o['valid_quotes']=9
  self.assertIsNone(self.evaluate()['rank'])
 def test_order(self):
  other=copy.deepcopy(self.o);other.update(symbol='META',liquid=70)
  ranked=enrich({'AMD':self.o,'META':other},{},{})
  self.assertEqual((ranked['META']['rank'],ranked['AMD']['rank']),(1,2))
 def test_slot(self):
  t=datetime(2026,12,21,9,31,tzinfo=ET)
  k,s=due(t,None)
  self.assertEqual(s,STOCKS)
  self.assertFalse(due(t+timedelta(minutes=4),k)[1])
  self.assertEqual(due(t+timedelta(minutes=5),k)[1],STOCKS)
  self.assertFalse(due(t.replace(day=25),None)[1])
if __name__=='__main__':unittest.main()
