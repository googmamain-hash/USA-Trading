import unittest
from datetime import timedelta
from core import NAMES
from regime import classify, decide, score, review, panel
from simulator import update
from comparison import compare
import test_v7

class Regime(unittest.TestCase):
    setUp=test_v7.Comparison.setUp
    save=test_v7.Comparison.save
    prepare=test_v7.Comparison.prepare

    def obs(self,value=20):
        return dict(bar_day=str(self.t.date()),asof='10:30',
                    returns_bp={n:value for n in NAMES},
                    vol=dict(intraday=dict(vix=15,vix3m=18,bar=self.t.replace(minute=30,second=0).isoformat())))

    def test_directions(self):
        for x,side in [(20,'CALL'),(-20,'PUT'),(19,'CASH'),(-19,'CASH')]:
            self.assertEqual(classify(self.t,self.obs(x))['route'],side)
        x=self.obs()
        for k in NAMES[-4:]:x['returns_bp'][k]=0
        self.assertEqual(classify(self.t,x)['route'],'CASH')

    def test_data(self):
        for x in [{},dict(self.obs(),asof='10:29',bar_day='2026-12-20'),dict(self.obs(),vol={})]:
            self.assertEqual(classify(self.t,x)['regime'],'UNKNOWN')
        x=self.obs()
        x['vol']['intraday']['vix']=19
        self.assertEqual(classify(self.t,x)['regime'],'INVERTED')
        x['vol']['intraday']['bar']=(self.t+timedelta(minutes=2)).isoformat()
        self.assertEqual(classify(self.t,x)['regime'],'UNKNOWN')

    def test_lock(self):
        d=decide(self.root,self.t,self.obs())
        self.assertEqual(decide(self.root,self.t+timedelta(minutes=1),self.obs(-30)),d)
        self.assertEqual(d['route'],'CALL')

    def test_miss(self):
        self.assertEqual(decide(self.root,self.t-timedelta(minutes=2),{})['status'],'WAITING')
        self.assertEqual(decide(self.root,self.t+timedelta(minutes=3),self.obs())['status'],'MISSED')
        self.assertEqual(decide(self.root,self.t.replace(day=24),{})['status'],'NO FULL SESSION')

    def test_incomplete(self):
        record=decide(self.root,self.t,{})
        self.assertEqual(score(record,{},{}),dict(state='INPUT GAP'))
        self.assertEqual(decide(self.root,self.t,self.obs()),record)
        self.assertNotIn('<img>',panel(dict(reason='<img>')))

    def test_replay(self):
        d=decide(self.root,self.t,self.obs())
        x=dict(symbol='SPY',side='call',status='CLOSED',entry=self.t.isoformat())
        self.assertEqual(score(d,x,{})['state'],'INVALID ENTRY')
        self.assertEqual(score(d,dict(x,replay=True),{})['state'],'REPLAY EXCLUDED')

    def run_case(self,value,missing=False):
        self.prepare(missing)
        choice=decide(self.root,self.t,self.obs(value))
        for m in [0,5,65,69]:
            t=self.t+timedelta(minutes=m)
            data=compare(self.root,t,update(self.root,t))
            out=review(self.root,t,dict(comparison=data),choice)['outcome']
        return out

    def test_call(self):
        out=self.run_case(30)
        self.assertEqual((out['net'],out['opposite'],out['lift']),(4.72,-35.28,40))
    def test_put(self):
        out=self.run_case(-30)
        self.assertEqual(out['net'],-35.28)
    def test_unpriced(self):
        self.assertEqual(self.run_case(-30,True),dict(state='UNPRICED'))
    def test_cash(self):
        self.assertEqual(self.run_case(0),dict(state='CASH',net=0))

    def test_audit(self):
        from audit_selector import summarize
        self.run_case(30)
        a=summarize(self.root)
        self.assertEqual((a['closed'],a['matched'],a['average_lift']),(1,1,40))
        (self.root/'regime_2026-12-22.json').write_text('{')
        self.assertEqual(summarize(self.root)['counts']['INVALID'],1)

    def test_no_false_profit(self):
        from audit_selector import summarize
        self.run_case(-30,True)
        a=summarize(self.root)
        self.assertEqual(a['counts'],{'UNPRICED':1})
        self.assertIsNone(a['closed_net'])
