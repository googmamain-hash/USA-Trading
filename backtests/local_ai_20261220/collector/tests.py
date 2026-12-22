#!/usr/bin/env python3
"""Network-free test battery for the local_ai_20261220 read-only collector.

Every test injects the deterministic FixtureProvider, synthetic signals and
synthetic spot references.  Nothing here touches the network, any broker,
any order path, or the real data/local_ai_quotes/ storage root (all outputs
go to temp dirs / this folder's dry_run area only).

Run:  python tests.py
Prints one PASS/FAIL line per test and exits non-zero if any test fails.
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import os as _os
import sys as _sys
import sysconfig as _sysconfig
import tempfile
import traceback
from datetime import date, datetime, timedelta, timezone
from pathlib import Path


def _bootstrap_calendar():
    """Load this folder's calendar.py as `ny_cal`, keeping the stdlib
    `calendar` module importable (this dir is sys.path[0])."""
    std_path = _os.path.join(_sysconfig.get_paths()["stdlib"], "calendar.py")
    cur = _sys.modules.get("calendar")
    if cur is None or _os.path.abspath(getattr(cur, "__file__", "")) != _os.path.abspath(std_path):
        spec = _ilu.spec_from_file_location("calendar", std_path)
        mod = _ilu.module_from_spec(spec)
        _sys.modules["calendar"] = mod
        try:
            spec.loader.exec_module(mod)
        except BaseException:
            if cur is None:
                _sys.modules.pop("calendar", None)
            else:
                _sys.modules["calendar"] = cur
            raise
    if "ny_cal" not in _sys.modules:
        here = _os.path.dirname(_os.path.abspath(__file__))
        spec2 = _ilu.spec_from_file_location("ny_cal", _os.path.join(here, "calendar.py"))
        mod2 = _ilu.module_from_spec(spec2)
        _sys.modules["ny_cal"] = mod2
        spec2.loader.exec_module(mod2)
    return _sys.modules["ny_cal"]


cal = _bootstrap_calendar()

HERE = Path(__file__).resolve().parent
if str(HERE) not in _sys.path:
    _sys.path.insert(0, str(HERE))

import collector as col            # noqa: E402
import providers as prov           # noqa: E402
import signals as sig              # noqa: E402

UTC = timezone.utc
SESSION = date(2026, 12, 17)       # Thursday session used by the dry run
NEXT_SESSION = date(2026, 12, 18)  # Friday session (split-boundary check)

TESTS: list = []


def test(fn):
    TESTS.append(fn)
    return fn


def ck(cond, msg):
    if not cond:
        raise AssertionError(msg)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def make_signals(signal_date: date, corr: str = "HIGH", ratio: str = "INVERTED",
                 corr_ok: bool = True, ratio_ok: bool = True) -> dict:
    """Synthetic pre-open signal record (tests never read real data here)."""
    prev = cal.prev_session(signal_date)

    def block(name: str, state: str, ok: bool) -> dict:
        return {
            "name": name, "state": state, "eligible": ok,
            "reason": None if ok else "synthetic ineligible input",
            "source": "synthetic_test_fixture",
            "as_of": prev.isoformat() if ok else None,
            "raw": {"reference_session": prev.isoformat()},
        }

    return {
        "signal_date": signal_date.isoformat(),
        "signal_definition": "computed BEFORE open from prior completed closes only",
        "prior_completed_session": prev.isoformat(),
        "session_open_et": cal.iso_z(cal.session_open(signal_date)),
        "as_of_utc": cal.iso_z(cal.to_utc(cal.et(prev.year, prev.month, prev.day, 9, 15))),
        "correlation": block("#2 correlation shock convexity", corr, corr_ok),
        "ratio": block("#3 inverted-curve downside acceleration", ratio, ratio_ok),
        "eligible": corr_ok and ratio_ok,
        "note": "synthetic test signals",
    }


def make_spots(spx: float = 6974.08, spy: float = 688.57) -> dict:
    return {"SPX": {"value": spx, "as_of": "2026-12-16", "source": "test"},
            "SPY": {"value": spy, "as_of": "2026-12-16", "source": "test"}}


def new_root(tag: str) -> Path:
    return Path(tempfile.mkdtemp(prefix=f"local_ai_{tag}_"))


def run(signal_date: date, provider, root, *, signals=None, spots=None,
        windows=col.WINDOW_KEYS, run_id=None, registry=None) -> dict:
    return col.run_session(
        signal_date, provider, root,
        signals_record=signals if signals is not None else make_signals(signal_date),
        spots=spots if spots is not None else make_spots(),
        registry=[] if registry is None else registry,
        windows=windows, run_id=run_id)


def decision_for(summary: dict, window_key: str, package_id: str) -> dict:
    for row in summary["decisions"]:
        if row["window_key"] == window_key and row["package_id"] == package_id:
            return row
    raise AssertionError(f"no decision row for {window_key}/{package_id}")


def raw_records(summary: dict, window_key: str) -> list[dict]:
    return summary["raw_records"][window_key]


def synthetic_closes(sessions: list[date], base: float = 100.0) -> list[tuple[date, dict]]:
    rows = []
    for i, d in enumerate(sessions):
        row = {}
        for k, s in enumerate(sig.TEN):
            row[s] = round(base * (1.0 + 0.01 * ((i * (k + 2) + k) % 13) / 13.0), 4)
        rows.append((d, row))
    return rows


# ---------------------------------------------------------------------------
# provider variants used to force each reject path (monkeypatched in place
# of the default FixtureProvider - still offline and deterministic)
# ---------------------------------------------------------------------------
class StaleAllProvider(prov.FixtureProvider):
    """Exchange timestamps 10 s old -> fails the age <= 2 s rule."""
    def _quote(self, at_utc, contract):
        q = super()._quote(at_utc, contract)
        q["utc_exchange_ts"] = cal.iso_z(at_utc - timedelta(seconds=10))
        return q


class StaleExitProvider(StaleAllProvider):
    """Only the 15:50 window is stale (entry is fine, exit never valid)."""
    def _quote(self, at_utc, contract):
        q = super()._quote(at_utc, contract)
        if at_utc.astimezone(cal.NY).hour != 15:
            q["utc_exchange_ts"] = cal.iso_z(at_utc - timedelta(milliseconds=400))
        return q


class CrossedProvider(prov.FixtureProvider):
    """bid > ask -> crossed market."""
    def _quote(self, at_utc, contract):
        q = super()._quote(at_utc, contract)
        q["bid"] = round(q["ask"] + 0.10, 2)
        return q


class MissingLegProvider(prov.FixtureProvider):
    """Drops the SPXW put leg entirely -> missing leg must be rejected."""
    def snapshot(self, at_utc, contracts):
        keep = [c for c in contracts if not (c["root"] == "SPXW" and c["right"] == "P")]
        return super().snapshot(at_utc, keep)


class DuplicateProvider(prov.FixtureProvider):
    """Returns every packet twice -> duplicates must be deduped."""
    def snapshot(self, at_utc, contracts):
        qs = super().snapshot(at_utc, contracts)
        return qs + [dict(q) for q in qs]


class DisconnectOnceProvider(prov.FixtureProvider):
    """First request raises (disconnect), later requests succeed."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.calls = 0

    def snapshot(self, at_utc, contracts):
        self.calls += 1
        if self.calls == 1:
            raise ConnectionError("simulated feed disconnect")
        return super().snapshot(at_utc, contracts)


class AlwaysDownProvider(prov.FixtureProvider):
    """Never answers -> window closes with no snapshot; gaps stay missing."""
    def snapshot(self, at_utc, contracts):
        raise ConnectionError("feed down all session")


class ZeroSizeProvider(prov.FixtureProvider):
    """Zero displayed sizes -> size must cover the legs."""
    def _quote(self, at_utc, contract):
        q = super()._quote(at_utc, contract)
        q["bid_size"] = 0
        q["ask_size"] = 0
        return q


class FatAskProvider(prov.FixtureProvider):
    """Long leg ask pushed above the payoff cap -> DEBIT_CAP_EXCEEDED."""
    def snapshot(self, at_utc, contracts):
        qs = super().snapshot(at_utc, contracts)
        longs = [c for c in contracts if c["package"] == "spy_put_vertical" and c["role"] == "buy"]
        shorts = [c for c in contracts if c["package"] == "spy_put_vertical" and c["role"] == "sell"]
        if longs and shorts:
            width = abs(longs[0]["strike"] - shorts[0]["strike"])
            for q in qs:
                if q["contract_id"] == longs[0]["contract_id"]:
                    q["bid"] = 0.01
                    q["ask"] = round(width + 100.0, 2)
        return qs


class CreditProvider(prov.FixtureProvider):
    """Package would be a credit instead of a debit -> NOT_DEBIT."""
    def snapshot(self, at_utc, contracts):
        qs = super().snapshot(at_utc, contracts)
        for c in contracts:
            if c["package"] != "spy_put_vertical":
                continue
            for q in qs:
                if q["contract_id"] != c["contract_id"]:
                    continue
                if c["role"] == "buy":
                    q["bid"], q["ask"] = 0.05, 0.10
                else:
                    q["bid"], q["ask"] = 0.50, 0.55
        return qs


# ---------------------------------------------------------------------------
# 1. calendar: DST
# ---------------------------------------------------------------------------
@test
def test_dst_spring_forward():
    """DST spring-forward: sessions switch UTC-5 -> UTC-4 on 2026-03-08"""
    ck(cal.is_session(date(2026, 3, 6)), "Friday before spring forward is a session")
    ck(cal.is_session(date(2026, 3, 9)), "Monday after spring forward is a session")
    ck(cal.to_utc(cal.session_open(date(2026, 3, 6)))
       == datetime(2026, 3, 6, 14, 30, tzinfo=UTC), "pre-DST open must be 14:30Z")
    ck(cal.to_utc(cal.session_open(date(2026, 3, 9)))
       == datetime(2026, 3, 9, 13, 30, tzinfo=UTC), "post-DST open must be 13:30Z")
    ck(cal.to_utc(cal.session_close(date(2026, 3, 9)))
       == datetime(2026, 3, 9, 20, 0, tzinfo=UTC), "post-DST close must be 20:00Z")
    op = cal.session_open(date(2026, 3, 9))
    ck(op.utcoffset() == timedelta(hours=-4), "EDT offset must be -4h")
    ck(cal.from_utc(cal.to_utc(op)) == op, "ET<->UTC round trip must be exact")
    ck(cal.to_utc(cal.et(2026, 3, 8, 2, 30)).hour == 7, "2:30 ET on 2026-03-08 is 07:30Z (EDT)")


@test
def test_dst_fall_back():
    """DST fall-back: sessions switch UTC-4 -> UTC-5 on 2026-11-01"""
    ck(cal.is_session(date(2026, 10, 30)), "Friday before fall back is a session")
    ck(cal.is_session(date(2026, 11, 2)), "Monday after fall back is a session")
    ck(cal.to_utc(cal.session_open(date(2026, 10, 30)))
       == datetime(2026, 10, 30, 13, 30, tzinfo=UTC), "EDT open must be 13:30Z")
    ck(cal.to_utc(cal.session_open(date(2026, 11, 2)))
       == datetime(2026, 11, 2, 14, 30, tzinfo=UTC), "EST open must be 14:30Z")
    ck(cal.to_utc(cal.session_close(date(2026, 11, 2)))
       == datetime(2026, 11, 2, 21, 0, tzinfo=UTC), "EST close must be 21:00Z")
    op = cal.session_open(date(2026, 11, 2))
    ck(op.utcoffset() == timedelta(hours=-5), "EST offset must be -5h")
    ck(cal.from_utc(cal.to_utc(op)) == op, "ET<->UTC round trip must be exact")


# ---------------------------------------------------------------------------
# 2. calendar: holidays and half days
# ---------------------------------------------------------------------------
@test
def test_holiday_skip():
    """NYSE holidays are skipped by is_session / prev_session"""
    holidays = [date(2026, 1, 1), date(2026, 1, 19), date(2026, 2, 16),
                date(2026, 4, 3), date(2026, 5, 25), date(2026, 6, 19),
                date(2026, 9, 7), date(2026, 11, 26), date(2026, 12, 25),
                date(2027, 7, 5), date(2027, 12, 24), date(2027, 12, 31)]
    for d in holidays:
        ck(not cal.is_session(d), f"{d} must not be a session")
        ck(cal.is_holiday(d), f"{d} must be an observed holiday")
    ck(not cal.is_session(date(2026, 12, 19)), "Saturday is not a session")
    ck(not cal.is_session(date(2026, 12, 20)), "Sunday is not a session")
    ck(cal.prev_session(date(2026, 11, 27)) == date(2026, 11, 25),
       "prev_session must step over Thanksgiving")
    ck(cal.prev_session(date(2026, 12, 28)) == date(2026, 12, 24),
       "prev_session must step over Christmas (to Christmas Eve half day)")
    ck(cal.prev_session(date(2026, 4, 6)) == date(2026, 4, 2),
       "prev_session must step over Good Friday")
    ck(cal.is_session(date(2026, 11, 27)), "day after Thanksgiving IS a session")
    ck(cal.easter(2026) == date(2026, 4, 5), "easter 2026 must be 2026-04-05")
    ck(cal.easter(2033) == date(2033, 4, 17), "easter 2033 must be 2033-04-17")
    for y in range(2026, 2034):
        for d in cal.holidays(y):
            ck(d.weekday() < 5, f"holiday {d} must fall on a weekday")


@test
def test_half_day_flag():
    """13:00 ET early closes: day after Thanksgiving, Christmas Eve, Jul 3"""
    ck(cal.is_early_close(date(2026, 11, 27)), "day after Thanksgiving is a half day")
    ck(cal.to_utc(cal.session_close(date(2026, 11, 27)))
       == datetime(2026, 11, 27, 18, 0, tzinfo=UTC), "TG Friday close must be 18:00Z")
    ck(cal.is_early_close(date(2026, 12, 24)), "Christmas Eve 2026 is a half day")
    ck(cal.to_utc(cal.session_close(date(2026, 12, 24)))
       == datetime(2026, 12, 24, 18, 0, tzinfo=UTC), "Christmas Eve close must be 18:00Z")
    ck(not cal.is_early_close(date(2026, 12, 23)), "Christmas Eve eve is a full session")
    ck(cal.session_close(date(2026, 12, 23)).hour == 16, "regular close must be 16:00 ET")
    ck(cal.is_session(date(2026, 7, 3)) and cal.is_early_close(date(2026, 7, 3)),
       "July 3 when July 4 is Saturday must be a 13:00 early close (build spec)")
    ck(cal.session_close(date(2026, 7, 3)).hour == 13, "July 3 close must be 13:00 ET")
    ck(not cal.is_early_close(date(2026, 7, 4)), "July 4 (Saturday) is not a session")
    ck(not cal.is_early_close(date(2026, 11, 26)), "Thanksgiving is closed, not a half day")


# ---------------------------------------------------------------------------
# 3. signals: fail-closed inputs and no lookahead
# ---------------------------------------------------------------------------
@test
def test_signal_stale_and_incomplete_rejected():
    """Missing/stale inputs -> state 'unknown' with a reason, never a guess"""
    signal_date = SESSION
    sessions = cal.prior_sessions(signal_date, 25)
    rows = synthetic_closes(sessions)

    corr = sig.compute_correlation(signal_date, rows)
    ck(corr["eligible"] and corr["state"] in ("HIGH", "LOW", "NEUTRAL"),
       f"complete inputs must be eligible, got {corr}")
    ck(corr["raw"]["n_pairs"] == 45, "45 unique Pearson pairs required")
    ck(corr["raw"]["window"][1] == cal.prev_session(signal_date).isoformat(),
       "window must end at the prior completed session")

    stale = sig.compute_correlation(signal_date, rows[:-1])
    ck(stale["state"] == "unknown" and not stale["eligible"], "stale inputs -> unknown")
    ck("stale" in (stale["reason"] or ""), f"stale reason expected, got {stale['reason']}")

    incomplete = [(d, dict(r)) for d, r in rows]
    last_d, last_r = incomplete[-1]
    last_r.pop("TSLA")
    incomplete[-1] = (last_d, last_r)
    inc = sig.compute_correlation(signal_date, incomplete)
    ck(inc["state"] == "unknown" and not inc["eligible"], "incomplete inputs -> unknown")
    ck("TSLA" in (inc["reason"] or ""), f"reason must name the missing name, got {inc['reason']}")

    ratio_ok = sig.compute_ratio(signal_date, [(d, 30.0, 25.0) for d in sessions])
    ck(ratio_ok["state"] == "INVERTED" and ratio_ok["eligible"], "30/25 = 1.20 -> INVERTED")
    ck(abs(ratio_ok["raw"]["ratio"] - 1.2) < 1e-12, "raw ratio must be kept")
    ck(sig.compute_ratio(signal_date, [(d, 20.0, 25.0) for d in sessions])["state"] == "STEEP",
       "0.80 -> STEEP")
    ck(sig.compute_ratio(signal_date, [(d, 22.0, 25.0) for d in sessions])["state"] == "NEUTRAL",
       "0.88 -> NEUTRAL")
    stale_r = sig.compute_ratio(signal_date, [(d, 30.0, 25.0) for d in sessions[:-1]])
    ck(stale_r["state"] == "unknown" and "stale" in (stale_r["reason"] or ""),
       "stale VIX/VIX3M -> unknown")
    none_r = sig.compute_ratio(signal_date, [])
    ck(none_r["state"] == "unknown", "empty ratio input -> unknown")


