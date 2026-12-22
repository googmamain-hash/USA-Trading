import unittest,socket
from unittest.mock import patch
from datetime import datetime,timedelta
from feed_check import status,connectivity,panel,ET,STOCKS,ETFS
class Feed(unittest.TestCase):
    t=datetime(2026,12,21,9,35,tzinfo=ET)
    def test_dns(self):
        with patch('socket.getaddrinfo',side_effect=socket.gaierror(11001,'failed')):
            self.assertTrue(all(x=='DNS ERROR 11001' for x in connectivity().values()))
        result=status(self.t,{k:dict(reason='DNSError') for k in STOCKS+ETFS},{})
        self.assertEqual(result['state'],'UNAVAILABLE')
        self.assertIn('13 DNS errors',panel(result))
    def test_stale(self):
        for delta in (-1,10,30):
            rows={k:dict(received=(self.t-timedelta(minutes=delta)).isoformat(),status='OK') for k in STOCKS+ETFS}
            self.assertEqual(status(self.t,rows,{})['received'],0)
    def test_partial(self):
        rows={k:dict(received=self.t.isoformat(),status='OK') for k in STOCKS+ETFS}
        self.assertEqual(status(self.t,rows,{})['state'],'PARTIAL')
        self.assertEqual(status(self.t,rows,{'intraday':{'vix':13}})['state'],'RECEIVING')
        self.assertEqual(status(self.t.replace(day=25),rows,{})['state'],'OUTSIDE COLLECTION')
