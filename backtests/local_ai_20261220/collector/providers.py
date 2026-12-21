#!/usr/bin/env python3
"""Read-only quote providers for the local_ai_20261220 collector.

No orders, no broker connections, no payments, no scraping.  Every provider
is passive: it answers ``snapshot(at_utc, contracts)`` with a list of quote
dictionaries and exposes an ``entitlement`` record describing exactly what
the vendor contract allows.

Providers
---------
FixtureProvider     deterministic offline fixtures; replays are byte-identical
                    for the same (date, window, contract) triple.  Synthetic
                    quotes only - NEVER written into data/local_ai_quotes/.
LseChainProvider    read-only wrapper around data/lse_client.py
                    ``_request('/v3/options/chain', {'market':'us_options',
                    'underlying':sym})``.  That endpoint returns last_price /
                    IV / greeks but NO bid/ask, so bid and ask are None and
                    entitlement['quotes'] is False.  Live pulls are guarded
                    by try/except and a ``live`` flag that is OFF by default.
RobinhoodProvider   stub: the real data path is the Robinhood MCP tools,
                    which are callable from an agent, not from a script.
                    snapshot() raises RuntimeError with that message; the
                    entitlement record is filled in from the agent's
                    inspection of get_option_quotes (2026-12-20).
RobinhoodFileProvider  reads the RAW get_option_quotes response an agent
                    saved to a file (plus a contract_id -> instrument_id
                    map) and yields per-contract quotes.  This provider
                    NEVER calls MCP itself (agent-only tool): it only
                    parses a file.  delay_seconds = receipt_utc -
                    updated_at, computed from the file; the vendor's raw
                    price strings and the nanosecond updated_at string are
                    preserved verbatim (no re-formatting loss).
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence
from zoneinfo import ZoneInfo

UTC = timezone.utc
NY = ZoneInfo("America/New_York")

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]              # C:/USA Trading
FIXTURE_DIR = HERE / "fixtures"

# Fixture defaults: last completed daily closes available at build time
# (data/spx_vix_daily.parquet 2026-12-16, data/underlying_daily_long SPY
# 2026-12-15).  They seed synthetic spot references only - they are not
# quotes and are never presented as contemporaneous market data.
DEFAULT_BASE_SPOTS: dict[str, float] = {"SPX": 6974.08, "SPY": 688.57}


def iso_z(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError(f"naive datetime {dt!r}")
    u = dt.astimezone(UTC)
    ms = u.microsecond // 1000
    return f"{u.strftime('%Y-%m-%dT%H:%M:%S')}.{ms:03d}Z"


def occ_symbol(root: str, expiry: str, right: str, strike: float) -> str:
    """OCC option symbol: <root padded to 6><YYMMDD><C|P><strike*1000 zero-padded 8>."""
    y, m, d = expiry.split("-")
    code = f"{root.upper():<6}"[:6]
    return f"{code}{y[2:4]}{m}{d}{right.upper()}{int(round(strike * 1000)):08d}"


def make_contract(root: str, expiry: str, right: str, strike: float,
                  underlying: str, multiplier: int = 100, settlement: str = "PM",
                  package: str = "", role: str = "buy") -> dict[str, Any]:
    return {
        "contract_id": occ_symbol(root, expiry, right, strike),
        "root": root,
        "expiry": expiry,
        "strike": float(strike),
        "right": right.upper(),
        "underlying": underlying,
        "multiplier": int(multiplier),
        "settlement": settlement,
        "package": package,
        "role": role,
    }


# ---------------------------------------------------------------------------
# base class
# ---------------------------------------------------------------------------
class Provider:
    """Passive quote source.  Subclasses set ``name`` and ``entitlement``."""

    name = "base"
    entitlement: dict[str, Any] = {}

    def snapshot(self, at_utc: datetime, contracts: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        raise NotImplementedError

    def _entitlement_fields(self) -> dict[str, Any]:
        return dict(self.entitlement)


# ---------------------------------------------------------------------------
# 1) deterministic offline fixtures
# ---------------------------------------------------------------------------
class FixtureProvider(Provider):
    """Seeded, deterministic, offline quote source.

    The RNG for each quote is seeded by sha256(date | window | contract_id |
    seed_version), so a replay of the same request produces byte-identical
    JSON.  Quotes are synthetic: bid/ask are always positive and uncrossed,
    exchange timestamps sit at most ~0.9 s before ``at_utc`` and receipt
    timestamps at most ~0.5 s after it.
    """

    name = "fixture_offline"

    def __init__(self, base_spots: dict[str, float] | None = None,
                 seed_version: str = "fx1",
                 fixture_dir: str | Path | None = None) -> None:
        self.base_spots = dict(base_spots or DEFAULT_BASE_SPOTS)
        self.seed_version = seed_version
        self.fixture_dir = Path(fixture_dir) if fixture_dir else FIXTURE_DIR
        self.entitlement = {
            "vendor": "fixture_offline (synthetic)",
            "delay_seconds": 0,
            "consolidated_nbbo": False,
            "historical": True,
            "script_callable": True,
            "quotes": True,
            "note": ("synthetic deterministic fixtures - not market data; "
                     "never written into data/local_ai_quotes/"),
        }

    # -- seeding ---------------------------------------------------------
    def _rng(self, at_utc: datetime, contract_id: str) -> random.Random:
        ny = at_utc.astimezone(NY)
        key = f"{ny:%Y-%m-%d}|{ny:%H:%M:%S}|{contract_id}|{self.seed_version}"
        digest = hashlib.sha256(key.encode("utf-8")).digest()
        return random.Random(int.from_bytes(digest[:8], "big"))

    # -- one quote -------------------------------------------------------
    def _quote(self, at_utc: datetime, contract: dict[str, Any]) -> dict[str, Any]:
        rng = self._rng(at_utc, contract["contract_id"])
        underlying = contract.get("underlying", "SPX")
        base = float(self.base_spots.get(underlying, 0.0))
        if base <= 0:
            raise KeyError(f"no fixture base spot for underlying {underlying!r}")
        # synthetic contemporaneous reference tick (fixture only)
        ref = round(base * (1.0 + (rng.random() - 0.5) * 0.004), 4)
        ref_ts = at_utc - timedelta(milliseconds=rng.randint(150, 600))

        strike = float(contract["strike"])
        right = contract["right"]
        intrinsic = max(0.0, ref - strike) if right == "C" else max(0.0, strike - ref)
        moneyness = (strike - ref) / ref
        time_value = ref * 0.0040 * math.exp(-((moneyness / 0.012) ** 2))
        mid = max(intrinsic + time_value, 0.05)
        half = mid * (0.010 + 0.010 * rng.random())
        bid = round(max(0.01, mid - half), 2)
        ask = round(max(bid + 0.01, mid + half), 2)
        bid_size = rng.randint(1, 40)
        ask_size = rng.randint(1, 40)

        ex_ts = at_utc - timedelta(milliseconds=rng.randint(100, 900))
        rc_ts = at_utc + timedelta(milliseconds=rng.randint(20, 500))

        return {
            "contract_id": contract["contract_id"],
            "root": contract["root"],
            "expiry": contract["expiry"],
            "strike": strike,
            "right": right,
            "multiplier": contract.get("multiplier", 100),
            "underlying": underlying,
            "package": contract.get("package", ""),
            "role": contract.get("role", "buy"),
            "settlement": contract.get("settlement", "PM"),
            "vendor": self.name,
            "bid": bid,
            "ask": ask,
            "bid_size": bid_size,
            "ask_size": ask_size,
            "underlying_ref": ref,
            "underlying_ref_ts": iso_z(ref_ts),
            "utc_exchange_ts": iso_z(ex_ts),
            "utc_receipt_ts": iso_z(rc_ts),
            "quote_kind": "synthetic_fixture",
        }

    def snapshot(self, at_utc: datetime, contracts: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        if at_utc.tzinfo is None:
            raise ValueError("at_utc must be timezone-aware")
        return [self._quote(at_utc, c) for c in contracts]


# ---------------------------------------------------------------------------
# 2) LSE read-only chain (real, but no bid/ask)
# ---------------------------------------------------------------------------
class LseChainProvider(Provider):
    """Read-only LSE options chain pull.

    Entitlement: chain endpoint is script-callable, but the payload carries
    last_price / IV / greeks only - NO bid/ask - so entitlement['quotes'] is
    False and every returned quote has bid=ask=None.  Live access is OFF by
    default: pass live=True (CLI: --live) to allow the read-only HTTP call.
    Any failure is caught and recorded; nothing is ever fabricated.
    """

    name = "lse_options_chain"

    def __init__(self, live: bool = False, repo_root: str | Path | None = None) -> None:
        self.live = bool(live)
        self.repo_root = Path(repo_root) if repo_root else REPO_ROOT
        self.last_error: str | None = None
        self.entitlement = {
            "vendor": "london_strategic_edge /v3/options/chain",
            "delay_seconds": None,          # not published (only greeks_as_of)
            "consolidated_nbbo": False,     # single vendor, not OPRA/NBBO
            "historical": False,            # current snapshot only
            "script_callable": True,
            "quotes": False,                # last_price/iv/greeks only - no bid/ask
            "note": "entitlement gap: no bid/ask, no sizes, no consolidated NBBO",
        }

    # -- payload helpers -------------------------------------------------
    @staticmethod
    def _rows(payload: Any) -> list[dict[str, Any]]:
        if isinstance(payload, list):
            return [r for r in payload if isinstance(r, dict)]
        if isinstance(payload, dict):
            for key in ("data", "rows", "chain", "options", "results", "items"):
                if isinstance(payload.get(key), list):
                    return [r for r in payload[key] if isinstance(r, dict)]
            return [payload]
        return []

    @staticmethod
    def _field(row: dict[str, Any], *names: str) -> Any:
        for n in names:
            if n in row and row[n] is not None:
                return row[n]
        return None

    @classmethod
    def _match(cls, row: dict[str, Any], contract: dict[str, Any]) -> bool:
        expiry = cls._field(row, "expiry", "expiration", "exp_date", "expiry_date")
        if expiry is None:
            return False
        expiry = str(expiry)[:10]
        if expiry != contract["expiry"]:
            return False
        strike = cls._field(row, "strike", "strike_price")
        if strike is None or abs(float(strike) - float(contract["strike"])) > 1e-6:
            return False
        right = cls._field(row, "right", "type", "option_type", "call_put")
        if right is None:
            return False
        return str(right).upper()[:1] == contract["right"].upper()[:1]

    # -- snapshot --------------------------------------------------------
    def snapshot(self, at_utc: datetime, contracts: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        if not self.live:
            raise RuntimeError("LSE live capture disabled by default; re-run with --live "
                               "(read-only chain pull)")
        self.last_error = None
        try:
            if str(self.repo_root) not in sys.path:
                sys.path.insert(0, str(self.repo_root))
            from data import lse_client  # repo-local, read-only

            underlying_syms = sorted({c.get("underlying", "SPY") for c in contracts})
            rows_by_sym: dict[str, list[dict[str, Any]]] = {}
            for sym in underlying_syms:
                body, _headers = lse_client._request(
                    "/v3/options/chain", {"market": "us_options", "underlying": sym})
                payload = json.loads(body.decode() if isinstance(body, (bytes, bytearray)) else body)
                rows_by_sym[sym] = self._rows(payload)

            out: list[dict[str, Any]] = []
            for c in contracts:
                sym = c.get("underlying", "SPY")
                match = next((r for r in rows_by_sym.get(sym, []) if self._match(r, c)), None)
                if match is None:
                    continue  # missing contract -> caller sees MISSING_QUOTE, no fabrication
                exch = self._field(match, "greeks_as_of", "updated_at", "as_of", "timestamp")
                under_ts = self._field(match, "underlying_at", "underlying_as_of")
                ref = self._field(match, "underlying_price", "spot", "underlying_price_last")
                out.append({
                    "contract_id": c["contract_id"],
                    "root": c["root"],
                    "expiry": c["expiry"],
                    "strike": float(c["strike"]),
                    "right": c["right"],
                    "multiplier": c.get("multiplier", 100),
                    "underlying": sym,
                    "package": c.get("package", ""),
                    "role": c.get("role", "buy"),
                    "settlement": c.get("settlement", "PM"),
                    "vendor": self.name,
                    "bid": None,            # entitlement gap: no bid/ask
                    "ask": None,
                    "bid_size": None,
                    "ask_size": None,
                    "last_price": self._field(match, "last_price", "last", "close"),
                    "iv": self._field(match, "iv", "implied_volatility"),
                    "underlying_ref": ref,
                    "underlying_ref_ts": str(under_ts) if under_ts else None,
                    "utc_exchange_ts": str(exch) if exch else None,
                    "utc_receipt_ts": iso_z(at_utc),
                    "quote_kind": "vendor_chain_no_bid_ask",
                })
            return out
        except Exception as exc:  # noqa: BLE001 - read-only guard, never fabricate
            self.last_error = f"{type(exc).__name__}: {exc}"
            return []


# ---------------------------------------------------------------------------
# 3) Robinhood MCP stub (agent-only path)
# ---------------------------------------------------------------------------
class RobinhoodProvider(Provider):
    """Stub for the Robinhood MCP quote path.

    Entitlement filled in from the agent-side inspection of MCP
    ``get_option_quotes`` (2026-12-20): bid/ask, sizes and updated_at are
    present, but it is single-venue (consolidated=false), current-only
    (historical=false) and callable from an agent, not a script
    (script_callable=false).
    """

    name = "robinhood_mcp"

    def __init__(self) -> None:
        self.entitlement = {
            "vendor": "robinhood_mcp get_option_quotes",
            "delay_seconds": 0,
            "consolidated_nbbo": False,   # single venue
            "historical": False,          # current snapshots only
            "script_callable": False,     # agent/MCP only
            "quotes": True,
            "fields": ["bid", "ask", "bid_size", "ask_size", "updated_at", "iv", "greeks"],
            "note": "inspected 2026-12-20 by agent; MCP-only, no historical archive",
        }

    def snapshot(self, at_utc: datetime, contracts: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        raise RuntimeError("MCP-only: callable from an agent, not a script")


# ---------------------------------------------------------------------------
# 4) Robinhood MCP file ingest (agent captures the MCP call, script reads
#    only the saved file - no MCP call is ever made from code)
# ---------------------------------------------------------------------------
_OCC_RE = re.compile(r"^[A-Z]{1,6} *\d{6}[CP]\d{8}$")   # OCC option symbol


def parse_utc(s: str) -> datetime:
    """Parse a UTC ISO string (Z suffix, any number of fractional digits).

    Python's fromisoformat accepts nanosecond precision and truncates it to
    microseconds; callers that need byte-exactness keep the ORIGINAL string
    (this parser is only used for arithmetic).
    """
    body = str(s).strip()
    if body.endswith("Z"):
        body = body[:-1] + "+00:00"
    dt = datetime.fromisoformat(body)
    if dt.tzinfo is None:
        raise ValueError(f"naive datetime {s!r}; expected a UTC timestamp")
    return dt.astimezone(UTC)


def _as_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _as_int(v: Any) -> int | None:
    if v is None:
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return int(float(v))
        except (TypeError, ValueError):
            return None


class RobinhoodFileProvider(Provider):
    """Ingest an agent-saved Robinhood MCP ``get_option_quotes`` response.

    Flow (the MCP tool itself is agent-only; this class NEVER calls it):

      1. an agent resolves contracts to instrument UUIDs and calls
         ``mcp__robinhood_trading__get_option_quotes``;
      2. the agent saves the RAW response JSON verbatim to a file shaped
         ``{"data": {"results": [{"quote": {...}, "close": {...}}]}}``;
      3. this provider parses that file and answers ``snapshot()`` with one
         quote per requested contract.

    Contract matching needs a ``contract_id -> instrument_id`` map, taken
    from (first hit wins): the explicit ``instrument_map`` argument, an
    explicit ``map_path`` file, a top-level ``instrument_map`` /
    ``contracts`` key inside the response file, or an auto-discovered
    sidecar ``<name>.map.json``.  An unmapped contract or an absent result
    yields no quote - the caller records MISSING_QUOTE/MISSING_LEG; nothing
    is ever fabricated.

    ``receipt_utc`` (explicit argument > response file > sidecar > the
    snapshot instant) anchors both metrics:
        delay_seconds = receipt_utc - updated_at   (entitlement, computed)
        quote age     = receipt_utc - updated_at   (validated <= 2 s)
    Prices arrive as STRINGS and sizes as ints; prices are parsed to float
    for validation while the vendor's raw strings are kept verbatim in
    ``vendor_raw`` and ``utc_exchange_ts`` keeps the original nanosecond
    ISO string - no re-formatting loss.
    """

    name = "robinhood_mcp"

    def __init__(self, ingest_path: str | Path, map_path: str | Path | None = None,
                 receipt_utc: Any = None,
                 instrument_map: dict[str, str] | None = None) -> None:
        self.ingest_path = Path(ingest_path)
        self.map_path = Path(map_path) if map_path else None
        self.map_arg = dict(instrument_map) if instrument_map else None
        self.receipt_arg = parse_utc(receipt_utc) if isinstance(receipt_utc, str) else receipt_utc
        self.last_error: str | None = None
        self.last_receipt_utc: datetime | None = None
        self.instrument_map: dict[str, str] = {}
        self.map_file: Path | None = None
        self.entitlement: dict[str, Any] = {
            "vendor": "robinhood_mcp",
            "delay_seconds": None,            # computed from the file (receipt - updated_at)
            "consolidated_nbbo": False,       # single venue, not OPRA/NBBO
            "historical": False,              # current snapshots only
            "script_callable": False,         # quotes come from an agent's MCP call
            "quotes": True,                   # bid/ask + sizes present
            "fields": ["bid", "ask", "bid_size", "ask_size", "updated_at",
                       "mark_price", "open_interest", "volume"],
            "ingest_mode": "file (agent-saved MCP response; this provider never calls MCP)",
            "source_file": str(self.ingest_path),
            "note": ("raw get_option_quotes response saved by an agent; "
                     "delay_seconds = receipt_utc - updated_at, computed from the file"),
        }
        try:
            self.synthetic = FIXTURE_DIR.resolve() in self.ingest_path.resolve().parents
        except OSError:                       # pragma: no cover - unreadable path
            self.synthetic = False
        # fail fast on a missing/malformed response, then resolve map + receipt
        doc = self._read_response()
        results = self._extract_results(doc)
        self._sidecar = self._read_sidecar()
        self.instrument_map = self._resolve_map(doc, self._sidecar)
        receipt = (self._receipt_from(self.receipt_arg)
                   or self._receipt_from(doc)
                   or self._receipt_from(self._sidecar))
        if receipt is not None:
            self._refresh_delay(results, receipt)

    # -- file access ----------------------------------------------------
    def _read_response(self) -> Any:
        with self.ingest_path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _read_sidecar(self) -> dict[str, Any]:
        """Explicit --map file, else the auto-discovered <name>.map.json."""
        if self.map_path is not None:
            with self.map_path.open("r", encoding="utf-8") as fh:
                return json.load(fh)
        p = self.ingest_path
        cands = ([p.with_name(p.stem + ".map.json")] if p.suffix == ".json" else []) \
            + [p.with_name(p.name + ".map.json")]
        for c in cands:
            if c.exists():
                self.map_file = c
                with c.open("r", encoding="utf-8") as fh:
                    return json.load(fh)
        return {}

    @staticmethod
    def _extract_results(doc: Any) -> list[dict[str, Any]]:
        """Results list from the verbatim MCP shape (or a bare list)."""
        if isinstance(doc, list):
            return [r for r in doc if isinstance(r, dict)]
        if isinstance(doc, dict):
            data = doc.get("data", doc)
            if isinstance(data, dict) and isinstance(data.get("results"), list):
                return [r for r in data["results"] if isinstance(r, dict)]
            if isinstance(doc.get("results"), list):
                return [r for r in doc["results"] if isinstance(r, dict)]
        raise ValueError('unrecognized MCP get_option_quotes response: expected '
                         '{"data": {"results": [{"quote": ..., "close": ...}]}}')

    @staticmethod
    def _map_from(doc: Any) -> dict[str, str]:
        """contract_id -> instrument_id from {cid: uuid} / {uuid: cid} /
        {"instrument_map": ...} / {"contracts": [{contract_id, ...}]}."""
        out: dict[str, str] = {}
        if doc is None:
            return out
        if isinstance(doc, dict):
            if isinstance(doc.get("instrument_map"), (dict, list)):
                return RobinhoodFileProvider._map_from(doc["instrument_map"])
            if isinstance(doc.get("contracts"), list):
                return RobinhoodFileProvider._map_from(doc["contracts"])
            for k, v in doc.items():
                if not isinstance(k, str) or not isinstance(v, str):
                    continue
                if _OCC_RE.match(k):          # {contract_id: instrument_id}
                    out[k] = v
                elif _OCC_RE.match(v):        # {instrument_id: contract_id}
                    out[v] = k
        elif isinstance(doc, list):
            for e in doc:
                if isinstance(e, dict) and e.get("contract_id") and e.get("instrument_id"):
                    out[str(e["contract_id"])] = str(e["instrument_id"])
        return out

    def _resolve_map(self, doc: Any, sidecar: Any) -> dict[str, str]:
        if self.map_arg is not None:          # explicit dict wins
            return self._map_from(self.map_arg)
        if self.map_path is not None:         # explicit file wins
            return self._map_from(sidecar)
        return self._map_from(doc) or self._map_from(sidecar)

    @staticmethod
    def _receipt_from(src: Any) -> datetime | None:
        if src is None:
            return None
        if isinstance(src, datetime):
            if src.tzinfo is None:
                raise ValueError(f"receipt_utc {src!r} must be timezone-aware")
            return src.astimezone(UTC)
        if isinstance(src, str) and src.strip():
            return parse_utc(src)
        if isinstance(src, dict):
            for key in ("receipt_utc", "captured_at_utc"):
                v = src.get(key)
                if isinstance(v, str) and v.strip():
                    return parse_utc(v)
        return None

    def _refresh_delay(self, results: Sequence[dict[str, Any]], receipt: datetime) -> None:
        """delay_seconds = receipt_utc - updated_at (worst/oldest lag wins)."""
        lags: list[float] = []
        for r in results:
            q = r.get("quote") if isinstance(r, dict) else None
            if isinstance(q, dict) and q.get("updated_at"):
                try:
                    lags.append((receipt - parse_utc(str(q["updated_at"]))).total_seconds())
                except ValueError:
                    continue                  # unparseable timestamp -> no lag claim
        if lags:
            self.entitlement["delay_seconds"] = round(max(lags), 6)

    # -- snapshot --------------------------------------------------------
    def snapshot(self, at_utc: datetime, contracts: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        if at_utc.tzinfo is None:
            raise ValueError("at_utc must be timezone-aware")
        self.last_error = None
        doc = self._read_response()
        results = self._extract_results(doc)
        receipt = (self._receipt_from(self.receipt_arg)
                   or self._receipt_from(doc)
                   or self._receipt_from(self._sidecar)
                   or at_utc)
        self.last_receipt_utc = receipt
        self._refresh_delay(results, receipt)
        if contracts and not self.instrument_map:
            raise RuntimeError(
                f"no instrument map found for {self.ingest_path.name}: save "
                f"{self.ingest_path.stem}.map.json with contract_id -> instrument_id "
                '(or add a top-level "instrument_map" key to the response file)')
        by_instrument: dict[str, dict[str, Any]] = {}
        for r in results:
            q = r.get("quote")
            if isinstance(q, dict) and q.get("instrument_id"):
                by_instrument[str(q["instrument_id"])] = r
        out: list[dict[str, Any]] = []
        for c in contracts:
            iid = self.instrument_map.get(str(c.get("contract_id")))
            if not iid:
                continue                      # unmapped -> caller sees MISSING_QUOTE
            row = by_instrument.get(iid)
            if row is None:
                continue                      # contract absent from the response
            q = row.get("quote")
            if not isinstance(q, dict):
                continue
            bid = _as_float(q.get("bid_price"))     # vendor sends STRINGS
            ask = _as_float(q.get("ask_price"))
            if bid is None or ask is None:
                continue                      # unusable price -> stays missing
            ex_ts: str | None = None
            delay: float | None = None
            raw_updated = q.get("updated_at")
            if raw_updated:
                try:
                    parsed = parse_utc(str(raw_updated))
                    ex_ts = str(raw_updated)  # RAW nanosecond string, verbatim
                    delay = round((receipt - parsed).total_seconds(), 6)
                except ValueError:
                    ex_ts = None              # unparseable -> NO_TIMESTAMP
            out.append({
                "contract_id": c["contract_id"],
                "root": c["root"],
                "expiry": c["expiry"],
                "strike": float(c["strike"]),
                "right": c["right"],
                "multiplier": c.get("multiplier", 100),
                "underlying": c.get("underlying", ""),
                "package": c.get("package", ""),
                "role": c.get("role", "buy"),
                "settlement": c.get("settlement", "PM"),
                "vendor": self.name,
                "bid": bid,
                "ask": ask,
                "bid_size": _as_int(q.get("bid_size")),
                "ask_size": _as_int(q.get("ask_size")),
                "mark_price": _as_float(q.get("mark_price")),
                "iv": q.get("implied_volatility"),
                "delta": q.get("delta"),
                "open_interest": _as_int(q.get("open_interest")),
                "volume": _as_int(q.get("volume")),
                "underlying_ref": None,       # MCP response carries no live spot
                "underlying_ref_ts": None,
                "utc_exchange_ts": ex_ts,     # raw updated_at, no re-formatting
                "utc_receipt_ts": iso_z(receipt),
                "delay_seconds": delay,
                "quote_kind": "mcp_option_quote_file",
                "vendor_raw": {"quote": dict(q), "close": row.get("close")},
            })
        return out


# ---------------------------------------------------------------------------
# registry
# ---------------------------------------------------------------------------
def get_provider(kind: str, live: bool = False, **kwargs: Any) -> Provider:
    kind = kind.lower()
    if kind in ("fixture", "fixtures", "offline"):
        return FixtureProvider(**kwargs)
    if kind in ("lse", "lse_chain", "london"):
        return LseChainProvider(live=live, **kwargs)
    if kind in ("robinhood", "rh", "mcp"):
        if kwargs.get("ingest"):             # agent-saved file -> file ingest
            return RobinhoodFileProvider(kwargs.pop("ingest"), **kwargs)
        return RobinhoodProvider(**kwargs)
    raise ValueError(f"unknown provider {kind!r} (fixture | lse | robinhood)")


if __name__ == "__main__":  # pragma: no cover - manual inspection aid
    from datetime import datetime as _dt

    at = _dt(2026, 12, 17, 14, 40, 0, tzinfo=UTC)
    c = make_contract("SPXW", "2026-12-17", "C", 6975, "SPX", package="spxw_atm")
    p = FixtureProvider()
    q1 = p.snapshot(at, [c])
    q2 = p.snapshot(at, [c])
    same = json.dumps(q1, sort_keys=True) == json.dumps(q2, sort_keys=True)
    print("fixture replay byte-identical:", same)
    print(json.dumps(q1[0], indent=2, sort_keys=True))
    print("LSE entitlement:", json.dumps(LseChainProvider().entitlement, indent=2, sort_keys=True))
    print("RH entitlement:", json.dumps(RobinhoodProvider().entitlement, indent=2, sort_keys=True))