@test
def test_no_lookahead():
    """Signals use only closes strictly before the signal date"""
    signal_date = SESSION
    prev = cal.prev_session(signal_date)
    sessions = cal.prior_sessions(signal_date, 25)
    rows = synthetic_closes(sessions)
    clean = sig.compute_correlation(signal_date, rows)

    # a row dated ON the signal date (impossible pre-open) must be ignored
    poisoned = list(rows) + [(signal_date, {s: 1e9 for s in sig.TEN})]
    dirty = sig.compute_correlation(signal_date, poisoned)
    ck(clean["raw"]["mean_pearson"] == dirty["raw"]["mean_pearson"],
       "signal-date row must not change the correlation")
    ck(dirty["raw"]["window"][1] == prev.isoformat(), "window must end at the prior session")
    ck(dirty["as_of"] == prev.isoformat(), "as-of must be the prior completed session")

    ratio_clean = sig.compute_ratio(signal_date, [(d, 25.0, 25.0) for d in sessions])
    ratio_dirty = sig.compute_ratio(
        signal_date, [(d, 25.0, 25.0) for d in sessions] + [(signal_date, 99.0, 1.0)])
    ck(ratio_clean["raw"]["ratio"] == ratio_dirty["raw"]["ratio"] == 1.0,
       "signal-date VIX row must not change the ratio")
    ck(ratio_dirty["as_of"] == prev.isoformat(), "ratio as-of must be the prior session")

    # real frozen data: reference session must be 2026-12-16 for 2026-12-17
    rec = sig.compute_signals(SESSION)
    ck(rec["signal_date"] == "2026-12-17", "signal date must be the session")
    ck(rec["correlation"]["raw"]["reference_session"] == "2026-12-16",
       "correlation reference must be the prior completed session")
    ck(rec["ratio"]["raw"]["reference_session"] == "2026-12-16",
       "ratio reference must be the prior completed session")
    w = rec["correlation"]["raw"].get("window")
    if w:
        ck(w[1] <= "2026-12-16", f"return window must end <= 2026-12-16, got {w}")
    else:
        ck(not rec["correlation"]["eligible"] and rec["correlation"]["reason"],
           "ineligible signal must carry a reason")
    if rec["ratio"]["eligible"]:
        ck(rec["ratio"]["as_of"] == "2026-12-16", "eligible ratio must be as-of prior session")


@test
def test_signals_fail_closed_real_data():
    """Frozen parquet inputs: eligibility decided by the last completed session"""
    rec = sig.compute_signals(SESSION)
    for block in (rec["correlation"], rec["ratio"]):
        if block["eligible"]:
            ck(block["as_of"] == cal.prev_session(SESSION).isoformat(),
               f"{block['name']} as-of must be the prior session")
            ck(block["reason"] is None, "eligible block must not carry a reason")
        else:
            ck(block["state"] == "unknown", "ineligible state must be unknown")
            ck(bool(block["reason"]), "ineligible block must explain why")
    ck(isinstance(rec["as_of_utc"], str) and rec["as_of_utc"].endswith("Z"),
       "record must carry an as-of UTC timestamp")
    ck("eligible" in rec, "record must carry an eligibility flag")


# ---------------------------------------------------------------------------
# 4. strike selection
# ---------------------------------------------------------------------------
@test
def test_strike_tie_resolves_lower():
    """Nearest listed strike with ties to the LOWER strike"""
    ck(col.nearest_strike(100.0, [90.0, 110.0]) == 90.0, "tie must resolve lower")
    ck(col.nearest_strike(6972.5, [6970.0, 6975.0]) == 6970.0, "SPXW tie must resolve lower")
    ck(col.pick_atm_strike(6974.08, col.default_spxw_grid(6974.08)) == 6975.0,
       "ATM must be the nearest $5 strike")
    ck(col.nearest_strike(685.4, [685.0, 686.0]) == 685.0, "nearest must not jump")
    long_k, short_k, err = col.pick_vertical_strikes(688.57, col.default_spy_grid(688.57))
    ck(err is None and long_k is not None, f"vertical selection failed: {err}")
    ck(abs(long_k - 0.995 * 688.57) <= 0.5, "long strike nearest to 99.5% of spot")
    ck(abs(short_k - 0.98 * 688.57) <= 0.5, "short strike nearest to 98% of spot")
    ck(long_k > short_k, "put debit vertical needs long strike above short strike")


@test
def test_vertical_distinct_strikes():
    """Distinct strikes mandatory: colliding targets step the short down"""
    grid = [90.0, 95.0, 100.0, 105.0, 110.0]
    # spot=100: 99.5% -> 100 and 98% -> 100 collide; short must step down
    long_k, short_k, err = col.pick_vertical_strikes(100.0, grid)
    ck(err is None, f"selection must succeed: {err}")
    ck(long_k == 100.0, f"long must be 100, got {long_k}")
    ck(short_k == 95.0, f"short must step down to 95, got {short_k}")
    ck(long_k != short_k, "strikes must be distinct")
    # no lower strike available -> explicit failure, never a silent duplicate
    _, _, err2 = col.pick_vertical_strikes(100.0, [100.0, 105.0])
    ck(err2 is not None, "must fail when no distinct lower strike exists")


# ---------------------------------------------------------------------------
# 5. fees (frozen O convention)
# ---------------------------------------------------------------------------
@test
def test_fees():
    """$0.64 RT/contract + half quoted spread each way + $0.01/share each way"""
    ck(col.leg_round_trip_fees(0.20, 0.10, 1) == 17.64,
       "per-contract RT fees must be 0.64 + 2.00 + half spreads")
    ck(col.leg_round_trip_fees(0.40, 0.20, 1) == 32.64, "second leg fees wrong")
    total = col.package_fees([{"entry_spread": 0.20, "exit_spread": 0.10},
                              {"entry_spread": 0.40, "exit_spread": 0.20}], qty=1)
    ck(total == 50.28, f"package RT fees must be 50.28, got {total}")
    ck(col.leg_round_trip_fees(0.20, 0.10, 2) == 35.28, "qty=2 fees wrong")
    ck(col.leg_entry_fees(0.20, 1) == 11.32, "entry-only fees must be half the RT components")


# ---------------------------------------------------------------------------
# 6. quote validation paths (full sessions, fixture provider)
# ---------------------------------------------------------------------------
@test
def test_stale_quote_rejected():
    """age > 2 s -> STALE_QUOTE, no entry, no ledger row"""
    root = new_root("stale")
    s = run(SESSION, StaleAllProvider(), root)
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["status"] == "rejected", f"stale quotes must not enter: {row}")
    ck(row["reject_reason"] == "STALE_QUOTE", f"expected STALE_QUOTE, got {row['reject_reason']}")
    rec = raw_records(s, "094000")[0]
    ck(rec["quote_age_seconds"] is not None and rec["quote_age_seconds"] > 2.0,
       f"raw record must show the age, got {rec['quote_age_seconds']}")
    ck(s["ledger"] == [], "nothing entered -> empty ledger")
    ck(all(r["reject_reason"] for r in raw_records(s, "094000")), "every leg must carry a reason")


@test
def test_missing_leg_rejected():
    """A dropped leg -> MISSING_LEG for that package, others unaffected"""
    root = new_root("missleg")
    s = run(SESSION, MissingLegProvider(), root)
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["reject_reason"] == "MISSING_LEG", f"expected MISSING_LEG, got {row['reject_reason']}")
    ck(row["status"] == "rejected", "missing leg must reject the package")
    missing = [r for r in raw_records(s, "094000") if not r["present"]]
    ck(len(missing) == 1 and missing[0]["right"] == "P" and missing[0]["root"] == "SPXW",
       "the dropped SPXW put must be recorded as missing with a reason")
    ck(missing[0]["bid"] is None and missing[0]["ask"] is None,
       "missing data must stay missing (no fabricated quotes)")
    other = decision_for(s, "094000", "spy_put_vertical")
    ck(other["status"] == "entered", "the untouched package must still enter")


@test
def test_duplicate_packet_deduped():
    """Duplicate packets collapse to one record per (run_id, window, contract)"""
    root = new_root("dupe")
    s = run(SESSION, DuplicateProvider(), root)
    ck(s["windows"]["094000"]["duplicate_packets"] == 4,
       f"4 duplicate packets expected, got {s['windows']['094000']['duplicate_packets']}")
    recs = raw_records(s, "094000")
    ids = [r["contract_id"] for r in recs]
    ck(len(ids) == len(set(ids)) == 4, f"one record per contract expected, got {ids}")
    rows = [d for d in s["decisions"] if d["window_key"] == "094000"]
    ck(len(rows) == 2, f"exactly one decision row per package, got {len(rows)}")
    with Path(s["files"]["raw"][0]).open() as fh:
        on_disk = json.load(fh)
    ck(len(on_disk["records"]) == 4, "raw file must hold 4 deduped records")
    ck(on_disk["duplicate_packets"] == 4, "raw file must log the duplicate count")


@test
def test_restart_after_entry_no_double_enter():
    """A restart with the same run_id never re-enters or rewrites raw files"""
    root = new_root("restart")
    s1 = run(SESSION, prov.FixtureProvider(), root)
    raw_path = Path(s1["files"]["raw"][0])
    bytes_before = raw_path.read_bytes()
    ck(decision_for(s1, "094000", "spxw_atm")["status"] == "entered", "first run must enter")
    ck(len(s1["ledger"]) == 2, f"first run must close both packages, got {s1['ledger']}")

    s2 = run(SESSION, prov.FixtureProvider(), root)   # same deterministic run_id
    ck(raw_path.read_bytes() == bytes_before, "immutable raw file must not be rewritten")
    ck(s2["windows"]["094000"]["status"] == "deduplicated_restart",
       f"entry window must dedupe, got {s2['windows']['094000']['status']}")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        entries = [d for d in s2["decisions"]
                   if d["window_key"] == "094000" and d["package_id"] == pkg
                   and d["status"] == "entered"]
        ck(len(entries) == 1, f"restart must not double-enter {pkg}, got {len(entries)} rows")
    ck(len(s2["ledger"]) == 2, f"restart must keep one ledger row per package, got {s2['ledger']}")
    ck(s2["duplicates_dropped"] >= 1, "dedupe must report the dropped duplicates")
    with Path(s2["files"]["decisions"]).open() as fh:
        doc = json.load(fh)
    keys = [(d["run_id"], d["window_key"], d["package_id"]) for d in doc["decisions"]]
    ck(len(keys) == len(set(keys)), "decision keys must be unique")


@test
def test_missing_exit_full_debit_loss_ledger():
    """A missing/invalid exit stays in the ledger at FULL DEBIT LOSS"""
    root = new_root("noexit")
    s = run(SESSION, StaleExitProvider(), root)
    entry = decision_for(s, "094000", "spxw_atm")
    ck(entry["status"] == "entered", "entry must succeed (only exit is stale)")
    exit_row = decision_for(s, "155000", "spxw_atm")
    ck(exit_row["status"] == "exit_pending", f"exit must be pending, got {exit_row['status']}")
    ck(len(s["ledger"]) == 2, f"both entered packages must stay in the ledger, got {s['ledger']}")
    led = next(l for l in s["ledger"] if l["package_id"] == "spxw_atm")
    ck(led["status"] == "pending_review" and led["flag"] == "pending_review",
       "missing exit must be flagged pending_review")
    ck(led["exit_credit_per_share"] is None, "no fabricated exit price")
    expected_loss = round(-float(entry["entry_debit_per_share"]) * 100 * 1, 6)
    ck(led["gross_pnl_usd"] == expected_loss,
       f"gross must be the FULL debit loss {expected_loss}, got {led['gross_pnl_usd']}")
    ck(led["net_pnl_usd"] <= led["gross_pnl_usd"], "net loss includes entry fees")
    ck(led["exit_reason"] and led["exit_reason"].startswith("EXIT_"),
       f"exit reason must be recorded, got {led['exit_reason']}")


@test
def test_crossed_market_rejected():
    """bid >= ask -> CROSSED_MARKET"""
    root = new_root("crossed")
    s = run(SESSION, CrossedProvider(), root)
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["reject_reason"] == "CROSSED_MARKET", f"expected CROSSED_MARKET, got {row['reject_reason']}")
    ck(s["ledger"] == [], "crossed markets must never enter")


@test
def test_debit_cap_rejected():
    """debit >= finite payoff cap -> DEBIT_CAP_EXCEEDED (debit only, too)"""
    root = new_root("cap")
    s = run(SESSION, FatAskProvider(), root)
    row = decision_for(s, "094000", "spy_put_vertical")
    ck(row["reject_reason"] == "DEBIT_CAP_EXCEEDED",
       f"expected DEBIT_CAP_EXCEEDED, got {row['reject_reason']}")
    led_rows = [l for l in s["ledger"] if l["package_id"] == "spy_put_vertical"]
    ck(led_rows == [], "capped package must not enter")


@test
def test_credit_package_rejected():
    """A credit instead of a debit -> NOT_DEBIT"""
    root = new_root("credit")
    s = run(SESSION, CreditProvider(), root)
    row = decision_for(s, "094000", "spy_put_vertical")
    ck(row["reject_reason"] == "NOT_DEBIT", f"expected NOT_DEBIT, got {row['reject_reason']}")


@test
def test_size_insufficient_rejected():
    """Zero size -> SIZE_INSUFFICIENT (size must cover the legs)"""
    root = new_root("size")
    s = run(SESSION, ZeroSizeProvider(), root)
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["reject_reason"] == "SIZE_INSUFFICIENT",
       f"expected SIZE_INSUFFICIENT, got {row['reject_reason']}")


@test
def test_window_missed_disconnect_logged_no_gap_fill():
    """Disconnects are logged; a window with no snapshot leaves missing data"""
    root = new_root("down")
    s = run(SESSION, AlwaysDownProvider(), root)
    for wk in col.WINDOW_KEYS:
        ck(s["windows"][wk]["capture_status"] == "no_snapshot",
           f"{wk} must end with no_snapshot, got {s['windows'][wk]['capture_status']}")
        for rec in raw_records(s, wk):
            ck(rec["present"] is False and rec["bid"] is None and rec["ask"] is None,
               "missing data must stay missing with a reason")
            ck(rec["reject_reason"] == "NO_SNAPSHOT", f"expected NO_SNAPSHOT, got {rec['reject_reason']}")
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["reject_reason"] == "NO_SNAPSHOT", "entry must be rejected, not guessed")
    ck(s["ledger"] == [], "no snapshot -> no ledger rows")
    log = Path(s["files"]["disconnects"])
    ck(log.exists(), "disconnects.log must exist")
    lines = [json.loads(x) for x in log.read_text().splitlines() if x.strip()]
    ck(len(lines) >= 2, f"disconnect events must be logged, got {len(lines)}")
    ck(all(l["event"] == "disconnect" and "error" in l for l in lines),
       "log lines must be structured disconnect events")


@test
def test_disconnect_recovers_and_is_logged():
    """A single disconnect inside the window is logged but capture still works"""
    root = new_root("disc1")
    s = run(SESSION, DisconnectOnceProvider(), root)
    ck(s["windows"]["094000"]["capture_status"] == "ok", "capture must recover")
    ck(s["windows"]["094000"]["disconnects"] >= 1, "the disconnect must be counted")
    ck(decision_for(s, "094000", "spxw_atm")["status"] == "entered",
       "recovered capture must still enter")
    lines = [json.loads(x) for x in Path(s["files"]["disconnects"]).read_text().splitlines()
             if x.strip()]
    ck(len(lines) == 1, f"exactly one disconnect expected, got {len(lines)}")


# ---------------------------------------------------------------------------
# 7. storage, dedupe, split boundaries, P&L bookkeeping
# ---------------------------------------------------------------------------
@test
def test_raw_snapshots_immutable():
    """Raw snapshots are write-once: overwriting raises FileExistsError"""
    root = new_root("immutable")
    store = col.SessionStore(root, SESSION)
    store.ensure()
    payload = {"format": "local_ai_quotes_raw_v1", "records": []}
    path = store.write_raw("rTEST", "094000", payload)
    ck(path.exists(), "raw file must exist")
    try:
        store.write_raw("rTEST", "094000", {"records": ["different"]})
    except FileExistsError:
        pass
    else:
        raise AssertionError("second write must refuse to overwrite")
    with path.open() as fh:
        ck(json.load(fh)["records"] == [], "first write must be untouched")


@test
def test_split_boundary_contracts_change_between_sessions():
    """Expiry/root change across sessions and a stock split never collide"""
    root = new_root("split")
    s17 = run(SESSION, prov.FixtureProvider(), root)
    s18 = run(NEXT_SESSION, prov.FixtureProvider(), root)
    ids17 = {r["contract_id"] for r in raw_records(s17, "094000")}
    ids18 = {r["contract_id"] for r in raw_records(s18, "094000")}
    ck(ids17 and ids18, "both sessions must produce contracts")
    ck(not (ids17 & ids18), f"contract ids must not collide across sessions: "
                            f"{sorted(ids17 & ids18)}")
    ck(all(cid.endswith("261217") or "261217" in cid for cid in ids17), "session 1 expiry 2026-12-17")
    ck(all("261218" in cid for cid in ids18), "session 2 expiry 2026-12-18")

    # 2:1 split between sessions: spot halves -> different strikes/ids
    before = col.build_packages(SESSION, 6974.08, 688.57)
    after = col.build_packages(NEXT_SESSION, 3487.04, 344.285)
    ids_before = {c["contract_id"] for c in col.flatten_packages(before)}
    ids_after = {c["contract_id"] for c in col.flatten_packages(after)}
    ck(not (ids_before & ids_after), "split must produce a disjoint contract set")
    atm_before = before[0]["legs"][0]["strike"]
    atm_after = after[0]["legs"][0]["strike"]
    ck(atm_after < atm_before, "ATM strike must follow the split down")

    # the exit window must retain the EXACT opening contracts even if the
    # reference spot changed between the two runs
    root2 = new_root("retain")
    a = run(SESSION, prov.FixtureProvider(), root2, windows=("094000",))
    b = run(SESSION, prov.FixtureProvider(), root2, windows=("155000",),
            spots=make_spots(spy=344.285, spx=3487.04))
    entry_ids = {r["contract_id"] for r in raw_records(a, "094000")}
    exit_ids = {r["contract_id"] for r in raw_records(b, "155000")}
    fresh_ids = {c["contract_id"] for c in col.flatten_packages(
        col.build_packages(SESSION, 3487.04, 344.285))}
    ck(exit_ids == entry_ids, "exit must reuse the exact opening contracts")
    ck(exit_ids != fresh_ids, "exit must not rebuild contracts from the new spot")
    ck(decision_for(b, "155000", "spxw_atm")["status"] == "closed",
       "exit against retained contracts must close the package")


