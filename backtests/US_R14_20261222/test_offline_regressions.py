"""Offline regression tests for US-R14 Stage 3 (no network, no production writes).

Covers: input gaps (stale/future/missing bars), shortened sessions, exact-bar lookup
(no forward-fill, duplicate rejected), ledger transaction replay, duplicate runs.

Isolated copies: iso/jobs/paper_watch/*.py (installed modules copied read-only),
iso/jobs/last30_overnight_paper.py + iso/data/lse_client.py stub.
Run:  venv python -m unittest -v test_offline_regressions
"""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ISO_PW = HERE / "iso/jobs/paper_watch"
sys.path.insert(0, str(ISO_PW))
import books  # noqa: E402
import core  # noqa: E402
import regime  # noqa: E402

ET = ZoneInfo("America/New_York")


def load_l30():
    p = HERE / "iso/jobs/last30_overnight_paper.py"
    spec = importlib.util.spec_from_file_location("l30_iso", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def obs_at(t: datetime, ret=None, asof="10:30", bar_day=None, vlabel="2026-12-21T10:29:00-05:00",
           vix=17.0, vix3m=20.0, ratio=0.8):
    names = list(core.NAMES)
    if ret is None:
        ret = {n: (30.0 if i < 9 else -5.0) for i, n in enumerate(names)}
    return {"returns_bp": ret, "asof": asof, "bar_day": bar_day or str(t.date()),
            "vol": {"intraday": {"bar": vlabel, "vix": vix, "vix3m": vix3m}}, "ratio": ratio}


class RegimeGapTests(unittest.TestCase):
    t = datetime(2026, 12, 21, 10, 31, 0, tzinfo=ET)

    def test_fresh_broad_rise_is_call(self):
        names = list(core.NAMES)
        ret = {n: 30.0 for n in names}
        r = regime.classify(self.t, obs_at(self.t, ret=ret))
        self.assertEqual((r["regime"], r["route"]), ("UP", "CALL"))

    def test_fresh_broad_fall_is_put(self):
        names = list(core.NAMES)
        ret = {n: -30.0 for n in names}
        r = regime.classify(self.t, obs_at(self.t, ret=ret))
        self.assertEqual((r["regime"], r["route"]), ("DOWN", "PUT"))

    def test_mixed_when_no_broad_trend(self):
        names = list(core.NAMES)
        ret = {n: (25.0 if i < 5 else -25.0) for i, n in enumerate(names)}
        r = regime.classify(self.t, obs_at(self.t, ret=ret))
        self.assertEqual((r["regime"], r["route"]), ("MIXED", "CASH"))

    def test_missing_breadth_name_is_input_gap(self):
        ret = {n: 30.0 for n in list(core.NAMES)[:-1]}
        r = regime.classify(self.t, obs_at(self.t, ret=ret))
        self.assertEqual(r["regime"], "UNKNOWN")
        self.assertEqual(r["reason"], "Incomplete breadth")

    def test_nonfinite_return_is_input_gap(self):
        ret = {n: 30.0 for n in core.NAMES}
        ret[list(core.NAMES)[0]] = float("nan")
        self.assertEqual(regime.classify(self.t, obs_at(self.t, ret=ret))["regime"], "UNKNOWN")

    def test_stale_price_bar_label_rejected(self):
        # label 10:27 => 240 s old (>150 s max)
        r = regime.classify(self.t, obs_at(self.t, asof="10:27"))
        self.assertEqual(r["reason"], "Missing or stale price or volatility bar")

    def test_price_bar_wrong_day_rejected(self):
        r = regime.classify(self.t, obs_at(self.t, bar_day="2026-12-18"))
        self.assertEqual(r["regime"], "UNKNOWN")

    def test_future_vol_bar_rejected(self):
        r = regime.classify(self.t, obs_at(self.t, vlabel="2026-12-21T10:31:30-05:00"))
        self.assertEqual(r["regime"], "UNKNOWN")

    def test_stale_vol_bar_rejected(self):
        r = regime.classify(self.t, obs_at(self.t, vlabel="2026-12-21T10:20:00-05:00"))
        self.assertEqual(r["regime"], "UNKNOWN")

    def test_nonpositive_vix_rejected(self):
        r = regime.classify(self.t, obs_at(self.t, vix=0.0))
        self.assertEqual(r["regime"], "UNKNOWN")

    def test_inverted_curve_routes_cash(self):
        r = regime.classify(self.t, obs_at(self.t, vix=21.0, vix3m=20.0))
        self.assertEqual((r["regime"], r["route"]), ("INVERTED", "CASH"))


class DecideWindowTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="uw_r14_"))
        self.t = datetime(2026, 12, 21, 10, 31, 10, tzinfo=ET)

    def test_lock_then_replay_same_record(self):
        obs = obs_at(self.t)
        a = regime.decide(self.root, self.t, obs)
        b = regime.decide(self.root, self.t + timedelta(seconds=40), obs)
        self.assertEqual(a["status"], "LOCKED")
        self.assertEqual(a["at"], b["at"])

    def test_waiting_before_1031(self):
        r = regime.decide(self.root, datetime(2026, 12, 21, 10, 30, 59, tzinfo=ET), obs_at(self.t))
        self.assertEqual(r["status"], "WAITING")

    def test_missed_after_lock_window(self):
        r = regime.decide(self.root, datetime(2026, 12, 21, 10, 35, 0, tzinfo=ET), obs_at(self.t))
        self.assertEqual(r["status"], "MISSED")
        self.assertEqual(r["route"], "CASH")

    def test_early_close_no_decision(self):
        r = regime.decide(self.root, datetime(2026, 11, 27, 10, 31, 0, tzinfo=ET), obs_at(self.t))
        self.assertEqual(r["status"], "NO FULL SESSION")

    def test_future_stamp_in_record_rejected(self):
        bad = dict(status="LOCKED", regime="UP", route="CALL", at="2026-12-21T10:40:00-05:00")
        (self.root / "regime_2026-12-21.json").write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ValueError):
            regime.decide(self.root, self.t, obs_at(self.t))

    def test_locked_outside_window_rejected(self):
        bad = dict(status="LOCKED", regime="UP", route="CALL", at="2026-12-21T10:36:00-05:00")
        (self.root / "regime_2026-12-21.json").write_text(json.dumps(bad), encoding="utf-8")
        with self.assertRaises(ValueError):
            regime.decide(self.root, self.t + timedelta(minutes=10), obs_at(self.t))

    def test_naive_timestamp_rejected(self):
        with self.assertRaises(ValueError):
            regime.decide(self.root, datetime(2026, 12, 21, 10, 31, 0), obs_at(self.t))


class ExactBarTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_l30()

    def df(self, rows):
        return pd.DataFrame({"et": [pd.Timestamp(r[0], tz=ET) for r in rows],
                             "open": [r[1] for r in rows], "close": [r[2] for r in rows]})

    def test_exact_bar_found(self):
        d = self.df([("2026-12-21 15:29", np.nan, 100.0), ("2026-12-21 15:59", np.nan, 101.0)])
        self.assertEqual(self.m.exact(d, "2026-12-21", 389, "close"), 101.0)

    def test_missing_1559_not_forward_filled(self):
        d = self.df([("2026-12-21 15:29", np.nan, 100.0), ("2026-12-21 15:58", np.nan, 100.5)])
        self.assertIsNone(self.m.exact(d, "2026-12-21", 389, "close"))

    def test_duplicate_1559_row_rejected(self):
        d = self.df([("2026-12-21 15:59", np.nan, 101.0), ("2026-12-21 15:59", np.nan, 102.0)])
        self.assertIsNone(self.m.exact(d, "2026-12-21", 389, "close"))

    def test_nonpositive_or_nan_rejected(self):
        d0 = self.df([("2026-12-21 15:59", np.nan, 0.0)])
        dn = self.df([("2026-12-21 15:59", np.nan, np.nan)])
        self.assertIsNone(self.m.exact(d0, "2026-12-21", 389, "close"))
        self.assertIsNone(self.m.exact(dn, "2026-12-21", 389, "close"))

    def test_exact_0930_open_uses_slot_zero(self):
        d = self.df([("2026-12-21 09:30", 100.0, np.nan)])
        self.assertEqual(self.m.exact(d, "2026-12-21", 0, "open"), 100.0)

    def test_calendar_early_close_and_following(self):
        s = self.m._sessions
        self.assertEqual(s.close(date(2026, 11, 27)), 780)        # early close
        self.assertEqual(s.close(date(2026, 12, 25)), 0)          # holiday
        self.assertEqual(s.following(date(2026, 12, 24)), date(2026, 12, 28))


