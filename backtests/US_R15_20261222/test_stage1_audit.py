#!/usr/bin/env python3
"""Isolated synthetic-fixture tests for stage1_replay_audit.py (no network, no live root).

Every fixture is built under R15/fixtures_stage1/<case>/paper_watch — never inside
jobs/paper_watch. Tests assert the audit classifies stale/future/duplicate/missing/valid
records correctly and never changes any fixture file.

Run:  python -m unittest -v test_stage1_audit
"""
from __future__ import annotations

import hashlib
import json
import shutil
import sys
import unittest
from datetime import date, datetime, timedelta
from pathlib import Path

R15 = Path(__file__).resolve().parent
sys.path.insert(0, str(R15))
import stage1_replay_audit as A  # noqa: E402

ET = A.ET
FIX = R15 / "fixtures_stage1"
DAY = date(2026, 12, 21)
EXPIRY = date(2026, 12, 22)
FUTURE_DAY = date(2027, 1, 4)
FUTURE_EXPIRY = date(2027, 1, 8)


def ts(day: date, hh: int, mm: int, ss: int = 0, us: int = 123456) -> datetime:
    return datetime(day.year, day.month, day.day, hh, mm, ss, us, tzinfo=ET)


def sdt(dt: datetime) -> str:
    return dt.isoformat()


def contract(symbol: str, expiry: date, strike: float, side: str) -> str:
    return f"{symbol}{expiry:%y%m%d}{'C' if side == 'call' else 'P'}{round(strike * 1000):08d}"


def make_snapshot(root: Path, day: date, expiry: date, received: datetime, *,
                  spot: float = 730.3, spot_time: datetime | None = None,
                  last_trade: datetime | None = None, strikes=(700.0, 730.0, 737.3, 745.0),
                  stale_legs: bool = False, duplicate: bool = False,
                  spot_age_s: int = 70) -> Path:
    """Write one SPY option receipt with valid structure by default."""
    folder = root / "options" / str(day)
    folder.mkdir(parents=True, exist_ok=True)
    spot_time = spot_time or (received - timedelta(seconds=spot_age_s)).replace(second=0, microsecond=0)
    last_trade = last_trade or (received - timedelta(seconds=30))
    rows = {}
    for side in ("call", "put"):
        for k in strikes:
            code = contract("SPY", expiry, k, side)
            lt = (received - timedelta(seconds=390)) if stale_legs else last_trade
            rows[code] = dict(contractSymbol=code, lastTradeDate=lt.astimezone(A.ET).isoformat().replace("+00:00", "Z"),
                              strike=k, lastPrice=1.0, bid=1.00, ask=1.05, change=0.0, percentChange=0.0,
                              volume=100.0, openInterest=10, impliedVolatility=0.2,
                              inTheMoney=False, contractSize="REGULAR", currency="USD", side=side)
    obj = dict(expiry=str(expiry), received=sdt(received), rows=rows, spot=spot,
               spot_time=sdt(spot_time), summary={}, symbol="SPY")
    name = f"SPY_{expiry}_{received.astimezone(A.ET):%H%M%S%f}.json"
    path = folder / name
    text = json.dumps(obj)
    if duplicate:
        text = text.replace('"symbol": "SPY"', '"symbol": "SPY", "symbol": "SPY"', 1)
    path.write_text(text, encoding="utf-8")
    return path


def valid_returns(spy: float = -25.0, qqq: float = -25.0) -> dict[str, float]:
    """MIXED regime (down=7<8) but BCCS CREDIT and every / other TTM route CASH."""
    r = {n: 5.0 for n in A.NAMES}
    r.update(SPY=spy, QQQ=qqq)
    for n in ("AAPL", "MSFT", "NVDA", "TSLA", "AMZN"):  # 5 falling, 6 rising
        r[n] = -5.0
    return r


