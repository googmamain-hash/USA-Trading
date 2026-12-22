import unittest
from dashboard import render,stock_panel


class StockDisplay(unittest.TestCase):
    def setUp(self):
        self.row=dict(status="OK",date="2026-12-18",expiry="2026-12-24",
                      rv20=32.4,atm_iv=73.52,iv_gap=41.12,excess_bp=-11,rank=3,
                      valid_quotes=10,rows=25,median_spread=.121,liquid_share=.70,
                      earnings_status="Unknown",health=dict(age_minutes=3,completed=7,expected=8),
                      scan=dict(put=dict(status="LEARNING",history=3),call=dict(status="UNUSUAL",history=26)))

    def test_panel(self):
        text=render({"stocks":{"NVDA":self.row}})
        for term in ("Stock options","1 / 10","2026-12-24","-11.0","32.40","73.52","41.12","12.1%","70.0%","7 / 8","3 prior days","26 prior days","UNUSUAL","LEARNING"):
            self.assertIn(term,text)

    def test_stale(self):
        for row in (dict(self.row,status="STALE"),dict(self.row,status="REFERENCE ONLY"),dict(self.row,valid_quotes=0),dict(self.row,health=dict(status="STALE"))):
            text=stock_panel({"MU":row})
            for term in ("73.52","41.12","UNUSUAL","70.0%"):
                self.assertNotIn(term,text)

    def test_incomplete_sample(self):
        self.row['scan']['call']['history']=19
        text=stock_panel({"AMD":self.row})
        self.assertNotIn("UNUSUAL",text)
        self.assertIn("19 prior days",text)

    def test_errors(self):
        text=stock_panel({"META":dict(self.row,reason="<img>",earnings_status="<script>")})
        self.assertNotIn("<img>",text)
        self.assertIn("&lt;script&gt;",text)
        self.assertIn('0 / 10',stock_panel({}))