@test
def test_closed_package_pnl_and_fees():
    """Closed packages: gross = (credit - debit) x 100, fees per frozen O"""
    root = new_root("pnl")
    s = run(SESSION, prov.FixtureProvider(), root)
    ck(len(s["ledger"]) == 2, f"both packages must close, got {s['ledger']}")
    entry_by_pkg: dict[str, list[dict]] = {}
    for r in raw_records(s, "094000"):
        entry_by_pkg.setdefault(r["package"], []).append(r)
    exit_recs = {r["contract_id"]: r for r in raw_records(s, "155000")}
    for led in s["ledger"]:
        pkg = led["package_id"]
        entry_recs = entry_by_pkg[pkg]
        buy = [r for r in entry_recs if r["role"] == "buy"]
        sell = [r for r in entry_recs if r["role"] == "sell"]
        debit = round(sum(r["ask"] for r in buy) - sum(r["bid"] for r in sell), 6)
        credit = round(sum(exit_recs[r["contract_id"]]["bid"] for r in buy)
                       - sum(exit_recs[r["contract_id"]]["ask"] for r in sell), 6)
        expected_gross = round((credit - debit) * 100, 6)
        fee_legs = []
        for r in entry_recs:
            ex = exit_recs[r["contract_id"]]
            fee_legs.append({"entry_spread": round(r["ask"] - r["bid"], 6),
                             "exit_spread": round(ex["ask"] - ex["bid"], 6)})
        expected_fees = col.package_fees(fee_legs, 1)
        ck(led["status"] == "closed" and led["flag"] is None,
           f"{pkg}: closed package flag must be clear")
        ck(abs(led["entry_debit_per_share"] - debit) < 1e-9,
           f"{pkg}: ledger debit must match quotes")
        ck(abs(led["exit_credit_per_share"] - credit) < 1e-9,
           f"{pkg}: ledger credit must match quotes")
        ck(led["gross_pnl_usd"] == expected_gross,
           f"{pkg}: gross {led['gross_pnl_usd']} != {expected_gross}")
        ck(led["fees_usd"] == expected_fees,
           f"{pkg}: fees {led['fees_usd']} != {expected_fees}")
        ck(led["net_pnl_usd"] == round(expected_gross - expected_fees, 6),
           f"{pkg}: net must be gross - fees")
        ck(led["exit_reason"] is None, f"{pkg}: closed package has no exit reason")
        ck(led["contract_ids"] == [r["contract_id"] for r in entry_recs],
           f"{pkg}: ledger must name the opening contracts")


# ---------------------------------------------------------------------------
# 8. fixtures, entitlements, proposal #4 earnings module
# ---------------------------------------------------------------------------
@test
def test_fixture_replay_byte_identical():
    """FixtureProvider replays are byte-identical for (date, window, contract)"""
    fp = prov.FixtureProvider()
    contracts = col.flatten_packages(col.build_packages(SESSION, 6974.08, 688.57))
    at = datetime(2026, 12, 17, 14, 40, 0, tzinfo=UTC)
    a = json.dumps(fp.snapshot(at, contracts), sort_keys=True)
    b = json.dumps(fp.snapshot(at, contracts), sort_keys=True)
    ck(a == b, "same request must replay byte-identically")
    other = json.dumps(fp.snapshot(datetime(2026, 12, 17, 20, 50, 0, tzinfo=UTC), contracts),
                       sort_keys=True)
    ck(a != other, "different window must produce different quotes")
    golden_path = HERE / "fixtures" / "golden_2026-12-17_094000.json"
    ck(golden_path.exists(), "golden fixture file must exist")
    golden = json.loads(golden_path.read_text(encoding="utf-8"))
    ck(a == json.dumps(golden, sort_keys=True), "snapshot must match the committed golden fixture")
    # deterministic across instances
    fp2 = prov.FixtureProvider()
    ck(json.dumps(fp2.snapshot(at, contracts), sort_keys=True) == a,
       "a fresh provider instance must replay identically")


@test
def test_entitlement_records():
    """Entitlement gaps are explicit: LSE has no quotes, Robinhood is MCP-only"""
    lse = prov.LseChainProvider()
    ent = lse.entitlement
    ck(ent["quotes"] is False, "LSE chain must declare quotes=false (no bid/ask)")
    ck(ent["consolidated_nbbo"] is False, "LSE must declare no consolidated NBBO")
    ck(ent["script_callable"] is True, "LSE chain is script-callable")
    ck(ent["delay_seconds"] is None, "LSE delay is unpublished -> None, not a guess")
    try:
        lse.snapshot(datetime.now(UTC), [])
    except RuntimeError as exc:
        ck("live" in str(exc).lower(), f"--live guard message, got {exc}")
    else:
        raise AssertionError("LSE snapshot must refuse to run with live=False")
    ck(lse.last_error is None, "no error recorded while simply disabled")

    rh = prov.RobinhoodProvider()
    try:
        rh.snapshot(datetime.now(UTC), [])
    except RuntimeError as exc:
        ck(str(exc) == "MCP-only: callable from an agent, not a script",
           f"exact MCP-only message expected, got {exc}")
    else:
        raise AssertionError("Robinhood snapshot must raise")
    r = rh.entitlement
    ck(r["script_callable"] is False and r["quotes"] is True
       and r["consolidated_nbbo"] is False and r["historical"] is False,
       "Robinhood entitlement must reflect the agent inspection")
    ck("bid" in r["fields"] and "updated_at" in r["fields"],
       "Robinhood fields must include bid and updated_at")

    fx = prov.FixtureProvider().entitlement
    ck(fx["script_callable"] is True and fx["historical"] is True, "fixture entitlement")
    ck("synthetic" in fx["vendor"].lower(), "fixture vendor must say synthetic")


@test
def test_earnings_module():
    """#4: AMC registry, E-1/E captures, 1-3 DTE expiry, 28-day placebo"""
    reg = [
        {"symbol": "AAPL", "earn_date": "2027-01-28",
         "release_utc": "2027-01-29T01:00:00.000Z", "timing": "AMC",
         "confirmed": True, "known_as_of": None},
        {"symbol": "MSFT", "earn_date": "2027-01-29",
         "release_utc": "2027-01-30T02:00:00.000Z", "timing": "AMC",
         "confirmed": True, "known_as_of": "2027-01-28T20:30:00.000Z"},
    ]
    expiries = ["2027-01-29", "2027-01-30", "2027-02-05"]

    # earliest expiry 1-3 calendar DTE after E, nothing outside the band
    ck(col.earliest_expiry_after(date(2027, 1, 28), expiries) == "2027-01-29",
       "earliest 1-3 DTE expiry must win")
    ck(col.earliest_expiry_after(date(2027, 1, 28), ["2027-01-28", "2027-02-05"]) is None,
       "0 DTE and 8 DTE must both be rejected")
    ck(col.earliest_expiry_after(date(2027, 1, 28), []) is None, "no expiry source -> None")

    # schedule known by E-1 15:30 ET
    ck(col.schedule_status(reg[1], date(2027, 1, 28)) == "ok",
       "known at E-1 15:30 ET must be ok")
    late = dict(reg[1], known_as_of="2027-01-28T21:00:00.000Z")  # 16:00 ET, after deadline
    ck(col.schedule_status(late, date(2027, 1, 28)) == "LATE_SCHEDULE",
       "known after E-1 15:30 ET must be LATE_SCHEDULE")
    ck(col.schedule_status(reg[0], date(2027, 1, 28)) == "TODO_UNVERIFIED",
       "missing as-known timestamp must stay TODO_UNVERIFIED")

    # E day capture at 15:40 with expiry selection
    plan_e = col.earnings_plan(date(2027, 1, 28), reg, expiry_candidates=expiries)
    e_cap = [c for c in plan_e["captures"] if "E day" in c["reason"]]
    ck(len(e_cap) == 1 and e_cap[0]["symbols"] == ["AAPL"], "E day capture for AAPL")
    ck(e_cap[0]["capture_et"] == "2027-01-28 15:40", "capture must be at 15:40 ET")
    ck(e_cap[0]["earliest_expiry_1_3_dte"] == "2027-01-29" and e_cap[0]["dte"] == 1,
       "expiry must be 1 calendar DTE after E")
    ck(any("28-day placebo" in c["reason"] for c in plan_e["captures"]),
       "a non-event control capture must be planned every session")

    # E-1 capture
    plan_e1 = col.earnings_plan(date(2027, 1, 27), reg, expiry_candidates=expiries)
    e1 = [c for c in plan_e1["captures"] if "E-1" in c["reason"]]
    ck(len(e1) == 1 and e1[0]["symbols"] == ["AAPL"], "E-1 capture for AAPL")
    ck(e1[0]["capture_et"] == "2027-01-27 15:40", "E-1 capture at 15:40 ET")

    # placebo control day: E + 28 calendar days, moved to a session
    ck(col.placebo_control_day(date(2027, 1, 28)) == date(2027, 2, 25),
       "control day must be E+28 (session)")
    ck(col.placebo_control_day(date(2027, 1, 25)) == date(2027, 2, 22),
       "weekend control must move to the next session")

    # corporate action / multiplier verification gaps stay explicit
    ck(plan_e["corporate_action_check"] == "TODO_UNVERIFIED",
       "corporate actions must be TODO_UNVERIFIED")
    ck(plan_e["multiplier_check"] == "TODO_UNVERIFIED", "multiplier must be TODO_UNVERIFIED")
    ck(plan_e["deadline_rule"].startswith("schedule must be known by E-1 15:30"),
       "deadline rule must be stated")
    ck(plan_e["registry_size"] == 2, "registry size must be reported")

    # AMC filter: before-16:00 ET releases are not after-close
    import tempfile as _tf
    import pandas as p
    with _tf.TemporaryDirectory() as td:
        frame = p.DataFrame({
            "symbol": ["AAPL", "AAPL", "MSFT"],
            "datetime": ["2027-03-01T21:00:00+00:00",   # 16:00 ET (winter) -> AMC
                         "2027-03-01T18:00:00+00:00",   # 13:00 ET -> not AMC
                         "2027-05-20T20:00:00+00:00"],  # 16:00 ET (summer) -> AMC
        })
        frame.to_parquet(Path(td) / "earnings_sp500.parquet")
        rows = col.load_earnings_registry(td)
        ck(len(rows) == 2, f"only after-close rows must register, got {rows}")
        ck(all(r["timing"] == "AMC" and r["known_as_of"] is None for r in rows),
           "registered rows must be AMC with unknown as-known timestamp")


@test
def test_fixture_guard_keeps_real_dir_clean():
    """Synthetic fixtures are refused for the real storage root"""
    try:
        col.run_session(SESSION, prov.FixtureProvider(), col.DEFAULT_OUT_ROOT,
                        signals_record=make_signals(SESSION), spots=make_spots(),
                        registry=[])
    except SystemExit as exc:
        ck("data/local_ai_quotes" in str(exc), f"guard message must name the real root: {exc}")
    else:
        raise AssertionError("fixture provider must be refused for data/local_ai_quotes/")


# ---------------------------------------------------------------------------
# 9. Robinhood MCP file ingest (agent-saved get_option_quotes responses)
# ---------------------------------------------------------------------------
RHO_FIXTURE = HERE / "fixtures" / "mcp_quotes_sample.json"
RHO_MAP = HERE / "fixtures" / "mcp_quotes_sample.map.json"
RHO_UPDATED = "2026-12-17T14:39:57.123456789Z"      # exactly 3 s before receipt
RHO_FRESH_UPDATED = "2026-12-17T14:39:59.500000000Z"  # 0.5 s before the 09:40 receipt
RHO_EXIT_UPDATED = "2026-12-17T20:49:59.500000000Z"   # 0.5 s before the 15:50 receipt
RHO_UUIDS = {
    "SPXW  261217C07300000": "a1b2c3d4-0001-4a01-8b01-000000000001",
    "SPXW  261217P07300000": "a1b2c3d4-0002-4a02-8b02-000000000002",
    "SPY   261217P00723000": "a1b2c3d4-0003-4a03-8b03-000000000003",
    "SPY   261217P00712000": "a1b2c3d4-0004-4a04-8b04-000000000004",
}


def rho_doc() -> dict:
    return json.loads(RHO_FIXTURE.read_text(encoding="utf-8"))


def rho_write(root: Path, doc: dict, name: str = "mcp_capture.json") -> Path:
    p = root / name
    p.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return p


def rho_provider(ingest=None, use_sidecar: bool = True, receipt_utc=None):
    """File-ingest provider.  use_sidecar=True keeps the fixture's
    <name>.map.json (fixed receipt); False injects the map directly and the
    receipt falls back to the snapshot instant."""
    kw: dict = {}
    if not use_sidecar:
        kw["instrument_map"] = dict(RHO_UUIDS)
    if receipt_utc is not None:
        kw["receipt_utc"] = receipt_utc
    return prov.RobinhoodFileProvider(ingest or RHO_FIXTURE, **kw)


def rho_contracts() -> list:
    """The contracts the ingest path requests (emit selection, real spots)."""
    return col.flatten_packages(col.emit_packages(SESSION, col.load_reference_spots(),
                                                  make_signals(SESSION)))


def run_ingest(signal_date: date, provider, root, *, signals=None, spots=None,
               windows=("094000",), run_id=None) -> dict:
    """What `--ingest` does: emit-derived packages, reselect disabled."""
    sigs = signals if signals is not None else make_signals(signal_date)
    sp = spots if spots is not None else col.load_reference_spots()
    packages = col.emit_packages(signal_date, sp, sigs)
    return col.run_session(signal_date, provider, root, signals_record=sigs,
                           spots=sp, registry=[], windows=windows, run_id=run_id,
                           base_packages=packages, reselect=False)


@test
def test_robinhood_file_parse_string_prices():
    """MCP file: string prices -> floats, raw nanosecond strings preserved"""
    p = rho_provider()
    at = col._window_scheduled(SESSION, "094000")
    quotes = p.snapshot(at, rho_contracts())
    ck(len(quotes) == 4, f"one quote per mapped contract, got {len(quotes)}")
    by = {q["contract_id"]: q for q in quotes}
    c = by["SPXW  261217C07300000"]
    ck(isinstance(c["bid"], float) and c["bid"] == 4.1,
       f"string '4.100000' -> float, got {c['bid']!r}")
    ck(isinstance(c["ask"], float) and c["ask"] == 4.4,
       f"string '4.400000' -> float, got {c['ask']!r}")
    ck(isinstance(c["bid_size"], int) and isinstance(c["ask_size"], int),
       "sizes arrive as ints")
    ck((c["bid_size"], c["ask_size"]) == (2, 1), f"verbatim sizes, got {c['bid_size']}/{c['ask_size']}")
    ck(c["utc_exchange_ts"] == RHO_UPDATED, "nanosecond updated_at kept byte-exact")
    ck(c["vendor_raw"]["quote"]["bid_price"] == "4.100000",
       "raw price string preserved in the snapshot (no re-formatting loss)")
    ck(c["vendor_raw"]["close"]["symbol"] == "SPX", "verbatim close block preserved")
    ck(c["delay_seconds"] == 3.0, f"per-quote delay, got {c['delay_seconds']}")
    ck(c["quote_kind"] == "mcp_option_quote_file" and c["vendor"] == "robinhood_mcp", "kind/vendor")
    ts = cal.parse_z(c["utc_exchange_ts"])
    ck(ts == datetime(2026, 12, 17, 14, 39, 57, 123456, tzinfo=UTC),
       f"nanosecond timestamp must parse (truncated to microseconds), got {ts}")
    ent = p.entitlement
    ck(ent["quotes"] is True and ent["vendor"] == "robinhood_mcp", "entitlement flags")
    # an inline instrument_map inside the response file also works
    import tempfile as _tf
    with _tf.TemporaryDirectory() as td:
        doc = rho_doc()
        doc["instrument_map"] = dict(RHO_UUIDS)
        fp = Path(td) / "inline_map.json"
        fp.write_text(json.dumps(doc), encoding="utf-8")
        q2 = prov.RobinhoodFileProvider(fp).snapshot(at, rho_contracts())
        ck(len(q2) == 4, f"inline instrument_map must match all contracts, got {len(q2)}")


@test
def test_robinhood_file_stale_rejected():
    """file ingest: updated_at 3 s before receipt -> STALE_QUOTE, no entry"""
    root = new_root("rh_stale")
    s = run_ingest(SESSION, rho_provider(), root, windows=("094000",))
    recs = raw_records(s, "094000")
    ck(len(recs) == 4, f"all four contracts recorded, got {len(recs)}")
    for r in recs:
        ck(r["present"] is True, "the quote exists - it is stale, not absent")
        ck(r["reject_reason"] == "STALE_QUOTE",
           f"age 3.0 s > 2 s must reject, got {r['reject_reason']}")
        ck(r["quote_age_seconds"] == 3.0,
           f"age = receipt_utc - updated_at = 3.0, got {r['quote_age_seconds']}")
        ck(r["bid"] is not None, "stale quotes are REJECTED, never deleted or fabricated")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s, "094000", pkg)
        ck(row["status"] == "rejected" and row["reject_reason"] == "STALE_QUOTE",
           f"{pkg}: expected rejected/STALE_QUOTE, got {row['status']}/{row['reject_reason']}")
    ck(s["ledger"] == [], "stale quotes must never enter the ledger")
    w = s["windows"]["094000"]
    ck(w["capture_status"] == "ok" and w["within_30s"] is True
       and w["quoted"] == 4 and w["rejected"] == 4,
       f"file receipt inside the 30 s window, all four rejected: {w}")
    # the CLI ingest mode runs end to end and reports the same reason
    import contextlib, io as _io
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = col.main(["--provider", "robinhood", "--ingest", str(RHO_FIXTURE),
                       "--date", SESSION.isoformat(), "--window", "094000",
                       "--out", str(new_root("rh_cli"))])
    ck(rc == 0, f"CLI --ingest must exit 0, got {rc}")
    out = buf.getvalue()
    ck("STALE_QUOTE" in out and "robinhood_mcp" in out and "ingest file:" in out,
       "CLI output must name the vendor and the reject reason")


@test
def test_robinhood_file_crossed_rejected():
    """fresh MCP file with bid > ask -> CROSSED_MARKET"""
    doc = rho_doc()
    for r in doc["data"]["results"]:
        r["quote"]["updated_at"] = RHO_FRESH_UPDATED
        r["quote"]["bid_price"] = f"{float(r['quote']['ask_price']) + 1.0:.6f}"
    root = new_root("rh_cross")
    fp = rho_write(root, doc)
    s = run_ingest(SESSION, rho_provider(fp, use_sidecar=False), root / "store",
                   windows=("094000",))
    recs = raw_records(s, "094000")
    ck(all(r["quote_age_seconds"] == 0.5 for r in recs),
       "fresh quotes (0.5 s) so the age rule passes and the cross is what rejects")
    ck(all(r["reject_reason"] == "CROSSED_MARKET" for r in recs),
       f"every leg must be CROSSED_MARKET, got {[r['reject_reason'] for r in recs]}")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s, "094000", pkg)
        ck(row["status"] == "rejected" and row["reject_reason"] == "CROSSED_MARKET",
           f"{pkg}: expected CROSSED_MARKET, got {row['status']}/{row['reject_reason']}")
    ck(s["ledger"] == [], "crossed markets must never enter")


