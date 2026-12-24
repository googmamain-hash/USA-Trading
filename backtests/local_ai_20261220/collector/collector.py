#!/usr/bin/env python3
"""Read-only US options quote collector (local_ai_20261220).

Orchestrates one session day for proposals #2 and #3 of
docs/LOCAL_AI_PROPOSALS.md, under the frozen O/Q/gate conventions.

    (i)   compute #2/#3 signals BEFORE the open from prior completed closes
          (signals.py) - never a guess, 'unknown' when input is missing/stale;
    (ii)  capture provider snapshots at 09:40:00 and 15:50:00 ET (+30 s) for
          the required contracts:
            #2 same-day SPXW ATM call and put (PM settled, root 'SPXW'),
            #3 same-day SPY put debit vertical 99.5 % / 98 % of spot
               (nearest listed strike, ties to LOWER, distinct strikes);
    (iii) validate: age <= 2 s, bid < ask (never crossed), size covering the
          legs, first synchronous snapshot within 30 s of the scheduled time;
          reject with a reason code, debit only, reject debit >= the finite
          payoff cap;
    (iv)  persist IMMUTABLE raw snapshots to <root>/<date>/raw/
          <run_id>_<window>.json (never overwritten; restarts dedupe by
          (run_id, window, contract_id)) and DERIVED decisions to
          <root>/<date>/derived/decisions.json; disconnects go to
          derived/disconnects.log; missing data stays missing with a reason.

Exit bookkeeping: a missing exit stays in the ledger at FULL DEBIT LOSS
flagged 'pending_review'.

AUDIT CORRECTIONS (2026-12-20)
  (2) STRICT 0DTE: both #2 and #3 use contracts whose expiry EQUALS the
      session date; a missing same-day expiry emits a selection_error and
      omits the arm's contracts, and ingest rejects any other expiry with
      EXPIRY_MISMATCH (never a substitution).
  (3) LIVE UNDERLYING REFERENCE: --spot-json (<= 30 s old, else
      REFERENCE_STALE / REFERENCE_UNAVAILABLE) plus the ACTUAL listed
      strikes via --strikes-json (LISTED_STRIKES_REQUIRED); the daily-close
      fallback is dry/fixture output only - real storage (--allow-real-root)
      requires both files.
  (4) one ingest validation checklist (validate_ingest_package) with a
      reject reason code per rule: SESSION_MISMATCH, TIMESTAMP_FABRICATED,
      STALE_QUOTE, WINDOW_MISSED, MISSING_LEG / LEGS_UNSYNCHRONIZED,
      MULTIPLIER_MISMATCH, TYPE_MISMATCH, EXPIRY_MISMATCH, CROSSED_MARKET,
      EXIT_CONTRACT_MISMATCH (+ the frozen FULL DEBIT LOSS exit rule).

Proposal #4 earnings module: confirmed after-close registry that must be
known by E-1 15:30 ET, E-1/E captures at 15:40 ET for the Ten names with
earliest expiry 1-3 calendar DTE after E, plus a non-event control capture
each session for the 28-day placebo.  Corporate-action and multiplier
verification are marked TODO_UNVERIFIED where no data exists.

HARD SAFETY: no orders, no broker connections, no payments, no scraping.
Synthetic (fixture) quotes are refused for the real storage root
data/local_ai_quotes/ - dry runs must pass --out <collector>/dry_run.
"""
from __future__ import annotations

import importlib.util as _ilu
import json
import os as _os
import sys as _sys
import sysconfig as _sysconfig
from datetime import date as _date, datetime as _datetime, timedelta as _timedelta
from typing import Any


def _bootstrap_calendar():
    """Keep the stdlib `calendar` importable while loading this folder's
    calendar.py under the alias `ny_cal` (see signals.py for the details)."""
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

import argparse
import hashlib
import time as _time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Sequence

import providers as prov
import signals as sig

UTC = timezone.utc
HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]                     # C:/USA Trading
DEFAULT_DATA_ROOT = REPO_ROOT / "data"
DEFAULT_OUT_ROOT = REPO_ROOT / "data" / "local_ai_quotes"
DRY_RUN_ROOT = HERE / "dry_run"

WINDOW_KEYS: tuple[str, ...] = ("094000", "155000")
WINDOW_LABELS = {"094000": "09:40:00", "155000": "15:50:00"}
WINDOW_ET = {"094000": (9, 40, 0), "155000": (15, 50, 0)}
CAPTURE_WINDOW_S = 30        # first synchronous snapshot within 30 s
MAX_QUOTE_AGE_S = 2.0        # O: age <= 2 seconds
QTY = 1                      # O: one package per signal
REFERENCE_MAX_AGE_S = 30.0   # --spot-json live reference must be <= 30 s old
REFERENCE_SKEW_S = 2.0       # provider quote clock may lead local clock by ~1 s

# reason codes (raw records + decisions)
R_MISSING_QUOTE = "MISSING_QUOTE"
R_MISSING_LEG = "MISSING_LEG"
R_NO_TIMESTAMP = "NO_TIMESTAMP"
R_STALE_QUOTE = "STALE_QUOTE"
R_FUTURE_TS = "FUTURE_TIMESTAMP"
R_CROSSED = "CROSSED_MARKET"
R_NON_POSITIVE = "NON_POSITIVE_QUOTE"
R_SIZE = "SIZE_INSUFFICIENT"
R_NO_SNAPSHOT = "NO_SNAPSHOT"
R_WINDOW_MISSED = "WINDOW_MISSED"
R_NOT_DEBIT = "NOT_DEBIT"
R_DEBIT_CAP = "DEBIT_CAP_EXCEEDED"
R_STRUCTURE = "INVALID_SPREAD_STRUCTURE"
R_SELECTION = "SELECTION_ERROR"
R_SIGNAL_UNKNOWN = "SIGNAL_UNKNOWN"
R_SIGNAL_NEUTRAL = "SIGNAL_NEUTRAL"
R_NO_ENTRY = "NO_ENTRY"
R_EXIT_MISSING = "EXIT_MISSING"
R_EXIT_INVALID = "EXIT_INVALID"
R_AWAITING = "AWAITING_EXIT"
R_DUPLICATE = "DUPLICATE_RESTART"
R_NOT_DUE = "NOT_DUE"
# audit corrections (2026-12-20): strict 0DTE expiry, live underlying
# reference, and the single ingest timestamp/execution checklist
R_EXPIRY_MISMATCH = "EXPIRY_MISMATCH"
R_SESSION_MISMATCH = "SESSION_MISMATCH"
R_TS_FABRICATED = "TIMESTAMP_FABRICATED"
R_LEGS_UNSYNC = "LEGS_UNSYNCHRONIZED"
R_MULTIPLIER_MISMATCH = "MULTIPLIER_MISMATCH"
R_TYPE_MISMATCH = "TYPE_MISMATCH"
R_EXIT_CONTRACT_MISMATCH = "EXIT_CONTRACT_MISMATCH"
R_REFERENCE_STALE = "REFERENCE_STALE"
R_REFERENCE_UNAVAILABLE = "REFERENCE_UNAVAILABLE"
R_LISTED_STRIKES_REQUIRED = "LISTED_STRIKES_REQUIRED"

# every reason code above (used to detect a code-prefixed selection_error)
REASON_CODES: set[str] = {v for k, v in list(globals().items())
                          if k.startswith("R_") and isinstance(v, str)}

ACTIONABLE = {
    "correlation": {sig.STATE_HIGH, sig.STATE_LOW},
    "ratio": {sig.STATE_INVERTED, sig.STATE_STEEP},
}


# ---------------------------------------------------------------------------
# clocks
# ---------------------------------------------------------------------------
class VirtualClock:
    """Deterministic clock for dry runs and tests (never sleeps)."""

    def __init__(self, start: datetime) -> None:
        self._t = start

    def now(self) -> datetime:
        return self._t

    def advance(self, seconds: float) -> None:
        self._t += timedelta(seconds=seconds)


class LiveClock:
    """Real clock; advance() sleeps (only used with an explicit --live run)."""

    def now(self) -> datetime:
        return datetime.now(UTC)

    def advance(self, seconds: float) -> None:
        if seconds > 0:
            _time.sleep(seconds)


# ---------------------------------------------------------------------------
# strike selection (frozen O conventions)
# ---------------------------------------------------------------------------
def nearest_strike(target: float, strikes: Sequence[float]) -> float:
    """Nearest listed strike; ties resolve to the LOWER strike."""
    grid = sorted({float(s) for s in strikes})
    if not grid:
        raise ValueError("empty strike grid")
    return min(grid, key=lambda s: (abs(s - float(target)), s))


def pick_atm_strike(spot: float, strikes: Sequence[float]) -> float:
    return nearest_strike(spot, strikes)


def pick_vertical_strikes(spot: float, strikes: Sequence[float],
                          pct_long: float = 0.995, pct_short: float = 0.980
                          ) -> tuple[float | None, float | None, str | None]:
    """SPY 99.5 % / 98 % put debit vertical: nearest listed strikes, ties to
    LOWER, distinct strikes mandatory (the short is stepped down when both
    targets resolve to the same strike)."""
    grid = sorted({float(s) for s in strikes})
    if not grid:
        return None, None, "empty strike grid"
    long_k = nearest_strike(pct_long * spot, grid)
    short_k = nearest_strike(pct_short * spot, grid)
    if short_k >= long_k:
        below = [s for s in grid if s < long_k]
        if not below:
            return None, None, "no distinct lower strike listed"
        short_k = max(below)
    if short_k >= long_k:
        return None, None, "distinct strikes not achievable"
    return long_k, short_k, None


def default_spxw_grid(spot: float, step: float = 5.0, n: int = 10) -> list[float]:
    center = round(spot / step) * step
    return [center + i * step for i in range(-n, n + 1)]


def default_spy_grid(spot: float, step: float = 1.0, n: int = 40) -> list[float]:
    center = round(spot / step) * step
    return [center + i * step for i in range(-n, n + 1)]


def build_packages(session_date: _date, spx_spot: float, spy_spot: float) -> list[dict[str, Any]]:
    """Pre-open contract selection for both packages (PM settled, same day)."""
    d = session_date.isoformat()
    spx_grid = default_spxw_grid(spx_spot)
    atm = pick_atm_strike(spx_spot, spx_grid)
    spxw_legs = [
        prov.make_contract("SPXW", d, "C", atm, "SPX", settlement="PM",
                           package="spxw_atm", role="buy"),
        prov.make_contract("SPXW", d, "P", atm, "SPX", settlement="PM",
                           package="spxw_atm", role="buy"),
    ]
    spy_grid = default_spy_grid(spy_spot)
    long_k, short_k, err = pick_vertical_strikes(spy_spot, spy_grid)
    spy_legs: list[dict[str, Any]] = []
    if err is None and long_k is not None and short_k is not None:
        spy_legs = [
            prov.make_contract("SPY", d, "P", long_k, "SPY", settlement="PM",
                               package="spy_put_vertical", role="buy"),
            prov.make_contract("SPY", d, "P", short_k, "SPY", settlement="PM",
                               package="spy_put_vertical", role="sell"),
        ]
    return [
        {"package_id": "spxw_atm", "signal_name": "correlation", "legs": spxw_legs,
         "selection_error": None, "spots_used": {"SPX": float(spx_spot)}},
        {"package_id": "spy_put_vertical", "signal_name": "ratio", "legs": spy_legs,
         "selection_error": err, "spots_used": {"SPY": float(spy_spot)}},
    ]


