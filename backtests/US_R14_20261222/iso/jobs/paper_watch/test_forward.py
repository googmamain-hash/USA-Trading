import unittest,tempfile
from books import *
from source import evaluate,NAMES
from dashboard import render
class Check(unittest.TestCase):
 def setUp(self):
  t=tempfile.TemporaryDirectory()
  self.addCleanup(t.cleanup)
  self.root=Path(t.name)
  self.d=datetime(2026,12,21,15,55,tzinfo=ET)
  self.r=dict(flag=True,candidates='SPY,QQQ',asof='15:54')
 def test_time(self):
  t=self.d
  self.assertIsNone(decision(self.root,t-timedelta(seconds=1),t,self.r))
  self.assertIsNone(decision(self.root,t,t+timedelta(minutes=2),self.r))
  self.assertTrue(decision(self.root,t,t,self.r)['flag'])
  self.assertTrue(decision(self.root,t,t,dict(self.r,flag=False))['flag'])
 def test_sessions(self):
  self.assertEqual(close(date(2026,12,24)),780)
  self.assertEqual(following(date(2026,12,24)),date(2026,12,28))
  self.assertEqual(following(date(2027,3,25)),date(2027,3,29))
  self.assertEqual(close(date(2028,7,3)),780)
  t=self.d.replace(day=24)
  self.assertIsNone(decision(self.root,t,t,self.r))
 def test_books(self):
  t=self.d
  decision(self.root,t,t,self.r)
  x=t.replace(day=22,hour=9,minute=30)
  a=pd.DataFrame([[100.,200.],[101.,202.]],index=[t.replace(minute=57),x],columns=pd.MultiIndex.from_product([['Open'],['SPY','QQQ']]))
  settle(self.root,a,x)
  self.assertEqual(report(self.root)['pending'],1)
  settle(self.root,a.rename(index={x:x.replace(day=23)}),x.replace(day=23,minute=31))
  self.assertEqual(report(self.root)['pending'],1)
  settle(self.root,a,x.replace(minute=31))
  s=report(self.root)
  self.assertEqual((s['A'],s['B'],s['C']),(98,0,48))
  self.assertEqual(s['C_constant'],48)
  from forward_stats import analyze
  self.assertIn('pooled',analyze(self.root))
  o=json.loads(next(self.root.glob('outcome*')).read_text())
  self.assertAlmostEqual(sum(o['contribution'].values()),o['base'])
 def test_window_controls(self):
  frame=pd.DataFrame(dict(A=[100.,100.,100.],flag=[True,False,False],block=[0,0,0]))
  pooled=rescore(frame)
  late=rescore(pooled.iloc[1:])
  self.assertAlmostEqual(late.B_constant.sum(),198.)
  self.assertAlmostEqual(late.C_constant.sum(),198.)
  self.assertAlmostEqual(rescore(pooled.iloc[:1]).B_constant.sum(),0.)
 def test_locked_csv(self):
  from unittest.mock import patch
  from forward_stats import analyze
  decision(self.root,self.d,self.d,self.r)
  lock(self.root/'outcome_2026-12-21.json',dict(base=.01,flag=True))
  p=self.root/'paired_bp.csv'
  p.write_text('old content')
  with patch('books.os.replace',side_effect=PermissionError):
   self.assertIn('locked',analyze(self.root))
   self.assertEqual(p.read_text(),'old content')
   self.assertEqual(len(list(self.root.iterdir())),3)
 def test_unknown(self):
  t=self.d
  decision(self.root,t,t,dict(self.r,flag=None))
  s=report(self.root)
  self.assertEqual((s['unknown'],s['n']),(1,0))
 def test_prices(self):
  t=self.d
  a=pd.DataFrame([[101.]*11,[100.]*11],index=[t-timedelta(minutes=31),t-timedelta(minutes=1)],columns=pd.MultiIndex.from_product([['Close'],NAMES]))
  self.assertIsNone(evaluate(a,t,None)['flag'])
  with self.assertRaises(KeyError):evaluate(a.iloc[:1],t,None)
  self.assertNotIn('<img src=x>',render(dict(error='<img src=x>')))
if __name__=='__main__':unittest.main()