@test
def test_robinhood_file_missing_leg():
    """dropped result -> MISSING_LEG for that package, others unaffected"""
    doc = rho_doc()
    put_uuid = RHO_UUIDS["SPXW  261217P07300000"]
    doc["data"]["results"] = [r for r in doc["data"]["results"]
                              if r["quote"]["instrument_id"] != put_uuid]
    for r in doc["data"]["results"]:
        r["quote"]["updated_at"] = RHO_FRESH_UPDATED
    root = new_root("rh_missleg")
    fp = rho_write(root, doc)
    s = run_ingest(SESSION, rho_provider(fp, use_sidecar=False), root / "store",
                   windows=("094000",))
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["status"] == "rejected" and row["reject_reason"] == "MISSING_LEG",
       f"expected rejected/MISSING_LEG, got {row['status']}/{row['reject_reason']}")
    recs = raw_records(s, "094000")
    ck(len(recs) == 4, "the missing contract is still RECORDED, with a reason")
    missing = [r for r in recs if not r["present"]]
    ck(len(missing) == 1 and missing[0]["contract_id"] == "SPXW  261217P07300000",
       f"exactly the dropped SPXW put must be missing, got {[m['contract_id'] for m in missing]}")
    ck(missing[0]["bid"] is None and missing[0]["ask"] is None,
       "missing data stays missing (no fabricated quote)")
    other = decision_for(s, "094000", "spy_put_vertical")
    ck(other["status"] == "entered", f"the untouched package must still enter, got {other}")
    ck(other["entry_debit_per_share"] == 1.7,
       f"vertical debit = 3.60 - 1.90, got {other['entry_debit_per_share']}")
    ck(s["ledger"] == [], "entry window only: no exit -> no ledger row")


@test
def test_robinhood_delay_seconds_computed():
    """entitlement delay_seconds = receipt_utc - updated_at (computed)"""
    p = prov.RobinhoodFileProvider(RHO_FIXTURE)
    ent = p.entitlement
    ck(ent["vendor"] == "robinhood_mcp" and ent["quotes"] is True, "vendor/quotes flags")
    ck(ent["consolidated_nbbo"] is False and ent["historical"] is False
       and ent["script_callable"] is False,
       "single venue, current-only, agent-captured")
    ck(ent["delay_seconds"] == 3.0,
       f"delay = receipt - updated_at must be 3.0, got {ent['delay_seconds']}")
    receipt = cal.parse_z(json.loads(RHO_MAP.read_text(encoding="utf-8"))["receipt_utc"])
    updated = cal.parse_z(RHO_UPDATED)
    ck((receipt - updated).total_seconds() == 3.0, "fixture encodes exactly 3 s of lag")
    ck(ent["delay_seconds"] == (receipt - updated).total_seconds(),
       "delay_seconds must equal receipt_utc - updated_at")
    at = col._window_scheduled(SESSION, "094000")
    quotes = p.snapshot(at, rho_contracts())
    ck(all(q["delay_seconds"] == 3.0 for q in quotes), "per-quote delay recorded")
    ck(all(q["utc_receipt_ts"] == "2026-12-17T14:40:00.123Z" for q in quotes),
       "receipt timestamp derived from the file receipt")
    # an explicit receipt shifts the delay by exactly the same amount
    p2 = prov.RobinhoodFileProvider(RHO_FIXTURE,
                                    receipt_utc="2026-12-17T14:40:05.123456789Z")
    ck(p2.entitlement["delay_seconds"] == 8.0,
       f"receipt 5 s later -> delay 8.0, got {p2.entitlement['delay_seconds']}")


@test
def test_emit_contracts_both_arms():
    """emit-contracts: both arms, ties-lower ATM, floor vertical, MCP hint"""
    spots = col.load_reference_spots()
    doc = col.emit_contracts(SESSION, "094000", spots=spots,
                             signals_record=make_signals(SESSION))
    entries = doc["contracts"]
    ck(len(entries) == 4, f"two contracts per arm, got {len(entries)}")
    spxw = [e for e in entries if e["chain_symbol"] == "SPXW"]
    spy = [e for e in entries if e["chain_symbol"] == "SPY"]
    ck(len(spxw) == 2 and len(spy) == 2, "SPXW ATM pair + SPY put vertical")
    # #2: same-session SPXW ATM call + put, PM settled, multiplier 100
    ck(all(e["expiry"] == SESSION.isoformat() for e in spxw),
       f"same-day SPXW expiry, got {[e['expiry'] for e in spxw]}")
    ck({e["right"] for e in spxw} == {"C", "P"}, "one call and one put")
    ck(all(e["role"] == "buy" for e in spxw), "both ATM legs are buys")
    ck(spxw[0]["strike"] == spxw[1]["strike"], "one ATM strike for both rights")
    ck(abs(spxw[0]["strike"] - spots["SPX"]["value"]) <= 2.5,
       "ATM = nearest $5 strike to spot")
    ck(all(e["multiplier"] == 100 and e["settlement"] == "PM" for e in spxw),
       "PM settled, multiplier 100")
    ck(spxw[0]["signal_state"] == "HIGH" and spy[0]["signal_state"] == "INVERTED",
       "each entry carries its signal_state")
    # #3: 'nearest listed <= target' floors, distinct strikes, STRICT 0DTE
    long = next(e for e in spy if e["role"] == "buy")
    short = next(e for e in spy if e["role"] == "sell")
    ck(long["strike"] <= 0.995 * spots["SPY"]["value"] < long["strike"] + 1,
       f"long = largest listed <= 99.5% of spot, got {long['strike']}")
    ck(short["strike"] <= 0.98 * spots["SPY"]["value"] < short["strike"] + 1,
       f"short = largest listed <= 98% of spot, got {short['strike']}")
    ck(long["strike"] > short["strike"], "distinct strikes, long above short")
    ck(long["right"] == short["right"] == "P", "put vertical")
    dte = (date.fromisoformat(long["expiry"]) - SESSION).days
    ck(dte == 0 and long["expiry"] == SESSION.isoformat(),
       f"STRICT 0DTE: SPY expiry must EQUAL the session date, got DTE {dte} "
       f"({long['expiry']})")
    ck(long["expiry"] == short["expiry"], "both vertical legs share one expiry")
    # ties resolve LOWER for the ATM strike (6972.5 is equidistant 6970/6975)
    tie = col.emit_contracts(
        SESSION, "094000",
        spots={"SPX": {"value": 6972.5, "as_of": "test", "source": "test"},
               "SPY": {"value": 688.57, "as_of": "test", "source": "test"}},
        signals_record=make_signals(SESSION))
    atm = [e for e in tie["contracts"] if e["chain_symbol"] == "SPXW"][0]
    ck(atm["strike"] == 6970.0,
       f"tie 6970/6975 must resolve LOWER, got {atm['strike']}")
    # resolve hint: exact MCP tools + args (string args per the real schemas)
    hint = doc["resolve_hint"]
    ck(hint["tools"] == ["mcp__robinhood_trading__get_option_instruments",
                         "mcp__robinhood_trading__get_option_quotes"], "tool names")
    ck(hint["step1"]["tool"] == "mcp__robinhood_trading__get_option_instruments", "step1 tool")
    ck(set(hint["step1"]["args"]) == {"chain_symbol", "expiration_dates",
                                      "strike_price", "type"},
       "step1 arg names")
    ck(hint["step2"]["tool"] == "mcp__robinhood_trading__get_option_quotes"
       and "instrument_ids" in hint["step2"]["args"], "step2 tool + instrument_ids")
    for e in entries:
        a = e["resolve"]["args"]
        ck(e["resolve"]["tool"] == "mcp__robinhood_trading__get_option_instruments", "per-entry tool")
        ck(isinstance(a["chain_symbol"], str) and isinstance(a["expiration_dates"], str)
           and isinstance(a["strike_price"], str) and a["type"] in ("call", "put"),
           f"MCP arg types are strings / call|put, got {a}")
        ck(a["expiration_dates"] == e["expiry"]
           and a["strike_price"] == f"{float(e['strike']):.4f}"
           and a["type"] == ("call" if e["right"] == "C" else "put"),
           "per-entry args must match the entry itself")
        ck(e["instrument_id"] is None, "agent fills instrument_id in step 1")
        ck({"role", "chain_symbol", "expiry", "strike", "right", "multiplier",
            "signal_state"} <= set(e), "entry carries the required fields")
    # the CLI mode prints PURE JSON on stdout
    import contextlib, io as _io
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = col.main(["--emit-contracts", "--date", SESSION.isoformat(),
                       "--window", "094000"])
    ck(rc == 0, f"--emit-contracts must exit 0, got {rc}")
    cli = json.loads(buf.getvalue())
    ck(cli["format"] == "local_ai_emit_contracts_v1" and cli["window_key"] == "094000"
       and len(cli["contracts"]) == 4, "CLI output is the emit document")
    ck(cli["scheduled_utc"] == cal.iso_z(col._window_scheduled(SESSION, "094000")),
       "scheduled capture time included")


@test
def test_robinhood_file_replay_byte_identical():
    """same ingest file -> byte-identical raw snapshot on replay"""
    import re as _re
    root_a, root_b = new_root("rh_rep_a"), new_root("rh_rep_b")
    rid = "rrhreplay01"
    s1 = run_ingest(SESSION, rho_provider(), root_a, run_id=rid)
    s2 = run_ingest(SESSION, rho_provider(), root_b, run_id=rid)
    p1, p2 = Path(s1["files"]["raw"][0]), Path(s2["files"]["raw"][0])

    def strip_clock(text: str) -> str:
        return _re.sub(r'"written_utc": "[^"]+"', '"written_utc": "X"', text)

    t1, t2 = p1.read_text(encoding="utf-8"), p2.read_text(encoding="utf-8")
    ck(strip_clock(t1) == strip_clock(t2),
       "same file -> byte-identical raw snapshot (only written_utc may differ)")
    a, b = json.loads(t1), json.loads(t2)
    ck(a["records"] == b["records"], "records must be identical on replay")
    ck(all(r["utc_exchange_ts"] == RHO_UPDATED for r in a["records"]),
       "raw nanosecond strings survive the round trip byte-identically")
    ck(a["entitlement"]["delay_seconds"] == b["entitlement"]["delay_seconds"] == 3.0,
       "computed delay is stable across replays")
    d1 = json.loads(Path(s1["files"]["decisions"]).read_text(encoding="utf-8"))
    d2 = json.loads(Path(s2["files"]["decisions"]).read_text(encoding="utf-8"))
    for key in ("run_id", "provider", "signal_states", "decisions", "ledger"):
        ck(d1[key] == d2[key], f"derived {key} must match on replay")
    # provider-level replay too: same request -> same bytes
    at = col._window_scheduled(SESSION, "094000")
    ja = json.dumps(rho_provider().snapshot(at, rho_contracts()), sort_keys=True)
    jb = json.dumps(rho_provider().snapshot(at, rho_contracts()), sort_keys=True)
    ck(ja == jb, "provider snapshot must replay byte-identically")


@test
def test_robinhood_file_entry_and_exit_close():
    """fresh MCP files enter at 09:40 and close at 15:50 through the ledger"""
    entry_doc = rho_doc()
    for r in entry_doc["data"]["results"]:
        r["quote"]["updated_at"] = RHO_FRESH_UPDATED
    exit_doc = rho_doc()
    for r in exit_doc["data"]["results"]:
        r["quote"]["updated_at"] = RHO_EXIT_UPDATED
    root = new_root("rh_close")
    entry_fp = rho_write(root, entry_doc, "entry_0940.json")
    exit_fp = rho_write(root, exit_doc, "exit_1550.json")
    rid = "rhclose0001"
    s1 = run_ingest(SESSION, rho_provider(entry_fp, use_sidecar=False),
                    root / "store", windows=("094000",), run_id=rid)
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s1, "094000", pkg)
        ck(row["status"] == "entered", f"{pkg} must enter, got {row['status']}/{row['reject_reason']}")
    ck(decision_for(s1, "094000", "spxw_atm")["entry_debit_per_share"] == 8.7,
       "ATM debit = 4.40 + 4.30")
    ck(decision_for(s1, "094000", "spy_put_vertical")["entry_debit_per_share"] == 1.7,
       "vertical debit = long ask 3.60 - short bid 1.90")
    s2 = run_ingest(SESSION, rho_provider(exit_fp, use_sidecar=False),
                    root / "store", windows=("155000",), run_id=rid)
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s2, "155000", pkg)
        ck(row["status"] == "closed" and row["reject_reason"] is None,
           f"{pkg} exit must close, got {row['status']}/{row['reject_reason']}")
    led = {l["package_id"]: l for l in s2["ledger"]}
    ck(set(led) == {"spxw_atm", "spy_put_vertical"}, f"both packages in the ledger, got {led}")
    ck(led["spxw_atm"]["gross_pnl_usd"] == -60.0,
       f"(8.10 - 8.70) x 100, got {led['spxw_atm']['gross_pnl_usd']}")
    ck(led["spy_put_vertical"]["gross_pnl_usd"] == -40.0,
       f"(1.30 - 1.70) x 100, got {led['spy_put_vertical']['gross_pnl_usd']}")
    for pkg, row in led.items():
        ck(row["status"] == "closed" and row["flag"] is None, f"{pkg}: closed, flag clear")
        ck(row["net_pnl_usd"] <= row["gross_pnl_usd"], f"{pkg}: net includes fees")
        ck(row["exit_reason"] is None, f"{pkg}: clean exit")


@test
def test_robinhood_file_missing_exit_full_debit_loss():
    """file path: a stale exit stays at FULL DEBIT LOSS pending_review"""
    entry_doc = rho_doc()
    for r in entry_doc["data"]["results"]:
        r["quote"]["updated_at"] = RHO_FRESH_UPDATED
    stale_exit_doc = rho_doc()          # updated_at still 3 s before the 09:40 receipt
    root = new_root("rh_noexit")
    entry_fp = rho_write(root, entry_doc, "entry_0940.json")
    exit_fp = rho_write(root, stale_exit_doc, "exit_stale.json")
    rid = "rhnoexit001"
    s1 = run_ingest(SESSION, rho_provider(entry_fp, use_sidecar=False),
                    root / "store", windows=("094000",), run_id=rid)
    ck(decision_for(s1, "094000", "spxw_atm")["status"] == "entered", "entry must succeed")
    s2 = run_ingest(SESSION, rho_provider(exit_fp, use_sidecar=False),
                    root / "store", windows=("155000",), run_id=rid)
    led = {l["package_id"]: l for l in s2["ledger"]}
    ck(set(led) == {"spxw_atm", "spy_put_vertical"},
       f"entered packages must stay in the ledger, got {led}")
    for pkg, row in led.items():
        ck(row["status"] == "pending_review" and row["flag"] == "pending_review",
           f"{pkg}: missing/invalid exit must be pending_review")
        ck(row["exit_credit_per_share"] is None, f"{pkg}: no fabricated exit price")
        ck(str(row["exit_reason"]).startswith("EXIT_INVALID"),
           f"{pkg}: exit reason recorded, got {row['exit_reason']}")
        debit = 8.7 if pkg == "spxw_atm" else 1.7
        ck(row["gross_pnl_usd"] == round(-debit * 100, 6),
           f"{pkg}: FULL DEBIT LOSS expected {-debit * 100}, got {row['gross_pnl_usd']}")
    exit_row = decision_for(s2, "155000", "spxw_atm")
    ck(exit_row["status"] == "exit_pending" and "STALE_QUOTE" in str(exit_row["reject_reason"]),
       f"stale exit -> exit_pending, got {exit_row['status']}/{exit_row['reject_reason']}")


# ---------------------------------------------------------------------------
# 10. audit corrections (2026-12-20): strict 0DTE, live underlying
#     reference, and the single ingest timestamp/execution checklist
# ---------------------------------------------------------------------------
def run_ingest_v(signal_date: date, provider, root, *, signals=None, spots=None,
                 windows=("094000",), run_id=None, packages=None,
                 reselect=False) -> dict:
    """The --ingest path WITH the audit validation checklist wired in
    (run_session(ingest_validate=True)); everything else mirrors --ingest."""
    sigs = signals if signals is not None else make_signals(signal_date)
    sp = spots if spots is not None else col.load_reference_spots()
    pkgs = packages if packages is not None else col.emit_packages(signal_date, sp, sigs)
    pkgs = col.validate_package_expiry(pkgs, signal_date)
    return col.run_session(signal_date, provider, root, signals_record=sigs,
                           spots=sp, registry=[], windows=windows, run_id=run_id,
                           base_packages=pkgs, reselect=reselect,
                           ingest_validate=True)


def rho_fresh(updated: str = RHO_FRESH_UPDATED) -> dict:
    """The fixture MCP response with fresh updated_at values."""
    doc = rho_doc()
    for r in doc["data"]["results"]:
        r["quote"]["updated_at"] = updated
    return doc


def write_spot_json(root: Path, spx: float, spy: float, age_s: float = 5.0,
                    name: str = "spot.json") -> Path:
    now = datetime.now(UTC)
    doc = {"SPX": {"value": spx, "ts_utc": cal.iso_z(now - timedelta(seconds=age_s))},
           "SPY": {"value": spy, "ts_utc": cal.iso_z(now - timedelta(seconds=age_s))}}
    p = root / name
    p.write_text(json.dumps(doc), encoding="utf-8")
    return p


def write_strikes_json(root: Path, spxw: list, spy: list,
                       name: str = "strikes.json") -> Path:
    p = root / name
    p.write_text(json.dumps({"SPXW": spxw, "SPY": spy}), encoding="utf-8")
    return p


def expect_refusal(fn, code: str, msg: str) -> str:
    """Run fn(); it must raise SystemExit carrying `code`; return the message."""
    try:
        fn()
    except SystemExit as exc:
        ck(code in str(exc), f"{msg}: expected {code}, got {exc}")
        return str(exc)
    raise AssertionError(f"{msg}: expected SystemExit {code}, nothing raised")


class StaggeredReceiptProvider(prov.RobinhoodFileProvider):
    """Every second leg carries a receipt 1 s later -> LEGS_UNSYNCHRONIZED."""
    def snapshot(self, at_utc, contracts):
        qs = super().snapshot(at_utc, contracts)
        for i, q in enumerate(qs):
            if i % 2 == 1:
                rc = prov.parse_utc(q["utc_receipt_ts"]) + timedelta(seconds=1)
                q["utc_receipt_ts"] = prov.iso_z(rc)
        return qs