class _FakeDT(datetime):
    FIXED = datetime(2026, 12, 21, 17, 0, tzinfo=ET)

    @classmethod
    def now(cls, tz=None):
        return cls.FIXED.astimezone(tz) if tz else cls.FIXED


class LedgerDuplicateRunTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_l30()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="uw_r14_l30_"))
        (self.tmp / "jobs").mkdir()
        (self.tmp / "logs").mkdir()
        self.m.STATE = self.tmp / "jobs/last30_state.json"
        self.m.LEDGER = self.tmp / "logs/last30_trades.jsonl"
        self.m.datetime = _FakeDT
        self.m.notify = lambda text: None
        bars = pd.DataFrame({
            "et": [pd.Timestamp("2026-12-21 09:30", tz=ET), pd.Timestamp("2026-12-21 15:29", tz=ET),
                   pd.Timestamp("2026-12-21 15:59", tz=ET)],
            "open": [100.0, np.nan, np.nan], "close": [np.nan, 100.0, 98.0]})
        self.bars = bars
        self.m.bounded_fetch = lambda sym, start, end: bars.copy()

    def rows(self):
        if not self.m.LEDGER.exists():
            return []
        return [json.loads(x) for x in self.m.LEDGER.read_text(encoding="utf-8").splitlines() if x.strip()]

    def test_duplicate_run_is_idempotent(self):
        self.m.run_batch()
        st = json.loads(self.m.STATE.read_text())
        self.assertEqual(len(st["pending"]), len(self.m.SYMS))
        n1 = len(self.rows())
        self.m.run_batch()
        st2 = json.loads(self.m.STATE.read_text())
        self.assertEqual(len(self.rows()), n1)
        self.assertEqual(len(st2["pending"]), len(st["pending"]))
        keys = [(r["symbol"], r["date"], r["status"]) for r in self.rows()]
        self.assertEqual(len(keys), len(set(keys)))

    def test_interrupted_transaction_is_replayed_not_duplicated(self):
        rec = dict(symbol="SPY", date="2026-12-18", r30=-2.0, entry_close=100.0, status="pending",
                   deep=False, abs_r30=2.0)
        tx = dict(events=[rec], state=dict(pending=[rec], done=[]))
        self.m.STATE.with_suffix(".transaction").write_text(json.dumps(tx), encoding="utf-8")
        self.m.run_batch()
        rows = self.rows()
        pend = [r for r in rows if r["symbol"] == "SPY" and r["date"] == "2026-12-18" and r["status"] == "pending"]
        closed = [r for r in rows if r["symbol"] == "SPY" and r["date"] == "2026-12-18" and r["status"] == "closed"]
        self.assertEqual(len(pend), 1)         # replayed once
        self.assertEqual(len(closed), 1)       # settled at 2026-12-21 09:30 open (100.0)
        self.assertAlmostEqual(closed[0]["pnl_pct"], -0.02, places=6)
        self.assertFalse(self.m.STATE.with_suffix(".transaction").exists())
        n1 = len(rows)
        self.m.run_batch()
        self.assertEqual(len(self.rows()), n1)  # replay of finished state adds nothing
        keys = [(r["symbol"], r["date"], r["status"]) for r in self.rows()]
        self.assertEqual(len(keys), len(set(keys)))


if __name__ == "__main__":
    unittest.main(verbosity=2)
