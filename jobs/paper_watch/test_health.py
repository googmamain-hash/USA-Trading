import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from health import audit, ET, SYMBOLS


class HealthTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.t = datetime(2026, 12, 21, 9, 31, tzinfo=ET)

    def write(self, symbol="SPY", delay=0, expiry=1, ref=1, bid=1):
        t = self.t + timedelta(minutes=delay)
        e = t.date() + timedelta(days=expiry)
        rows = {}
        for side in ["call", "put"]:
            c = f"{symbol}{e:%y%m%d}{side[0].upper()}00700000"
            rows[c] = dict(side=side, contractSymbol=c, strike=700, bid=bid, ask=1.1)
        data = dict(symbol=symbol, expiry=str(e), spot=700,
                    spot_time=(t-timedelta(minutes=ref)).isoformat(),
                    received=t.isoformat(), rows=rows)
        p = self.root / "options" / str(t.date()) / f"{symbol}_{e}_{t:%H%M%S%f}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data))
        return p

    def check(self, offset):
        data = audit(self.root, (self.t+timedelta(minutes=offset)).astimezone(timezone.utc))
        json.dumps(data, allow_nan=False)
        return data["symbols"]["SPY"]

    def test_premarket_and_grace(self):
        self.write(delay=-30)
        self.assertEqual(self.check(2)["status"], "WAITING")
        x = self.check(3)
        self.assertEqual((x["status"], x["completed"], x["premarket"]), ("MISSING", 0, 1))
        self.assertIsNone(x["latest"])

    def test_slots(self):
        for symbol in SYMBOLS:
            self.write(symbol)
        self.write(delay=5)
        x = audit(self.root, self.t+timedelta(minutes=3))
        self.assertEqual((x["status"], x["expected"], x["scheduled"]), ("OK", 1, 78))
        self.assertEqual(self.check(3)["age_minutes"], 3)
        self.assertEqual(self.check(8)["coverage"], 1)
        self.assertEqual(self.check(16)["status"], "STALE")
        self.assertEqual(self.check(16)["missing_slots"], ["09:41"])

    def test_duplicate_and_corrupt(self):
        self.write()
        self.write(expiry=2)
        self.write(delay=1)
        p = self.write(delay=5)
        p.write_text("{")
        x = self.check(8)
        self.assertEqual((x["duplicates"],x["duplicate_timestamps"],x["invalid"]),(2,1,1))
        self.assertEqual(x["coverage"], .5)
        self.write(delay=5)
        self.assertEqual(self.check(8)["invalid"], 0)

    def test_old_spot_and_quotes(self):
        self.write(ref=5)
        self.assertEqual(self.check(3)["invalid"], 1)
        self.write(delay=5, bid=2.)
        x = self.check(8)
        self.assertEqual((x["valid_quotes"],x["rows"],x["status"]), (0,2,"DEGRADED"))

    def test_schedule(self):
        x = audit(self.root,self.t.replace(day=24,hour=13))
        self.assertEqual((x["status"],x["expected"]), ("CLOSED",42))
        self.assertEqual(audit(self.root,self.t.replace(day=25))["scheduled"],0)
        with self.assertRaises(ValueError):
            audit(self.root,self.t.replace(tzinfo=None))
