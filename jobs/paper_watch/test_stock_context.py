from datetime import datetime,timedelta
from unittest import TestCase,main
from unittest.mock import patch
import json
import pandas as pd
import stock_context as c


class ContextChecks(TestCase):
    def setUp(self):
        self.t = datetime(2026,12,21,11,0,tzinfo=c.ET)
        d = c._dates(self.t.date())
        self.q = pd.DataFrame([dict(symbol=k, date=j, close=100.) for k in ('SPY','AMD') for j in d])
        self.q.loc[self.q.index[-1], 'close'] = 101.
        self.e = pd.DataFrame(dict(symbol=['AMD','NVDA'], datetime=['2026-12-22T01:00:00Z','2026-12-23T21:00:00+00:00']))

    def read(self,age=1):
        def get(name, cols):
            return (self.e if name.startswith('earnings') else self.q, self.t-timedelta(days=age))
        with patch.object(c, '_file', get):
            data = c.context(self.t)
        json.dumps(data,allow_nan=False)
        return data

    def test_exact_dates(self):
        self.q.loc[len(self.q)] = ('AMD','2026-12-21',200.)
        row = self.read()['AMD']
        self.assertEqual(row['date'],'2026-12-18')
        self.assertAlmostEqual(row['excess_bp'],100.)
        self.assertEqual(row['spy_rv20'],0.)
        self.assertGreater(row['rv20'],0.)

    def test_gap_and_duplicate(self):
        self.q.loc[len(self.q)] = self.q.iloc[-1]
        self.assertIsNone(self.read()['AMD']['rv20'])
        self.q=self.q.iloc[1:-1]
        self.assertIsNone(self.read()['AMD']['excess_bp'])

    def test_calendar(self):
        a = self.read()
        self.assertEqual(a['AMD']['earnings'],'2026-12-21')
        self.assertEqual(a['NVDA']['earnings_status'],'UNVERIFIED')
        self.assertEqual(a['TSLA']['earnings_status'],'UNKNOWN')
        self.assertEqual(self.read(8)['AMD']['earnings_status'],'STALE')
        self.assertIsNone(self.read(8)['AMD']['earnings'])

    def test_missing(self):
        with patch.object(c,'_file', side_effect=OSError):
            a = c.context(self.t)
        self.assertEqual(len(a),10)
        self.assertIsNone(a['AMD']['earnings'])
        self.assertIsNone(a['AMD']['excess_bp'])


if __name__=='__main__':
    main()
