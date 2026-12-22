import unittest
from unittest.mock import patch
import volatility as v, pandas as pd, numpy as np
import json,tempfile
from pathlib import Path
from datetime import datetime,timedelta
class Checks(unittest.TestCase):
 def setUp(self):
  self.t=datetime(2026,12,21,10,12,0,tzinfo=v.ET)
  self.a=pd.Series([17.,40.],index=[self.t-timedelta(minutes=1),self.t])
 def test_aligned(self):
  b=self.a.tz_convert('America/Chicago')*2
  self.assertEqual(v.sync(self.a,b,self.t)['ratio'],.5)
  self.assertEqual(v.sync(self.a,b,self.t)['vix'],17.)
  self.assertEqual(v.sync(self.a,b.shift(1),self.t),{})
 def test_cross_day(self):
  b=self.a.copy();b.index-=timedelta(days=3)
  self.assertEqual(v.sync(self.a,b,self.t),{})
  self.assertEqual(v.sync(b,b,self.t),{})
 def test_age(self):
  self.assertEqual(v.sync(self.a,self.a,self.t+timedelta(minutes=5)),{})
  self.assertEqual(v.sync(self.a,self.a*0,self.t),{})
 def test_reference(self):
  d=v.history_dates(self.t)
  self.assertEqual(d[-1],'2026-12-18')
  self.assertEqual(d[0],'2026-11-19')
  z={k:pd.Series([x]*21,index=d) for k,x in zip(['SPY','^VIX','^VIX3M'],[100.,12.,16.])}
  self.assertEqual(v.daily(z,d)['rv20'],0.)
  z['SPY'].iloc[10]=np.nan
  with self.assertRaises(ValueError):v.daily(z,d)
 def test_dashboard_age(self):
  with tempfile.TemporaryDirectory() as root,patch.object(v,'ROOT',Path(root)):
   obj=dict(daily={'date':'2026-12-17'},intraday=v.sync(self.a,self.a,self.t))
   (Path(root)/'vol_latest.json').write_text(json.dumps(obj))
   self.assertFalse(v.read(self.t)['daily'])
   self.assertTrue(v.read(self.t)['intraday'])
   self.assertFalse(v.read(self.t+timedelta(minutes=5))['intraday'])
if __name__=='__main__':unittest.main()
