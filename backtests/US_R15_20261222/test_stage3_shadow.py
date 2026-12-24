#!/usr/bin/env python3
"""Isolated synthetic tests for Stage 3 forward-only PEAD shadow evaluator.

All fixture state/inputs live under R15/fixtures_stage3; no network, no broker,
no scheduling, no LLM. Tests cover valid lifecycle, restart idempotence, lookahead
rejection, missing entry/exit/reaction prices, missing/stale input files, duplicate
bars/events, immutable forward_start, manifest flow and replay separation.

Run:  python -m unittest -v test_stage3_shadow
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import unittest
from datetime import date, datetime
from pathlib import Path

import pandas as pd

R15 = Path(__file__).resolve().parent
sys.path.insert(0, str(R15))
import pead_shadow as S  # noqa: E402
import pead_historical_replay as H  # noqa: E402

FIX = R15 / "fixtures_stage3"
BASE_SYMS = ("AAPL", "MSFT", "SPY")
BARS_START = date(2026, 11, 2)
BARS_END = date(2027, 2, 26)
D_OLD = date(2026, 11, 4)
D_NEW = date(2026, 12, 4)
ENTRY = date(2026, 12, 7)
EXIT = date(2026, 12, 18)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_case(name: str, *, missing_entry=False, missing_exit=False, missing_D=False,
               dup_bar=False, dup_event=False, rows_end: date = BARS_END,
               stale_bars_dir=None) -> tuple[Path, Path, Path]:
    root = FIX / name
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    sessions = [d for d in S.session_list(BARS_START, rows_end)]
    rows = []
    overrides = {
        ("AAPL", date(2026, 11, 3)): (100.0, 100.0, 1_000_000.0),
        ("AAPL", D_OLD): (100.0, 110.0, 1_500_000.0),          # old strong event (+10%)
        ("AAPL", date(2026, 12, 3)): (100.0, 100.0, 1_000_000.0),
        ("AAPL", D_NEW): (100.0, 105.0, 2_000_000.0),          # new strong (+5%), volume PASS
        ("AAPL", ENTRY): (106.0, 107.0, 1_000_000.0),
        ("AAPL", date(2026, 12, 8)): (999.0, 999.0, 1_000_000.0),  # must never be used
        ("AAPL", EXIT): (100.0, 120.0, 1_000_000.0),
        ("SPY", ENTRY): (500.0, 500.0, 1_000_000.0),
        ("SPY", EXIT): (500.0, 510.0, 1_000_000.0),
    }
    for d in sessions:
        for sym in BASE_SYMS:
            base = 500.0 if sym == "SPY" else 100.0
            o, c, v = overrides.get((sym, d), (base, base, 1_000_000.0))
            if missing_entry and sym == "AAPL" and d == ENTRY:
                continue
            if missing_exit and sym == "AAPL" and d == EXIT:
                continue
            if missing_D and sym == "AAPL" and d == D_NEW:
                continue
            rows.append(dict(symbol=sym, date=str(d), open=o, close=c, volume=v))
    if dup_bar:
        rows.append(dict(symbol="AAPL", date=str(ENTRY), open=777.0, close=777.0, volume=1_000_000.0))
    if rows_end == BARS_END:
        # include a late bar far after as_of to prove future rows are filtered
        pass
    bars = pd.DataFrame(rows)
    events_rows = [
        ("MSFT", "2026-12-03T21:00:00+00:00"),   # D=12-04, reaction 0 -> weak
        ("AAPL", "2026-12-10T21:00:00+00:00"),   # D=12-11 -> future at asof 12-04
        ("AAPL", "2026-11-03T21:00:00+00:00"),   # D=11-04 -> strong but historical
        ("AAPL", "2026-12-03T21:00:00+00:00"),   # D=12-04 -> strong new signal
    ]
    if dup_event:
        events_rows.append(("AAPL", "2026-12-03T21:00:00+00:00"))
    events = pd.DataFrame(events_rows, columns=["symbol", "datetime"])
    bars_path, events_path = root / "bars.csv", root / "events.csv"
    bars.to_csv(bars_path, index=False)
    events.to_csv(events_path, index=False)
    (root / "manifest.json").write_text(json.dumps(dict(
        as_of=str(D_NEW), forward_start="2026-12-01", bars="bars.csv", events="events.csv",
        source="synthetic R15 fixture")), encoding="utf-8")
    return root, bars_path, events_path


def run(root: Path, asof: date, state="state", **kw):
    return S.run_shadow(bars_path=root / "bars.csv", events_path=root / "events.csv",
                        asof=str(asof), state_dir=root / state,
                        forward_start=kw.pop("forward_start", "2026-12-01"), **kw)


class Stage3ShadowTests(unittest.TestCase):

    def test_01_valid_signal_pending_and_no_lookahead(self):
        root, _, _ = build_case("valid_lifecycle")
        rep = run(root, D_NEW)
        self.assertEqual(rep["status"], "OK")
        c = rep["counts"]
        self.assertEqual(c["new_signals"], 1)
        self.assertEqual(c["weak_ignored"], 1)                 # MSFT 0% ignored
        self.assertGreaterEqual(c["historical_rejected"], 1)  # old AAPL strong rejected
        self.assertGreaterEqual(c["future_events_ignored"], 1)
        self.assertGreater(rep["input"]["future_bar_rows_ignored"], 0)
        st = json.loads((root / "state" / "state.json").read_text())
        self.assertEqual(list(st["positions"]), [f"AAPL|{D_NEW}"])
        rec = st["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "PENDING_ENTRY")
        self.assertEqual(rec["vclass"], "PASS")
        self.assertAlmostEqual(rec["reaction"], 0.05, places=9)
        self.assertIsNone(rec["entry"])              # entry bar 12-07 exists in file but is future
        self.assertIsNone(rec["exit"])
        # exactly one ledger SIGNAL row
        lines = [json.loads(l) for l in (root / "state" / "ledger.jsonl").read_text().splitlines()]
        self.assertEqual(len(lines), 1)
        self.assertEqual(lines[0]["event"], "SIGNAL")

    def test_02_restart_idempotence_same_asof(self):
        root, _, _ = build_case("idempotent")
        rep1 = run(root, D_NEW)
        h_state, h_led = sha(root / "state" / "state.json"), sha(root / "state" / "ledger.jsonl")
        rep2 = run(root, D_NEW)
        self.assertEqual(rep2["status"], "OK")
        self.assertEqual(rep2["counts"]["new_signals"], 0)
        self.assertEqual(rep2["changes"], [])
        self.assertEqual(rep1["positions_status"], rep2["positions_status"])
        self.assertEqual(h_state, sha(root / "state" / "state.json"))
        self.assertEqual(h_led, sha(root / "state" / "ledger.jsonl"))

    def test_03_entry_next_open_exact_and_idempotent(self):
        root, _, _ = build_case("entry_next_open")
        run(root, D_NEW)
        rep = run(root, ENTRY)
        c = rep["counts"]
        self.assertEqual(c["entries_recorded"], 1)
        self.assertEqual(c["new_signals"], 0)
        rec = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "OPEN")
        self.assertEqual(rec["entry_date"], str(ENTRY))
        self.assertEqual(rec["entry"], 106.0)       # not 999 from 12-08
        self.assertEqual(rec["exit_date"], str(EXIT))
        h1 = sha(root / "state" / "state.json")
        rep_b = run(root, ENTRY)
        self.assertEqual(rep_b["changes"], [])
        self.assertEqual(h1, sha(root / "state" / "state.json"))
        # one ENTRY line total in ledger
        ev = [json.loads(l)["event"] for l in (root / "state" / "ledger.jsonl").read_text().splitlines()]
        self.assertEqual(ev.count("ENTRY"), 1)

    def test_04_exit_d_plus_10_and_metrics(self):
        root, _, _ = build_case("exit_metrics")
        run(root, D_NEW)
        run(root, ENTRY)
        rep = run(root, EXIT)
        c = rep["counts"]
        self.assertEqual(c["exits_recorded"], 1)
        rec = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "CLOSED")
        self.assertEqual(rec["exit_date"], str(EXIT))
        self.assertEqual(rec["exit"], 120.0)
        gross = 120.0 / 106.0 - 1.0
        self.assertAlmostEqual(rec["gross_return_pct"], round(gross * 100, 6), places=5)
        self.assertAlmostEqual(rec["net_return_pct_5bp"], round((gross - 5e-4) * 100, 6), places=5)
        self.assertAlmostEqual(rec["net_return_pct_2bp"], round((gross - 2e-4) * 100, 6), places=5)
        self.assertAlmostEqual(rec["net_return_pct_10bp"], round((gross - 1e-3) * 100, 6), places=5)
        self.assertAlmostEqual(rec["spy_return_pct"], 2.0, places=6)
        self.assertAlmostEqual(rec["net_excess_bp_5"], round((gross - 0.02) * 1e4 - 5, 6), places=4)
        self.assertEqual(rec["benchmark_status"], "OK")
        h = sha(root / "state" / "state.json")
        rep_b = run(root, EXIT)
        self.assertEqual(rep_b["changes"], [])
        self.assertEqual(h, sha(root / "state" / "state.json"))
        ev = [json.loads(l)["event"] for l in (root / "state" / "ledger.jsonl").read_text().splitlines()]
        self.assertEqual(ev.count("SIGNAL"), 1)
        self.assertEqual(ev.count("ENTRY"), 1)
        self.assertEqual(ev.count("EXIT"), 1)

    def test_05_missing_entry_bar_no_fabricated_fill(self):
        root, _, _ = build_case("missing_entry", missing_entry=True)
        run(root, D_NEW)
        rep = run(root, ENTRY)
        self.assertEqual(rep["counts"]["entry_unavailable"], 1)
        self.assertEqual(rep["counts"]["entries_recorded"], 0)
        rec = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "ENTRY_UNAVAILABLE")
        self.assertIsNone(rec["entry"])
        # later run does not revive or substitute 12-08 price
        rep2 = run(root, EXIT)
        rec2 = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec2["status"], "ENTRY_UNAVAILABLE")
        self.assertIsNone(rec2["entry"])
        self.assertEqual(rep2["counts"]["entries_recorded"], 0)

    def test_06_missing_exit_bar_stays_unavailable(self):
        root, _, _ = build_case("missing_exit", missing_exit=True)
        run(root, D_NEW)
        run(root, ENTRY)
        rep = run(root, EXIT)
        self.assertEqual(rep["counts"]["exit_unavailable"], 1)
        self.assertEqual(rep["counts"]["exits_recorded"], 0)
        rec = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "EXIT_UNAVAILABLE")
        self.assertIsNone(rec["exit"])
        self.assertNotIn("net_return_pct_5bp", rec)
        # a later session must not fill at a later close
        rep2 = run(root, date(2026, 12, 21))
        rec2 = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec2["status"], "EXIT_UNAVAILABLE")
        self.assertIsNone(rec2["exit"])
        self.assertEqual(rep2["counts"]["exits_recorded"], 0)

    def test_07_missing_reaction_close(self):
        root, _, _ = build_case("missing_D", missing_D=True)
        rep = run(root, D_NEW)
        self.assertEqual(rep["counts"]["reaction_unavailable"], 1)
        self.assertEqual(rep["counts"]["new_signals"], 0)
        rec = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "REACTION_UNAVAILABLE")
        self.assertIsNone(rec["entry"])

    def test_08_missing_files_and_stale_data(self):
        root, bars, events = build_case("missing_files")
        rep = S.run_shadow(bars_path=root / "nope.csv", events_path=events, asof=str(D_NEW),
                           state_dir=root / "state", forward_start="2026-12-01")
        self.assertEqual(rep["status"], "DATA_MISSING")
        self.assertFalse((root / "state").exists())
        rep = S.run_shadow(bars_path=bars, events_path=root / "nope.csv", asof=str(D_NEW),
                           state_dir=root / "state", forward_start="2026-12-01")
        self.assertEqual(rep["status"], "DATA_MISSING")
        self.assertFalse((root / "state").exists())
        rep = S.run_shadow(bars_path=bars, events_path=events, asof=str(D_NEW),
                           state_dir=root / "state", manifest_path=root / "nope.json")
        self.assertEqual(rep["status"], "DATA_MISSING")
        # stale: bars stop before as_of -> fail closed, no state written
        root2, bars2, events2 = build_case("stale_input", rows_end=date(2026, 12, 3))
        rep = run(root2, D_NEW)
        self.assertEqual(rep["status"], "DATA_STALE")
        self.assertFalse((root2 / "state" / "state.json").exists())

    def test_09_lookahead_and_asof_order(self):
        root, _, _ = build_case("lookahead")
        run(root, D_NEW)
        run(root, ENTRY)
        h = sha(root / "state" / "state.json")
        rep = run(root, D_NEW)   # rewind below saved as_of
        self.assertEqual(rep["status"], "ASOF_BEFORE_STATE")
        self.assertEqual(h, sha(root / "state" / "state.json"))
        rep2 = run(root, ENTRY, forward_start="2026-11-01")  # cannot move forward_start earlier
        self.assertEqual(rep2["status"], "FORWARD_START_IMMUTABLE")
        self.assertEqual(h, sha(root / "state" / "state.json"))

    def test_10_duplicate_bars_and_events(self):
        root, _, _ = build_case("dups", dup_bar=True, dup_event=True)
        rep = run(root, D_NEW)
        self.assertEqual(rep["counts"]["new_signals"], 1)
        self.assertGreaterEqual(rep["counts"]["duplicate_events_deduped"], 1)
        rep2 = run(root, ENTRY)
        # conflicting duplicate entry bar -> both copies excluded -> no fill
        self.assertEqual(rep2["counts"]["entry_unavailable"], 1)
        rec = json.loads((root / "state" / "state.json").read_text())["positions"][f"AAPL|{D_NEW}"]
        self.assertEqual(rec["status"], "ENTRY_UNAVAILABLE")
        self.assertIsNone(rec["entry"])

    def test_11_manifest_flow_and_missing_manifest(self):
        root, _, _ = build_case("manifest_flow")
        rep = S.run_shadow(manifest_path=root / "manifest.json", state_dir=root / "state")
        self.assertEqual(rep["status"], "OK")
        self.assertEqual(rep["counts"]["new_signals"], 1)
        self.assertEqual(rep["input"]["manifest"], str(root / "manifest.json"))
        repm = S.run_shadow(manifest_path=root / "absent.json", state_dir=root / "state2")
        self.assertEqual(repm["status"], "DATA_MISSING")

    def test_12_historical_replay_separate(self):
        root, bars, events = build_case("replay_separation")
        b = pd.read_csv(bars)
        ev = pd.read_csv(events)
        hist = H.replay_events(b, ev, date(2026, 11, 1), date(2026, 12, 18))
        # old AAPL 11-04 and new AAPL 12-04 both strong; MSFT weak; future event out of window
        syms_dates = [(str(r.symbol), str(r.date)) for r in hist.itertuples()]
        self.assertIn(("AAPL", "2026-11-04"), syms_dates)
        self.assertIn(("AAPL", "2026-12-04"), syms_dates)
        self.assertNotIn("MSFT", [s for s, _ in syms_dates])
        summ = H.summarize(hist)
        self.assertEqual(summ["mode"], "HISTORICAL_REPLAY_NOT_FORWARD")
        self.assertEqual(summ["events"], 2)
        self.assertEqual(set(summ["costs"]), {"2", "5", "10"})
        # replay writes no shadow state
        self.assertFalse((root / "state").exists())
        # forward shadow rejects the same old event (historical) and only signals 12-04
        rep = run(root, D_NEW)
        st = json.loads((root / "state" / "state.json").read_text())
        self.assertEqual(list(st["positions"]), [f"AAPL|{D_NEW}"])
        self.assertGreaterEqual(rep["counts"]["historical_rejected"], 1)

    def test_13_ledger_matches_state_transitions(self):
        root, _, _ = build_case("ledger_consistency")
        run(root, D_NEW)
        run(root, ENTRY)
        run(root, EXIT)
        st = json.loads((root / "state" / "state.json").read_text())
        rec = st["positions"][f"AAPL|{D_NEW}"]
        lines = [json.loads(l) for l in (root / "state" / "ledger.jsonl").read_text().splitlines()]
        self.assertEqual(len(lines), len(rec["history"]))
        self.assertEqual([x["event"] for x in lines], ["SIGNAL", "ENTRY", "EXIT"])
        self.assertEqual([x["asof"] for x in lines], [str(D_NEW), str(ENTRY), str(EXIT)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
