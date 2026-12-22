import unittest
from dashboard import rehearsal, worker_summary, render

class TestUI6(unittest.TestCase):
    def test_blank(self):
        self.assertNotIn('0.00',rehearsal({}))
        self.assertNotIn('0.00',rehearsal(dict(closed=0,net=0,stress=0)))
        h=render({})
        self.assertIn('Worker health',h)
        self.assertIn('Execution rehearsal',h)
        self.assertIn('V6',h)
        self.assertIn('10:31 ET',h)
    def test_paper(self):
        x=dict(symbol='SPY',expiry='2026-12-24',entry='2026-12-21T15:36:00+00:00',
               exit='2026-12-21T11:36:00-05:00',debit=205,max_loss=210.28,max_gain=289.72,
               status='CLOSED',mid=18,cost=8.28,net=9.72,delta=12.5)
        s=rehearsal(dict(rows=[x],closed=1,net=9.72,unpriced=1,stress=-210.42))
        for v in ['SPY','10:36:00','11:36:00','205.00','210.28','289.72','+18.00','8.28','+9.72','+12.500','-210.42']:
            self.assertIn(v,s)
    def test_unpriced(self):
        s=rehearsal(dict(rows=[dict(symbol='MU',status='UNPRICED',net=777.13)],closed=0,unpriced=1,stress=-105))
        self.assertNotIn('777.13',s)
        self.assertIn('-105.00',s)
    def test_escape(self):
        bad='<script>attack()</script>'
        h=render(dict(simulation=dict(error=bad,status=bad,date=bad,rows=[dict(symbol=bad,status=bad,entry=bad,expiry=bad,reason=bad)]),
                      supervision=dict(mode=bad,state=bad,workers={'collector':dict(state=bad,reason=bad)})))
        self.assertNotIn(bad,h)
        self.assertIn('&lt;script&gt;',h)
    def test_supervisor(self):
        s=worker_summary(dict(mode='daily',state='DEGRADED',workers={'volatility':dict(state='BACKOFF',restarts=2,age_seconds=43,reason='slow feed')}))
        for v in ['DEGRADED','daily','BACKOFF','Restarts 2','43 s ago','slow feed']:
            self.assertIn(v,s)

if __name__=='__main__':unittest.main()