def flat_returns() -> dict[str, float]:
    """All routes CASH: MIXED, |SPY|,|QQQ|>10 (Theta CASH), <35, max>-20."""
    r = {n: 4.0 for n in A.NAMES}
    r.update(SPY=15.0, QQQ=-12.0, AAPL=-3.0, MSFT=-4.0, NVDA=2.0, TSLA=-6.0, AMZN=1.0)
    return r


def write_regime(root: Path, day: date, at: datetime, returns: dict[str, float], *,
                 status: str = "LOCKED", regime: str | None = None, route: str | None = None,
                 reason: str = "fixture", valid_inputs: bool = True) -> None:
    up = sum(v > 0 for v in returns.values())
    down = sum(v < 0 for v in returns.values())
    if regime is None:
        regime = "MIXED" if not (up >= 8 and min(returns["SPY"], returns["QQQ"]) >= 20) else "UP"
    if route is None:
        route = "CALL" if regime == "UP" else "PUT" if regime == "DOWN" else "CASH"
    rec = dict(regime=regime, route=route, reason=reason, status=status, at=sdt(at))
    if valid_inputs:
        rec.update(up=up, down=down, returns_bp=returns,
                   price_bar=sdt(at.replace(minute=at.minute - 1, second=0, microsecond=0)),
                   vol_bar=sdt(at.replace(minute=at.minute - 1, second=0, microsecond=0)),
                   vix=15.0, vix3m=18.0)
    (root / f"regime_{day}.json").write_text(json.dumps(rec), encoding="utf-8")


def obs_for(day: date, t: datetime, returns: dict[str, float], *,
            price_age_s: int = 66, bar: str | None = None,
            intraday: dict | None = None, issues=None) -> dict:
    """Monitor observation in the shape regime.classify() reads."""
    label = t - timedelta(seconds=price_age_s)
    label = label.replace(second=0, microsecond=0)
    vbar = (t - timedelta(seconds=66)).replace(second=0, microsecond=0)
    vol = dict(requested=sdt(t), received=sdt(t), daily=dict(date=str(day - timedelta(days=3)),
                                                              vix=15.0, vix3m=18.0),
               intraday=intraday if intraday is not None else dict(bar=sdt(vbar), vix=15.0, vix3m=18.0),
               issues=issues or [])
    return dict(asof=f"{label.hour:02d}:{label.minute:02d}", bar_day=str(day),
                returns_bp=returns, vol=vol, time=sdt(t))


def write_plan(root: Path, day: date, at: datetime, arms: dict[str, str]) -> None:
    (root / f"plan_{day}.json").write_text(
        json.dumps(dict(arms=arms, guard="PASS", at=sdt(at))), encoding="utf-8")


def write_lab(root: Path, day: date, arm: str, stage: str, rec: dict) -> None:
    (root / f"lab_{day}_{arm}_{stage}.json").write_text(json.dumps(rec), encoding="utf-8")


def closed_arm(root: Path, day: date, arm: str, route: str, expiry: date = EXPIRY) -> None:
    """Consistent lab + receipts for a valid closed spread (entry 10:36, exit 11:36)."""
    sig_t = ts(day, 10, 31, 30)
    ent_t = ts(day, 10, 36, 20)
    ex_t = ts(day, 11, 36, 20)
    make_snapshot(root, day, expiry, sig_t)
    make_snapshot(root, day, expiry, ent_t)
    make_snapshot(root, day, expiry, ex_t)
    write_lab(root, day, arm, "signal", dict(route=route, state="SELECTED", expiry=str(expiry),
                                             legs={"x": -1}, recorded=sdt(sig_t),
                                             signal=sdt(sig_t), signal_quotes={}))
    write_lab(root, day, arm, "entry", dict(route=route, state="OPEN", expiry=str(expiry),
                                            recorded=sdt(ent_t), entry=sdt(ent_t),
                                            paid=120.0, fee=5.28, max_loss=125.28,
                                            low=0.0, high=500.0))
    write_lab(root, day, arm, "exit", dict(route=route, state="CLOSED", expiry=str(expiry),
                                           recorded=sdt(ex_t), exit=sdt(ex_t),
                                           proceeds=160.0, net=34.72))


