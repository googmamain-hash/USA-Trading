import unittest, subprocess
from unittest.mock import patch
import numpy as np
import pandas as pd
from desk import reconcile,panel
from risk_research import evaluate
import daily

class Controls(unittest.TestCase):
    def test_reconcile(self):
        row=dict(date='2026-12-18',symbol='MSFT',entry_close=100,status='pending')
        state={'pending':[row]}
        self.assertFalse(reconcile(state,[row]))
        for tape in [[],[row,row],[dict(row,entry_close=50)],[row,dict(row,status='closed')]]:
            self.assertTrue(reconcile(state,tape))

    def test_escape(self):
        self.assertNotIn('<img>',panel(dict(issues=['<img>'])))

    def test_watchdog(self):
        with patch('daily.subprocess.Popen') as start,patch('daily.time.monotonic',side_effect=[0,365]):
            proc=start.return_value
            proc.wait.side_effect=[subprocess.TimeoutExpired('monitor',5),0]
            proc.poll.return_value=None
            self.assertEqual(daily.supervise(),74)
            proc.terminate.assert_called_once()

    def test_exit(self):
        with patch('daily.subprocess.Popen') as start:
            proc=start.return_value
            proc.wait.return_value=73
            proc.poll.return_value=73
            self.assertEqual(daily.supervise(),73)
            proc.terminate.assert_not_called()

    def test_no_future(self):
        d=pd.date_range('2020-01-01',periods=570)
        frame=pd.DataFrame(dict(date=d,symbol='SPY',next_date=d+pd.Timedelta(days=1),gap=np.arange(570)/1e5))
        a=evaluate(frame)
        frame.loc[564:,'gap']=.9
        b=evaluate(frame)
        self.assertEqual(a.ridge_bp.iloc[0],b.ridge_bp.iloc[0])
        with self.assertRaises(ValueError):evaluate(frame.drop(index=200))