def flatten_packages(packages: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for p in packages:
        out.extend(p["legs"])
    return out


# ---------------------------------------------------------------------------
# fees (frozen O: $0.64 RT per contract + half quoted spread each way
# + $0.01/share each way per contract)
# ---------------------------------------------------------------------------
def leg_round_trip_fees(entry_spread: float, exit_spread: float, qty: int = QTY) -> float:
    fees = 0.64 * qty                       # exchange/reg fees, round trip
    fees += 0.01 * 100.0 * 2 * qty          # $0.01/share each way, per contract
    fees += 0.5 * float(entry_spread) * 100.0 * qty   # half quoted spread, entry
    fees += 0.5 * float(exit_spread) * 100.0 * qty    # half quoted spread, exit
    return round(fees, 6)


def leg_entry_fees(entry_spread: float, qty: int = QTY) -> float:
    """Entry-side only (used for pending_review rows, no exit crossing)."""
    fees = 0.32 * qty                       # half of the $0.64 RT fee
    fees += 0.01 * 100.0 * qty              # $0.01/share entry way
    fees += 0.5 * float(entry_spread) * 100.0 * qty
    return round(fees, 6)


def package_fees(legs: Sequence[dict[str, float]], qty: int = QTY) -> float:
    """`legs` = [{"entry_spread":.., "exit_spread":..}, ...] - round trip."""
    total = 0.0
    for leg in legs:
        total += leg_round_trip_fees(leg["entry_spread"], leg["exit_spread"], qty)
    return round(total, 6)


# ---------------------------------------------------------------------------
# reference spots (daily-bar reference, not a live index tick)
# ---------------------------------------------------------------------------
def load_reference_spots(data_root: str | Path | None = None) -> dict[str, dict[str, Any]]:
    """Last completed daily closes used to seed the contract universe."""
    root = Path(data_root) if data_root else DEFAULT_DATA_ROOT
    out: dict[str, dict[str, Any]] = {}
    try:
        import pandas as p

        v = p.read_parquet(root / "spx_vix_daily.parquet").dropna(subset=["spx"])
        last = v.iloc[-1]
        out["SPX"] = {"value": float(last["spx"]),
                      "as_of": str(last["date"])[:10],
                      "source": "data/spx_vix_daily.parquet (last completed close)"}
    except Exception as exc:  # noqa: BLE001 - fall back to documented defaults
        out["SPX"] = {"value": prov.DEFAULT_BASE_SPOTS["SPX"], "as_of": None,
                      "source": f"fallback default ({type(exc).__name__})"}
    try:
        import pandas as p

        d = p.read_parquet(root / "underlying_daily_long.parquet")
        spy = d[d["symbol"] == "SPY"].dropna(subset=["close"]).iloc[-1]
        out["SPY"] = {"value": float(spy["close"]),
                      "as_of": str(spy["date"])[:10],
                      "source": "data/underlying_daily_long.parquet (last completed close)"}
    except Exception as exc:  # noqa: BLE001
        out["SPY"] = {"value": prov.DEFAULT_BASE_SPOTS["SPY"], "as_of": None,
                      "source": f"fallback default ({type(exc).__name__})"}
    return out


# ---------------------------------------------------------------------------
# live underlying reference (--spot-json) + listed strikes (--strikes-json)
# ---------------------------------------------------------------------------
def check_reference_freshness(spots: dict[str, dict[str, Any]],
                              now: datetime | None = None) -> dict[str, float]:
    """Validate a contemporaneous spot reference for BOTH underlyings.

    age = now_utc - ts_utc must be in [-REFERENCE_SKEW_S, REFERENCE_MAX_AGE_S]
    for SPX and SPY (small negative ages allow provider-clock lead).  Raises
    SystemExit with REFERENCE_STALE when the reference is older than the limit
    or too far in the future, REFERENCE_UNAVAILABLE when a
    spot or its ts_utc is missing/unparseable - the daily-close fallback is
    NEVER accepted here (dry-only, see emit_contracts).  Returns the
    per-symbol ages in seconds.
    """
    now = now or datetime.now(UTC)
    ages: dict[str, float] = {}
    for sym in ("SPX", "SPY"):
        entry = spots.get(sym)
        if not isinstance(entry, dict) or entry.get("value") is None:
            raise SystemExit(f"{R_REFERENCE_UNAVAILABLE}: no {sym} reference spot "
                             "(a fresh --spot-json capture is required here)")
        ts = entry.get("ts_utc")
        if not ts:
            raise SystemExit(
                f"{R_REFERENCE_UNAVAILABLE}: {sym} reference has no ts_utc "
                "(daily-close fallback is dry/fixture output only; pass a fresh "
                "--spot-json captured within "
                f"{REFERENCE_MAX_AGE_S:.0f} s)")
        try:
            ts_dt = cal.parse_z(str(ts))
        except (ValueError, TypeError) as exc:
            raise SystemExit(f"{R_REFERENCE_UNAVAILABLE}: {sym} ts_utc unparseable "
                             f"({ts!r}): {exc}") from exc
        age = (now - ts_dt).total_seconds()
        if age < -REFERENCE_SKEW_S or age > REFERENCE_MAX_AGE_S:
            raise SystemExit(
                f"{R_REFERENCE_STALE}: {sym} reference age {age:.3f}s outside "
                f"[{-REFERENCE_SKEW_S:g}, {REFERENCE_MAX_AGE_S:.0f}] s (ts_utc={ts}); re-capture "
                "the spot contemporaneously")
        ages[sym] = round(age, 6)
    return ages


def load_spot_reference(path: str | Path, now: datetime | None = None
                        ) -> dict[str, dict[str, Any]]:
    """Read ``--spot-json``: {"SPX": {"value": <float>, "ts_utc": "<ISO8601>"},
    "SPY": {...}} captured contemporaneously by the agent.  Structural
    problems -> REFERENCE_UNAVAILABLE, an out-of-window reference ->
    REFERENCE_STALE (both raise SystemExit = non-zero CLI exit, no
    contracts emitted).  Timestamps are taken verbatim from the file."""
    p = Path(path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{R_REFERENCE_UNAVAILABLE}: cannot read --spot-json "
                         f"{p}: {exc}") from exc
    if not isinstance(doc, dict):
        raise SystemExit(f"{R_REFERENCE_UNAVAILABLE}: --spot-json {p} must be an "
                         'object {"SPX": {...}, "SPY": {...}}')
    out: dict[str, dict[str, Any]] = {}
    for sym in ("SPX", "SPY"):
        entry = doc.get(sym)
        if not isinstance(entry, dict) or entry.get("value") is None \
                or not entry.get("ts_utc"):
            raise SystemExit(f"{R_REFERENCE_UNAVAILABLE}: --spot-json {p} is "
                             f"missing {sym}.value or {sym}.ts_utc")
        try:
            value = float(entry["value"])
        except (TypeError, ValueError) as exc:
            raise SystemExit(f"{R_REFERENCE_UNAVAILABLE}: --spot-json {p} "
                             f"{sym}.value is not a number: "
                             f"{entry['value']!r}") from exc
        out[sym] = {"value": value, "ts_utc": str(entry["ts_utc"]),
                    "as_of": None, "synthetic": False,
                    "source": f"live --spot-json {p.name} (agent MCP capture)"}
    check_reference_freshness(out, now=now)      # REFERENCE_STALE / UNAVAILABLE
    return out


def load_strikes_reference(path: str | Path) -> dict[str, list[float]]:
    """Read ``--strikes-json``: {"SPXW": [...listed strikes...],
    "SPY": [...]} fetched by the agent.  A missing/empty list raises
    LISTED_STRIKES_REQUIRED (real mode cannot select from a calendar
    guess)."""
    p = Path(path)
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{R_LISTED_STRIKES_REQUIRED}: cannot read "
                         f"--strikes-json {p}: {exc}") from exc
    if not isinstance(doc, dict):
        raise SystemExit(f"{R_LISTED_STRIKES_REQUIRED}: --strikes-json {p} must "
                         'be an object {"SPXW": [...], "SPY": [...]}')
    out: dict[str, list[float]] = {}
    for key in ("SPXW", "SPY"):
        vals = doc.get(key)
        if not isinstance(vals, list) or not vals:
            raise SystemExit(f"{R_LISTED_STRIKES_REQUIRED}: --strikes-json {p} "
                             f"must list the actual {key} strikes "
                             "(non-empty array required)")
        try:
            grid = sorted({float(v) for v in vals})
        except (TypeError, ValueError) as exc:
            raise SystemExit(f"{R_LISTED_STRIKES_REQUIRED}: --strikes-json {p} "
                             f"{key} strikes are not numbers: {exc}") from exc
        if not grid:
            raise SystemExit(f"{R_LISTED_STRIKES_REQUIRED}: --strikes-json {p} "
                             f"{key} strikes are empty")
        out[key] = grid
    return out