@test
def test_zero_dte_strict_expiry_both_arms():
    """audit #2: BOTH arms expire ON the session date; never substituted"""
    spots = col.load_reference_spots()
    for day in (SESSION, NEXT_SESSION):
        legs = col.flatten_packages(col.emit_packages(day, spots, make_signals(day)))
        ck(len(legs) == 4, f"{day}: two contracts per arm, got {len(legs)}")
        ck(all(c["expiry"] == day.isoformat() for c in legs),
           f"{day}: every contract must be 0DTE, got {[c['expiry'] for c in legs]}")
        spy = [c for c in legs if c["root"] == "SPY"]
        ck(all(c["expiry"] != col.nearest_listed_expiry(day).isoformat() for c in spy),
           "the old DTE >= 1 expiry must never be selected")
    # no same-day expiry (a non-session date) -> selection_error per arm, no contracts
    saturday = date(2026, 12, 19)
    pkgs = col.emit_packages(saturday, spots, make_signals(SESSION))
    ck(all(not p["legs"] for p in pkgs),
       "no contracts may be emitted without a same-day expiry")
    ck(all(p["selection_error"] and "0DTE" in p["selection_error"] for p in pkgs),
       f"each arm must carry a selection_error, got "
       f"{[p['selection_error'] for p in pkgs]}")
    # ingest guard: any other expiry -> EXPIRY_MISMATCH, contracts omitted
    good = col.emit_packages(SESSION, spots, make_signals(SESSION))
    ck(len(col.validate_package_expiry(good, SESSION)[0]["legs"]) == 2,
       "same-day packages pass the guard untouched")
    bad = json.loads(json.dumps(good))
    bad[1]["legs"][0]["expiry"] = "2026-12-18"       # SPY long off-session
    out = col.validate_package_expiry(bad, SESSION)
    ck(out[1]["legs"] == [], "the wrong-expiry arm must be omitted, not substituted")
    ck(out[1]["reject_reason"] == "EXPIRY_MISMATCH",
       f"expected EXPIRY_MISMATCH, got {out[1].get('reject_reason')}")
    ck(str(out[1]["selection_error"]).startswith("EXPIRY_MISMATCH"),
       f"selection_error must carry the code, got {out[1]['selection_error']}")
    ck(len(out[0]["legs"]) == 2, "the clean arm is untouched")


@test
def test_ingest_expiry_mismatch_rejected_both_arms():
    """audit #2 ingest: wrong expiry -> EXPIRY_MISMATCH for THAT arm only"""
    # SPXW arm on an off-session expiry
    root = new_root("exp_spxw")
    fp = rho_write(root, rho_fresh(), "cap.json")
    pkgs = col.emit_packages(SESSION, col.load_reference_spots(), make_signals(SESSION))
    pkgs[0]["legs"][0]["expiry"] = "2026-12-18"
    s = run_ingest_v(SESSION, rho_provider(fp, use_sidecar=False), root / "store",
                     packages=pkgs)
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["status"] == "rejected" and row["reject_reason"] == "EXPIRY_MISMATCH",
       f"expected rejected/EXPIRY_MISMATCH, got {row['status']}/{row['reject_reason']}")
    ck(decision_for(s, "094000", "spy_put_vertical")["status"] == "entered",
       "the same-day arm must be unaffected")
    ck(all("SPXW" not in r["contract_id"] for r in raw_records(s, "094000")),
       "the wrong-expiry arm's contracts must be omitted from the raw snapshot")
    ck(s["ledger"] == [], "an expiry-mismatched package must never enter the ledger")
    # SPY arm on an off-session expiry
    root2 = new_root("exp_spy")
    fp2 = rho_write(root2, rho_fresh(), "cap.json")
    pkgs2 = col.emit_packages(SESSION, col.load_reference_spots(), make_signals(SESSION))
    pkgs2[1]["legs"][0]["expiry"] = "2026-12-23"
    s2 = run_ingest_v(SESSION, rho_provider(fp2, use_sidecar=False), root2 / "store",
                      packages=pkgs2)
    row2 = decision_for(s2, "094000", "spy_put_vertical")
    ck(row2["status"] == "rejected" and row2["reject_reason"] == "EXPIRY_MISMATCH",
       f"expected rejected/EXPIRY_MISMATCH, got {row2['status']}/{row2['reject_reason']}")
    ck(decision_for(s2, "094000", "spxw_atm")["status"] == "entered",
       "the same-day SPXW arm must still enter")
    ck(all("SPY" not in r["contract_id"] for r in raw_records(s2, "094000")),
       "the off-session SPY contracts must be omitted")


@test
def test_emit_live_spot_json_selects_from_listed_strikes():
    """audit #3: fresh --spot-json + --strikes-json drive the selection"""
    import contextlib, io as _io
    root = new_root("spot_live")
    spot_p = write_spot_json(root, 6972.5, 688.57)
    strikes_p = write_strikes_json(root, [6971, 6974, 6980],
                                   [674, 680, 684, 686, 692])
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = col.main(["--emit-contracts", "--date", SESSION.isoformat(),
                       "--window", "094000", "--spot-json", str(spot_p),
                       "--strikes-json", str(strikes_p)])
    ck(rc == 0, f"--emit-contracts must exit 0, got {rc}")
    doc = json.loads(buf.getvalue())
    ck(doc["reference"]["mode"] == "live_spot_json",
       f"reference mode must be live, got {doc['reference']}")
    ck("listed strikes" in doc["reference"]["strikes_source"],
       f"strikes source must be the provided list, got {doc['reference']}")
    ages = doc["reference"]["spot_age_seconds"]
    ck(set(ages) == {"SPX", "SPY"} and all(0.0 <= a <= 30.0 for a in ages.values()),
       f"reference ages must be within 30 s, got {ages}")
    entries = doc["contracts"]
    spxw = [e for e in entries if e["chain_symbol"] == "SPXW"]
    spy = [e for e in entries if e["chain_symbol"] == "SPY"]
    ck(all(e["strike"] == 6971.0 for e in spxw),
       f"live spot 6972.5 ties 6971/6974 -> LOWER listed strike, got "
       f"{[e['strike'] for e in spxw]}")
    long = next(e for e in spy if e["role"] == "buy")
    short = next(e for e in spy if e["role"] == "sell")
    ck(long["strike"] == 684.0,
       f"long = largest LISTED strike <= 0.995*688.57, got {long['strike']}")
    ck(short["strike"] == 674.0,
       f"short = largest LISTED strike <= 0.98*688.57, got {short['strike']}")
    listed = {6971.0, 6974.0, 6980.0, 674.0, 680.0, 684.0, 686.0, 692.0}
    ck(all(float(e["strike"]) in listed for e in entries),
       "every selected strike must come from the provided list")
    ck(all(e["expiry"] == SESSION.isoformat() for e in entries),
       "strict 0DTE with a live reference")
    ck(all(float(e["strike"]) != 7300.0 for e in spxw),
       "the LIVE spot must be used, not the daily close (7301.33 -> 7300)")


@test
def test_emit_spot_json_stale_refused():
    """audit #3: a reference older than 30 s -> REFERENCE_STALE, no output"""
    import contextlib, io as _io
    root = new_root("spot_stale")
    spot_p = write_spot_json(root, 6974.0, 688.57, age_s=120.0)
    buf = _io.StringIO()

    def run_stale():
        with contextlib.redirect_stdout(buf):
            col.main(["--emit-contracts", "--date", SESSION.isoformat(),
                      "--window", "094000", "--spot-json", str(spot_p)])

    expect_refusal(run_stale, "REFERENCE_STALE", "stale --spot-json")
    ck(buf.getvalue() == "", "no contracts may be emitted for a stale reference")
    expect_refusal(
        lambda: col.check_reference_freshness(
            {"SPX": {"value": 1.0,
                     "ts_utc": cal.iso_z(datetime.now(UTC) - timedelta(seconds=60))},
             "SPY": {"value": 1.0, "ts_utc": cal.iso_z(datetime.now(UTC))}}),
        "REFERENCE_STALE", "SPX older than 30 s")
    # a future-dated timestamp is refused too (never silently accepted)
    expect_refusal(
        lambda: col.check_reference_freshness(
            {"SPX": {"value": 1.0,
                     "ts_utc": cal.iso_z(datetime.now(UTC) + timedelta(seconds=60))},
             "SPY": {"value": 1.0, "ts_utc": cal.iso_z(datetime.now(UTC))}}),
        "REFERENCE_STALE", "future ts_utc")


@test
def test_emit_spot_json_unavailable_refused():
    """audit #3: missing/unreadable/partial spot reference -> REFERENCE_UNAVAILABLE"""
    import contextlib, io as _io
    root = new_root("spot_missing")
    expect_refusal(
        lambda: col.main(["--emit-contracts", "--date", SESSION.isoformat(),
                          "--window", "094000",
                          "--spot-json", str(root / "does_not_exist.json")]),
        "REFERENCE_UNAVAILABLE", "missing --spot-json file")
    partial = root / "partial.json"
    partial.write_text(json.dumps(
        {"SPX": {"value": 6974.0, "ts_utc": cal.iso_z(datetime.now(UTC))}}),
        encoding="utf-8")
    msg = expect_refusal(
        lambda: col.main(["--emit-contracts", "--date", SESSION.isoformat(),
                          "--window", "094000", "--spot-json", str(partial)]),
        "REFERENCE_UNAVAILABLE", "--spot-json without SPY")
    ck("SPY" in msg, f"the refusal must name the missing symbol, got {msg}")
    # the daily-close fallback carries no ts_utc -> unavailable, not "fresh"
    expect_refusal(lambda: col.check_reference_freshness(col.load_reference_spots()),
                   "REFERENCE_UNAVAILABLE", "daily-close reference")
    # a partial strikes file is refused the same way
    bad_strikes = root / "strikes_partial.json"
    bad_strikes.write_text(json.dumps({"SPXW": [7300]}), encoding="utf-8")
    expect_refusal(
        lambda: col.main(["--emit-contracts", "--date", SESSION.isoformat(),
                          "--window", "094000", "--strikes-json", str(bad_strikes)]),
        "LISTED_STRIKES_REQUIRED", "--strikes-json without SPY")


@test
def test_real_mode_requires_fresh_spot_and_listed_strikes():
    """audit #3: --allow-real-root requires --spot-json AND --strikes-json"""
    import contextlib, io as _io
    root = new_root("real_mode")
    base = ["--emit-contracts", "--date", SESSION.isoformat(), "--window", "094000",
            "--allow-real-root"]
    expect_refusal(lambda: col.main(list(base)), "REFERENCE_UNAVAILABLE",
                   "real-mode emit without --spot-json")
    spot_p = write_spot_json(root, 7301.33, 727.39)
    expect_refusal(lambda: col.main(list(base) + ["--spot-json", str(spot_p)]),
                   "LISTED_STRIKES_REQUIRED", "real-mode emit without --strikes-json")
    strikes_p = write_strikes_json(root, [7300, 7305], [712, 723, 727])
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = col.main(list(base) + ["--spot-json", str(spot_p),
                                    "--strikes-json", str(strikes_p)])
    ck(rc == 0, f"real-mode emit with both files must exit 0, got {rc}")
    doc = json.loads(buf.getvalue())
    ck(len(doc["contracts"]) == 4, "both arms emitted")
    ck(all(e["expiry"] == SESSION.isoformat() for e in doc["contracts"]),
       "real-mode emit is strict 0DTE")
    ck(doc["reference"]["mode"] == "live_spot_json", "live reference recorded")
    # the daily-close fallback is refused for real mode at the API level too
    expect_refusal(
        lambda: col.emit_contracts(SESSION, "094000", spots=col.load_reference_spots(),
                                   signals_record=make_signals(SESSION),
                                   real_mode=True),
        "REFERENCE_UNAVAILABLE", "real-mode emit with daily-close spots")
    # ---- ingest: the same requirements ------------------------------
    ing = ["--provider", "robinhood", "--ingest", str(RHO_FIXTURE),
           "--date", SESSION.isoformat(), "--window", "094000",
           "--out", str(root / "store"), "--allow-real-root"]
    expect_refusal(lambda: col.main(list(ing)), "REFERENCE_UNAVAILABLE",
                   "real-mode ingest without --spot-json")
    expect_refusal(lambda: col.main(list(ing) + ["--spot-json", str(spot_p)]),
                   "LISTED_STRIKES_REQUIRED", "real-mode ingest without --strikes-json")
    buf2 = _io.StringIO()
    with contextlib.redirect_stdout(buf2):
        rc2 = col.main(list(ing) + ["--spot-json", str(spot_p),
                                    "--strikes-json", str(strikes_p)])
    ck(rc2 == 0, f"real-mode ingest with both files must exit 0, got {rc2}")
    out = buf2.getvalue()
    ck("robinhood_mcp" in out and "STALE_QUOTE" in out,
       "the ingest runs the normal validation pipeline (fixture is 3 s stale)")


@test
def test_ingest_session_mismatch_rejected():
    """audit #4: a receipt outside the intended trading session -> SESSION_MISMATCH"""
    root = new_root("sess_mm")
    fp = rho_write(root, rho_fresh(), "cap.json")
    p = prov.RobinhoodFileProvider(fp, instrument_map=dict(RHO_UUIDS),
                                   receipt_utc="2026-12-18T14:40:00Z")
    s = run_ingest_v(SESSION, p, root / "store")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s, "094000", pkg)
        ck(row["status"] == "rejected" and row["reject_reason"] == "SESSION_MISMATCH",
           f"{pkg}: expected rejected/SESSION_MISMATCH, got "
           f"{row['status']}/{row['reject_reason']}")
    ck(s["ledger"] == [], "a wrong-session capture must never enter the ledger")


@test
def test_ingest_timestamp_fabricated_rejected():
    """audit #4: missing updated_at or receipt < updated_at -> TIMESTAMP_FABRICATED"""
    # (a) updated_at missing from the source file
    doc = rho_fresh()
    for r in doc["data"]["results"]:
        r["quote"]["updated_at"] = None
    root = new_root("ts_missing")
    fp = rho_write(root, doc, "cap.json")
    s = run_ingest_v(SESSION, rho_provider(fp, use_sidecar=False), root / "store")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s, "094000", pkg)
        ck(row["status"] == "rejected" and row["reject_reason"] == "TIMESTAMP_FABRICATED",
           f"{pkg}: expected rejected/TIMESTAMP_FABRICATED, got "
           f"{row['status']}/{row['reject_reason']}")
    ck(s["ledger"] == [], "a fabricated timestamp must never enter the ledger")
    ck(all(r["utc_exchange_ts"] is None for r in raw_records(s, "094000")),
       "the missing timestamp stays missing in the raw snapshot (verbatim)")
    # (b) receipt_utc BEFORE updated_at (clock running backwards)
    root2 = new_root("ts_backwards")
    fp2 = rho_write(root2, rho_fresh(), "cap.json")
    p2 = prov.RobinhoodFileProvider(fp2, instrument_map=dict(RHO_UUIDS),
                                    receipt_utc="2026-12-17T14:39:00Z")
    s2 = run_ingest_v(SESSION, p2, root2 / "store")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s2, "094000", pkg)
        ck(row["status"] == "rejected" and row["reject_reason"] == "TIMESTAMP_FABRICATED",
           f"{pkg}: expected rejected/TIMESTAMP_FABRICATED, got "
           f"{row['status']}/{row['reject_reason']}")
    ck(s2["ledger"] == [], "receipt before updated_at must never enter")


@test
def test_ingest_legs_unsynchronized_rejected():
    """audit #4: legs quoted at different receipt times -> LEGS_UNSYNCHRONIZED"""
    root = new_root("unsync")
    fp = rho_write(root, rho_fresh(), "cap.json")
    p = StaggeredReceiptProvider(fp, instrument_map=dict(RHO_UUIDS))
    s = run_ingest_v(SESSION, p, root / "store")
    for pkg in ("spxw_atm", "spy_put_vertical"):
        row = decision_for(s, "094000", pkg)
        ck(row["status"] == "rejected" and row["reject_reason"] == "LEGS_UNSYNCHRONIZED",
           f"{pkg}: expected rejected/LEGS_UNSYNCHRONIZED, got "
           f"{row['status']}/{row['reject_reason']}")
    ck(s["ledger"] == [], "unsynchronized legs must never enter the ledger")


@test
def test_ingest_multiplier_mismatch_rejected():
    """audit #4: trade value multiplier != 100 -> MULTIPLIER_MISMATCH"""
    root = new_root("mult")
    fp = rho_write(root, rho_fresh(), "cap.json")
    pkgs = col.emit_packages(SESSION, col.load_reference_spots(), make_signals(SESSION))
    pkgs[0]["legs"][0]["multiplier"] = 50        # SPXW call carries x50
    s = run_ingest_v(SESSION, rho_provider(fp, use_sidecar=False), root / "store",
                     packages=pkgs)
    row = decision_for(s, "094000", "spxw_atm")
    ck(row["status"] == "rejected" and row["reject_reason"] == "MULTIPLIER_MISMATCH",
       f"expected rejected/MULTIPLIER_MISMATCH, got {row['status']}/{row['reject_reason']}")
    ck(decision_for(s, "094000", "spy_put_vertical")["status"] == "entered",
       "the x100 arm must be unaffected")
    ck(s["ledger"] == [], "a wrong multiplier must never enter the ledger")


@test
def test_ingest_type_mismatch_rejected():
    """audit #4: right != the expected C/P -> TYPE_MISMATCH"""
    root = new_root("type")
    fp = rho_write(root, rho_fresh(), "cap.json")
    pkgs = col.emit_packages(SESSION, col.load_reference_spots(), make_signals(SESSION))
    pkgs[1]["legs"][0]["right"] = "C"            # SPY long leg claims a CALL
    s = run_ingest_v(SESSION, rho_provider(fp, use_sidecar=False), root / "store",
                     packages=pkgs)
    row = decision_for(s, "094000", "spy_put_vertical")
    ck(row["status"] == "rejected" and row["reject_reason"] == "TYPE_MISMATCH",
       f"expected rejected/TYPE_MISMATCH, got {row['status']}/{row['reject_reason']}")
    ck(decision_for(s, "094000", "spxw_atm")["status"] == "entered",
       "the correct C/P arm must be unaffected")
    ck(s["ledger"] == [], "a wrong option type must never enter the ledger")


