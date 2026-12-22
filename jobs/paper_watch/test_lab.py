import json,unittest
from datetime import timedelta
from unittest.mock import patch
import lab, startup, test_regime

class Full(unittest.TestCase):
    setUp=test_regime.Regime.setUp
    save=test_regime.Regime.save
    prepare=test_regime.Regime.prepare
    obs=test_regime.Regime.obs

    def book(self):
        return dict(books={'last30':[],'pead':[],'pead500':[]})

    def choice(self,x):
        from regime import decide
        return decide(self.root,self.t,self.obs(x))

    def simulate(self,x,desk=None,missing=False):
        self.prepare(missing)
        choice=self.choice(x)
        for m in (0,5,65):
            out=lab.run(self.root,self.t+timedelta(minutes=m),choice,desk or self.book())
        return out['rows']

    def test_trend(self):
        r=self.simulate(25)
        self.assertEqual(r['Trend']['net'],4.72)
        self.assertEqual(r['TTM']['net'],4.72)
        self.assertEqual(r['Momentum']['state'],'CASH')

    def test_momentum_and_credit(self):
        r=self.simulate(-40)
        self.assertEqual(r['Momentum']['net'],-35.28)
        self.assertEqual(r['TTM']['route'],'PUT')
        self.assertEqual(r['BCCS']['max_loss'],80.28)
        self.assertEqual(r['BCCS']['net'],-65.28)

    def test_fly(self):
        self.prepare()
        for file in self.dir.glob('*.json'):
            obj=json.loads(file.read_text())
            for row in obj['rows'].values():
                if row['side']=='put' and row['strike']==100:
                    row.update(bid=1.8 if obj['received'][11:16]!='11:36' else 1.3,ask=1.85 if obj['received'][11:16]!='11:36' else 1.35)
                if obj['received'][11:16]=='11:36' and row['side']=='call' and row['strike']==100:
                    row.update(bid=2.3,ask=2.35)
            file.write_text(json.dumps(obj))
        c=self.choice(0)
        for m in (0,5,65):
            r=lab.run(self.root,self.t+timedelta(minutes=m),c,self.book())['rows']
        self.assertEqual(r['TTM']['route'],'FLY')
        entry_credit = 200 + 180 - 155 - 145
        exit_debit = 235 + 135 - 200 - 110
        self.assertEqual(r['Theta']['max_loss'],round(100-entry_credit+10.56,2))
        self.assertEqual(r['Theta']['net'],round(entry_credit-exit_debit-10.56,2))

    def test_overlap(self):
        b=self.book()
        b['books']['pead']=['SPY']
        r=self.simulate(40,b)
        self.assertEqual(r['TTM']['state'],'BLOCKED')
        self.assertEqual(r['Trend']['state'],'CLOSED')

    def test_drawdown(self):
        self.assertNotEqual(lab.guard({},[]),'PASS')
        self.assertNotEqual(lab.guard(self.book(),[dict(state='CLOSED',net=-50,max_loss=50)]*3),'PASS')
        self.assertNotEqual(lab.guard(self.book(),[dict(state='UNPRICED')]+[dict(state='CASH')]*21),'PASS')
        b=self.book()
        b['books']['last30']=lab.NAMES[1:7]
        self.assertEqual(lab.guard(b,[]),'Basket concentration')

    def test_gap(self):
        self.assertEqual(self.simulate(-40,missing=True)['TTM']['state'],'UNPRICED')
        d=lab.research(self.root,self.t+timedelta(minutes=70))
        self.assertIsNone(d['arms']['TTM']['all']['net'])
        self.assertTrue(d['issues'])

    def test_missed(self):
        r=lab.run(self.root,self.t+timedelta(minutes=5),self.choice(40),self.book())
        self.assertEqual(r['rows']['TTM']['state'],'GAP')

    def test_review(self):
        self.simulate(40)
        d=lab.research(self.root,self.t+timedelta(minutes=70))
        self.assertEqual(d['paired']['Trend'],dict(n=1,mean=0))
        self.assertEqual(d['arms']['TTM']['first']['trades'],1)
        self.assertIsNone(d['arms']['TTM']['second']['net'])
        self.assertEqual(lab.metrics([dict(state='CLOSED',net=x) for x in (12,-10,-5,4)])['drawdown'],15)

    def test_startup(self):
        (self.root/'Start.cmd').touch()
        for action in ('enable','enable','status','disable','disable'):
            self.assertEqual(startup.configure(self.dir,self.root,action),action!='disable')
        p=self.dir/'USA_Trading_Paper_V13.cmd'
        p.write_text('other')
        with self.assertRaises(FileExistsError):startup.configure(self.dir,self.root,'disable')
        self.assertEqual(p.read_text(),'other')

    def test_inversion(self):
        self.assertEqual(set(lab.routes(dict(status='LOCKED',regime='INVERTED')).values()),{'CASH'})
        self.assertEqual(set(lab.routes(dict(status='MISSED')).values()),{'GAP'})



    def test_second_gate(self):
        self.prepare()
        d=self.choice(25)
        lab.run(self.root,self.t,d,self.book())
        b=self.book()
        b['books']['pead']=['SPY']
        entry=self.t+timedelta(minutes=5)
        result=lab.run(self.root,entry,d,b)
        self.assertEqual(result['rows']['TTM']['state'],'BLOCKED')
        self.assertEqual(lab.run(self.root,entry,d,self.book())['rows']['TTM']['state'],'BLOCKED')
        self.assertEqual(result['rows']['Trend']['state'],'OPEN')

    def test_exit_not_blocked(self):
        self.prepare()
        d=self.choice(25)
        for m in (0,5):
            lab.run(self.root,self.t+timedelta(minutes=m),d,self.book())
        result=lab.run(self.root,self.t+timedelta(minutes=65),d,{})
        self.assertEqual(result['rows']['TTM']['state'],'CLOSED')
