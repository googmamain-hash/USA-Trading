import tempfile, unittest, json
from pathlib import Path
from datetime import timedelta, datetime
from scanner import scan, ET, close


class ScannerTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.t=datetime(2026,3,2,10,0,tzinfo=ET)

    def raw(self,t,value=100,lag=5,symbol='SPY',dte=1,modify=None):
        expiry=t.date()+timedelta(days=dte)
        rows={}
        for side in ['put','call']:
            for k in [98,99,100,101,102,104]:
                code=f'{symbol}{expiry:%y%m%d}{side[0].upper()}{k*1000:08d}'
                row=dict(contractSymbol=code,side=side,strike=k,
                         lastTradeDate=(t-timedelta(seconds=lag)).isoformat(),volume=value)
                if modify:modify(row)
                rows[code]=row
        folder=self.root/'options'/str(t.date())
        folder.mkdir(exist_ok=True,parents=True)
        p=folder/f'{symbol}_{expiry}_{t:%H%M%S%f}.json'
        p.write_text(json.dumps(dict(symbol=symbol,expiry=str(expiry),spot=100,
                                     received=t.isoformat(),spot_time=(t-timedelta(minutes=1)).replace(second=0,microsecond=0).isoformat(),rows=rows)))
        return p

    def pair(self,t,n=1,**kw):
        self.raw(t,**kw)
        path=self.raw(t+timedelta(minutes=5),100+n,**kw)
        return scan(self.root,path)

    def test_clock(self):
        self.assertEqual(self.pair(self.t.replace(hour=9))['status'],'WAITING')
        self.assertEqual(self.pair(self.t.replace(month=12,day=24,hour=13))['status'],'WAITING')
        self.assertEqual(self.pair(self.t.replace(month=12,day=25))['status'],'WAITING')
        self.raw(self.t)
        self.assertEqual(scan(self.root,self.raw(self.t+timedelta(minutes=9)))['status'],'WAITING')

    def test_lagged_price(self):
        a=self.raw(self.t)
        b=self.raw(self.t+timedelta(minutes=5),120)
        old=json.loads(a.read_text())
        old['spot_time']=(self.t-timedelta(minutes=3)).isoformat()
        a.write_text(json.dumps(old))
        self.assertEqual(scan(self.root,b)['status'],'UNKNOWN')
        old.pop('spot_time')
        a.write_text(json.dumps(old))
        self.assertEqual(scan(self.root,b)['status'],'UNKNOWN')

    def test_increments(self):
        out=self.pair(self.t,2)
        self.assertEqual(out['call']['eligible'],5)
        self.assertEqual(out['call']['change'],10)
        self.assertEqual(out['call']['rate'],2)
        self.assertEqual(out['status'],'LEARNING')
        self.assertIsNone(out['call']['unusual'])
        json.dumps(out,allow_nan=False)

    def test_invalid(self):
        self.assertEqual(self.pair(self.t,0)['status'],'UNKNOWN')
        self.assertEqual(self.pair(self.t,-1)['call']['resets'],5)
        self.assertEqual(self.pair(self.t,5,lag=360)['status'],'UNKNOWN')
        self.assertEqual(self.pair(self.t,4,modify=lambda r:r.update(volume=None)
                                   if r['strike']>=100 else None)['status'],'UNKNOWN')
        p=self.raw(self.t+timedelta(minutes=5),104)
        p.write_text(p.read_text().replace('{"symbol":','{"symbol": "BAD","symbol":'))
        self.assertEqual(scan(self.root,p)['status'],'UNKNOWN')

    def test_threshold_and_isolation(self):
        t=self.t
        count=0
        while count<20:
            if close(t.date()) and t.weekday()<4 and close((t+timedelta(days=1)).date()):
                z=self.pair(t,2)
                self.assertEqual(z['call']['history'],count)
                self.assertEqual(z['status'],'LEARNING')
                count+=1
            t+=timedelta(days=1)
        while not close(t.date()):t+=timedelta(days=1)
        self.assertEqual(self.pair(t,20,symbol='QQQ')['call']['history'],0)
        self.assertEqual(self.pair(t,20,dte=3)['call']['history'],0)
        self.assertEqual(self.pair(t.replace(hour=11),20)['call']['history'],0)
        self.assertEqual(self.pair(t,20)['status'],'UNUSUAL')
        self.assertEqual(self.pair(t,20)['call']['history'],20)
        self.assertEqual(self.pair(t+timedelta(minutes=6),1)['status'],'NORMAL')
        self.assertEqual(self.pair(self.t,20)['call']['history'],0)


if __name__=='__main__':
    unittest.main()
