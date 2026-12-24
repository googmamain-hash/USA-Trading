#!/usr/bin/env python3
"""Offline synthetic tests for US-R18 forward runner (no network, only local temp under R18)."""
from __future__ import annotations

import hashlib
import json
import shutil
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import pead_r18_runner as runner

BASE = Path(__file__).resolve().parent
TMP_ROOT = BASE / "_test_tmp"
ASOF = "2026-12-22"
FS = "2026-12-22"
HIST_D = "2026-12-17"


def _sha(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _all_sessions(a: date, b: date) -> list[str]:
    mod = runner.load_pead_shadow()
    return [d.isoformat() for d in mod.session_list(a, b)]


def build_fixture(data_dir: Path) -> None:
    data_dir.mkdir(parents=True, exist_ok=True)
    dates = _all_sessions(date(2026, 9, 1), date(2027, 2, 5))
    assert "2026-12-22" in dates and "2026-12-23" in dates
    rows = []
    for sym in ("ABC", "XYZ"):
        for d in dates:
            rows.append(dict(symbol=sym, date=d, open=100.0, high=101.0, low=99.0,
                             close=100.0, volume=1000.0))
    stocks = pd.DataFrame(rows)
    # ABC: strong forward reaction on D=2026-12-22 (release 2026-12-21 after close)
    def set_stock(sym, d, **kw):
        m = (stocks.symbol == sym) & (stocks.date == d)
        assert m.sum() == 1, (sym, d)
        for k, v in kw.items():
            stocks.loc[m, k] = v
    set_stock("ABC", "2026-12-21", close=100.0, open=100.0, volume=1000.0)
    set_stock("ABC", "2026-12-22", open=101.0, close=103.0, high=103.5, low=100.5, volume=5000.0)
    set_stock("ABC", "2026-12-23", open=105.0, close=106.0, high=106.5, low=104.5, volume=1000.0)
    set_stock("ABC", "2026-12-24", open=999.0, close=999.0, high=999.0, low=999.0, volume=1000.0)
    # XYZ: strong historical reaction on D=2026-12-17, before the forward boundary
    set_stock("XYZ", "2026-12-16", close=100.0, open=100.0, volume=1000.0)
    set_stock("XYZ", "2026-12-17", open=101.0, close=104.0, high=104.5, low=100.5, volume=5000.0)
    set_stock("XYZ", "2026-12-18", open=104.0, close=104.0, volume=1000.0)
    stocks.to_parquet(data_dir / "sp500_daily.parquet", index=False)

    # Complete SPY benchmark on every session in the fixture
    spy = pd.DataFrame({
        "date": dates, "symbol": "SPY", "open": 500.0, "high": 501.0, "low": 499.0,
        "close": 501.0, "volume": 1000000.0,
    })
    # distinct positive benchmark prices around the test window
    for d, o, c in [("2026-12-21", 500.0, 501.0), ("2026-12-22", 502.0, 503.0),
                    ("2026-12-23", 504.0, 505.0), ("2026-12-24", 506.0, 507.0)]:
        m = spy.date == d
        spy.loc[m, "open"] = o
        spy.loc[m, "close"] = c
    spy.to_parquet(data_dir / "underlying_daily_long.parquet", index=False)

    events = pd.DataFrame([
        dict(symbol="ABC", datetime="2026-12-21T16:00:00-05:00", eps_est=1.0, eps_rep=1.1, surprise_pct=10.0),
        dict(symbol="XYZ", datetime="2026-12-17T09:00:00-05:00", eps_est=1.0, eps_rep=1.1, surprise_pct=10.0),
        dict(symbol="FUT", datetime="2026-12-23T16:00:00-05:00", eps_est=1.0, eps_rep=1.1, surprise_pct=10.0),
    ])
    events.to_parquet(data_dir / "earnings_sp500.parquet", index=False)


def load_frame(data_dir: Path, name: str) -> pd.DataFrame:
    return pd.read_parquet(data_dir / name)


def save_frame(df: pd.DataFrame, data_dir: Path, name: str) -> None:
    df.to_parquet(data_dir / name, index=False)


def state_of(root: Path) -> dict:
    return json.loads((root / "shadow_state" / "state.json").read_text(encoding="utf-8"))


class RunnerTests(unittest.TestCase):
    def setUp(self):
        TMP_ROOT.mkdir(parents=True, exist_ok=True)
        self.tmp = Path(tempfile.mkdtemp(prefix="r18_", dir=str(TMP_ROOT)))
        self.data = self.tmp / "data"
        self.root = self.tmp / "run"
        build_fixture(self.data)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_it(self, asof=ASOF, fs=FS, **kwargs):
        return runner.run_runner(asof=asof, forward_start=fs, data_dir=self.data,
                                 root=self.root, **kwargs)

    def assert_no_state_no_prepared(self, asof=ASOF):
        self.assertFalse((self.root / "shadow_state" / "state.json").exists())
        self.assertFalse((self.root / "prepared" / asof).exists())

    # ---------- core forward behaviour / no lookahead ----------
    def test_forward_signal_no_lookahead(self):
        res = self.run_it()
        self.assertEqual(res["status"], "OK", res)
        self.assertTrue(res["state_written"])
        prep = res["prepared"]
        self.assertEqual(prep["spy_benchmark"]["status"], "COMPLETE")
        self.assertEqual(prep["row_counts"]["events_after_asof_excluded"], 1)  # FUT 12-23 excluded
        bars = pd.read_csv(Path(prep["prepared_dir"]) / "bars.csv")
        self.assertLessEqual(bars["date"].max(), ASOF)
        self.assertNotIn("2026-12-23", set(bars["date"]))
        events = pd.read_csv(Path(prep["prepared_dir"]) / "events.csv")
        self.assertTrue((pd.to_datetime(events["datetime"], utc=True).dt.tz_convert("America/New_York")
                         .dt.strftime("%Y-%m-%d") <= ASOF).all())
        self.assertNotIn("FUT", set(events["symbol"]))
        st = state_of(self.root)
        self.assertEqual(set(st["positions"].keys()), {"ABC|2026-12-22"})
        rec = st["positions"]["ABC|2026-12-22"]
        self.assertEqual(rec["status"], "PENDING_ENTRY")
        self.assertAlmostEqual(rec["reaction"], 0.03, places=6)
        self.assertIsNone(rec["entry"])  # 12-23 open=105 exists in source but is future
        self.assertEqual(rec["entry_date"], "2026-12-23")
        self.assertEqual(rec["vclass"], "PASS")
        self.assertAlmostEqual(rec["volume_ratio"], 5.0, places=6)
        counts = res["shadow"]["counts"]
        self.assertEqual(counts["new_signals"], 1)
        self.assertEqual(counts["historical_rejected"], 1)  # XYZ rejected
        self.assertEqual(counts["future_events_ignored"], 0)
        self.assertEqual(counts["weak_ignored"], 0)

    def test_rerun_byte_identical_and_changes_empty(self):
        res1 = self.run_it()
        self.assertEqual(res1["status"], "OK")
        sp = self.root / "shadow_state" / "state.json"
        lp = self.root / "shadow_state" / "ledger.jsonl"
        prep = Path(res1["prepared"]["prepared_dir"])
        snap = {p: _sha(p) for p in [sp, lp, prep / "bars.csv", prep / "events.csv", prep / "manifest.json"]}
        res2 = self.run_it()
        self.assertEqual(res2["status"], "OK")
        self.assertEqual(res2["shadow"]["changes"], [])
        for p, h in snap.items():
            self.assertEqual(_sha(p), h, f"{p} changed on rerun")
        self.assertEqual(res2["shadow"]["state_written"], True)

    def test_progression_records_entry_on_exact_next_session_open(self):
        res1 = self.run_it()
        self.assertEqual(res1["status"], "OK")
        self.assertIsNone(state_of(self.root)["positions"]["ABC|2026-12-22"]["entry"])
        res2 = self.run_it(asof="2026-12-23")
        self.assertEqual(res2["status"], "OK", res2)
        st = state_of(self.root)
        self.assertEqual(set(st["positions"].keys()), {"ABC|2026-12-22"})
        rec = st["positions"]["ABC|2026-12-22"]
        self.assertEqual(rec["status"], "OPEN")
        self.assertEqual(rec["entry"], 105.0)
        self.assertIsNone(rec["exit"])
        self.assertGreater(rec["exit_date"], "2026-12-23")
        # prepared input for 12-23 must stop at 12-23 (no 12-24 999px row)
        bars = pd.read_csv(Path(res2["prepared"]["prepared_dir"]) / "bars.csv")
        self.assertEqual(bars["date"].max(), "2026-12-23")
        abc23 = bars[(bars.symbol == "ABC") & (bars.date == "2026-12-23")].iloc[0]
        self.assertEqual(abc23["open"], 105.0)
        self.assertNotIn("2026-12-24", set(bars["date"]))

    def test_historical_not_backfilled_state_starting_before_boundary(self):
        res = self.run_it(asof="2026-12-18", fs=FS)
        self.assertEqual(res["status"], "OK", res)
        st = state_of(self.root)
        self.assertEqual(st["forward_start"], FS)
        self.assertEqual(st["positions"], {})
        self.assertEqual(res["shadow"]["counts"]["historical_rejected"], 1)  # XYZ
        # later forward run sees only the forward event, never backfills XYZ
        res2 = self.run_it(asof=ASOF, fs=FS)
        self.assertEqual(res2["status"], "OK", res2)
        st2 = state_of(self.root)
        self.assertEqual(set(st2["positions"].keys()), {"ABC|2026-12-22"})
        self.assertNotIn("XYZ|2026-12-17", st2["positions"])
        self.assertEqual(res2["shadow"]["counts"]["historical_rejected"], 1)

    def test_separation_historical_replay_not_invoked_and_r15_untouched(self):
        src = (BASE / "pead_r18_runner.py").read_text(encoding="utf-8")
        self.assertNotIn("historical_replay", src)
        self.assertFalse(hasattr(runner, "run_historical_replay"))
        r15 = runner.R15_DIR
        watch = [r15 / "pead_shadow.py", r15 / "pead_historical_replay.py",
                 r15 / "stage3_historical_replay.json", r15 / "shadow_state" / "state.json",
                 r15 / "shadow_state" / "ledger.jsonl"]
        before = {p: _sha(p) for p in watch if p.exists()}
        before_listing = sorted(p.name for p in r15.iterdir())
        res = self.run_it()
        self.assertEqual(res["status"], "OK")
        after = {p: _sha(p) for p in watch if p.exists()}
        after_listing = sorted(p.name for p in r15.iterdir())
        self.assertEqual(before, after)
        self.assertEqual(before_listing, after_listing)

    # ---------- data gaps / fail closed ----------
    def test_spy_missing_on_asof_fails_closed(self):
        spy = load_frame(self.data, "underlying_daily_long.parquet")
        save_frame(spy[spy.date != ASOF], self.data, "underlying_daily_long.parquet")
        res = self.run_it()
        self.assertEqual(res["status"], "SPY_BENCHMARK_INCOMPLETE", res)
        self.assertFalse(res["state_written"])
        self.assertIn(ASOF, res["details"]["missing_spy_sessions"])
        self.assert_no_state_no_prepared()

    def test_spy_mid_window_gap_fails_closed(self):
        spy = load_frame(self.data, "underlying_daily_long.parquet")
        save_frame(spy[spy.date != "2026-11-10"], self.data, "underlying_daily_long.parquet")
        res = self.run_it()
        self.assertEqual(res["status"], "SPY_BENCHMARK_INCOMPLETE", res)
        self.assertIn("2026-11-10", res["details"]["missing_spy_sessions"])
        self.assert_no_state_no_prepared()

    def test_spy_duplicate_date_fails_closed(self):
        spy = load_frame(self.data, "underlying_daily_long.parquet")
        dup = spy[spy.date == ASOF].copy()
        save_frame(pd.concat([spy, dup], ignore_index=True), self.data, "underlying_daily_long.parquet")
        res = self.run_it()
        self.assertEqual(res["status"], "SPY_BENCHMARK_INCOMPLETE", res)
        self.assertIn(ASOF, res["details"]["duplicate_spy_sessions"])
        self.assert_no_state_no_prepared()

    def test_spy_invalid_price_fails_closed(self):
        spy = load_frame(self.data, "underlying_daily_long.parquet")
        spy.loc[spy.date == "2026-12-11", "close"] = np.nan
        save_frame(spy, self.data, "underlying_daily_long.parquet")
        res = self.run_it()
        self.assertEqual(res["status"], "SPY_BENCHMARK_INCOMPLETE", res)
        self.assertIn("2026-12-11", res["details"]["invalid_spy_sessions"])
        self.assert_no_state_no_prepared()

    def test_stale_stock_input_fails_closed(self):
        stocks = load_frame(self.data, "sp500_daily.parquet")
        save_frame(stocks[stocks.date != ASOF], self.data, "sp500_daily.parquet")
        res = self.run_it()
        self.assertEqual(res["status"], "STALE_INPUT", res)
        self.assert_no_state_no_prepared()

    def test_missing_events_file_fails_closed(self):
        (self.data / "earnings_sp500.parquet").unlink()
        res = self.run_it()
        self.assertEqual(res["status"], "DATA_MISSING", res)
        self.assert_no_state_no_prepared()

    def test_non_session_asof_fails_closed(self):
        res = self.run_it(asof="2026-12-25")
        self.assertEqual(res["status"], "NOT_A_SESSION", res)
        self.assert_no_state_no_prepared("2026-12-25")

    def test_forward_boundary_minimum_enforced(self):
        res = self.run_it(fs="2026-12-21")
        self.assertEqual(res["status"], "FORWARD_BOUNDARY_INVALID", res)
        self.assert_no_state_no_prepared()
        res2 = self.run_it(fs="2026-12-18")
        self.assertEqual(res2["status"], "FORWARD_BOUNDARY_INVALID", res2)

    def test_forward_start_immutable(self):
        res = self.run_it()
        self.assertEqual(res["status"], "OK")
        sp = self.root / "shadow_state" / "state.json"
        h = _sha(sp)
        res2 = self.run_it(fs="2026-12-23")
        self.assertEqual(res2["status"], "FORWARD_START_IMMUTABLE", res2)
        self.assertEqual(_sha(sp), h)

    def test_failed_rerun_keeps_prior_state_unchanged(self):
        res = self.run_it()
        self.assertEqual(res["status"], "OK")
        sp = self.root / "shadow_state" / "state.json"
        lp = self.root / "shadow_state" / "ledger.jsonl"
        snap = {sp: _sha(sp), lp: _sha(lp)}
        spy = load_frame(self.data, "underlying_daily_long.parquet")
        save_frame(spy[spy.date != "2026-12-23"], self.data, "underlying_daily_long.parquet")
        res2 = self.run_it(asof="2026-12-23")
        self.assertEqual(res2["status"], "SPY_BENCHMARK_INCOMPLETE", res2)
        for p, h in snap.items():
            self.assertEqual(_sha(p), h)
        self.assertFalse((self.root / "prepared" / "2026-12-23").exists())

    def test_asof_before_state_refused(self):
        res = self.run_it()
        self.assertEqual(res["status"], "OK")
        sp = self.root / "shadow_state" / "state.json"
        h = _sha(sp)
        res2 = self.run_it(asof="2026-12-21")
        self.assertEqual(res2["status"], "ASOF_BEFORE_STATE", res2)
        self.assertEqual(_sha(sp), h)
        self.assertFalse((self.root / "prepared" / "2026-12-21").exists())

    def test_text_output_cannot_escape_root(self):
        res = runner.run_runner(asof=ASOF, forward_start=FS, data_dir=self.data,
                                root=self.root, state_dir=self.tmp / "outside_state")
        self.assertEqual(res["status"], "OUTPUT_OUTSIDE_ROOT", res)
        self.assert_no_state_no_prepared()


if __name__ == "__main__":
    unittest.main(verbosity=2)
