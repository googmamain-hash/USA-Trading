import unittest, json, os
from unittest.mock import patch
import test_execution as fixtures
from datetime import timedelta
from comparison import compare, comparison_panel, pair
from simulator import ticket, update
import daily

class Comparison(unittest.TestCase):
    setUp = fixtures.Execution.setUp
    save = fixtures.Execution.save

    def prepare(self, missing=False):
        for m in [0,5,65]:
            file = self.save(m)
            raw = json.loads(file.read_text())
            if not (missing and m==65):
                for k,b in [(100,2 if m<65 else 1.5),(99,1.4 if m<65 else 1.1)]:
                    code = f'SPY261222P{k*1000:08d}'
                    raw['rows'][code] = dict(next(iter(raw['rows'].values())),
                        side='put',strike=k,bid=b,ask=b+.05,contractSymbol=code)
            file.write_text(json.dumps(raw))

    def run_pair(self,m):
        t = self.t+timedelta(minutes=m)
        sim = update(self.root,t)
        return compare(self.root,t,sim)

    def test_bear(self):
        self.prepare()
        for m in [0,5,65]:
            r=ticket(self.root,'SPY',self.t+timedelta(minutes=m),'put')
        self.assertEqual((r['high'],r['low'],r['debit'],r['credit'],r['net']),(100,99,65,35,-35.28))
        self.assertLess(r['delta'],0)
        self.assertAlmostEqual(r['breakeven'],99.2972)

    def test_paired(self):
        self.prepare()
        for m in [0,5,65]:
            data=self.run_pair(m)
        row=data['rows'][0]
        self.assertEqual((row['sample'],row['combined'],row['combined_cost']),('Forward',-30.56,30.56))
        self.assertIn('1 forward pairs',comparison_panel(data))
        self.assertEqual(data,self.run_pair(67))

    def test_missing(self):
        self.prepare(True)
        row=self.run_pair(70)['rows'][0]
        self.assertEqual((row['call'],row['put'],row['combined']),('CLOSED','UNPRICED',None))

    def test_reconstruction(self):
        self.prepare()
        data=self.run_pair(70)
        self.assertEqual(data['rows'][0]['sample'],'Replay')
        self.assertNotIn('Forward total',comparison_panel(data))

    def test_mismatch(self):
        self.prepare()
        t=self.t+timedelta(minutes=70)
        a=ticket(self.root,'SPY',t)
        b=ticket(self.root,'SPY',t,'put')
        b['entry']=b['exit']
        self.assertEqual(pair(a,b)['sample'],'Unmatched')

    def test_no_ai(self):
        with patch.dict(os.environ,{'OPENAI_API_KEY':'x','HERMES_HOME':'x','CHATGPT_TOKEN':'x'}):
            for k in ('OPENAI_API_KEY','CHATGPT_TOKEN','HERMES_HOME'):
                self.assertNotIn(k,daily.environment())

    def test_recovery(self):
        with patch('daily.supervise',side_effect=[1,2,0]),patch('daily.time.sleep') as sleep:
            self.assertEqual(daily.main(),0)
            self.assertEqual(sleep.call_count,45)

    def test_no_double_launch(self):
        with patch('daily.supervise',return_value=73) as run:
            self.assertEqual(daily.main(),73)
            run.assert_called_once()

    def test_extended_cooldown(self):
        from supervisor import Worker
        from test_supervisor import MockChild
        with patch('supervisor.subprocess.Popen',MockChild):
            w=Worker(self.root,'collector')
            w.starts=4
            w.failed(1,'offline')
            w.check(1800)
            self.assertIsNone(w.proc)
            w.check(1801)
            self.assertEqual(w.state,'STARTING')
            w.stop()