@test
def test_ingest_validation_checklist_codes():
    """audit #4: one checklist, one reject code per rule (unit level)"""
    cid = "SPXW  261217C07300000"
    pkg = {"package_id": "spxw_atm", "signal_name": "correlation",
           "legs": [{"contract_id": cid, "root": "SPXW", "expiry": "2026-12-17",
                     "strike": 7300.0, "right": "C", "multiplier": 100,
                     "role": "buy", "package": "spxw_atm"}],
           "selection_error": None}

    def rec(**kw):
        base = {"contract_id": cid, "expiry": "2026-12-17", "right": "C",
                "multiplier": 100, "bid": 4.1, "ask": 4.4, "present": True,
                "quote_age_seconds": 0.5, "reject_reason": None,
                "utc_exchange_ts": "2026-12-17T14:39:59.500Z",
                "utc_receipt_ts": "2026-12-17T14:40:00.000Z"}
        base.update(kw)
        return base

    ok_meta = {"status": "ok", "within_30s": True}

    def chk(records, meta=None, package=None, day=SESSION, ids=None, wk="094000"):
        return col.validate_ingest_package(
            package or pkg, records, meta or ok_meta, day,
            window_key=wk, entry_contract_ids=ids)

    ck(chk([rec()]) is None, "a clean package passes the checklist")
    ck(chk([rec(quote_age_seconds=5.0, reject_reason="STALE_QUOTE")]) == "STALE_QUOTE",
       "QUOTE_AGE (age > 2 s) -> STALE_QUOTE")
    ck(chk([rec()], meta={"status": "window_missed", "within_30s": False})
       == "WINDOW_MISSED", "receipt outside the window -> WINDOW_MISSED")
    ck(chk([rec(present=False, bid=None, ask=None)]) == "MISSING_LEG",
       "one leg missing -> MISSING_LEG")
    ck(chk([rec(bid=5.0, ask=4.0)]) == "CROSSED_MARKET", "bid >= ask -> CROSSED_MARKET")
    ck(chk([rec(expiry="2026-12-18")]) == "EXPIRY_MISMATCH",
       "expiry != session date -> EXPIRY_MISMATCH")
    ck(chk([rec(right="P")]) == "TYPE_MISMATCH", "wrong C/P -> TYPE_MISMATCH")
    ck(chk([rec(multiplier=50)]) == "MULTIPLIER_MISMATCH",
       "multiplier != 100 -> MULTIPLIER_MISMATCH")
    ck(chk([rec()], day=date(2026, 12, 19)) == "SESSION_MISMATCH",
       "non-session date -> SESSION_MISMATCH")
    ck(chk([rec()], day=date(2026, 12, 18)) == "SESSION_MISMATCH",
       "receipt on another session day -> SESSION_MISMATCH")
    ck(chk([rec()], wk="155000", ids=["SPXW  261218C07300000"])
       == "EXIT_CONTRACT_MISMATCH", "exit contracts != entry contracts")
    # legs from different receipt instants
    cid2 = "SPXW  261217P07300000"
    pkg2 = json.loads(json.dumps(pkg))
    pkg2["legs"].append({"contract_id": cid2, "root": "SPXW", "expiry": "2026-12-17",
                         "strike": 7300.0, "right": "P", "multiplier": 100,
                         "role": "buy", "package": "spxw_atm"})
    ck(chk([rec(), rec(contract_id=cid2, right="P",
                       utc_receipt_ts="2026-12-17T14:40:01.000Z")],
           package=pkg2) == "LEGS_UNSYNCHRONIZED",
       "legs from different receipt times -> LEGS_UNSYNCHRONIZED")
    ck(chk([rec(), rec(contract_id=cid2, right="P")], package=pkg2) is None,
       "legs from ONE receipt instant pass")


@test
def test_exit_uses_entry_contract_ids():
    """the 15:50 exit must quote EXACTLY the entry contracts (audit #4)"""
    # fixture path
    root = new_root("exit_ids")
    s = run(SESSION, prov.FixtureProvider(), root)
    for pkg in ("spxw_atm", "spy_put_vertical"):
        entry = decision_for(s, "094000", pkg)
        exit_row = decision_for(s, "155000", pkg)
        ck(entry["contract_ids"] and entry["contract_ids"] == exit_row["contract_ids"],
           f"{pkg}: exit contract ids {exit_row['contract_ids']} != entry "
           f"{entry['contract_ids']}")
        ck(exit_row["status"] == "closed", f"{pkg}: exit must close, got {exit_row}")
    ck({r["contract_id"] for r in raw_records(s, "094000")} ==
       {r["contract_id"] for r in raw_records(s, "155000")},
       "entry and exit raw snapshots must hold the same contracts")
    # file-ingest path (fresh entry + fresh exit)
    root2 = new_root("exit_ids_rho")
    entry_fp = rho_write(root2, rho_fresh(), "entry_0940.json")
    exit_fp = rho_write(root2, rho_fresh(RHO_EXIT_UPDATED), "exit_1550.json")
    rid = "exitids0001"
    s1 = run_ingest_v(SESSION, rho_provider(entry_fp, use_sidecar=False),
                      root2 / "store", windows=("094000",), run_id=rid)
    s2 = run_ingest_v(SESSION, rho_provider(exit_fp, use_sidecar=False),
                      root2 / "store", windows=("155000",), run_id=rid)
    for pkg in ("spxw_atm", "spy_put_vertical"):
        e = decision_for(s1, "094000", pkg)
        x = decision_for(s2, "155000", pkg)
        ck(e["contract_ids"] == x["contract_ids"],
           f"{pkg}: ingest exit must reuse the entry contract ids")
        ck(x["status"] == "closed", f"{pkg}: ingest exit must close, got {x}")
    ck({r["contract_id"] for r in raw_records(s1, "094000")} ==
       {r["contract_id"] for r in raw_records(s2, "155000")},
       "ingest entry/exit raw snapshots must hold the same contracts")
    # a divergent exit package -> EXIT_CONTRACT_MISMATCH (+ frozen loss rule)
    entry_row = {
        "status": "entered", "signal_state": "HIGH",
        "contract_ids": [cid := "SPXW  261217C07300000"],
        "entry_debit_per_share": 8.7,
        "entry_records": [{"contract_id": cid, "multiplier": 100,
                           "bid": 4.1, "ask": 4.4}],
    }
    exit_pkg = {"package_id": "spxw_atm", "signal_name": "correlation",
                "selection_error": None,
                "legs": [
                    {"contract_id": cid, "root": "SPXW", "expiry": "2026-12-17",
                     "strike": 7300.0, "right": "C", "multiplier": 100,
                     "role": "buy", "package": "spxw_atm"},
                    {"contract_id": "SPXW  261217P07300000", "root": "SPXW",
                     "expiry": "2026-12-17", "strike": 7300.0, "right": "P",
                     "multiplier": 100, "role": "buy", "package": "spxw_atm"}]}

    def erec(c, right):
        return {"contract_id": c, "expiry": "2026-12-17", "right": right,
                "multiplier": 100, "bid": 4.1, "ask": 4.4, "present": True,
                "quote_age_seconds": 0.5, "reject_reason": None, "role": "buy",
                "utc_exchange_ts": "2026-12-17T20:49:59.500Z",
                "utc_receipt_ts": "2026-12-17T20:50:00.000Z"}

    dec, led = col.decide_exit(exit_pkg, entry_row,
                               [erec(cid, "C"), erec("SPXW  261217P07300000", "P")],
                               {"status": "ok", "within_30s": True}, "rTEST",
                               SESSION, "test_vendor", {}, due=True, ingest=True)
    ck(dec["status"] == "exit_pending",
       f"a divergent exit must not close, got {dec['status']}")
    ck(dec["reject_reason"] == "EXIT_INVALID:EXIT_CONTRACT_MISMATCH",
       f"expected EXIT_INVALID:EXIT_CONTRACT_MISMATCH, got {dec['reject_reason']}")
    ck(led is not None and led["status"] == "pending_review"
       and led["flag"] == "pending_review",
       "the frozen missing-exit rule keeps it pending_review")
    ck(led["gross_pnl_usd"] == round(-8.7 * 100, 6),
       f"FULL DEBIT LOSS expected {-8.7 * 100}, got {led['gross_pnl_usd']}")
    ck(led["exit_reason"] == "EXIT_INVALID:EXIT_CONTRACT_MISMATCH",
       f"exit reason recorded, got {led['exit_reason']}")


# ---------------------------------------------------------------------------
# mcp_direct - deterministic read-only MCP JSON-RPC collector (offline tests)
# ---------------------------------------------------------------------------
import io as _io
import re as _re
import time as _time

import mcp_direct as md                        # noqa: E402

FAKE_TOKEN = "FAKE_rh_token_value_0123456789"
FAKE_REFRESH = "FAKE_rh_refresh_value_0123456789"
CHAINS_PAYLOAD = {"data": {"chains": [
    {"id": "chain-1", "symbol": "SPXW", "settle_on_open": False},
    {"id": "chain-2", "symbol": "SPX", "settle_on_open": False}]},
    "guide": "offline fake"}


class _FakeMCP(md.MCPClient):
    """MCPClient whose HTTP layer is a canned answer queue.

    The real protocol code (initialize / notifications/initialized /
    tools/call, allowlist, payload parsing) runs unchanged and every
    JSON-RPC message it builds is recorded in ``payloads`` - no network is
    ever touched, so unit tests stay offline.
    """

    def __init__(self, url="https://mcp.example.test/mcp/trading",
                 token=FAKE_TOKEN, answers=None, error_at=None,
                 connect_error=None, extra_headers=None, timer=None):
        super().__init__(url, token, extra_headers=extra_headers, timer=timer)
        self.answers = list(answers or [])
        self.error_at = error_at              # (http_call_no, exception) to raise
        self.connect_error = connect_error
        self.payloads: list = []
        self.http_calls = 0

    def connect(self):
        if self.connect_error is not None:
            raise self.connect_error

    def _http_post(self, payload):
        self.http_calls += 1
        self.payloads.append(payload)
        if self.error_at is not None and self.http_calls == self.error_at[0]:
            raise self.error_at[1]
        if not self.answers:
            raise AssertionError(
                f"unexpected JSON-RPC message #{self.http_calls}: "
                f"{payload.get('method')}")
        return self.answers.pop(0), "application/json"


def _init_answers():
    """initialize response + empty-body ack for notifications/initialized."""
    return [{"jsonrpc": "2.0", "id": 1,
             "result": {"protocolVersion": "2025-06-18", "capabilities": {},
                        "serverInfo": {"name": "fake-mcp", "version": "0"}}},
            None]


def _tool(text, rid=2):
    return {"jsonrpc": "2.0", "id": rid,
            "result": {"content": [{"type": "text", "text": text}]}}


def _fake_env(tmp, expires_in=3600):
    """Fake Hermes config + OAuth token store under tmp -> (env, token)."""
    cfg = Path(tmp) / "config.yaml"
    cfg.write_text("mcp_servers:\n"
                   "  robinhood-trading:\n"
                   "    url: https://mcp.example.test/mcp/trading\n"
                   "    auth: oauth\n"
                   "  other-server:\n"
                   "    url: https://other.example.test/mcp\n",
                   encoding="utf-8")
    tok_dir = Path(tmp) / "mcp-tokens"
    tok_dir.mkdir(parents=True, exist_ok=True)
    (tok_dir / "robinhood-trading.json").write_text(json.dumps({
        "access_token": FAKE_TOKEN, "token_type": "Bearer",
        "refresh_token": FAKE_REFRESH,
        "expires_at": _time.time() + expires_in,
    }), encoding="utf-8")
    return {"HERMES_CONFIG": str(cfg), "HERMES_HOME": str(Path(tmp))}, FAKE_TOKEN


def _run_main(argv, answers, env, error_at=None, connect_error=None):
    """Run mcp_direct.main offline -> (rc, stdout, stderr, client)."""
    made = {}

    def factory(url, token, extra_headers=None, timer=None):
        client = _FakeMCP(url, token, answers=answers, error_at=error_at,
                          connect_error=connect_error,
                          extra_headers=extra_headers, timer=timer)
        made["client"] = client
        return client

    out, err = _io.StringIO(), _io.StringIO()
    rc = md.main(list(argv), client_factory=factory, env=dict(env),
                 stdout=out, stderr=err)
    return rc, out.getvalue(), err.getvalue(), made.get("client")


def _write_emit(tmp, tool="mcp__robinhood_trading__get_option_instruments"):
    """Synthetic --emit-contracts document with two SPXW contracts."""
    emit = {"format": "local_ai_emit_contracts_v1", "signal_date": "2026-12-22",
            "window": "09:40:00", "window_key": "094000",
            "contracts": [
                {"package_id": "spxw_atm", "role": "buy", "chain_symbol": "SPXW",
                 "contract_id": "SPXW  261222C07300000", "expiry": "2026-12-22",
                 "strike": 7300.0, "right": "C", "multiplier": 100,
                 "settlement": "PM", "instrument_id": None,
                 "resolve": {"tool": tool,
                             "args": {"chain_symbol": "SPXW",
                                      "expiration_dates": "2026-12-22",
                                      "strike_price": "7300.0000",
                                      "type": "call"}}},
                {"package_id": "spxw_atm", "role": "sell", "chain_symbol": "SPXW",
                 "contract_id": "SPXW  261222P07300000", "expiry": "2026-12-22",
                 "strike": 7300.0, "right": "P", "multiplier": 100,
                 "settlement": "PM", "instrument_id": None,
                 "resolve": {"tool": tool,
                             "args": {"chain_symbol": "SPXW",
                                      "expiration_dates": "2026-12-22",
                                      "strike_price": "7300.0000",
                                      "type": "put"}}}]}
    path = Path(tmp) / "emit.json"
    path.write_text(json.dumps(emit, indent=2), encoding="utf-8")
    return path, emit


@test
def test_mcp_direct_allowlist_refuses_non_read_tools():
    """mcp_direct: only the 5 read tools may be called, refused before any I/O"""
    ck(md.ALLOWED_TOOLS == ("get_option_chains", "get_option_instruments",
                            "get_option_quotes", "get_index_quotes",
                            "get_equity_quotes"),
       f"allowlist changed: {md.ALLOWED_TOOLS}")
    for bad in ("place_equity_order", "cancel_option_order", "get_option_orders",
                "mcp__robinhood_trading__place_option_order",
                "mcp__robinhood_trading__cancel_equity_order"):
        client = _FakeMCP(answers=[])
        try:
            client.call_tool(bad, {"symbol": "SPY"})
        except md.ToolRefused:
            pass
        else:
            raise AssertionError(f"{bad!r} was NOT refused")
        ck(client.http_calls == 0,
           f"{bad!r}: refusal must happen before any HTTP I/O")
    ck(md.exit_code_for(md.ToolRefused("x")) == md.EXIT_MCP,
       "ToolRefused must map to exit 3")
    # ...and through the CLI: a non-allowlisted resolve tool fails with 3
    with tempfile.TemporaryDirectory() as tmp:
        env, _ = _fake_env(tmp)
        emit, _ = _write_emit(
            tmp, tool="mcp__robinhood_trading__place_option_order")
        rc, _o, err, client = _run_main(["--resolve", "--emit", str(emit)],
                                        _init_answers(), env)
        ck(rc == md.EXIT_MCP, f"expected exit 3, got {rc}: {err}")
        ck("TOOL_REFUSED" in err, f"missing TOOL_REFUSED in: {err}")
        ck("place_option_order" in err, f"refused tool name missing: {err}")
        ck(not any(p.get("method") == "tools/call" for p in client.payloads),
           "no tools/call may be issued for a refused tool")


@test
def test_mcp_direct_config_parse_and_secret_never_printed():
    """mcp_direct: fake config parsed; token value never reaches any output"""
    with tempfile.TemporaryDirectory() as tmp:
        env, token = _fake_env(tmp)
        answers = _init_answers() + [_tool(json.dumps(CHAINS_PAYLOAD))]
        rc, out, err, client = _run_main(["--smoke"], answers, env)
        ck(rc == md.EXIT_OK, f"smoke failed rc={rc}: {err}")
        ck(token not in out, "token leaked into stdout")
        ck(token not in err, "token leaked into stderr")
        ck(FAKE_REFRESH not in out and FAKE_REFRESH not in err,
           "refresh_token leaked into output")
        ck("token_key=access_token" in err, f"token key name missing: {err}")
        ck(_re.search(r"token_len=\d+", err) is not None,
           f"token length missing: {err}")
        ck("keys=['auth', 'url']" in err, f"config key names missing: {err}")
        ck("mcp.example.test" in err and "auth=oauth" in err,
           f"config summary missing: {err}")
        # --smoke prints EXACTLY one stdout line: the documented object
        lines = [ln for ln in out.splitlines() if ln.strip()]
        ck(len(lines) == 1, f"smoke stdout must be one line, got {lines!r}")
        payload = json.loads(lines[0])
        ck(set(payload) == {"ok", "n_chains", "symbols", "session_id_present"},
           f"smoke keys: {sorted(payload)}")
        ck(payload["ok"] is True and payload["n_chains"] == 2
           and payload["symbols"] == ["SPX", "SPXW"]
           and payload["session_id_present"] is False,
           f"smoke payload: {payload}")
        # phase timings went to stderr, not stdout
        ck("[mcp_direct] phase=connect" in err
           and "[mcp_direct] phase=initialize" in err
           and "phase=tools_call:get_option_chains" in err
           and "phase=total" in err,
           f"phase timings missing from stderr: {err}")


@test
def test_mcp_direct_config_and_auth_errors_exit_2():
    """mcp_direct: missing server key / expired token -> exit 2, names only"""
    # (a) config without mcp_servers.robinhood-trading
    with tempfile.TemporaryDirectory() as tmp:
        cfg = Path(tmp) / "config.yaml"
        cfg.write_text("mcp_servers:\n  other-server:\n"
                       "    url: https://other.example.test/mcp\n",
                       encoding="utf-8")
        env = {"HERMES_CONFIG": str(cfg), "HERMES_HOME": str(Path(tmp))}
        rc, _o, err, client = _run_main(["--smoke"], [], env)
        ck(rc == md.EXIT_CONFIG, f"expected exit 2, got {rc}: {err}")
        ck("CONFIG_ERROR" in err and "mcp_servers.robinhood-trading" in err,
           f"missing key name in: {err}")
        ck(client is None, "client must not be built on a config error")
    # (b) expired OAuth token
    with tempfile.TemporaryDirectory() as tmp:
        env, token = _fake_env(tmp, expires_in=-60)
        rc, _o, err, client = _run_main(["--smoke"], _init_answers(), env)
        ck(rc == md.EXIT_CONFIG, f"expected exit 2, got {rc}: {err}")
        ck("AUTH_ERROR" in err and "expires_at" in err,
           f"missing error class/key name in: {err}")
        ck(token not in err, "expired-token error leaked the token")
        ck(client is None, "client must not be built on an auth error")
    # (c) HTTP 401 from the endpoint (message crafted with the token in it)
    with tempfile.TemporaryDirectory() as tmp:
        env, token = _fake_env(tmp)
        err401 = md.AuthError("HTTP 401 from endpoint: Bearer " + token)
        rc, _o, err, _c = _run_main(["--smoke"], [], env, error_at=(1, err401))
        ck(rc == md.EXIT_CONFIG, f"expected exit 2, got {rc}: {err}")
        ck("AUTH_ERROR" in err, f"missing AUTH_ERROR in: {err}")
        ck(token not in err, "401 error leaked the token")
        ck("REDACTED" in err, f"redaction marker missing in: {err}")


