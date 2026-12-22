"""Local rendering checks with fixture data only."""
import unittest
from dashboard import render

class Board(unittest.TestCase):
    def test_missing(self):
        h=render({})
        for label in ['SPY','QQQ','IWM','US options monitor','Market breadth','Next-session outcomes','No orders','WAITING','STALE']:
            self.assertIn(label,h)
        self.assertNotIn('https://',h)
        self.assertNotIn(chr(65533),h)

    def test_escape(self):
        bad='"><img src=x onerror=alert(1)>'
        h=render({'state':bad,'error':bad,'market':{'SPY':{'status':bad,'expiry':bad,
            'scan':{'call':{'status':bad}},'oi_bands':[{'strike':bad,'put':bad,'call':-1}]}}})
        self.assertNotIn('<img',h)
        self.assertIn('&lt;img',h)

    def test_side_activity(self):
        h=render({'market':{'QQQ':{'spot':376.32,'status':'OK','received':'2026-12-21T15:22:30-05:00',
            'scan':{'minutes':5,'call':{'status':'UNUSUAL','history':20,'rate':345.3},
                    'put':{'status':'LEARNING','history':4}},
            'oi_bands':[{'strike':376,'put':17532,'call':0}]}}})
        for label in ['2026-12-21 15:22:30','UNUSUAL','LEARNING','17,532','345.3','376.32']:
            self.assertIn(label,h)
