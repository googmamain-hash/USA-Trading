import json
import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime, timedelta

import pandas as pd
import options_feed as opt


class FeedTest(unittest.TestCase):
    def setUp(self):
        d = TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.now = datetime(2026, 12, 21, 10, 30, tzinfo=opt.ET)
        self.exp = '2026-12-22'
        self.chain = SimpleNamespace()
        for k, side in [('calls','C'),('puts','P')]:
            setattr(self.chain, k, pd.DataFrame([dict(
                contractSymbol=f'SPY261222{side}00700000', strike=700.0, volume=10.,
                bid=3.0, ask=3.30, lastTradeDate=self.now-timedelta(minutes=1),
                openInterest=12, impliedVolatility=0.2)]))
        mock = patch.object(opt.yf, 'Ticker')
        self.ticker = mock.start().return_value
        self.addCleanup(mock.stop)
        self.ticker.option_chain.return_value = self.chain

    def fetch(self):
        result = opt.collect(self.root,self.exp,self.now,700.)
        json.dumps(result, allow_nan=False)
        return result

    def test_match(self):
        a = self.fetch()
        self.assertEqual(a['status'], 'OK')
        self.assertIsNone(a['call_change'])
        self.assertEqual(a['liquid'],2)
        self.assertAlmostEqual(a['median_spread'], .30/3.15)
        c,p = a['atm_call'],a['atm_put']
        self.assertAlmostEqual(c['delta'] - p['delta'], 1)
        self.assertGreater(c['gamma'],0)
        self.assertLess(p['theta'],0)
        self.assertGreater(c['vega'],0)
        self.now += timedelta(minutes=1)
        self.chain.calls.loc[0,'volume'] = 14
        self.chain.calls.loc[0,'openInterest'] = 90
        self.chain.puts.loc[0,'volume'] = 2
        b = self.fetch()
        self.assertEqual((b['call_change'], b['put_change'], b['matched'], b['resets']), (4,None,1,1))
        self.assertEqual(len(list(self.root.rglob('*.json'))), 2)
        self.ticker.option_chain.assert_called_with(self.exp)

    def test_no_stale_or_crossed(self):
        self.chain.calls.loc[0,'lastTradeDate'] = self.now - timedelta(days=3)
        self.chain.puts.loc[0,'ask'] = 1
        a = self.fetch()
        self.assertIsNone(a['call_volume'])
        self.assertIsNone(a['atm_call']['delta'])
        self.assertIsNone(a['atm_put']['gamma'])
        self.assertIsNone(a['atm_put']['spread'])
        self.assertEqual(a['liquid'], 1)

    def test_no_cross_day(self):
        self.fetch()
        self.now += timedelta(days=1)
        for frame in [self.chain.calls,self.chain.puts]:
            frame.loc[0,'lastTradeDate'] = self.now - timedelta(minutes=1)
        self.assertEqual(self.fetch()['matched'],0)

    def test_reject_mismatch(self):
        self.chain.calls.loc[0,'contractSymbol'] = 'SPY261223C00700000'
        self.assertEqual(self.fetch()['status'],'UNKNOWN')
        self.assertEqual(list(self.root.rglob('*.json')), [])

    def test_outage(self):
        self.ticker.option_chain.side_effect = TimeoutError('private')
        out=self.fetch()
        self.assertEqual(out['status'],'UNKNOWN')
        self.assertNotIn('private',str(out))


if __name__ == '__main__':
    unittest.main()