@test
def test_mcp_direct_jsonrpc_message_shapes():
    """mcp_direct: initialize / notifications/initialized / tools/call shapes"""
    with tempfile.TemporaryDirectory() as tmp:
        env, _ = _fake_env(tmp)
        answers = _init_answers() + [_tool(json.dumps(CHAINS_PAYLOAD))]
        rc, _o, err, client = _run_main(["--smoke"], answers, env)
        ck(rc == md.EXIT_OK, f"smoke failed rc={rc}: {err}")
        msgs = client.payloads
        ck([m.get("method") for m in msgs]
           == ["initialize", "notifications/initialized", "tools/call"],
           f"message sequence: {[m.get('method') for m in msgs]}")
        init = msgs[0]
        ck(init.get("jsonrpc") == "2.0", "initialize jsonrpc version")
        ck(isinstance(init.get("id"), int), "initialize id must be an int")
        params = init.get("params", {})
        ck(params.get("protocolVersion") == md.PROTOCOL_VERSION,
           f"protocolVersion: {params.get('protocolVersion')}")
        ck(params.get("capabilities") == {}, "capabilities must be {}")
        info = params.get("clientInfo", {})
        ck(isinstance(info.get("name"), str) and info["name"]
           and isinstance(info.get("version"), str) and info["version"],
           f"clientInfo: {info}")
        note = msgs[1]
        ck(note.get("method") == "notifications/initialized"
           and "id" not in note and note.get("jsonrpc") == "2.0",
           f"notification shape: {note}")
        call = msgs[2]
        ck(call.get("jsonrpc") == "2.0" and isinstance(call.get("id"), int)
           and call["id"] != init["id"], "tools/call id must be a fresh int")
        ck(call.get("params") == {"name": "get_option_chains",
                                  "arguments": {"underlying_symbol": "SPX"}},
           f"tools/call params: {call.get('params')}")
        # resolve forwards each entry's resolve.args verbatim
        emit, emit_doc = _write_emit(tmp)
        inst = {"data": {"instruments": [{"id": "uuid-1",
                                          "chain_symbol": "SPXW",
                                          "expiration_date": "2026-12-22",
                                          "strike_price": "7300.0000",
                                          "type": "call"}]}}
        answers2 = _init_answers() + [_tool(json.dumps(inst)),
                                      _tool(json.dumps(inst))]
        rc2, _o2, err2, client2 = _run_main(["--resolve", "--emit", str(emit)],
                                            answers2, env)
        ck(rc2 == md.EXIT_OK, f"resolve failed rc={rc2}: {err2}")
        tcalls = [m for m in client2.payloads if m.get("method") == "tools/call"]
        ck(len(tcalls) == 2, f"expected 2 tools/call, got {len(tcalls)}")
        for entry, msg in zip(emit_doc["contracts"], tcalls):
            ck(msg["params"]["name"] == "get_option_instruments",
               f"tool name: {msg['params']['name']}")
            ck(msg["params"]["arguments"] == entry["resolve"]["args"],
               "resolve.args must be forwarded verbatim")


@test
def test_mcp_direct_map_response_schema_matches_ingest():
    """mcp_direct: written map/response files satisfy collector --ingest"""
    fixture_map = json.loads(
        (HERE / "fixtures" / "mcp_quotes_sample.map.json").read_text(encoding="utf-8"))
    fixture_text = (HERE / "fixtures" / "mcp_quotes_sample.json").read_text(
        encoding="utf-8")
    with tempfile.TemporaryDirectory() as tmp:
        env, _ = _fake_env(tmp)
        # --resolve over the four fixture contract ids
        emit = {"format": "local_ai_emit_contracts_v1",
                "window_key": "094000",
                "contracts": [
                    {"package_id": "p", "role": "buy", "chain_symbol": cid.split()[0],
                     "contract_id": cid, "expiry": "2026-12-17", "strike": 7300.0,
                     "right": cid[16], "multiplier": 100, "settlement": "PM",
                     "instrument_id": None,
                     "resolve": {"tool": "mcp__robinhood_trading__get_option_instruments",
                                 "args": {"chain_symbol": cid.split()[0],
                                          "expiration_dates": "2026-12-17",
                                          "strike_price": "7300.0000",
                                          "type": "call"}}}
                    for cid in fixture_map["instrument_map"]]}
        emit_path = Path(tmp) / "emit.json"
        emit_path.write_text(json.dumps(emit), encoding="utf-8")
        answers = _init_answers() + [
            _tool(json.dumps({"data": {"instruments": [
                {"id": iid, "chain_symbol": cid.split()[0],
                 "expiration_date": "2026-12-17", "strike_price": "7300.0000",
                 "type": "call"}]}}))
            for cid, iid in fixture_map["instrument_map"].items()]
        rc, _o, err, _c = _run_main(["--resolve", "--emit", str(emit_path)],
                                    answers, env)
        ck(rc == md.EXIT_OK, f"resolve failed rc={rc}: {err}")
        map_path = Path(tmp) / "emit.map.json"     # default: <emit stem>.map.json
        ck(map_path.exists(), "default resolve map path is <emit>.map.json")
        doc = json.loads(map_path.read_text(encoding="utf-8"))
        ck(set(doc) == {"instrument_map", "receipt_utc"},
           f"map schema must be exactly instrument_map+receipt_utc: {sorted(doc)}")
        ck(doc["instrument_map"] == fixture_map["instrument_map"],
           f"instrument_map content: {doc['instrument_map']}")
        ck(_re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z",
                         doc["receipt_utc"]) is not None,
           f"receipt_utc format: {doc['receipt_utc']}")
        # what collector.py --ingest does with the map file
        ck(prov.RobinhoodFileProvider._map_from(doc)
           == fixture_map["instrument_map"], "_map_from() rejects our map")
        rdt = prov.RobinhoodFileProvider._receipt_from(doc)
        ck(rdt is not None and rdt.tzinfo is not None,
           f"_receipt_from() rejects our receipt: {rdt}")
        # --quotes: raw response VERBATIM + <out>.map.json sidecar
        out_path = Path(tmp) / "quotes.json"
        answers2 = _init_answers() + [_tool(fixture_text)]
        rc, _o, err, _c = _run_main(
            ["--quotes", "--map", str(map_path), "--out", str(out_path)],
            answers2, env)
        ck(rc == md.EXIT_OK, f"quotes failed rc={rc}: {err}")
        ck(out_path.read_bytes() == fixture_text.encode("utf-8"),
           "response file must be the tool payload VERBATIM (byte identical)")
        sidecar = Path(str(out_path) + ".map.json")
        ck(sidecar.exists(), f"sidecar <out>.map.json missing: {sidecar}")
        sdoc = json.loads(sidecar.read_text(encoding="utf-8"))
        ck(set(sdoc) == {"instrument_map", "receipt_utc"},
           f"sidecar schema: {sorted(sdoc)}")
        ck(sdoc["instrument_map"] == fixture_map["instrument_map"],
           "sidecar instrument_map must be the --map input")
        ck(sidecar.stat().st_mtime >= out_path.stat().st_mtime,
           "receipt_utc (sidecar) must be captured after the response write")
        rdt2 = prov.RobinhoodFileProvider._receipt_from(sdoc)
        ck(rdt2 is not None and rdt2.tzinfo is not None,
           f"sidecar receipt rejected: {rdt2}")
        # ...and the provider --ingest constructs accepts both files
        provider = prov.RobinhoodFileProvider(out_path)   # auto-discovers sidecar
        ck(provider.instrument_map == fixture_map["instrument_map"],
           f"provider map: {provider.instrument_map}")
        ck(provider.map_file == sidecar,
           f"provider discovered {provider.map_file}, wanted {sidecar}")
        ck(len(prov.RobinhoodFileProvider._extract_results(
            json.loads(fixture_text))) == 4, "provider rejects our response file")


@test
def test_mcp_direct_error_code_mapping():
    """mcp_direct: documented exit codes 0/2/3/4 for every failure class"""
    ck(md.exit_code_for(md.ConfigError("x")) == md.EXIT_CONFIG, "ConfigError->2")
    ck(md.exit_code_for(md.AuthError("x")) == md.EXIT_CONFIG, "AuthError->2")
    ck(md.exit_code_for(md.MCPError("x")) == md.EXIT_MCP, "MCPError->3")
    ck(md.exit_code_for(md.ToolRefused("x")) == md.EXIT_MCP, "ToolRefused->3")
    ck(md.exit_code_for(md.InvalidResult("x")) == md.EXIT_INVALID,
       "InvalidResult->4")
    ck(md.exit_code_for(RuntimeError("x")) == 1, "unexpected->1")
    with tempfile.TemporaryDirectory() as tmp:
        env, token = _fake_env(tmp)
        # 3: JSON-RPC error on tools/call
        answers = _init_answers() + [
            {"jsonrpc": "2.0", "id": 2,
             "error": {"code": -32601, "message": "Method not found"}}]
        rc, _o, err, _c = _run_main(["--smoke"], answers, env)
        ck(rc == md.EXIT_MCP, f"JSON-RPC error -> expected 3, got {rc}: {err}")
        ck("MCP_ERROR" in err and "-32601" in err, f"error detail missing: {err}")
        # 3: transport failure while connecting
        rc, _o, err, _c = _run_main(["--smoke"], [], env,
                                    connect_error=md.MCPError("connect failed"))
        ck(rc == md.EXIT_MCP, f"connect failure -> expected 3, got {rc}: {err}")
        # 4: empty result (valid JSON-RPC, zero chains)
        answers = _init_answers() + [_tool(json.dumps({"data": {"chains": []}}))]
        rc, _o, err, _c = _run_main(["--smoke"], answers, env)
        ck(rc == md.EXIT_INVALID, f"empty result -> expected 4, got {rc}: {err}")
        ck("INVALID_RESULT" in err, f"error class missing: {err}")
        # 4: malformed payload (not JSON)
        answers = _init_answers() + [_tool("<html>gateway error</html>")]
        rc, _o, err, _c = _run_main(["--smoke"], answers, env)
        ck(rc == md.EXIT_INVALID, f"bad payload -> expected 4, got {rc}: {err}")
        # 2: HTTP 401 carrying the token in its text -> redacted
        answers = []
        err401 = md.AuthError("HTTP 401 Unauthorized: Bearer " + token)
        rc, _o, err, _c = _run_main(["--smoke"], answers, env,
                                    error_at=(1, err401))
        ck(rc == md.EXIT_CONFIG, f"HTTP 401 -> expected 2, got {rc}: {err}")
        ck(token not in err, "token leaked through an auth error")
        # 0: happy path
        answers = _init_answers() + [_tool(json.dumps(CHAINS_PAYLOAD))]
        rc, out, _err, _c = _run_main(["--smoke"], answers, env)
        ck(rc == md.EXIT_OK, f"happy path -> expected 0, got {rc}")
        ck(json.loads(out.strip())["ok"] is True, "smoke ok flag")


# ---------------------------------------------------------------------------
# capture_session - one-command deterministic wrapper (offline tests)
# ---------------------------------------------------------------------------
import capture_session as cs                        # noqa: E402

# canned provider payloads for mcp_direct --spot (shapes captured from the
# real robinhood-trading server; nothing here touches the network)
SPOT_INDEX_PAYLOAD = {
    "data": {"quotes": [{
        "instrument_id": "432fbbb8-b82c-454a-852d-eb85382c7066",
        "symbol": "SPX", "value": "7301.33", "state": "",
        "venue_timestamp": "2026-12-22T14:40:00.03278-05:00",
        "updated_at": "2026-12-22T14:40:05.954914961-05:00"}]},
    "guide": "offline fake"}
SPOT_EQUITY_PAYLOAD = {
    "data": {"results": [{
        "symbol": "SPY",
        "quote": {"symbol": "SPY",
                  "last_trade_price": "727.320000",
                  "venue_last_trade_time": "2026-12-22T19:39:50Z",
                  "bid_price": "728.400000",
                  "venue_bid_time": "2026-12-22T19:39:56Z",
                  "ask_price": "728.550000",
                  "venue_ask_time": "2026-12-22T19:39:57Z",
                  "state": "active"},
        "close": {"symbol": "SPY", "date": "2026-12-21", "price": "719.14"}}]},
    "guide": "offline fake"}


def _instruments_payload(strikes, next_cursor=None, chain="SPXW",
                         expiry="2026-12-22", include_strike=True):
    """get_option_instruments payload (vendor shape: data.instruments + data.next)."""
    data = {"instruments": [
        {"id": f"i-{chain}-{s}-{t}", "chain_symbol": chain,
         "expiration_date": expiry,
         "strike_price": (f"{float(s):.4f}" if include_strike else None),
         "type": t, "state": "active", "tradability": "tradable",
         "trade_value_multiplier": "100.0000"}
        for s in strikes for t in ("call", "put")]}
    if next_cursor:
        data["next"] = next_cursor
    return {"data": data}


@test
def test_mcp_direct_spot_uses_source_timestamps():
    """mcp_direct --spot: provider timestamps (never the local clock), exit 4 on a bad leg"""
    with tempfile.TemporaryDirectory() as tmp:
        env, _ = _fake_env(tmp)
        out_p = Path(tmp) / "spot.json"
        answers = _init_answers() + [_tool(json.dumps(SPOT_INDEX_PAYLOAD)),
                                     _tool(json.dumps(SPOT_EQUITY_PAYLOAD))]
        rc, out, err, client = _run_main(["--spot", "--out", str(out_p)],
                                         answers, env)
        ck(rc == md.EXIT_OK, f"--spot failed rc={rc}: {err}")
        tcalls = [p for p in client.payloads if p.get("method") == "tools/call"]
        ck([t["params"]["name"] for t in tcalls]
           == ["get_index_quotes", "get_equity_quotes"],
           f"the two quote tools must be called, got "
           f"{[t['params']['name'] for t in tcalls]}")
        ck(tcalls[0]["params"]["arguments"] == {"symbols": ["SPX"]},
           f"SPX index call args: {tcalls[0]['params']['arguments']}")
        ck(tcalls[1]["params"]["arguments"] == {"symbols": ["SPY"]},
           f"SPY equity call args: {tcalls[1]['params']['arguments']}")
        doc = json.loads(out_p.read_text(encoding="utf-8"))
        ck(set(doc) == {"SPX", "SPY"}, f"spot schema keys: {sorted(doc)}")
        ck(set(doc["SPX"]) == {"value", "ts_utc"}
           and set(doc["SPY"]) == {"value", "ts_utc"},
           f"each leg carries value+ts_utc only: {doc}")
        ck(isinstance(doc["SPX"]["value"], float) and doc["SPX"]["value"] == 7301.33,
           f"SPX value must be the index level as a float, got {doc['SPX']['value']!r}")
        ck(doc["SPY"]["value"] == 728.475,
           f"SPY value must be (bid+ask)/2 = 728.475, got {doc['SPY']['value']!r}")
        # ts_utc comes from the PROVIDER, verbatim - never the local clock
        ck(doc["SPX"]["ts_utc"] == "2026-12-22T14:40:05.954914961-05:00",
           f"SPX ts_utc must be the provider's updated_at, got {doc['SPX']['ts_utc']!r}")
        ck(doc["SPY"]["ts_utc"] == "2026-12-22T19:39:57Z",
           f"SPY ts_utc must be the provider's venue time, got {doc['SPY']['ts_utc']!r}")
        now = datetime.now(UTC)
        for leg in ("SPX", "SPY"):
            dt = md.parse_source_ts(doc[leg]["ts_utc"])
            ck(dt is not None, f"{leg} ts_utc must parse: {doc[leg]['ts_utc']!r}")
            ck(abs((now - dt).total_seconds()) > 60,
               f"{leg} ts_utc must not be the local clock ({doc[leg]['ts_utc']})")
        # phase timings on stderr, no local timestamp written into the file
        ck("phase=tools_call:get_index_quotes[SPX]" in err
           and "phase=tools_call:get_equity_quotes[SPY]" in err
           and "phase=total" in err,
           f"phase timings missing from stderr: {err}")
        ck(len([l for l in out.splitlines() if l.strip()]) == 1,
           f"--spot stdout must be one JSON line, got {out!r}")
        # refusals: a leg without a usable price or timestamp -> exit 4
        no_value = {"data": {"quotes": [
            {"symbol": "SPX", "venue_timestamp": "2026-12-22T14:40:00-05:00"}]}}
        rc2, _o2, err2, _c = _run_main(
            ["--spot", "--out", str(Path(tmp) / "s2.json")],
            _init_answers() + [_tool(json.dumps(no_value)),
                               _tool(json.dumps(SPOT_EQUITY_PAYLOAD))], env)
        ck(rc2 == md.EXIT_INVALID, f"missing SPX value -> expected 4, got {rc2}: {err2}")
        no_ts = {"data": {"quotes": [{"symbol": "SPX", "value": "7301.33"}]}}
        rc3, _o3, err3, _c = _run_main(
            ["--spot", "--out", str(Path(tmp) / "s3.json")],
            _init_answers() + [_tool(json.dumps(no_ts)),
                               _tool(json.dumps(SPOT_EQUITY_PAYLOAD))], env)
        ck(rc3 == md.EXIT_INVALID, f"missing SPX timestamp -> expected 4, got {rc3}: {err3}")
        no_bid = {"data": {"results": [{"symbol": "SPY", "quote": {
            "bid_price": "0.000000", "ask_price": "0.000000"}}]}}
        rc4, _o4, err4, _c = _run_main(
            ["--spot", "--out", str(Path(tmp) / "s4.json")],
            _init_answers() + [_tool(json.dumps(SPOT_INDEX_PAYLOAD)),
                               _tool(json.dumps(no_bid))], env)
        ck(rc4 == md.EXIT_INVALID, f"zero bid/ask -> expected 4, got {rc4}: {err4}")
        # --spot without --out is a usage error (exit 2), no client built
        rc5, _o5, err5, _c = _run_main(["--spot"], [], env)
        ck(rc5 == md.EXIT_CONFIG, f"--spot without --out -> expected 2, got {rc5}: {err5}")