# ---------------------------------------------------------------------------
# immutable storage
# ---------------------------------------------------------------------------
class SessionStore:
    """Filesystem layout for one signal date under a storage root.

    raw/       immutable provider snapshots - write-once, never overwritten
    derived/   decisions.json (rewritten with dedupe) + disconnects.log
    """

    def __init__(self, root: str | Path, signal_date: _date) -> None:
        self.root = Path(root) / signal_date.isoformat()
        self.raw_dir = self.root / "raw"
        self.derived_dir = self.root / "derived"

    def ensure(self) -> None:
        self.raw_dir.mkdir(parents=True, exist_ok=True)
        self.derived_dir.mkdir(parents=True, exist_ok=True)

    # -- raw ------------------------------------------------------------
    def raw_path(self, run_id: str, window_key: str) -> Path:
        return self.raw_dir / f"{run_id}_{window_key}.json"

    def has_raw(self, run_id: str, window_key: str) -> bool:
        return self.raw_path(run_id, window_key).exists()

    def read_raw(self, run_id: str, window_key: str) -> dict[str, Any]:
        with self.raw_path(run_id, window_key).open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def write_raw(self, run_id: str, window_key: str, payload: dict[str, Any]) -> Path:
        path = self.raw_path(run_id, window_key)
        if path.exists():
            raise FileExistsError(f"refusing to overwrite immutable raw snapshot: {path}")
        tmp = path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(payload, fh, indent=2, sort_keys=True, default=str)
            fh.write("\n")
        _os.replace(tmp, path)          # atomic publish
        return path

    # -- derived --------------------------------------------------------
    @property
    def decisions_path(self) -> Path:
        return self.derived_dir / "decisions.json"

    @property
    def disconnects_path(self) -> Path:
        return self.derived_dir / "disconnects.log"

    def read_decisions(self) -> dict[str, Any]:
        if not self.decisions_path.exists():
            return {"decisions": [], "ledger": []}
        with self.decisions_path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        data.setdefault("decisions", [])
        data.setdefault("ledger", [])
        return data

    def write_decisions(self, data: dict[str, Any]) -> Path:
        self.derived_dir.mkdir(parents=True, exist_ok=True)
        tmp = self.decisions_path.with_suffix(".json.tmp")
        with tmp.open("w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, indent=2, sort_keys=True, default=str)
            fh.write("\n")
        _os.replace(tmp, self.decisions_path)
        return self.decisions_path

    def log_disconnect(self, event: dict[str, Any]) -> None:
        self.derived_dir.mkdir(parents=True, exist_ok=True)
        with self.disconnects_path.open("a", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(event, sort_keys=True, default=str) + "\n")


# ---------------------------------------------------------------------------
# validation
# ---------------------------------------------------------------------------
def validate_quote(quote: dict[str, Any] | None, role: str, now: datetime,
                   qty: int = QTY) -> tuple[float | None, str | None]:
    """(age_seconds, reject_reason).  reason None means the leg is usable."""
    if quote is None:
        return None, R_MISSING_QUOTE
    bid, ask = quote.get("bid"), quote.get("ask")
    if bid is None or ask is None:
        return None, R_MISSING_QUOTE
    exch = quote.get("utc_exchange_ts")
    if not exch:
        return None, R_NO_TIMESTAMP
    ex_dt = cal.parse_z(str(exch))
    age = (now - ex_dt).total_seconds()
    if age < 0:
        return round(age, 6), R_FUTURE_TS
    if age > MAX_QUOTE_AGE_S:
        return round(age, 6), R_STALE_QUOTE
    if bid <= 0 or ask <= 0:
        return round(age, 6), R_NON_POSITIVE
    if bid >= ask:
        return round(age, 6), R_CROSSED
    size = quote.get("ask_size") if role == "buy" else quote.get("bid_size")
    if size is None or int(size) < qty:
        return round(age, 6), R_SIZE
    return round(age, 6), None


def payoff_cap_per_share(package: dict[str, Any]) -> float | None:
    """Finite payoff cap for a debit vertical (strike width); None otherwise."""
    legs = package.get("legs", [])
    if len(legs) == 2 and {l["role"] for l in legs} == {"buy", "sell"}:
        return abs(float(legs[0]["strike"]) - float(legs[1]["strike"]))
    return None


# ---------------------------------------------------------------------------
# the ONE ingest timestamp / execution validation checklist
# ---------------------------------------------------------------------------
def validate_ingest_package(package: dict[str, Any],
                            records: Sequence[dict[str, Any]],
                            capture_meta: dict[str, Any],
                            session_date: _date, *,
                            window_key: str,
                            entry_contract_ids: Sequence[str] | None = None
                            ) -> str | None:
    """Explicit validation checklist for an ingested package (audit #4).

    Returns the FIRST failing reject reason code, or None when the package
    passes every rule.  Each rule has its own code:

      SESSION_MISMATCH        session date wrong / not the intended session
                              (non-session date, or a receipt whose ET date
                              is not the intended trading session)
      TIMESTAMP_FABRICATED    missing or unparseable updated_at/receipt_utc,
                              or receipt_utc before updated_at (every
                              timestamp must come from the source verbatim)
      STALE_QUOTE (QUOTE_AGE) age > 2 s
      WINDOW_MISSED           receipt outside 30 s of the scheduled window
      MISSING_LEG             a required leg is absent from the snapshot
      LEGS_UNSYNCHRONIZED     legs quoted at different receipt times
      MULTIPLIER_MISMATCH     trade value multiplier != 100
      TYPE_MISMATCH           right != the expected C/P
      EXPIRY_MISMATCH         expiry != the session date (strict 0DTE)
      CROSSED_MARKET          bid >= ask
      EXIT_CONTRACT_MISMATCH  exit snapshot contracts differ from the entry

    The frozen missing-exit rule (FULL DEBIT LOSS, pending_review) is
    applied by decide_exit on top of this checklist.
    """
    d = session_date.isoformat()
    # scope every record check to THIS package's contracts (the caller passes
    # the whole window's records; sibling packages must not fail this one)
    pkg_ids = {str(c.get("contract_id")) for c in package.get("legs", [])}
    scoped = [r for r in records if str(r.get("contract_id")) in pkg_ids]
    present = [r for r in scoped if r.get("present")]

    # 1) session date / intended trading session
    if not cal.is_session(session_date):
        return R_SESSION_MISMATCH
    for r in present:
        rc_s = r.get("utc_receipt_ts")
        if not rc_s:
            continue                      # no receipt -> TIMESTAMP_FABRICATED
        try:
            rc = cal.parse_z(str(rc_s))
        except (ValueError, TypeError):
            return R_TS_FABRICATED
        if rc.astimezone(cal.NY).date().isoformat() != d:
            return R_SESSION_MISMATCH

    # 2) timestamps must exist, parse, and not run backwards
    for r in present:
        ex_s, rc_s = r.get("utc_exchange_ts"), r.get("utc_receipt_ts")
        if not ex_s or not rc_s:
            return R_TS_FABRICATED
        try:
            ex_dt = cal.parse_z(str(ex_s))
            rc_dt = cal.parse_z(str(rc_s))
        except (ValueError, TypeError):
            return R_TS_FABRICATED
        if rc_dt < ex_dt:
            return R_TS_FABRICATED

    # 3) quote age <= 2 s
    for r in present:
        age = r.get("quote_age_seconds")
        if r.get("reject_reason") == R_STALE_QUOTE or \
                (age is not None and age > MAX_QUOTE_AGE_S):
            return R_STALE_QUOTE

    # 4) receipt within 30 s of the scheduled window
    if capture_meta.get("status") == "window_missed" or \
            not capture_meta.get("within_30s", False):
        return R_WINDOW_MISSED

    # 5) every required leg present, all legs from ONE receipt instant
    by_id = {r.get("contract_id"): r for r in records}
    for c in package.get("legs", []):
        r = by_id.get(c.get("contract_id"))
        if r is None or not r.get("present"):
            return R_MISSING_LEG
    if len({str(r.get("utc_receipt_ts")) for r in present}) > 1:
        return R_LEGS_UNSYNC

    # 6) multiplier
    for c in package.get("legs", []):
        if int(c.get("multiplier", 100)) != 100:
            return R_MULTIPLIER_MISMATCH
    for r in present:
        if int(r.get("multiplier", 100) or 0) != 100:
            return R_MULTIPLIER_MISMATCH

    # 7) right must be the expected C/P (OCC symbol slot + package shape)
    for r in present:
        cid = str(r.get("contract_id") or "")
        if len(cid) >= 13 and cid[12] in ("C", "P") and \
                str(r.get("right") or "").upper()[:1] != cid[12]:
            return R_TYPE_MISMATCH
    rights = sorted(str(c.get("right", "")).upper()
                    for c in package.get("legs", []))
    if len(rights) == 2:
        pid = package.get("package_id")
        if pid == "spxw_atm" and rights != ["C", "P"]:
            return R_TYPE_MISMATCH
        if pid == "spy_put_vertical" and rights != ["P", "P"]:
            return R_TYPE_MISMATCH

    # 8) strict 0DTE: expiry == session date
    for c in package.get("legs", []):
        if str(c.get("expiry")) != d:
            return R_EXPIRY_MISMATCH
    for r in present:
        if str(r.get("expiry")) != d:
            return R_EXPIRY_MISMATCH

    # 9) never trade a crossed market
    for r in present:
        bid, ask = r.get("bid"), r.get("ask")
        if r.get("reject_reason") == R_CROSSED or \
                (bid is not None and ask is not None and float(bid) >= float(ask)):
            return R_CROSSED

    # 10) exit snapshot must hold the ENTRY contracts (exit window only)
    if entry_contract_ids is not None:
        wanted = {str(c) for c in entry_contract_ids}
        if pkg_ids - wanted or \
                {str(r.get("contract_id")) for r in present} - wanted:
            return R_EXIT_CONTRACT_MISMATCH
    return None


# ---------------------------------------------------------------------------
# snapshot request loop (disconnect aware, window bounded)
# ---------------------------------------------------------------------------
def request_snapshot(provider: prov.Provider, scheduled: datetime, contracts: Sequence[dict[str, Any]],
                     store: SessionStore, window_key: str, clock: Any) -> tuple[list[dict[str, Any]] | None, dict[str, Any]]:
    """Request one synchronous snapshot inside [scheduled, scheduled+30 s].

    Disconnects (provider exceptions) are logged to derived/disconnects.log
    and retried until the window closes; a window that never produced a
    snapshot returns (None, status='no_snapshot') - gaps are never filled.
    """
    meta: dict[str, Any] = {
        "status": "no_snapshot",
        "scheduled_utc": cal.iso_z(scheduled),
        "request_utc": None,
        "receipt_utc": None,
        "attempts": 0,
        "disconnects": 0,
        "last_error": None,
        "within_30s": False,
    }
    while True:
        now = clock.now()
        if (now - scheduled).total_seconds() > CAPTURE_WINDOW_S:
            return None, meta
        meta["attempts"] += 1
        try:
            quotes = provider.snapshot(now, contracts)
            err = getattr(provider, "last_error", None)
            if quotes == [] and err:
                raise RuntimeError(f"provider returned no rows: {err}")
        except Exception as exc:  # noqa: BLE001 - disconnect handling
            meta["disconnects"] += 1
            meta["last_error"] = f"{type(exc).__name__}: {exc}"
            store.log_disconnect({
                "ts": cal.iso_z(now), "window": window_key,
                "window_label": WINDOW_LABELS[window_key],
                "event": "disconnect", "attempts": meta["attempts"],
                "error": meta["last_error"],
            })
            clock.advance(1.0)
            continue
        meta["request_utc"] = cal.iso_z(now)
        receipts = [cal.parse_z(str(q["utc_receipt_ts"])) for q in quotes
                    if q.get("utc_receipt_ts")]
        receipt = max(receipts) if receipts else now
        meta["receipt_utc"] = cal.iso_z(receipt)
        meta["within_30s"] = (receipt - scheduled).total_seconds() <= CAPTURE_WINDOW_S
        meta["status"] = "ok" if meta["within_30s"] else "window_missed"
        return quotes, meta


# ---------------------------------------------------------------------------
# record building
# ---------------------------------------------------------------------------
def _record(contract: dict[str, Any], quote: dict[str, Any] | None, *,
            run_id: str, signal_date: _date, window_key: str, scheduled: datetime,
            now: datetime, signal_state: str, provider: prov.Provider,
            present: bool, absent_reason: str = R_MISSING_QUOTE,
            validate_now: datetime | None = None) -> dict[str, Any]:
    # validate_now: anchor for the age rule.  The file-ingest provider passes
    # the FILE's receipt time (receipt_utc - updated_at <= 2 s); every other
    # provider keeps the existing behaviour (age measured from `now`).
    age, reason = validate_quote(quote, contract.get("role", "buy"),
                                 validate_now if validate_now is not None else now)
    if quote is None:
        reason = absent_reason          # missing stays missing, with a reason
    q = quote or {}
    rec = {
        "run_id": run_id,
        "signal_date": signal_date.isoformat(),
        "window": WINDOW_LABELS[window_key],
        "window_key": window_key,
        "scheduled_utc": cal.iso_z(scheduled),
        "captured_at_utc": cal.iso_z(now),
        "present": bool(present and quote is not None),
        "contract_id": contract["contract_id"],
        "root": contract["root"],
        "expiry": contract["expiry"],
        "strike": float(contract["strike"]),
        "right": contract["right"],
        "multiplier": int(contract.get("multiplier", 100)),
        "underlying": contract.get("underlying", ""),
        "settlement": contract.get("settlement", "PM"),
        "package": contract.get("package", ""),
        "role": contract.get("role", "buy"),
        "bid": q.get("bid"),
        "ask": q.get("ask"),
        "bid_size": q.get("bid_size"),
        "ask_size": q.get("ask_size"),
        "utc_exchange_ts": q.get("utc_exchange_ts"),
        "utc_receipt_ts": q.get("utc_receipt_ts"),
        "quote_age_seconds": age,
        "underlying_ref": q.get("underlying_ref"),
        "underlying_ref_ts": q.get("underlying_ref_ts"),
        "vendor": provider.name,
        "entitlement": dict(provider.entitlement),
        "delay_seconds": provider.entitlement.get("delay_seconds"),
        "signal": signal_state,
        "reject_reason": reason,
        "quote_kind": q.get("quote_kind"),
    }
    if q.get("vendor_raw") is not None:
        # file-ingest path: the vendor's RAW price strings / verbatim MCP
        # sub-objects ride along in the immutable snapshot (no re-formatting)
        rec["vendor_raw"] = q["vendor_raw"]
    return rec


def dedupe_quotes(quotes: Sequence[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], int]:
    """Drop duplicate packets: one quote per contract_id, first wins."""
    out: dict[str, dict[str, Any]] = {}
    dupes = 0
    for q in quotes:
        cid = q.get("contract_id")
        if cid in out:
            dupes += 1
            continue
        out[cid] = q
    return out, dupes


# ---------------------------------------------------------------------------
# decisions / ledger
# ---------------------------------------------------------------------------
def _signal_state(signals_record: dict[str, Any], signal_name: str) -> str:
    if signal_name == "correlation":
        return str(signals_record["correlation"]["state"])
    return str(signals_record["ratio"]["state"])


def _leg_detail(records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in records:
        out.append({
            "contract_id": r["contract_id"], "role": r["role"], "root": r["root"],
            "expiry": r["expiry"], "strike": r["strike"], "right": r["right"],
            "multiplier": r["multiplier"], "bid": r["bid"], "ask": r["ask"],
            "bid_size": r["bid_size"], "ask_size": r["ask_size"],
            "utc_exchange_ts": r["utc_exchange_ts"], "utc_receipt_ts": r["utc_receipt_ts"],
            "quote_age_seconds": r["quote_age_seconds"],
        })
    return out


def decide_entry(package: dict[str, Any], records: Sequence[dict[str, Any]],
                 capture_meta: dict[str, Any], signals_record: dict[str, Any],
                 run_id: str, signal_date: _date, vendor: str,
                 entitlement: dict[str, Any], qty: int = QTY,
                 ingest: bool = False) -> dict[str, Any]:
    """Entry decision for one package at the 09:40 window."""
    state = _signal_state(signals_record, package["signal_name"])
    row: dict[str, Any] = {
        "run_id": run_id,
        "signal_date": signal_date.isoformat(),
        "window": WINDOW_LABELS["094000"],
        "window_key": "094000",
        "package_id": package["package_id"],
        "signal_name": package["signal_name"],
        "signal_state": state,
        "contract_ids": [c["contract_id"] for c in package["legs"]],
        "qty": qty,
        "vendor": vendor,
        "entitlement": dict(entitlement),
        "delay_seconds": entitlement.get("delay_seconds"),
        "status": "rejected",
        "reject_reason": None,
        "entry_debit_per_share": None,
        "entry_prices": None,
        "fees_usd": None,
        "entry_records": None,
    }
    if package.get("reject_reason"):
        row["reject_reason"] = str(package["reject_reason"])
        return row
    err = package.get("selection_error")
    if err:
        err = str(err)
        # a code-prefixed selection_error (e.g. EXPIRY_MISMATCH: ...) keeps
        # its own reason code instead of being masked as SELECTION_ERROR
        row["reject_reason"] = (err if err.split(":", 1)[0] in REASON_CODES
                                else f"{R_SELECTION}:{err}")
        return row
    if capture_meta.get("status") == "no_snapshot":
        row["reject_reason"] = R_NO_SNAPSHOT
        return row
    if ingest:
        # audit #4: the ONE ingest timestamp/execution checklist gates the
        # package before any signal, window or price reasoning (its own
        # order: SESSION_MISMATCH -> TIMESTAMP_FABRICATED -> QUOTE_AGE ->
        # WINDOW_MISSED -> legs -> multiplier/type/expiry -> crossed)
        code = validate_ingest_package(package, records, capture_meta, signal_date,
                                       window_key="094000")
        if code is not None:
            row["reject_reason"] = code
            return row
    if capture_meta.get("status") == "window_missed" or not capture_meta.get("within_30s", False):
        row["reject_reason"] = R_WINDOW_MISSED
        return row
    if state not in ACTIONABLE[package["signal_name"]]:
        row["status"] = "no_entry"
        row["reject_reason"] = (R_SIGNAL_UNKNOWN if state == sig.STATE_UNKNOWN
                                else R_SIGNAL_NEUTRAL)
        return row

    by_id = {r["contract_id"]: r for r in records}
    legs: list[dict[str, Any]] = []
    for c in package["legs"]:
        rec = by_id.get(c["contract_id"])
        if rec is None or not rec.get("present"):
            row["reject_reason"] = R_MISSING_LEG
            return row
        if rec.get("reject_reason"):
            row["reject_reason"] = rec["reject_reason"]
            return row
        legs.append(rec)

    buy = [l for l in legs if l["role"] == "buy"]
    sell = [l for l in legs if l["role"] == "sell"]
    if sell and len(buy) == 1 and len(sell) == 1:
        if float(buy[0]["strike"]) <= float(sell[0]["strike"]):
            row["reject_reason"] = R_STRUCTURE
            return row
    debit = sum(float(l["ask"]) for l in buy) - sum(float(l["bid"]) for l in sell)
    debit = round(debit, 6)
    if debit <= 0:
        row["reject_reason"] = R_NOT_DEBIT
        return row
    cap = payoff_cap_per_share(package)
    if cap is not None and debit >= cap:
        row["reject_reason"] = R_DEBIT_CAP
        return row

    spreads = [round(float(l["ask"]) - float(l["bid"]), 6) for l in legs]
    fees = round(sum(leg_entry_fees(s, qty) for s in spreads), 6)
    row.update({
        "status": "entered",
        "reject_reason": None,
        "entry_debit_per_share": debit,
        "payoff_cap_per_share": cap,
        "entry_prices": _leg_detail(legs),
        "entry_spreads": spreads,
        "fees_usd": fees,
        "entry_records": _leg_detail(legs),
        "entry_at_utc": max(str(l["utc_receipt_ts"]) for l in legs),
    })
    return row


def decide_exit(package: dict[str, Any], entry_row: dict[str, Any] | None,
                records: Sequence[dict[str, Any]], capture_meta: dict[str, Any],
                run_id: str, signal_date: _date, vendor: str,
                entitlement: dict[str, Any], due: bool = True,
                qty: int = QTY, ingest: bool = False
                ) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Exit decision + ledger row for one package at the 15:50 window.

    Returns (decision_row, ledger_row_or_None).
    """
    base = {
        "run_id": run_id,
        "signal_date": signal_date.isoformat(),
        "window": WINDOW_LABELS["155000"],
        "window_key": "155000",
        "package_id": package["package_id"],
        "signal_name": package["signal_name"],
        "signal_state": (entry_row or {}).get("signal_state"),
        "contract_ids": (entry_row or {}).get("contract_ids",
                                              [c["contract_id"] for c in package["legs"]]),
        "qty": qty,
        "vendor": vendor,
        "entitlement": dict(entitlement),
        "delay_seconds": entitlement.get("delay_seconds"),
        "status": "skipped",
        "reject_reason": None,
        "exit_credit_per_share": None,
        "exit_prices": None,
        "fees_usd": None,
    }
    if entry_row is None or entry_row.get("status") != "entered":
        base["reject_reason"] = R_NO_ENTRY
        return base, None
    if not due:
        base["status"] = "awaiting_exit"
        base["reject_reason"] = R_NOT_DUE
        return base, None

    debit = float(entry_row["entry_debit_per_share"])
    entry_legs = {l["contract_id"]: l for l in entry_row.get("entry_records", [])}
    mult = int(next(iter(entry_legs.values()))["multiplier"]) if entry_legs else 100

    def _pending(reason: str) -> tuple[dict[str, Any], dict[str, Any]]:
        fees = round(sum(leg_entry_fees(float(l["ask"]) - float(l["bid"]), qty)
                         for l in entry_legs.values()), 6) if entry_legs else 0.0
        gross = round(-debit * mult * qty, 6)
        dec = dict(base)
        dec.update({"status": "exit_pending", "reject_reason": reason,
                    "fees_usd": fees})
        led = {
            "run_id": run_id,
            "signal_date": signal_date.isoformat(),
            "package_id": package["package_id"],
            "contract_ids": base["contract_ids"],
            "qty": qty,
            "entry_window": WINDOW_LABELS["094000"],
            "exit_window": WINDOW_LABELS["155000"],
            "entry_debit_per_share": debit,
            "exit_credit_per_share": None,
            "gross_pnl_usd": gross,
            "fees_usd": fees,
            "net_pnl_usd": round(gross - fees, 6),
            "status": "pending_review",
            "flag": "pending_review",
            "exit_reason": reason,
            "note": "missing exit booked at FULL DEBIT LOSS pending audit",
        }
        return dec, led

    if capture_meta.get("status") == "no_snapshot":
        return _pending(R_EXIT_MISSING)

    if ingest:
        # audit #4: same checklist at the 15:50 exit (SESSION_MISMATCH ->
        # TIMESTAMP_FABRICATED -> QUOTE_AGE -> WINDOW_MISSED -> legs ->
        # multiplier/type/expiry -> crossed), including the
        # EXIT_CONTRACT_MISMATCH rule (exit must quote the ENTRY contracts)
        code = validate_ingest_package(package, records, capture_meta, signal_date,
                                       window_key="155000",
                                       entry_contract_ids=list(entry_legs))
        if code is not None:
            if code == R_MISSING_LEG:
                return _pending(R_EXIT_MISSING)
            return _pending(f"{R_EXIT_INVALID}:{code}")

    if capture_meta.get("status") == "window_missed" or not capture_meta.get("within_30s", False):
        return _pending(f"{R_EXIT_INVALID}:{R_WINDOW_MISSED}")

    by_id = {r["contract_id"]: r for r in records}
    exit_legs: list[dict[str, Any]] = []
    for cid, entry_leg in entry_legs.items():
        rec = by_id.get(cid)
        if rec is None or not rec.get("present"):
            return _pending(R_EXIT_MISSING)
        if rec.get("reject_reason"):
            return _pending(f"{R_EXIT_INVALID}:{rec['reject_reason']}")
        exit_legs.append(rec)

    # selling what we bought (bid), buying back what we sold (ask)
    credit = 0.0
    exit_detail = []
    fee_legs: list[dict[str, float]] = []
    for rec in exit_legs:
        entry_leg = entry_legs[rec["contract_id"]]
        if rec["role"] == "buy":
            px = float(rec["bid"])        # long leg sold at the bid -> inflow
            entry_px = float(entry_leg["ask"])
            credit += px
        else:
            px = float(rec["ask"])        # short leg bought back at the ask -> outflow
            entry_px = float(entry_leg["bid"])
            credit -= px
        entry_spread = round(float(entry_leg["ask"]) - float(entry_leg["bid"]), 6)
        exit_spread = round(float(rec["ask"]) - float(rec["bid"]), 6)
        fee_legs.append({"entry_spread": entry_spread, "exit_spread": exit_spread})
        exit_detail.append({**{k: rec[k] for k in
                               ("contract_id", "role", "bid", "ask", "bid_size", "ask_size",
                                "utc_exchange_ts", "utc_receipt_ts", "quote_age_seconds")},
                            "exit_price_per_share": px, "entry_price_per_share": entry_px})
    credit = round(credit, 6)
    gross = round((credit - debit) * mult * qty, 6)
    fees = package_fees(fee_legs, qty)
    dec = dict(base)
    dec.update({
        "status": "closed",
        "reject_reason": None,
        "exit_credit_per_share": credit,
        "exit_prices": exit_detail,
        "fees_usd": fees,
        "exit_at_utc": max(str(l["utc_receipt_ts"]) for l in exit_legs),
        "gross_pnl_usd": gross,
        "net_pnl_usd": round(gross - fees, 6),
    })
    led = {
        "run_id": run_id,
        "signal_date": signal_date.isoformat(),
        "package_id": package["package_id"],
        "contract_ids": base["contract_ids"],
        "qty": qty,
        "entry_window": WINDOW_LABELS["094000"],
        "exit_window": WINDOW_LABELS["155000"],
        "entry_debit_per_share": debit,
        "exit_credit_per_share": credit,
        "gross_pnl_usd": gross,
        "fees_usd": fees,
        "net_pnl_usd": round(gross - fees, 6),
        "status": "closed",
        "flag": None,
        "exit_reason": None,
        "note": None,
    }
    return dec, led


def _contracts_overlap(a: dict[str, Any], b: dict[str, Any]) -> bool:
    ca = set(a.get("contract_ids") or [])
    cb = set(b.get("contract_ids") or [])
    return bool(ca and cb and ca & cb)


def merge_rows(existing: list[dict[str, Any]], new_rows: Sequence[dict[str, Any]],
               key_fn) -> tuple[list[dict[str, Any]], int]:
    """Dedupe by (run_id, window, contract_id): existing rows win.

    Returns (merged, n_duplicates_dropped).
    """
    merged = list(existing)
    dropped = 0
    for row in new_rows:
        key = key_fn(row)
        if any(key_fn(e) == key for e in merged):
            dropped += 1
            continue
        scope = [e for e in merged
                 if e.get("run_id") == row.get("run_id")
                 and e.get("window_key", row.get("window_key")) == row.get("window_key")]
        if any(_contracts_overlap(e, row) for e in scope):
            dropped += 1
            continue
        merged.append(row)
    return merged, dropped


# ---------------------------------------------------------------------------
# proposal #4 earnings module
# ---------------------------------------------------------------------------
PLACEBO_OFFSET_DAYS = 28          # matched non-event control, calendar days
EARN_DEADLINE_ET = (15, 30)       # schedule must be known by E-1 15:30 ET
EARN_CAPTURE_ET = (15, 40)        # E-1 and E captures
CORPORATE_ACTION_STATUS = "TODO_UNVERIFIED"
MULTIPLIER_STATUS = "TODO_UNVERIFIED"


def load_earnings_registry(data_root: str | Path | None = None,
                           ten: Sequence[str] = sig.TEN) -> list[dict[str, Any]]:
    """Confirmed after-close (AMC) schedules for the Ten names.

    Source: data/earnings_sp500.parquet (release datetimes with UTC offset).
    The as-known timestamp is not in the data, so every entry carries
    known_as_of=None -> eligibility stays TODO_UNVERIFIED (never assumed).
    """
    root = Path(data_root) if data_root else DEFAULT_DATA_ROOT
    out: list[dict[str, Any]] = []
    try:
        import pandas as p

        frame = p.read_parquet(root / "earnings_sp500.parquet")
    except Exception:  # noqa: BLE001 - registry simply stays empty
        return out
    ten = set(ten)
    for row in frame.itertuples(index=False):
        if str(row.symbol) not in ten:
            continue
        try:
            ts = _datetime.fromisoformat(str(row.datetime))
        except ValueError:
            continue
        local = ts.astimezone(cal.NY)
        if local.hour < 16:          # before 16:00 ET is not after-close
            continue
        out.append({
            "symbol": str(row.symbol),
            "earn_date": local.date().isoformat(),
            "release_utc": cal.iso_z(ts.astimezone(UTC)),
            "release_et": local.strftime("%Y-%m-%d %H:%M ET"),
            "timing": "AMC",
            "confirmed": True,               # schedule row present in source data
            "known_as_of": None,             # as-known timestamp MISSING in source
        })
    out.sort(key=lambda e: (e["earn_date"], e["symbol"]))
    return out


def schedule_status(entry: dict[str, Any], signal_date: _date) -> str:
    """Is the schedule known by E-1 15:30 ET?  Never guessed."""
    earn = _date.fromisoformat(str(entry["earn_date"]))
    deadline_day = cal.prev_session(earn)          # E-1 session
    deadline = cal.to_utc(cal.et(deadline_day.year, deadline_day.month, deadline_day.day,
                                 *EARN_DEADLINE_ET))
    known = entry.get("known_as_of")
    if not known:
        return "TODO_UNVERIFIED"          # no as-known timestamp in source data
    known_dt = cal.parse_z(str(known)) if isinstance(known, str) else known
    return "ok" if known_dt <= deadline else "LATE_SCHEDULE"


def earliest_expiry_after(earn_date: _date, expiry_candidates: Sequence[str],
                          min_dte: int = 1, max_dte: int = 3) -> str | None:
    """Earliest listed expiry 1-3 calendar DTE after E (ties: earliest date)."""
    best: str | None = None
    for exp in sorted(set(str(e) for e in expiry_candidates)):
        try:
            d = _date.fromisoformat(exp[:10])
        except ValueError:
            continue
        dte = (d - earn_date).days
        if min_dte <= dte <= max_dte:
            if best is None or d < _date.fromisoformat(best[:10]):
                best = exp
    return best


def placebo_control_day(earn_date: _date) -> _date | None:
    """Non-event control: E + 28 calendar days, moved to a session."""
    cand = earn_date + timedelta(days=PLACEBO_OFFSET_DAYS)
    if not cal.is_session(cand):
        cand = cal.next_session(cand)
    return cand


def earnings_plan(signal_date: _date, registry: Sequence[dict[str, Any]],
                  ten: Sequence[str] = sig.TEN,
                  expiry_candidates: Sequence[str] | None = None) -> dict[str, Any]:
    """What #4 wants captured on `signal_date`.

    * E-1 (session before a confirmed AMC release) and E itself, both at
      15:40 ET, for Ten names whose earliest listed expiry is 1-3 calendar
      DTE after E;
    * a non-event control capture every session (28-day placebo match);
    * corporate-action / multiplier checks stay TODO_UNVERIFIED.
    """
    next_day = cal.next_session(signal_date)
    captures: list[dict[str, Any]] = []
    events_e_minus_1 = [e for e in registry if cal.prev_session(
        _date.fromisoformat(e["earn_date"])) == signal_date]
    events_e = [e for e in registry if e["earn_date"] == signal_date.isoformat()]
    for e in events_e_minus_1:
        earn = _date.fromisoformat(e["earn_date"])
        expiry = earliest_expiry_after(earn, expiry_candidates or [])
        captures.append({
            "symbols": [e["symbol"]],
            "capture_et": f"{signal_date.isoformat()} 15:40",
            "reason": "E-1 pre-announcement (before results)",
            "earn_date": e["earn_date"],
            "earliest_expiry_1_3_dte": expiry,
            "dte": (_date.fromisoformat(expiry[:10]) - earn).days if expiry else None,
            "schedule_status": schedule_status(e, signal_date),
        })
    for e in events_e:
        earn = _date.fromisoformat(e["earn_date"])
        expiry = earliest_expiry_after(earn, expiry_candidates or [])
        captures.append({
            "symbols": [e["symbol"]],
            "capture_et": f"{signal_date.isoformat()} 15:40",
            "reason": "E day, exit before results",
            "earn_date": e["earn_date"],
            "earliest_expiry_1_3_dte": expiry,
            "dte": (_date.fromisoformat(expiry[:10]) - earn).days if expiry else None,
            "schedule_status": schedule_status(e, signal_date),
        })
    event_symbols = {e["symbol"] for e in events_e_minus_1 + events_e}
    controls = [s for s in ten if s not in event_symbols]
    if controls:
        matched = [e["earn_date"] for e in registry
                   if placebo_control_day(_date.fromisoformat(e["earn_date"])) == signal_date]
        captures.append({
            "symbols": controls,
            "capture_et": f"{signal_date.isoformat()} 15:40",
            "reason": "non-event control day (28-day placebo)",
            "control_for_earn_dates": matched[:10],
            "matched_count": len(matched),
        })
    return {
        "signal_date": signal_date.isoformat(),
        "next_session": next_day.isoformat(),
        "deadline_rule": "schedule must be known by E-1 15:30 ET",
        "captures": captures,
        "registry_size": len(registry),
        "corporate_action_check": CORPORATE_ACTION_STATUS,
        "multiplier_check": MULTIPLIER_STATUS,
        "note": ("expiry candidates not available offline -> earliest 1-3 DTE "
                 "expiry stays None until an option listing source is authorized"),
    }


# ---------------------------------------------------------------------------
# session orchestration
# ---------------------------------------------------------------------------
def default_run_id(signal_date: _date, provider: prov.Provider) -> str:
    key = f"{signal_date.isoformat()}|{provider.name}|local_ai_capture"
    return "r" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _window_scheduled(signal_date: _date, window_key: str) -> datetime:
    y, m, d = (int(x) for x in signal_date.isoformat().split("-"))
    hh, mm, ss = WINDOW_ET[window_key]
    return cal.to_utc(cal.et(y, m, d, hh, mm, ss))


# ---------------------------------------------------------------------------
# contract emission for the agent capture path (--emit-contracts)
# ---------------------------------------------------------------------------
def nearest_listed_expiry(signal_date: _date, min_dte: int = 1) -> _date:
    """Nearest listed option expiry with DTE >= min_dte (calendar days).

    DEPRECATED for contract selection: proposals #2/#3 are STRICT 0DTE (the
    only permitted expiry is the session date itself - see same_day_expiry);
    this helper is kept for compatibility and is no longer used to pick a
    contract expiry.

    Offline there is no option-listing source (see README), so 'listed' is
    approximated by US equity session days - SPY weeklies list on every
    session day - and weekends/holidays are skipped via cal.is_session.
    """
    d = signal_date + timedelta(days=1)
    while not cal.is_session(d) or (d - signal_date).days < min_dte:
        d += timedelta(days=1)
    return d


def floor_strike(target: float, strikes: Sequence[float]) -> float | None:
    """'Nearest listed strike <= target': the largest listed strike at or
    below the target (a tie is impossible under the <= constraint)."""
    grid = sorted({float(s) for s in strikes})
    below = [s for s in grid if s <= float(target)]
    return max(below) if below else None


def same_day_expiry(signal_date: _date) -> _date | None:
    """Strict 0DTE: the ONLY expiry proposals #2/#3 may use is the session
    date itself.  Returns the session date when it is a trading session,
    else None - the caller must then emit a selection_error for the arm and
    omit its contracts (never substitute another expiry)."""
    return signal_date if cal.is_session(signal_date) else None


def emit_packages(signal_date: _date, spots: dict[str, dict[str, Any]],
                  signals_record: dict[str, Any],
                  strikes: dict[str, Sequence[float]] | None = None
                  ) -> list[dict[str, Any]]:
    """Contract selection for the agent capture path (--emit-contracts).

    #2 same-day SPXW ATM call + put: root SPXW, expiry = the session date,
       PM settled, multiplier 100, ATM = nearest listed strike to spot,
       ties LOWER.
    #3 SPY put debit vertical: long = nearest listed strike <= 0.995*spot,
       short = nearest listed strike <= 0.98*spot (both floors), distinct
       strikes mandatory (the short steps down on a collision).

    STRICT 0DTE for BOTH arms: the expiry of every contract equals the
    intended trading session date.  When no same-day expiry exists the arm
    carries a selection_error and NO contracts - another expiry is never
    substituted.

    ``strikes`` = {"SPXW": [...], "SPY": [...]} the ACTUAL listed strikes
    (agent-provided via ``--strikes-json``); every selected strike must come
    from that list (nearest, ties lower).  Without it the offline
    calendar-derived grids are used (dry/fixture mode only).

    ``--ingest`` re-derives this same selection, so emit and ingest always
    request the IDENTICAL contract set.  (The offline fixture path keeps
    the frozen nearest-rule vertical of build_packages - see the README
    deviation note; the two paths differ only in #3 strike selection.)
    """
    d = signal_date.isoformat()
    exp = same_day_expiry(signal_date)
    expiry_err: str | None = (
        None if exp is not None
        else f"no same-day (0DTE) expiry listed for session {d}")
    spx = float(spots["SPX"]["value"])
    spy = float(spots["SPY"]["value"])
    spx_grid = list(strikes["SPXW"]) if strikes and strikes.get("SPXW") \
        else default_spxw_grid(spx)
    spy_grid = list(strikes["SPY"]) if strikes and strikes.get("SPY") \
        else default_spy_grid(spy)
    atm = pick_atm_strike(spx, spx_grid)                # nearest, ties LOWER
    long_k = floor_strike(0.995 * spy, spy_grid)
    short_k = floor_strike(0.980 * spy, spy_grid)
    err: str | None = None
    if long_k is None or short_k is None:
        err = "no listed strike at or below the 99.5%/98% targets"
    elif short_k >= long_k:
        below = [s for s in spy_grid if s < long_k]
        short_k = max(below) if below else short_k
        if short_k >= long_k:
            err = "distinct strikes not achievable"
    if expiry_err is not None:
        err = expiry_err if err is None else f"{err}; {expiry_err}"
    spxw_legs: list[dict[str, Any]] = []
    spy_legs: list[dict[str, Any]] = []
    if expiry_err is None:
        spxw_legs = [
            prov.make_contract("SPXW", d, "C", atm, "SPX", settlement="PM",
                               package="spxw_atm", role="buy"),
            prov.make_contract("SPXW", d, "P", atm, "SPX", settlement="PM",
                               package="spxw_atm", role="buy"),
        ]
        if err is None and long_k is not None and short_k is not None:
            spy_legs = [
                prov.make_contract("SPY", d, "P", long_k, "SPY", settlement="PM",
                                   package="spy_put_vertical", role="buy"),
                prov.make_contract("SPY", d, "P", short_k, "SPY", settlement="PM",
                                   package="spy_put_vertical", role="sell"),
            ]
    return [
        {"package_id": "spxw_atm", "signal_name": "correlation", "legs": spxw_legs,
         "selection_error": expiry_err, "spots_used": {"SPX": spx}},
        {"package_id": "spy_put_vertical", "signal_name": "ratio", "legs": spy_legs,
         "selection_error": err, "spots_used": {"SPY": spy}},
    ]


def validate_package_expiry(packages: Sequence[dict[str, Any]],
                            signal_date: _date) -> list[dict[str, Any]]:
    """Ingest guard: every contract must be STRICT 0DTE (expiry == the
    intended session date).  A package holding any other expiry is rejected
    with reason code EXPIRY_MISMATCH and its contracts are OMITTED - the
    wrong expiry is never silently substituted."""
    d = signal_date.isoformat()
    out: list[dict[str, Any]] = []
    for p in packages:
        legs = list(p.get("legs") or [])
        bad = [c for c in legs if str(c.get("expiry")) != d]
        if bad:
            out.append({**p, "legs": [],
                        "selection_error": (
                            f"{R_EXPIRY_MISMATCH}: contract {bad[0].get('contract_id')} "
                            f"expires {bad[0].get('expiry')} != session date {d} "
                            "(strict 0DTE; no substitution)"),
                        "reject_reason": R_EXPIRY_MISMATCH})
        else:
            out.append(dict(p))
    return out


def emit_contracts(signal_date: _date, window_key: str, *,
                   data_root: str | Path | None = None,
                   signals_record: dict[str, Any] | None = None,
                   spots: dict[str, dict[str, Any]] | None = None,
                   strikes: dict[str, Sequence[float]] | None = None,
                   real_mode: bool = False,
                   now: datetime | None = None) -> dict[str, Any]:
    """JSON document for ``--emit-contracts``: the contracts to capture at
    ``window_key`` plus the exact MCP tools + arguments the agent must use
    to resolve them and pull quotes.

    ``spots`` from ``--spot-json`` is the LIVE underlying reference used for
    strike selection; ``strikes`` from ``--strikes-json`` is the ACTUAL
    listed strike list (every selection resolves to a listed strike, nearest,
    ties lower).  ``real_mode`` (--allow-real-root, i.e. output destined for
    data/local_ai_quotes/) REQUIRES a fresh spot reference
    (REFERENCE_STALE / REFERENCE_UNAVAILABLE) and listed strikes
    (LISTED_STRIKES_REQUIRED); the daily-close fallback is dry-only and is
    explicitly labeled synthetic.
    """
    if window_key not in WINDOW_KEYS:
        raise ValueError(f"unknown window {window_key!r} (expected one of {WINDOW_KEYS})")
    root = Path(data_root) if data_root else DEFAULT_DATA_ROOT
    if signals_record is None:
        signals_record = sig.compute_signals(signal_date, root)
    reference: dict[str, Any]
    if spots is None:
        if real_mode:
            raise SystemExit(
                f"{R_REFERENCE_UNAVAILABLE}: real-storage emit (data/local_ai_quotes) "
                "requires a fresh --spot-json {\"SPX\": {...}, \"SPY\": {...}} "
                f"captured within {REFERENCE_MAX_AGE_S:.0f} s; the daily-close "
                "fallback is dry/fixture output only")
        spots = load_reference_spots(root)
        reference = {"mode": "dry_daily_close_synthetic",
                     "note": ("daily-close fallback - explicitly SYNTHETIC, "
                              "dry/fixture output only")}
    elif real_mode or any(isinstance(e, dict) and e.get("ts_utc")
                          for e in spots.values()):
        # a reference carrying ts_utc is a live --spot-json capture: its age
        # is validated here (REFERENCE_STALE / REFERENCE_UNAVAILABLE)
        ages = check_reference_freshness(spots, now=now)
        reference = {"mode": "live_spot_json", "spot_age_seconds": ages}
    else:
        reference = {"mode": "provided_reference"}
    if strikes:
        reference["strikes_source"] = "actual listed strikes (--strikes-json)"
    elif real_mode:
        raise SystemExit(
            f"{R_LISTED_STRIKES_REQUIRED}: real-storage emit requires "
            '--strikes-json {"SPXW": [...], "SPY": [...]} of the ACTUAL listed '
            "strikes (calendar-derived grids are dry-only)")
    else:
        reference["strikes_source"] = "calendar-derived grid (dry mode only)"
    reference["zero_dte"] = ("expiry == session date for both arms; no "
                             "expiry substitution")
    packages = emit_packages(signal_date, spots, signals_record, strikes=strikes)
    scheduled = _window_scheduled(signal_date, window_key)
    entries: list[dict[str, Any]] = []
    for pkg in packages:
        state = _signal_state(signals_record, pkg["signal_name"])
        for leg in pkg["legs"]:
            entries.append({
                "package_id": pkg["package_id"],
                "signal_name": pkg["signal_name"],
                "signal_state": state,
                "role": leg["role"],
                "chain_symbol": leg["root"],
                "underlying": leg["underlying"],
                "expiry": leg["expiry"],
                "strike": leg["strike"],
                "right": leg["right"],
                "multiplier": leg["multiplier"],
                "settlement": leg["settlement"],
                "contract_id": leg["contract_id"],
                "instrument_id": None,        # the agent fills this in (step 1)
                "resolve": {
                    "tool": "mcp__robinhood_trading__get_option_instruments",
                    "args": {
                        "chain_symbol": leg["root"],
                        "expiration_dates": leg["expiry"],   # comma-separated YYYY-MM-DD
                        "strike_price": f"{float(leg['strike']):.4f}",
                        "type": "call" if leg["right"] == "C" else "put",
                    },
                },
            })
    return {
        "format": "local_ai_emit_contracts_v1",
        "signal_date": signal_date.isoformat(),
        "window": WINDOW_LABELS[window_key],
        "window_key": window_key,
        "scheduled_utc": cal.iso_z(scheduled),
        "capture_window_s": CAPTURE_WINDOW_S,
        "spots_used": spots,
        "reference": reference,
        "signal_states": {"correlation": _signal_state(signals_record, "correlation"),
                          "ratio": _signal_state(signals_record, "ratio")},
        "contracts": entries,
        "selection": {
            "spxw_atm": ("same-day SPXW (session date, PM settled, multiplier 100); "
                         "ATM = nearest listed strike to the LIVE spot, ties LOWER"),
            "spy_long": "nearest listed strike <= 0.995 * spot (floor)",
            "spy_short": ("nearest listed strike <= 0.98 * spot (floor); distinct strikes "
                          "mandatory - stepped down when both targets collide"),
            "spy_expiry": ("STRICT 0DTE: expiry == the session date for BOTH arms "
                           "(no DTE >= 1 substitution); a missing same-day expiry "
                           "emits a selection_error and omits the arm's contracts"),
            "reference": ("strike selection uses the LIVE --spot-json spot "
                          "(<= " f"{REFERENCE_MAX_AGE_S:.0f} s old) and the "
                          "--strikes-json listed strikes in real mode"),
        },
        "selection_errors": {p["package_id"]: p["selection_error"] for p in packages
                             if p.get("selection_error")},
        "resolve_hint": {
            "tools": ["mcp__robinhood_trading__get_option_instruments",
                      "mcp__robinhood_trading__get_option_quotes"],
            "step1": {
                "tool": "mcp__robinhood_trading__get_option_instruments",
                "args": {"chain_symbol": "<entry.chain_symbol>",
                         "expiration_dates": "<entry.expiry, comma-separated YYYY-MM-DD>",
                         "strike_price": "<entry.strike as string, e.g. '7300.0000'>",
                         "type": "call | put"},
                "note": ("one call per contract - the exact values are already in each "
                         "entry's resolve.args; keep the instrument UUID of the result "
                         "matching chain_symbol/expiration/strike/type and fill it into "
                         "that entry's instrument_id"),
            },
            "step2": {
                "tool": "mcp__robinhood_trading__get_option_quotes",
                "args": {"instrument_ids": ["<instrument_id of each contract>"]},
                "note": (f"one call for all contracts, inside the capture window "
                         f"{WINDOW_LABELS[window_key]} +/- {CAPTURE_WINDOW_S} s ET "
                         f"(scheduled {cal.iso_z(scheduled)}); receipt must land within "
                         f"{CAPTURE_WINDOW_S} s of the scheduled time"),
            },
            "step3": ("save the raw get_option_quotes response JSON VERBATIM to "
                      "<name>.json - top level {\"data\": {\"results\": [{\"quote\": ..., "
                      "\"close\": ...}]}} - never reformat it (prices are strings, "
                      "updated_at has nanoseconds)"),
            "step4": ("save this document with instrument_id filled in as <name>.map.json "
                      "next to the response file (auto-discovered), or copy its entries "
                      "into a top-level \"instrument_map\": {contract_id: instrument_id} "
                      "key inside the response file; include \"receipt_utc\": <UTC ISO "
                      "time the response was saved> so age and delay_seconds are measured "
                      "from the file receipt"),
            "step5": ("python collector.py --provider robinhood --ingest <name>.json "
                      f"--date {signal_date.isoformat()} --window {window_key} "
                      "--out <collector>/dry_run_robinhood"),
            "settlement_note": ("PM settled per build spec; use "
                                "mcp__robinhood_trading__get_option_chains to verify "
                                "settle_on_open on the chain before trusting the root"),
        },
        "entitlement_note": ("quotes are single-venue (consolidated_nbbo=false), "
                             "current-only (historical=false) and agent-captured "
                             "(script_callable=false); delay_seconds = receipt_utc - "
                             "updated_at and is validated at <= 2 s"),
    }


def _select_and_capture(store: SessionStore, provider: prov.Provider, signal_date: _date,
                        window_key: str, base_packages: list[dict[str, Any]],
                        states: dict[str, str], run_id: str, clock: Any,
                        spots: dict[str, dict[str, Any]],
                        reselect: bool = True) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """Capture one window and build raw records for every required contract.

    Entry window (09:40): two-phase selection - probe with the pre-open
    reference spot, then rebuild from the contemporaneous underlying_ref and
    (if the contract set changed) re-request, so ATM strikes reference the
    contemporaneous midpoint.  Exit window (15:50): the exact opening
    contracts are retained from the entry raw file.

    reselect=False (Robinhood file ingest): the contract set comes from the
    emitted/agent-captured package list and is NEVER rebuilt mid-capture,
    so the ingest requests exactly the contracts the agent quoted.
    """
    scheduled = _window_scheduled(signal_date, window_key)
    packages = base_packages
    contracts = flatten_packages(packages)
    quotes, meta = request_snapshot(provider, scheduled, contracts, store, window_key, clock)

    if window_key == "094000" and reselect and quotes is not None:
        # contemporaneous underlying references from the probe snapshot
        refs: dict[str, list[float]] = {}
        for q in quotes:
            if q.get("underlying_ref") is not None:
                refs.setdefault(q.get("underlying", ""), []).append(float(q["underlying_ref"]))
        spx_spot = (sum(refs["SPX"]) / len(refs["SPX"]) if refs.get("SPX")
                    else float(spots["SPX"]["value"]))
        spy_spot = (sum(refs["SPY"]) / len(refs["SPY"]) if refs.get("SPY")
                    else float(spots["SPY"]["value"]))
        final_packages = build_packages(signal_date, spx_spot, spy_spot)
        if {c["contract_id"] for c in flatten_packages(final_packages)} != \
           {c["contract_id"] for c in contracts}:
            packages = final_packages
            contracts = flatten_packages(packages)
            quotes2, meta2 = request_snapshot(provider, scheduled, contracts, store,
                                              window_key, clock)
            if quotes2 is not None:
                # accumulate both requests' counters (the retry/disconnect from
                # the probe request must not be lost)
                meta2["disconnects"] = meta.get("disconnects", 0) + meta2.get("disconnects", 0)
                meta2["attempts"] = meta.get("attempts", 0) + meta2.get("attempts", 0)
                if meta.get("last_error") and not meta2.get("last_error"):
                    meta2["last_error"] = meta["last_error"]
                quotes, meta = quotes2, meta2
            else:
                quotes = None
                meta2["disconnects"] = meta.get("disconnects", 0) + meta2.get("disconnects", 0)
                meta2["attempts"] = meta.get("attempts", 0) + meta2.get("attempts", 0)
                meta = meta2

    now = cal.parse_z(meta["request_utc"]) if meta.get("request_utc") else clock.now()
    # file-ingest providers anchor the age rule at the FILE's receipt time
    validate_now = getattr(provider, "last_receipt_utc", None)
    by_id, dupes = dedupe_quotes(quotes or [])
    absent_reason = R_NO_SNAPSHOT if quotes is None else R_MISSING_QUOTE
    records: list[dict[str, Any]] = []
    for pkg in packages:
        state = states.get(pkg["signal_name"], sig.STATE_UNKNOWN)
        for c in pkg["legs"]:
            q = by_id.get(c["contract_id"])
            records.append(_record(c, q, run_id=run_id, signal_date=signal_date,
                                   window_key=window_key, scheduled=scheduled, now=now,
                                   signal_state=state, provider=provider,
                                   present=q is not None,
                                   absent_reason=absent_reason,
                                   validate_now=validate_now))
    meta = dict(meta)
    meta["duplicate_packets"] = dupes
    meta["contracts_requested"] = len(contracts)
    meta["contracts_quoted"] = len(by_id)
    return records, meta, packages


def run_session(signal_date: _date, provider: prov.Provider, out_root: str | Path,
                *, signals_record: dict[str, Any] | None = None,
                spots: dict[str, dict[str, Any]] | None = None,
                data_root: str | Path | None = None,
                run_id: str | None = None, windows: Sequence[str] = WINDOW_KEYS,
                live: bool = False, clock: Any | None = None,
                registry: Sequence[dict[str, Any]] | None = None,
                expiry_candidates: Sequence[str] | None = None,
                qty: int = QTY,
                base_packages: list[dict[str, Any]] | None = None,
                reselect: bool = True,
                ingest_validate: bool = False) -> dict[str, Any]:
    """Run (or restart) the collector for one session day.  Read-only.

    base_packages: caller-supplied package/contract selection (the Robinhood
    file ingest passes the emitted contract set); default is the offline
    build_packages() selection.  reselect=False disables the entry-window
    probe->rebuild->re-request phase so an ingested file is matched against
    exactly the contracts that were emitted/captured.

    ingest_validate=True (the --ingest path): every package runs through the
    validate_ingest_package checklist (audit #4) and every contract must be
    strict 0DTE (validate_package_expiry, EXPIRY_MISMATCH).
    """
    out_root = Path(out_root)
    if isinstance(provider, prov.FixtureProvider) or getattr(provider, "synthetic", False):
        real = DEFAULT_OUT_ROOT.resolve()
        rp = out_root.resolve()
        if rp == real or real in rp.parents:
            raise SystemExit("refusing: synthetic fixture quotes must never be written "
                             "into data/local_ai_quotes/; pass --out <collector>/dry_run")
    store = SessionStore(out_root, signal_date)
    store.ensure()
    run_id = run_id or default_run_id(signal_date, provider)

    data_root = Path(data_root) if data_root else DEFAULT_DATA_ROOT
    if signals_record is None:
        signals_record = sig.compute_signals(signal_date, data_root)
    if spots is None:
        spots = load_reference_spots(data_root)

    if base_packages is None:
        base_packages = build_packages(signal_date, float(spots["SPX"]["value"]),
                                       float(spots["SPY"]["value"]))
    # strict 0DTE for BOTH strategies: any contract whose expiry differs
    # from the session date rejects its package (EXPIRY_MISMATCH), never
    # substituted
    base_packages = validate_package_expiry(base_packages, signal_date)
    states = {"correlation": _signal_state(signals_record, "correlation"),
              "ratio": _signal_state(signals_record, "ratio")}
    registry_rows = load_earnings_registry(data_root) if registry is None else list(registry)

    if clock is None:
        clock = VirtualClock(_window_scheduled(signal_date, "094000")) if not live else LiveClock()

    summary: dict[str, Any] = {
        "signal_date": signal_date.isoformat(),
        "run_id": run_id,
        "provider": provider.name,
        "entitlement": dict(provider.entitlement),
        "out_root": str(store.root),
        "signals": signals_record,
        "spots_used": spots,
        "windows": {},
        "decisions": [],
        "ledger": [],
        "files": {"raw": [], "decisions": None, "disconnects": None},
        "duplicates_dropped": 0,
        "earnings_plan": earnings_plan(signal_date, registry_rows,
                                       expiry_candidates=expiry_candidates),
        "corporate_action_check": CORPORATE_ACTION_STATUS,
        "multiplier_check": MULTIPLIER_STATUS,
        "mode": "live" if live else "dry/virtual",
    }

    window_records: dict[str, list[dict[str, Any]]] = {}
    window_meta: dict[str, dict[str, Any]] = {}
    window_packages: dict[str, list[dict[str, Any]]] = {}

    for wk in windows:
        scheduled = _window_scheduled(signal_date, wk)
        if clock.now() < scheduled:
            # subscribe/wait until the window opens (live sleeps, virtual jumps)
            clock.advance((scheduled - clock.now()).total_seconds())
        if store.has_raw(run_id, wk):
            raw = store.read_raw(run_id, wk)
            records = list(raw.get("records", []))
            meta = dict(raw.get("capture", {}))
            meta["status"] = meta.get("status", "ok")
            meta["deduplicated_restart"] = True
            packages = _packages_from_raw(raw) or base_packages
            status = "deduplicated_restart"
        else:
            if wk == "094000":
                records, meta, packages = _select_and_capture(
                    store, provider, signal_date, wk, base_packages, states,
                    run_id, clock, spots, reselect=reselect)
            else:
                # retain the exact opening contracts when the entry raw exists
                packages = base_packages
                if store.has_raw(run_id, "094000"):
                    entry_raw = store.read_raw(run_id, "094000")
                    packages = _packages_from_raw(entry_raw) or base_packages
                records, meta, packages = _select_and_capture(
                    store, provider, signal_date, wk, packages, states, run_id, clock, spots,
                    reselect=reselect)
            raw_payload = {
                "format": "local_ai_quotes_raw_v1",
                "signal_date": signal_date.isoformat(),
                "run_id": run_id,
                "window": WINDOW_LABELS[wk],
                "window_key": wk,
                "scheduled_utc": cal.iso_z(scheduled),
                "provider": provider.name,
                "entitlement": dict(provider.entitlement),
                "delay_seconds": provider.entitlement.get("delay_seconds"),
                "signal_states": states,
                "capture": meta,
                "duplicate_packets": meta.get("duplicate_packets", 0),
                "packages": [{"package_id": p["package_id"],
                              "signal_name": p.get("signal_name"),
                              "selection_error": p.get("selection_error"),
                              "reject_reason": p.get("reject_reason"),
                              "legs": [c["contract_id"] for c in p.get("legs", [])]}
                             for p in packages],
                "records": records,
                "written_utc": cal.iso_z(datetime.now(UTC)),
                "immutability": "write-once; restarts dedupe by (run_id, window, contract_id)",
            }
            try:
                store.write_raw(run_id, wk, raw_payload)
                status = meta.get("status", "ok")
            except FileExistsError:
                # concurrent restart won the race: keep theirs, never overwrite
                raw = store.read_raw(run_id, wk)
                records = list(raw.get("records", []))
                meta = dict(raw.get("capture", {}))
                meta["deduplicated_restart"] = True
                packages = _packages_from_raw(raw) or base_packages
                status = R_DUPLICATE
        window_records[wk] = records
        window_meta[wk] = meta
        window_packages[wk] = packages
        summary["files"]["raw"].append(str(store.raw_path(run_id, wk)))
        summary["windows"][wk] = {
            "label": WINDOW_LABELS[wk],
            "scheduled_utc": cal.iso_z(scheduled),
            "status": status,
            "capture_status": meta.get("status"),
            "attempts": meta.get("attempts"),
            "disconnects": meta.get("disconnects"),
            "within_30s": meta.get("within_30s"),
            "duplicate_packets": meta.get("duplicate_packets", 0),
            "contracts": len(records),
            "quoted": sum(1 for r in records if r.get("present")),
            "rejected": sum(1 for r in records if r.get("reject_reason")),
        }

    # ---- decisions + ledger (derived, deduped on restart) --------------
    existing = store.read_decisions()
    decision_key = lambda r: (r.get("run_id"), r.get("window_key"), r.get("package_id"))  # noqa: E731
    ledger_key = lambda r: (r.get("run_id"), r.get("package_id"))  # noqa: E731

    new_decisions: list[dict[str, Any]] = []
    new_ledger: list[dict[str, Any]] = []
    entry_rows_by_pkg: dict[str, dict[str, Any]] = {}
    for row in existing["decisions"]:
        if row.get("window_key") == "094000":
            entry_rows_by_pkg[row.get("package_id")] = row

    if "094000" in windows:
        for pkg in window_packages["094000"]:
            row = decide_entry(pkg, window_records["094000"], window_meta["094000"],
                               signals_record, run_id, signal_date, provider.name,
                               provider.entitlement, qty, ingest=ingest_validate)
            new_decisions.append(row)
            entry_rows_by_pkg[pkg["package_id"]] = row

    if "155000" in windows:
        for pkg in window_packages["155000"]:
            entry_row = entry_rows_by_pkg.get(pkg["package_id"])
            dec, led = decide_exit(pkg, entry_row, window_records["155000"],
                                   window_meta["155000"], run_id, signal_date,
                                   provider.name, provider.entitlement, due=True, qty=qty,
                                   ingest=ingest_validate)
            new_decisions.append(dec)
            if led is not None:
                new_ledger.append(led)

    merged_decisions, drop_d = merge_rows(existing["decisions"], new_decisions, decision_key)
    merged_ledger, drop_l = merge_rows(existing["ledger"], new_ledger, ledger_key)
    summary["duplicates_dropped"] = drop_d + drop_l

    decisions_doc = {
        "format": "local_ai_quotes_decisions_v1",
        "signal_date": signal_date.isoformat(),
        "run_id": run_id,
        "provider": provider.name,
        "generated_utc": cal.iso_z(datetime.now(UTC)),
        "signal_states": states,
        "decisions": merged_decisions,
        "ledger": merged_ledger,
        "duplicates_dropped_this_run": drop_d + drop_l,
        "corporate_action_check": CORPORATE_ACTION_STATUS,
        "multiplier_check": MULTIPLIER_STATUS,
    }
    store.write_decisions(decisions_doc)
    summary["files"]["decisions"] = str(store.decisions_path)
    if store.disconnects_path.exists():
        summary["files"]["disconnects"] = str(store.disconnects_path)
        summary["disconnect_lines"] = sum(
            1 for _ in store.disconnects_path.open("r", encoding="utf-8"))
    else:
        summary["disconnect_lines"] = 0
    summary["decisions"] = merged_decisions
    summary["ledger"] = merged_ledger
    summary["raw_records"] = window_records
    summary["raw_files"] = [str(store.raw_path(run_id, wk)) for wk in windows]
    return summary


def _packages_from_raw(raw: dict[str, Any]) -> list[dict[str, Any]]:
    """Rebuild package/contract definitions from a raw snapshot so later
    windows (and restarts) work with the EXACT captured contracts."""
    records = raw.get("records", [])
    by_pkg: dict[str, list[dict[str, Any]]] = {}
    meta: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for p in raw.get("packages", []):
        pid = p.get("package_id")
        meta[pid] = p
        by_pkg.setdefault(pid, [])
        order.append(pid)
    for r in records:
        pkg = r.get("package") or ""
        by_pkg.setdefault(pkg, []).append(r)
    out: list[dict[str, Any]] = []
    for pkg_id in order + [k for k in by_pkg if k not in order]:
        recs = by_pkg.get(pkg_id, [])
        info = meta.get(pkg_id) or {}
        if not recs and pkg_id not in meta:
            continue                      # unknown package, nothing to rebuild
        legs = [{
            "contract_id": r["contract_id"], "root": r["root"], "expiry": r["expiry"],
            "strike": r["strike"], "right": r["right"], "multiplier": r["multiplier"],
            "underlying": r.get("underlying", ""), "settlement": r.get("settlement", "PM"),
            "package": pkg_id, "role": r.get("role", "buy"),
        } for r in recs]
        out.append({
            "package_id": pkg_id,
            "signal_name": info.get("signal_name")
            or ("correlation" if pkg_id == "spxw_atm" else "ratio"),
            "legs": legs,
            "selection_error": info.get("selection_error"),
            "reject_reason": info.get("reject_reason"),
            "spots_used": {},
        })
    return out


# ---------------------------------------------------------------------------
# rendering / CLI
# ---------------------------------------------------------------------------
def render_summary(summary: dict[str, Any]) -> list[str]:
    s = summary
    lines: list[str] = []
    lines.append(f"=== local_ai quote collector dry run | {s['signal_date']} | "
                 f"provider={s['provider']} | mode={s['mode']} ===")
    lines.append(f"run_id={s['run_id']}  out_root={s['out_root']}")
    sigrec = s["signals"]
    corr, ratio = sigrec["correlation"], sigrec["ratio"]
    if corr["eligible"]:
        lines.append(f"signal #2 correlation: {corr['state']}  mean={corr['raw']['mean_pearson']:.4f} "
                     f"pairs={corr['raw']['n_pairs']} window={corr['raw']['window']} "
                     f"as_of={corr['as_of']}")
    else:
        lines.append(f"signal #2 correlation: {corr['state']}  (not eligible: {corr['reason']})")
    if ratio["eligible"]:
        raw = ratio["raw"]
        lines.append(f"signal #3 ratio:      {ratio['state']}  VIX={raw['vix']} "
                     f"VIX3M={raw['vix3m']} ratio={raw['ratio']:.4f} as_of={ratio['as_of']}")
    else:
        lines.append(f"signal #3 ratio:      {ratio['state']}  (not eligible: {ratio['reason']})")
    lines.append(f"reference spots: SPX={s['spots_used'].get('SPX')} | "
                 f"SPY={s['spots_used'].get('SPY')}")
    for wk in sorted(s["windows"]):
        w = s["windows"][wk]
        lines.append(f"window {w['label']} ({wk}): status={w['status']} "
                     f"capture={w['capture_status']} attempts={w['attempts']} "
                     f"disconnects={w['disconnects']} within_30s={w['within_30s']} "
                     f"contracts={w['contracts']} quoted={w['quoted']} "
                     f"rejected={w['rejected']} dup_packets={w['duplicate_packets']}")
    # per-contract capture lines (compact; missing legs shown with their reason)
    raw_records = s.get("raw_records") or {}
    for wk in sorted(raw_records):
        for rec in raw_records[wk]:
            if rec.get("present"):
                lines.append(f"  [{WINDOW_LABELS[wk]}] {rec['contract_id']} {rec['role']} "
                             f"bid={rec['bid']} ask={rec['ask']} "
                             f"sz={rec['bid_size']}/{rec['ask_size']} "
                             f"age={rec['quote_age_seconds']}s "
                             f"ref={rec['underlying_ref']} signal={rec['signal']} "
                             f"reject={rec['reject_reason']}")
            else:
                lines.append(f"  [{WINDOW_LABELS[wk]}] {rec['contract_id']} MISSING "
                             f"({rec['reject_reason']})")
    lines.append("decisions:")
    for dec in s["decisions"]:
        extra = ""
        if dec.get("entry_debit_per_share") is not None and dec["window_key"] == "094000":
            extra = f" debit={dec['entry_debit_per_share']}/sh fees={dec['fees_usd']}"
        if dec.get("exit_credit_per_share") is not None:
            extra += f" credit={dec['exit_credit_per_share']}/sh net={dec.get('net_pnl_usd')}"
        lines.append(f"  {dec['window']} {dec['package_id']}: signal={dec.get('signal_state')} "
                     f"status={dec['status']} reason={dec['reject_reason']}{extra}")
    if s["ledger"]:
        lines.append("ledger:")
        for led in s["ledger"]:
            lines.append(f"  {led['package_id']}: status={led['status']} flag={led['flag']} "
                         f"debit={led['entry_debit_per_share']} gross={led['gross_pnl_usd']} "
                         f"net={led['net_pnl_usd']} exit_reason={led['exit_reason']}")
    else:
        lines.append("ledger: empty (no package entered)")
    ep = s["earnings_plan"]
    lines.append(f"earnings #4: registry={ep['registry_size']} entries, "
                 f"captures_planned={len(ep['captures'])}, "
                 f"corporate_action={ep['corporate_action_check']}, "
                 f"multiplier={ep['multiplier_check']}")
    for cap in ep["captures"]:
        syms = cap["symbols"]
        shown = ",".join(syms[:3]) + (f"+{len(syms) - 3}" if len(syms) > 3 else "")
        extra = ""
        if cap.get("earliest_expiry_1_3_dte"):
            extra += f" expiry={cap['earliest_expiry_1_3_dte']}(DTE {cap.get('dte')})"
        if cap.get("schedule_status"):
            extra += f" schedule={cap['schedule_status']}"
        lines.append(f"  #4 {cap['capture_et']} [{shown}] {cap['reason']}{extra}")
    lines.append(f"disconnect log: {s['disconnect_lines']} event(s) "
                 f"-> {s['files'].get('disconnects') or 'none (no disconnects)'}")
    lines.append(f"duplicates dropped by dedupe: {s['duplicates_dropped']}")
    lines.append("files written:")
    for f in s["files"]["raw"]:
        lines.append(f"  raw      {f}")
    lines.append(f"  decisions {s['files']['decisions']}")
    if s["files"].get("disconnects"):
        lines.append(f"  log      {s['files']['disconnects']}")
    ent = s["entitlement"]
    lines.append(f"entitlement: vendor={ent.get('vendor')} delay={ent.get('delay_seconds')}s "
                 f"consolidated_nbbo={ent.get('consolidated_nbbo')} historical={ent.get('historical')} "
                 f"script_callable={ent.get('script_callable')} quotes={ent.get('quotes')}")
    lines.append("NO LIVE ACTIVATION: fixtures only; no orders, no broker, no scheduling created.")
    return lines


def _run_ingest(args: Any, signal_date: _date) -> int:
    """``--provider robinhood --ingest <file>``: validate an agent-saved MCP
    response through the EXISTING rules and persist it like any capture
    (immutable raw + derived decisions + ledger; reject with reason codes,
    never fabricate a quote)."""
    if args.provider != "robinhood":
        raise SystemExit("--ingest requires --provider robinhood (MCP quotes are "
                         "captured by an agent and read from a file)")
    if args.live:
        raise SystemExit("--live only applies to --provider lse")
    if args.window is None:
        raise SystemExit("--ingest requires --window 094000 or 155000")
    ingest_path = Path(args.ingest)
    if not ingest_path.exists():
        raise SystemExit(f"--ingest file not found: {ingest_path}")
    data_root = Path(args.data_root) if args.data_root else None
    try:
        provider = prov.RobinhoodFileProvider(ingest_path,
                                              map_path=Path(args.map) if args.map else None)
    except (OSError, ValueError) as exc:
        raise SystemExit(f"cannot read --ingest/--map file: {exc}")
    signals_record = sig.compute_signals(signal_date, data_root or DEFAULT_DATA_ROOT)
    # ---- live underlying reference + listed strikes (audit #3) ---------
    # real storage (data/local_ai_quotes, --allow-real-root) REQUIRES a
    # fresh --spot-json and the actual --strikes-json; the daily-close
    # fallback is dry/fixture output only
    real_mode = bool(args.allow_real_root)
    if getattr(args, "spot_json", None):
        spots = load_spot_reference(args.spot_json)
    elif real_mode:
        raise SystemExit(
            f"{R_REFERENCE_UNAVAILABLE}: real-storage ingest "
            "(data/local_ai_quotes) requires a fresh --spot-json "
            '{"SPX": {"value": ..., "ts_utc": ...}, "SPY": {...}} captured '
            f"within {REFERENCE_MAX_AGE_S:.0f} s; the daily-close fallback "
            "is dry/fixture output only")
    else:
        spots = load_reference_spots(data_root)
    if getattr(args, "strikes_json", None):
        strikes = load_strikes_reference(args.strikes_json)
    elif real_mode:
        raise SystemExit(
            f"{R_LISTED_STRIKES_REQUIRED}: real-storage ingest requires "
            '--strikes-json {"SPXW": [...], "SPY": [...]} of the ACTUAL '
            "listed strikes (calendar-derived grids are dry-only)")
    else:
        strikes = None
    # the SAME selection --emit-contracts printed: emit and ingest must
    # request the identical contract set (strict 0DTE, EXPIRY_MISMATCH guard)
    packages = emit_packages(signal_date, spots, signals_record, strikes=strikes)
    packages = validate_package_expiry(packages, signal_date)
    out_root = Path(args.out) if args.out else (HERE / "dry_run_robinhood")
    real = DEFAULT_OUT_ROOT.resolve()
    rp = out_root.resolve()
    if rp == real or real in rp.parents:
        if provider.synthetic:
            raise SystemExit("refusing: fixture-derived ingest output must never be "
                             "written into data/local_ai_quotes/; pass "
                             "--out <collector>/dry_run_robinhood")
        if not args.allow_real_root:
            raise SystemExit("refusing: pass --allow-real-root to store a REAL capture in "
                             "data/local_ai_quotes/, or --out <collector>/dry_run_robinhood")
    summary = run_session(signal_date, provider, out_root,
                          signals_record=signals_record, spots=spots,
                          data_root=data_root, run_id=args.run_id,
                          windows=(args.window,), live=False,
                          base_packages=packages, reselect=False,
                          ingest_validate=True)
    for line in render_summary(summary):
        print(line)
    print(f"ingest file: {ingest_path}")
    print(f"instrument map: {provider.map_file or provider.map_path or 'MISSING'}")
    print(f"receipt_utc: {cal.iso_z(provider.last_receipt_utc) if provider.last_receipt_utc else 'n/a'}"
          " (age/delay anchor)")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only US options quote collector (no orders, no broker).")
    ap.add_argument("--date", default=None,
                    help="session date YYYY-MM-DD (default: next session after today)")
    ap.add_argument("--provider", default="fixture", choices=["fixture", "lse", "robinhood"])
    ap.add_argument("--live", action="store_true",
                    help="allow the read-only LSE chain pull (default OFF)")
    ap.add_argument("--out", default=None,
                    help="storage root (default data/local_ai_quotes; use collector/dry_run "
                         "for fixture runs)")
    ap.add_argument("--run-id", default=None)
    ap.add_argument("--data-root", default=None)
    ap.add_argument("--window", default=None, choices=list(WINDOW_KEYS),
                    help="capture a single window (live deployments schedule one run per window)")
    ap.add_argument("--emit-contracts", action="store_true",
                    help="print the contracts + MCP resolve hint for --date/--window as JSON and exit")
    ap.add_argument("--ingest", default=None,
                    help="agent-saved Robinhood MCP get_option_quotes response JSON "
                         "(requires --provider robinhood and --window)")
    ap.add_argument("--map", default=None,
                    help="instrument-map sidecar for --ingest (default: <name>.map.json "
                         "auto-discovered next to the response file)")
    ap.add_argument("--allow-real-root", action="store_true",
                    help="permit --ingest output under data/local_ai_quotes/ (real captures "
                         "only; fixture-derived files are always refused)")
    ap.add_argument("--spot-json", default=None,
                    help="agent-captured LIVE underlying reference for --emit-contracts/"
                         "--ingest: {\"SPX\": {\"value\": <float>, \"ts_utc\": \"<ISO8601>\"}, "
                         "\"SPY\": {...}}; must be <= 30 s old (REFERENCE_STALE), is "
                         "REQUIRED with --allow-real-root (REFERENCE_UNAVAILABLE)")
    ap.add_argument("--strikes-json", default=None,
                    help="agent-fetched ACTUAL listed strikes for --emit-contracts/"
                         "--ingest: {\"SPXW\": [...], \"SPY\": [...]}; REQUIRED with "
                         "--allow-real-root (LISTED_STRIKES_REQUIRED)")
    args = ap.parse_args(list(argv) if argv is not None else None)

    if args.date:
        signal_date = _date.fromisoformat(args.date)
    else:
        today = datetime.now(cal.NY).date()
        signal_date = cal.next_session(today) if not cal.is_session(today) else today
    if not cal.is_session(signal_date):
        raise SystemExit(f"{signal_date.isoformat()} is not a US equity session "
                         f"(holiday/weekend) - nothing to capture")

    # ---- agent capture path: emit contracts / ingest a saved MCP file ----
    if args.emit_contracts and args.ingest:
        raise SystemExit("--emit-contracts and --ingest cannot be combined")
    if (args.spot_json or args.strikes_json) and \
            not (args.emit_contracts or args.ingest):
        raise SystemExit("--spot-json/--strikes-json apply to --emit-contracts "
                         "and --ingest only")
    if args.emit_contracts:
        if args.window is None:
            raise SystemExit("--emit-contracts requires --window 094000 or 155000")
        real_mode = bool(args.allow_real_root)
        # live reference: parsed + freshness-checked here (REFERENCE_STALE /
        # REFERENCE_UNAVAILABLE); required outright in real mode
        spots = load_spot_reference(args.spot_json) if args.spot_json else None
        if spots is None and real_mode:
            raise SystemExit(
                f"{R_REFERENCE_UNAVAILABLE}: --emit-contracts for real storage "
                "(--allow-real-root -> data/local_ai_quotes) requires a fresh "
                "--spot-json captured within "
                f"{REFERENCE_MAX_AGE_S:.0f} s; the daily-close fallback is "
                "dry/fixture output only")
        strikes = load_strikes_reference(args.strikes_json) if args.strikes_json \
            else None
        if strikes is None and real_mode:
            raise SystemExit(
                f"{R_LISTED_STRIKES_REQUIRED}: --emit-contracts for real storage "
                "requires --strikes-json {\"SPXW\": [...], \"SPY\": [...]} of the "
                "ACTUAL listed strikes")
        doc = emit_contracts(signal_date, args.window,
                             data_root=Path(args.data_root) if args.data_root else None,
                             spots=spots, strikes=strikes, real_mode=real_mode)
        print(json.dumps(doc, indent=2, sort_keys=True))
        return 0
    if args.ingest:
        return _run_ingest(args, signal_date)

    if args.provider == "robinhood" and args.live:
        raise SystemExit("--live only applies to --provider lse")
    provider = prov.get_provider(args.provider, live=args.live)

    out_root = Path(args.out) if args.out else DEFAULT_OUT_ROOT
    windows = (args.window,) if args.window else WINDOW_KEYS
    summary = run_session(signal_date, provider, out_root,
                          run_id=args.run_id,
                          data_root=Path(args.data_root) if args.data_root else None,
                          windows=windows, live=args.live)
    for line in render_summary(summary):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