def fresh_root(case: str) -> Path:
    root = FIX / case / "paper_watch"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    return root


def hash_tree(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


# --------------------------------------------------------------------------- tests

class Stage1AuditTests(unittest.TestCase):

    def test_01_valid_no_signal_control(self):
        root = fresh_root("valid_no_signal")
        at = ts(DAY, 10, 31, 6)
        write_regime(root, DAY, at, flat_returns(), regime="MIXED", route="CASH", reason="No broad trend")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CASH", Theta="CASH", Momentum="CASH", BCCS="CASH", TTM="CASH"))
        r = A.audit_session(root, DAY)
        self.assertEqual(r["classification"], "NO_SIGNAL_MIXED")
        self.assertEqual(r["positions_opened"], 0)
        self.assertEqual(r["unpriced_positions"], 0)
        for arm in A.ARMS:
            self.assertEqual(r["arms"][arm]["classification"], "NO_SIGNAL_CASH")

    def test_02_valid_closed_bccs_control(self):
        root = fresh_root("valid_closed_bccs")
        at = ts(DAY, 10, 31, 6)
        rets = valid_returns()
        write_regime(root, DAY, at, rets, regime="MIXED", route="CASH", reason="No broad trend")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CASH", Theta="CASH", Momentum="CASH", BCCS="CREDIT", TTM="CASH"))
        closed_arm(root, DAY, "BCCS", "CREDIT")
        r = A.audit_session(root, DAY)
        self.assertEqual(r["arms"]["BCCS"]["classification"], "CLOSED")
        self.assertEqual(r["classification"], "SIGNAL_POSITION_CLOSED")
        self.assertEqual(r["positions_opened"], 1)
        self.assertEqual(r["unpriced_positions"], 0)
        self.assertEqual(r["decision"]["classification"], "NO_SIGNAL_MIXED")

    def test_03_valid_ttm_template(self):
        root = fresh_root("valid_ttm")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL", reason="Broad rise")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        for arm in ("Trend", "Momentum", "TTM"):
            closed_arm(root, DAY, arm, "CALL")
        r = A.audit_session(root, DAY)
        self.assertEqual(r["classification"], "SIGNAL_POSITION_CLOSED")
        self.assertEqual(r["positions_opened"], 3)
        self.assertNotIn("PLAN_ROUTE_MISMATCH", [f["code"] for f in r["findings"]])
        self.assertEqual(r["decision"]["classification"], "SIGNAL_ROUTE_CALL")

    def test_04_missing_vix(self):
        root = fresh_root("missing_vix")
        at = ts(DAY, 10, 31, 6)
        write_regime(root, DAY, at, flat_returns(), status="LOCKED", regime="UNKNOWN", route="CASH",
                     reason="Missing or stale price or volatility bar", valid_inputs=False)
        write_plan(root, DAY, ts(DAY, 10, 31, 7), dict.fromkeys(A.ARMS, "GAP"))
        obs = obs_for(DAY, at, flat_returns(), bar=None, intraday={}, issues=["No aligned fresh minute"])
        r = A.audit_session(root, DAY, obs=obs)
        self.assertEqual(r["classification"], "INPUT_GAP_MISSING_VIX_VIX3M")
        self.assertEqual(r["decision"]["input_check"]["codes"], ["MISSING_VIX_VIX3M"])
        self.assertEqual(r["positions_opened"], 0)
        for arm in A.ARMS:
            self.assertEqual(r["arms"][arm]["classification"], "GAP_NO_TRADE")

    def test_05_stale_vix(self):
        root = fresh_root("stale_vix")
        at = ts(DAY, 10, 31, 6)
        write_regime(root, DAY, at, flat_returns(), regime="UNKNOWN", route="CASH", valid_inputs=False)
        write_plan(root, DAY, ts(DAY, 10, 31, 7), dict.fromkeys(A.ARMS, "GAP"))
        vbar = (at - timedelta(seconds=700))  # age 700s > 240s
        obs = obs_for(DAY, at, flat_returns(), intraday=dict(bar=sdt(vbar), vix=15.0, vix3m=18.0))
        r = A.audit_session(root, DAY, obs=obs)
        self.assertEqual(r["classification"], "INPUT_GAP_STALE_VIX_VIX3M")
        self.assertIn("STALE_VIX_VIX3M", r["decision"]["input_check"]["codes"])

    def test_06_stale_underlying_decision(self):
        root = fresh_root("stale_underlying_decision")
        at = ts(DAY, 10, 31, 6)
        write_regime(root, DAY, at, flat_returns(), regime="UNKNOWN", route="CASH", valid_inputs=False)
        write_plan(root, DAY, ts(DAY, 10, 31, 7), dict.fromkeys(A.ARMS, "GAP"))
        obs = obs_for(DAY, at, flat_returns(), price_age_s=600)   # >150s and not the last bar
        r = A.audit_session(root, DAY, obs=obs)
        self.assertEqual(r["classification"], "INPUT_GAP_STALE_UNDERLYING")
        self.assertIn("STALE_UNDERLYING", r["decision"]["input_check"]["codes"])

    def test_07_stale_underlying_signal_receipt(self):
        root = fresh_root("stale_underlying_receipt")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        # stale spot_time: received 10:31:30, spot_time 10:25 (390s old)
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30),
                      spot_time=ts(DAY, 10, 25, 0))
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SKIPPED",
                                                     recorded=sdt(ts(DAY, 10, 31, 30)),
                                                     reason="signal / missing or stale spot reference"))
        r = A.audit_session(root, DAY)
        self.assertEqual(r["arms"]["TTM"]["classification"], "SKIPPED_STALE_UNDERLYING")
        self.assertEqual(r["classification"], "SKIPPED_STALE_UNDERLYING")
        self.assertEqual(r["positions_opened"], 0)
        self.assertEqual(r["unpriced_positions"], 0)

    def test_08_stale_leg_timestamp(self):
        root = fresh_root("stale_leg")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30), stale_legs=True)
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SKIPPED",
                                                     recorded=sdt(ts(DAY, 10, 31, 30)),
                                                     reason="signal / stale or undated trade"))
        r = A.audit_session(root, DAY)
        self.assertEqual(r["arms"]["TTM"]["classification"], "SKIPPED_STALE_LEG_TIMESTAMP")
        self.assertEqual(r["classification"], "SKIPPED_STALE_LEG_TIMESTAMP")
        self.assertEqual(r["unpriced_positions"], 0)

    def test_09_future_timestamp(self):
        root = fresh_root("future_snapshot")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        # received 10:31:30 but spot_time 10:33:00 (future vs receipt)
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30), spot_time=ts(DAY, 10, 33, 0))
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SKIPPED",
                                                     recorded=sdt(ts(DAY, 10, 31, 30)),
                                                     reason="signal / Invalid quote"))
        r = A.audit_session(root, DAY, asof=ts(DAY, 12, 0, 0))
        self.assertEqual(r["arms"]["TTM"]["classification"], "SKIPPED_FUTURE_TIMESTAMP")
        self.assertEqual(r["classification"], "SKIPPED_FUTURE_TIMESTAMP")

    def test_10_future_decision(self):
        root = fresh_root("future_decision")
        at = ts(DAY, 10, 31, 6)
        write_regime(root, DAY, at, flat_returns(), regime="MIXED", route="CASH")
        write_plan(root, DAY, at, dict.fromkeys(A.ARMS, "CASH"))
        r = A.audit_session(root, DAY, asof=ts(DAY, 9, 0, 0))
        self.assertEqual(r["classification"], "FUTURE_DECISION")
        self.assertIn("FUTURE_TIMESTAMP", [f["code"] for f in r["decision"]["findings"]])

    def test_11_duplicate_keys_in_snapshot(self):
        root = fresh_root("duplicate_snapshot")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30), duplicate=True)
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SKIPPED",
                                                     recorded=sdt(ts(DAY, 10, 31, 30)),
                                                     reason="signal / Invalid quote"))
        r = A.audit_session(root, DAY)
        info = A.inspect_snapshot(root / "options" / str(DAY) /
                                  f"SPY_{EXPIRY}_103130123456.json")
        self.assertEqual(info["issues"], ["DUPLICATE_KEY"])
        self.assertEqual(r["arms"]["TTM"]["classification"], "SKIPPED_DUPLICATE_KEY")
        self.assertEqual(r["classification"], "SKIPPED_DUPLICATE_KEY")

    def test_12_missing_snapshot(self):
        root = fresh_root("missing_snapshot")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SKIPPED",
                                                     recorded=sdt(ts(DAY, 10, 31, 30)),
                                                     reason="signal / Missed receipt window"))
        r = A.audit_session(root, DAY)
        self.assertEqual(r["arms"]["TTM"]["classification"], "SKIPPED_MISSING_SNAPSHOT")
        self.assertEqual(r["positions_opened"], 0)

    def test_13_missing_leg(self):
        root = fresh_root("missing_leg")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30))
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SKIPPED",
                                                     recorded=sdt(ts(DAY, 10, 31, 30)),
                                                     reason="signal / Missing contract"))
        r = A.audit_session(root, DAY)
        # structural window is OK, so the recorded Reject reason decides
        self.assertEqual(r["arms"]["TTM"]["classification"], "SKIPPED_MISSING_LEG")

    def test_14_unpriced_exit_stale_leg(self):
        root = fresh_root("unpriced_stale_leg")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        for arm in ("Trend", "Momentum", "TTM"):
            sig_t, ent_t, ex_t = ts(DAY, 10, 31, 30), ts(DAY, 10, 36, 20), ts(DAY, 11, 36, 20)
            make_snapshot(root, DAY, EXPIRY, sig_t)
            make_snapshot(root, DAY, EXPIRY, ent_t)
            make_snapshot(root, DAY, EXPIRY, ex_t, stale_legs=True)   # exit legs stale
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SELECTED",
                                                     expiry=str(EXPIRY), legs={"x": -1},
                                                     recorded=sdt(sig_t)))
            write_lab(root, DAY, arm, "entry", dict(route="CALL", state="OPEN",
                                                    expiry=str(EXPIRY), recorded=sdt(ent_t),
                                                    paid=120.0, max_loss=125.28))
            write_lab(root, DAY, arm, "exit", dict(route="CALL", state="UNPRICED",
                                                   expiry=str(EXPIRY), recorded=sdt(ex_t),
                                                   reason="exit / stale or undated trade"))
        r = A.audit_session(root, DAY)
        self.assertEqual(r["classification"], "UNPRICED_POSITION")
        self.assertEqual(r["arms"]["TTM"]["classification"], "UNPRICED_POSITION")
        self.assertIn("UNPRICED_STALE_LEG_TIMESTAMP", r["arms"]["TTM"]["subcategory"])
        self.assertEqual(r["positions_opened"], 3)
        self.assertEqual(r["unpriced_positions"], 3)

    def test_15_unpriced_no_exit_record(self):
        root = fresh_root("unpriced_no_exit_record")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 36, 20))
        for arm in ("Trend", "Momentum", "TTM"):
            write_lab(root, DAY, arm, "signal", dict(route="CALL", state="SELECTED",
                                                     expiry=str(EXPIRY), legs={"x": -1},
                                                     recorded=sdt(ts(DAY, 10, 31, 30))))
            write_lab(root, DAY, arm, "entry", dict(route="CALL", state="OPEN",
                                                    expiry=str(EXPIRY),
                                                    recorded=sdt(ts(DAY, 10, 36, 20)),
                                                    paid=120.0, max_loss=125.28))
        r = A.audit_session(root, DAY)   # default asof = 16:00 ET, past exit window
        self.assertEqual(r["classification"], "UNPRICED_POSITION")
        self.assertIn("UNPRICED_NO_EXIT_RECORD", r["arms"]["TTM"]["subcategory"])
        self.assertEqual(r["unpriced_positions"], 3)

    def test_16_open_awaiting_exit_not_unpriced_yet(self):
        root = fresh_root("open_awaiting_exit")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 31, 30))
        make_snapshot(root, DAY, EXPIRY, ts(DAY, 10, 36, 20))
        write_lab(root, DAY, "TTM", "signal", dict(route="CALL", state="SELECTED",
                                                   expiry=str(EXPIRY), legs={"x": -1},
                                                   recorded=sdt(ts(DAY, 10, 31, 30))))
        write_lab(root, DAY, "TTM", "entry", dict(route="CALL", state="OPEN",
                                                  expiry=str(EXPIRY),
                                                  recorded=sdt(ts(DAY, 10, 36, 20)),
                                                  paid=120.0, max_loss=125.28))
        r = A.audit_session(root, DAY, asof=ts(DAY, 10, 50, 0))
        self.assertEqual(r["arms"]["TTM"]["classification"], "OPEN_AWAITING_EXIT")
        self.assertEqual(r["unpriced_positions"], 0)

    def test_17_loosened_gate_is_flagged_not_accepted(self):
        root = fresh_root("regime_rule_mismatch")
        at = ts(DAY, 10, 31, 6)
        rets = flat_returns()   # should be MIXED/CASH
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")  # false claim
        write_plan(root, DAY, at, dict.fromkeys(A.ARMS, "CASH"))
        r = A.audit_session(root, DAY)
        self.assertEqual(r["decision"]["classification"], "REGIME_RULE_MISMATCH")
        codes = [f["code"] for f in r["findings"]]
        self.assertIn("REGIME_RULE_MISMATCH", codes)

    def test_18_future_saved_session_with_obs_log(self):
        root = fresh_root("future_session")
        at = ts(FUTURE_DAY, 10, 31, 6)
        rets = flat_returns()
        write_regime(root, FUTURE_DAY, at, rets, regime="MIXED", route="CASH", reason="No broad trend")
        write_plan(root, FUTURE_DAY, ts(FUTURE_DAY, 10, 31, 7),
                   dict(Trend="CASH", Theta="CASH", Momentum="CASH", BCCS="CASH", TTM="CASH"))
        o = obs_for(FUTURE_DAY, at, rets)
        o["time"] = sdt(at)
        (root / "observations.jsonl").write_text(json.dumps(o) + "\n", encoding="utf-8")
        r = A.audit_session(root, FUTURE_DAY)
        self.assertEqual(r["classification"], "NO_SIGNAL_MIXED")
        self.assertEqual(r["observations_source"], "observations.jsonl")
        self.assertEqual(r["arms"]["BCCS"]["classification"], "NO_SIGNAL_CASH")

    def test_19_read_only_fixture_tree(self):
        root = fresh_root("read_only")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        closed_arm(root, DAY, "TTM", "CALL")
        before = hash_tree(root)
        A.audit_session(root, DAY)
        A.audit_root(root)
        after = hash_tree(root)
        self.assertEqual(before, after)

    def test_20_future_snapshot_vs_asof(self):
        root = fresh_root("future_asof")
        at = ts(DAY, 10, 31, 6)
        rets = {n: 5.0 for n in A.NAMES}
        rets.update(SPY=40.0, QQQ=40.0)
        write_regime(root, DAY, at, rets, regime="UP", route="CALL")
        write_plan(root, DAY, ts(DAY, 10, 31, 7),
                   dict(Trend="CALL", Theta="CASH", Momentum="CALL", BCCS="CASH", TTM="CALL"))
        closed_arm(root, DAY, "TTM", "CALL")
        before_snapshots = A.audit_session(root, DAY)["snapshot_integrity"]["n_files"]
        r = A.audit_session(root, DAY, asof=ts(DAY, 10, 31, 10))  # snapshots at 10:31:30+ are future
        # entry/exit records after asof are flagged as future, and future receipts counted
        codes = [f["code"] for f in r["findings"]]
        self.assertIn("FUTURE_RECORD", codes)
        self.assertGreaterEqual(before_snapshots, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