@test
def test_mcp_direct_strikes_schema_and_paging():
    """mcp_direct --strikes: schema, ascending grids, cursor paging, exit 4 on an empty chain"""
    with tempfile.TemporaryDirectory() as tmp:
        env, _ = _fake_env(tmp)
        emit = {"format": "local_ai_emit_contracts_v1", "signal_date": "2026-12-22",
                "window": "09:40:00", "window_key": "094000",
                "contracts": [
                    {"package_id": "spxw_atm", "chain_symbol": "SPXW",
                     "expiry": "2026-12-22",
                     "contract_id": "SPXW  261222C07300000"},
                    {"package_id": "spxw_atm", "chain_symbol": "SPXW",
                     "expiry": "2026-12-22",
                     "contract_id": "SPXW  261222P07300000"},
                    {"package_id": "spy_put_vertical", "chain_symbol": "SPY",
                     "expiry": "2026-12-22",
                     "contract_id": "SPY   261222P00723000"}]}
        emit_p = Path(tmp) / "emit.json"
        emit_p.write_text(json.dumps(emit), encoding="utf-8")
        out_p = Path(tmp) / "strikes.json"
        answers = _init_answers() + [
            _tool(json.dumps(_instruments_payload([7300, 7295],
                                                  next_cursor="cD02NDc1LjAwMDA="))),
            _tool(json.dumps(_instruments_payload([7310]))),
            _tool(json.dumps(_instruments_payload([674, 684, 680], chain="SPY")))]
        rc, out, err, client = _run_main(
            ["--strikes", "--emit", str(emit_p), "--out", str(out_p)],
            answers, env)
        ck(rc == md.EXIT_OK, f"--strikes failed rc={rc}: {err}")
        doc = json.loads(out_p.read_text(encoding="utf-8"))
        ck(set(doc) == {"SPXW", "SPY"}, f"strikes schema keys: {sorted(doc)}")
        ck(doc["SPXW"] == [7295.0, 7300.0, 7310.0],
           f"SPXW grid must merge both pages, ascending: {doc['SPXW']}")
        ck(doc["SPY"] == [674.0, 680.0, 684.0],
           f"SPY grid must be sorted ascending: {doc['SPY']}")
        ck(all(isinstance(v, float) for vs in doc.values() for v in vs),
           "strikes must be JSON numbers, not strings")
        ck(all(vs == sorted(vs) for vs in doc.values()),
           "every grid must be sorted ascending")
        tcalls = [p for p in client.payloads if p.get("method") == "tools/call"]
        ck(len(tcalls) == 3, f"expected 3 chain-wide calls, got {len(tcalls)}")
        ck(tcalls[0]["params"]["arguments"]
           == {"chain_symbol": "SPXW", "expiration_dates": "2026-12-22"},
           f"page 1 args (chain+expiry only): {tcalls[0]['params']['arguments']}")
        ck(tcalls[1]["params"]["arguments"]
           == {"chain_symbol": "SPXW", "expiration_dates": "2026-12-22",
               "cursor": "cD02NDc1LjAwMDA="},
           f"page 2 must pass the next cursor back verbatim: "
           f"{tcalls[1]['params']['arguments']}")
        ck(tcalls[2]["params"]["arguments"]
           == {"chain_symbol": "SPY", "expiration_dates": "2026-12-22"},
           f"the second chain starts without a cursor: {tcalls[2]['params']['arguments']}")
        ck("phase=tools_call:get_option_instruments[SPXW:page1]" in err
           and "phase=tools_call:get_option_instruments[SPY:page1]" in err,
           f"per-page phase timings missing from stderr: {err}")
        lines = [l for l in out.splitlines() if l.strip()]
        ck(len(lines) == 1, f"--strikes stdout must be one JSON line, got {out!r}")
        ck(json.loads(lines[0])["chains"] == {"SPXW": 3, "SPY": 3},
           f"stdout summary chains: {json.loads(lines[0])}")
        # a chain that yields no strikes is refused (exit 4), never invented
        empty_p = Path(tmp) / "emit_empty.json"
        empty_p.write_text(json.dumps(
            dict(emit, contracts=[emit["contracts"][0], emit["contracts"][2]])),
            encoding="utf-8")
        answers2 = _init_answers() + [
            _tool(json.dumps(_instruments_payload([]))),
            _tool(json.dumps(_instruments_payload([674], chain="SPY")))]
        rc2, _o2, err2, _c = _run_main(
            ["--strikes", "--emit", str(empty_p), "--out",
             str(Path(tmp) / "s2.json")], answers2, env)
        ck(rc2 == md.EXIT_INVALID, f"empty chain -> expected 4, got {rc2}: {err2}")
        ck("no listed strikes for SPXW" in err2,
           f"refusal must name the chain: {err2}")
        ck(not (Path(tmp) / "s2.json").exists(),
           "a refused chain must not write a strikes file")
        # --strikes without --emit/--out is a usage error (exit 2)
        rc3, _o3, err3, _c = _run_main(["--strikes"], [], env)
        ck(rc3 == md.EXIT_CONFIG, f"--strikes alone -> expected 2, got {rc3}: {err3}")


@test
def test_mcp_direct_allowlist_is_exactly_five_tools():
    """mcp_direct: allowlist is EXACTLY 5 read tools; a 6th name is refused before I/O"""
    ck(md.ALLOWED_TOOLS == ("get_option_chains", "get_option_instruments",
                            "get_option_quotes", "get_index_quotes",
                            "get_equity_quotes"),
       f"expected exactly the 5 read tools, got {md.ALLOWED_TOOLS}")
    ck(len(md.ALLOWED_TOOLS) == 5,
       f"allowlist must hold exactly 5 tools, got {len(md.ALLOWED_TOOLS)}")
    for bad in ("get_accounts", "get_portfolio", "search",
                "mcp__robinhood_trading__get_account",
                "mcp__robinhood_trading__get_account_activity",
                "mcp__robinhood_trading__place_equity_order"):
        client = _FakeMCP(answers=[])
        try:
            client.call_tool(bad, {"symbol": "SPY"})
        except md.ToolRefused:
            pass
        else:
            raise AssertionError(f"a 6th tool {bad!r} was NOT refused")
        ck(client.http_calls == 0,
           f"{bad!r}: the refusal must happen before any HTTP I/O")
    ck(md.exit_code_for(md.ToolRefused("x")) == md.EXIT_MCP,
       "a refused tool must keep exiting 3")


# ---------------------------------------------------------------------------
# capture_session - the one command a no_agent cron runs (offline tests)
# ---------------------------------------------------------------------------
class _StepResult:
    """Minimal subprocess.CompletedProcess stand-in for the wrapper tests."""

    def __init__(self, returncode: int = 0, stdout: str = "", stderr: str = ""):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


FAKE_EMIT_DOC = {
    "format": "local_ai_emit_contracts_v1", "signal_date": "2026-12-22",
    "window": "09:40:00", "window_key": "094000",
    "signal_states": {"correlation": "unknown", "ratio": "unknown"},
    "contracts": [
        {"package_id": "spxw_atm", "chain_symbol": "SPXW", "expiry": "2026-12-22",
         "contract_id": "SPXW  261222C07300000", "strike": 7300.0, "right": "C"},
        {"package_id": "spxw_atm", "chain_symbol": "SPXW", "expiry": "2026-12-22",
         "contract_id": "SPXW  261222P07300000", "strike": 7300.0, "right": "P"},
        {"package_id": "spy_put_vertical", "chain_symbol": "SPY", "expiry": "2026-12-22",
         "contract_id": "SPY   261222P00723000", "strike": 723.0, "right": "P"},
        {"package_id": "spy_put_vertical", "chain_symbol": "SPY", "expiry": "2026-12-22",
         "contract_id": "SPY   261222P00712000", "strike": 712.0, "right": "P"}],
}

FAKE_INGEST_OUT = (
    "=== local_ai quote collector dry run | 2026-12-22 | "
    "provider=robinhood_mcp | mode=dry/virtual ===\n"
    "run_id=rTESTRUNID00  out_root=/tmp/fake\n"
    "signal #2 correlation: unknown  (not eligible: prior session incomplete)\n"
    "signal #3 ratio:      unknown  (not eligible: stale VIX/VIX3M)\n"
    "window 09:40:00 (094000): status=ok capture=ok attempts=1 disconnects=0 "
    "within_30s=True contracts=4 quoted=0 rejected=4 dup_packets=0\n"
    "decisions:\n"
    "  09:40:00 spxw_atm: signal=unknown status=rejected "
    "reason=SESSION_MISMATCH\n"
    "  09:40:00 spy_put_vertical: signal=unknown status=rejected "
    "reason=STALE_QUOTE\n"
    "ledger: empty (no package entered)\n"
    "files written:\n"
    "  raw      /tmp/fake/raw/rTESTRUNID00_094000.json\n"
    "  decisions /tmp/fake/derived/decisions.json\n"
)


def _wrapper_runner(calls, *, emit_doc=None, ingest_out=None, fail_on=None):
    """Offline runner: records every argv, answers the canned steps, never runs."""
    def runner(argv):
        argv = list(argv)
        calls.append(argv)
        if fail_on is not None and fail_on in argv:
            return _StepResult(returncode=5,
                               stderr=f"{fail_on} simulated failure")
        if "--emit-contracts" in argv:
            return _StepResult(stdout=json.dumps(emit_doc or FAKE_EMIT_DOC))
        if "--ingest" in argv:
            return _StepResult(stdout=ingest_out or FAKE_INGEST_OUT)
        return _StepResult()
    return runner


def _run_wrapper(argv, calls, captures_dir=None, **kw):
    """Run capture_session.main offline -> (rc, stdout, stderr)."""
    out, err = _io.StringIO(), _io.StringIO()
    cap = (Path(captures_dir) if captures_dir
           else Path(tempfile.gettempdir()) / "capture_session_test_captures")
    rc = cs.main(list(argv), runner=_wrapper_runner(calls, **kw),
                 prepare=lambda root, d: cap,
                 stdout=out, stderr=err)
    return rc, out.getvalue(), err.getvalue()


@test
def test_capture_session_holiday_prints_nothing_exits_zero():
    """wrapper: a holiday/weekend date prints NOTHING (stdout+stderr) and exits 0"""
    calls = []

    def runner(argv):
        calls.append(list(argv))
        raise AssertionError(f"no subprocess may run on a holiday: {argv}")

    with tempfile.TemporaryDirectory() as tmp:
        for d in ("2026-12-25", "2026-12-20"):   # Christmas (holiday) + Sunday
            out, err = _io.StringIO(), _io.StringIO()
            rc = cs.main(["--date", d, "--window", "094000",
                          "--dry-out", str(Path(tmp) / "dry")],
                         runner=runner, stdout=out, stderr=err)
            ck(rc == 0, f"{d}: holiday must exit 0, got {rc}")
            ck(out.getvalue() == "",
               f"{d}: holiday stdout must be empty, got {out.getvalue()!r}")
            ck(err.getvalue() == "",
               f"{d}: holiday stderr must be empty, got {err.getvalue()!r}")
    ck(calls == [],
       f"the holiday gate must run before any step, got {len(calls)} call(s)")


@test
def test_capture_session_allow_real_root_only_for_real_root():
    """wrapper: --allow-real-root appears ONLY when the root IS data/local_ai_quotes"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        captures = str(tmp_p / "captures")
        # (a) the REAL root -> the flag must be passed
        calls_a = []
        rc, out_a, err_a = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--out", str(col.DEFAULT_OUT_ROOT)], calls_a,
            captures_dir=captures)
        ck(rc == 0, f"real-root run must succeed, got {rc}: {err_a}")
        ing_a = [a for a in calls_a if "--ingest" in a]
        ck(len(ing_a) == 1, f"exactly one ingest step expected, got {len(ing_a)}")
        ck("--allow-real-root" in ing_a[0],
           f"the real root must pass --allow-real-root: {ing_a[0]}")
        ck(str(col.DEFAULT_OUT_ROOT) in ing_a[0],
           f"ingest must target the real root: {ing_a[0]}")
        lines_a = out_a.splitlines()
        ck(len(lines_a) == 3,
           f"success must print EXACTLY 3 lines, got {len(lines_a)}: {lines_a}")
        ck(lines_a[0].startswith("signals: correlation="), f"line 1: {lines_a[0]}")
        ck(lines_a[1].startswith("window 09:40:00 (094000): "), f"line 2: {lines_a[1]}")
        ck(lines_a[2].startswith("decisions: "), f"line 3: {lines_a[2]}")
        ck("SESSION_MISMATCH" in lines_a[2] and "STALE_QUOTE" in lines_a[2],
           f"decision reasons must be shown, got {lines_a[2]}")
        ck("unknown" in lines_a[0], f"signal states must be shown: {lines_a[0]}")
        ck("within_30s=True contracts=4 quoted=0 rejected=4" in lines_a[1],
           f"window summary must be shown: {lines_a[1]}")
        ck("phase=strikes" in err_a and "phase=spot" in err_a
           and "phase=emit" in err_a and "phase=resolve" in err_a
           and "phase=quotes" in err_a and "phase=ingest" in err_a
           and "phase=total" in err_a,
           f"per-phase wall-clock timings missing from stderr: {err_a}")
        # (b) --dry-out -> never the flag
        calls_b = []
        rc, _o, err_b = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--dry-out", str(tmp_p / "timing_trial2")], calls_b,
            captures_dir=captures)
        ck(rc == 0, f"dry run must succeed, got {rc}: {err_b}")
        ck(all("--allow-real-root" not in a for a in calls_b),
           f"--dry-out must never pass --allow-real-root: {calls_b}")
        ck(any("--ingest" in a and str(tmp_p / "timing_trial2") in a
               for a in calls_b),
           f"ingest must target the dry root: {calls_b}")
        # (c) --out pointing somewhere else -> never the flag
        calls_c = []
        rc, _o, err_c = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--out", str(tmp_p / "other_root")], calls_c,
            captures_dir=captures)
        ck(rc == 0, f"alternate root run must succeed, got {rc}: {err_c}")
        ck(all("--allow-real-root" not in a for a in calls_c),
           f"a non-real --out must never pass --allow-real-root: {calls_c}")


@test
def test_capture_session_fresh_run_id_when_raw_exists():
    """wrapper: an existing write-once raw file gets a fresh --run-id (existing rows win)"""
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        captures = str(tmp_p / "captures")
        d = date(2026, 12, 22)
        rid = cs.default_run_id(d)
        ck(rid == "r" + __import__("hashlib").sha256(
            f"{d.isoformat()}|robinhood_mcp|local_ai_capture".encode()
        ).hexdigest()[:12],
           f"default run id must match collector.py's formula, got {rid}")
        # (a) no raw file yet -> the deterministic run id, no --run-id flag
        calls_a = []
        rc, out_a, err_a = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--dry-out", str(tmp_p / "rootA")], calls_a,
            captures_dir=captures)
        ck(rc == 0, f"first capture must succeed, got {rc}: {err_a}")
        ing_a = next(a for a in calls_a if "--ingest" in a)
        ck("--run-id" not in ing_a,
           f"a first capture must keep the deterministic run id: {ing_a}")
        # (b) the raw file for (date, window) already exists -> fresh --run-id
        root_b = tmp_p / "rootB"
        raw_dir = root_b / d.isoformat() / "raw"
        raw_dir.mkdir(parents=True)
        (raw_dir / f"{rid}_094000.json").write_text(
            json.dumps({"format": "local_ai_quotes_raw_v1", "records": []}),
            encoding="utf-8")
        calls_b = []
        rc, out_b, err_b = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--dry-out", str(root_b)], calls_b, captures_dir=captures)
        ck(rc == 0, f"repeat capture must succeed, got {rc}: {err_b}")
        ing_b = next(a for a in calls_b if "--ingest" in a)
        ck("--run-id" in ing_b,
           f"an existing raw file must trigger a fresh --run-id: {ing_b}")
        fresh = ing_b[ing_b.index("--run-id") + 1]
        ck(fresh != rid, f"the fresh run id must differ from {rid}, got {fresh}")
        ck(_re.fullmatch(r"r[0-9a-f]{12}", fresh) is not None,
           f"fresh run id shape: {fresh!r}")
        ck("phase=idempotency" in err_b and "raw_exists run_id_fresh=1" in err_b,
           f"the idempotency decision must be reported on stderr: {err_b}")
        # the immutable raw file must be untouched by the wrapper
        ck(json.loads((raw_dir / f"{rid}_094000.json").read_text(encoding="utf-8"))
           == {"format": "local_ai_quotes_raw_v1", "records": []},
           "the write-once raw file must never be rewritten")
        # two repeats get two DISTINCT fresh run ids
        calls_c = []
        rc, _o, _e = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--dry-out", str(root_b)], calls_c, captures_dir=captures)
        ing_c = next(a for a in calls_c if "--ingest" in a)
        fresh_c = ing_c[ing_c.index("--run-id") + 1]
        ck(fresh_c != fresh,
           f"each repeat must get its own fresh run id ({fresh} vs {fresh_c})")
        # ...and the success output is still exactly three short lines
        lines = out_b.splitlines()
        ck(len(lines) == 3, f"success must print EXACTLY 3 lines, got {lines}")
        ck(lines[0] == "signals: correlation=unknown ratio=unknown",
           f"line 1: {lines[0]}")
        ck(lines[1] == ("window 09:40:00 (094000): status=ok capture=ok "
                        "within_30s=True contracts=4 quoted=0 rejected=4"),
           f"line 2: {lines[1]}")
        ck(lines[2] == ("decisions: spxw_atm=rejected/SESSION_MISMATCH | "
                        "spy_put_vertical=rejected/STALE_QUOTE"),
           f"line 3: {lines[2]}")
        # a failing step propagates ITS exit code
        calls_d = []
        rc, _o, err_d = _run_wrapper(
            ["--date", "2026-12-22", "--window", "094000",
             "--dry-out", str(tmp_p / "rootD")], calls_d,
            captures_dir=captures, fail_on="--resolve")
        ck(rc == 5, f"a failing step's code must propagate, got {rc}: {err_d}")
        ck("FAIL step=resolve rc=5" in err_d,
           f"the failing step must be named on stderr: {err_d}")


# ---------------------------------------------------------------------------
# runner
# ---------------------------------------------------------------------------
def main() -> int:
    failures = []
    for fn in TESTS:
        doc = (fn.__doc__ or "").strip().splitlines()[0] if fn.__doc__ else ""
        try:
            fn()
        except Exception as exc:  # noqa: BLE001 - report and continue
            failures.append((fn.__name__, exc))
            print(f"FAIL {fn.__name__} :: {doc}")
            print(f"     {type(exc).__name__}: {exc}")
            traceback.print_exc()
        else:
            print(f"PASS {fn.__name__} :: {doc}")
    total = len(TESTS)
    print()
    print(f"SUMMARY: {total - len(failures)}/{total} passed, {len(failures)} failed")
    if failures:
        print("FAILED: " + ", ".join(name for name, _ in failures))
        return 1
    print("ALL TESTS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
