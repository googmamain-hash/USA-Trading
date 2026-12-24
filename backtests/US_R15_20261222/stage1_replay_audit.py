#!/usr/bin/env python3
"""Stage 1 — READ-ONLY replay audit of US SPY paper_watch records (TTM/BCCS etc.).

This module never writes into the audited root, never computes a fill price, never
prices a missing exit, and never relaxes a gate. It mirrors the frozen checks in
jobs/paper_watch/{regime,lab,simulator,scanner,books}.py only to classify what the
saved session records show:

  * missing / stale VIX-VIX3M pair (separate from stale prices)
  * stale underlying (price bar / spot_time) or stale leg timestamps
  * future timestamps and duplicate JSON keys
  * missing snapshots / legs
  * valid locked decision with no signal (CASH / INVERTED / MISSED)
  * an opened position without a valid exit (UNPRICED)

Run (writes only under this R15 folder):
  python stage1_replay_audit.py --root "C:/USA Trading/jobs/paper_watch" \
      --day 2026-12-21 --asof 2026-12-21T16:00:00-05:00 \
      --out-json stage1_audit_2026-12-21.json --out-txt stage1_audit_2026-12-21.txt
"""
from __future__ import annotations

import argparse
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ET = ZoneInfo("America/New_York")
WORKDIR = Path(__file__).resolve().parent

ARMS = ("Trend", "Theta", "Momentum", "BCCS", "TTM")
STEPS = (("signal", 631), ("entry", 636), ("exit", 696))
STAGE_WINDOW_MIN = 3
NAMES = "SPY QQQ AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO".split()
TICKERS = ("SPY", "QQQ", "IWM", "AAPL", "AMD", "AMZN", "AVGO", "GOOGL", "META",
           "MSFT", "MU", "NVDA", "TSLA")

# Frozen NYSE calendar copied from jobs/paper_watch/books.py (read-only reference).
_HOLIDAYS = {
    str(y) + "-" + m
    for y, mm in {
        2026: "01-01 01-19 02-16 04-03 05-25 06-19 07-03 09-07 11-26 12-25",
        2027: "01-01 01-18 02-15 03-26 05-31 06-18 07-05 09-06 11-25 12-24",
        2028: "01-17 02-21 04-14 05-29 06-19 07-04 09-04 11-23 12-25",
    }.items()
    for m in mm.split()
}
_EARLY = set("2026-11-27 2026-12-24 2027-11-26 2028-07-03 2028-11-24".split())


def close_minutes(d: date) -> int:
    """0 closed, 780 early close, 960 full session — same as books.close."""
    if not 2026 <= d.year <= 2028:
        raise ValueError("refresh calendar")
    if d.weekday() >= 5 or str(d) in _HOLIDAYS:
        return 0
    return 780 if str(d) in _EARLY else 960


def minute_of(t: datetime) -> int:
    return t.hour * 60 + t.minute


def parse_stamp(v):
    if not isinstance(v, str):
        raise ValueError("stamp not string")
    t = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone required")
    return t.astimezone(ET)


def _regular(t: datetime) -> bool:
    return 570 <= minute_of(t) < close_minutes(t.date())


def _no_duplicates(items):
    out = {}
    for k, v in items:
        if k in out:
            raise ValueError("duplicate key")
        out[k] = v
    return out


def _finite_pos(x) -> bool:
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def _numeric(x) -> bool:
    return type(x) in (int, float) and math.isfinite(x)


def _stage_start(day: date, minute: int) -> datetime:
    return datetime(day.year, day.month, day.day, minute // 60, minute % 60, tzinfo=ET)


# --------------------------------------------------------------------------- snapshots

def _leg_issue(row, t: datetime):
    """Mirror the quote() rejections in simulator.py (no fill is computed here)."""
    if not isinstance(row, dict):
        return "MISSING_LEG"
    if row.get("contractSize") != "REGULAR" or row.get("currency") != "USD":
        return "BAD_CONTRACT"
    b, a = row.get("bid"), row.get("ask")
    if not (_finite_pos(b) and _finite_pos(a)) or a < b:
        return "MISSING_OR_CROSSED_QUOTE"
    v = row.get("volume")
    if type(v) not in (float, int) or not math.isfinite(v) or v < 0 or v != int(v):
        return "BAD_VOLUME"
    raw = row.get("lastTradeDate")
    try:
        last = parse_stamp(raw)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return "LEG_UNDATED"
    if last > t:
        return "FUTURE_LEG_TIMESTAMP"
    if last.date() != t.date() or not _regular(last):
        return "STALE_LEG_TIMESTAMP"
    if (t - last).total_seconds() > 300:
        return "STALE_LEG_TIMESTAMP"
    return None


def _fresh_spot(stamp: datetime, spot_time) -> str | None:
    """Mirror scanner.fresh_spot; return an issue code or None."""
    if spot_time is None or not isinstance(spot_time, str):
        return "MISSING_UNDERLYING"
    try:
        bar = parse_stamp(spot_time)
    except (ValueError, TypeError, OverflowError):
        return "MISSING_UNDERLYING"
    if bar > stamp:
        return "FUTURE_TIMESTAMP"
    if not (_regular(stamp) and _regular(bar) and stamp.date() == bar.date()
            and not bar.second and not bar.microsecond
            and 60 <= (stamp - bar).total_seconds() <= 150):
        return "STALE_UNDERLYING"
    return None


def inspect_snapshot(path: Path, asof: datetime | None = None, deep: bool = True) -> dict:
    """Inspect one saved option snapshot without modifying it."""
    out = dict(file=path.name, dups=0)
    text = path.read_text(encoding="utf-8", errors="replace")
    try:
        x = json.loads(text, object_pairs_hook=_no_duplicates)
    except ValueError as exc:
        if "duplicate key" in str(exc):
            out.update(issues=["DUPLICATE_KEY"], ok=False, n_rows=0, reason="duplicate key")
        else:
            out.update(issues=["INVALID_JSON"], ok=False, n_rows=0, reason=str(exc)[:120])
        return out
    except OSError as exc:
        out.update(issues=["UNREADABLE"], ok=False, n_rows=0, reason=type(exc).__name__)
        return out

    issues: list[str] = []
    detail: list[str] = []
    try:
        stamp = parse_stamp(x["received"])
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        out.update(issues=["INVALID_RECEIVED"], ok=False, n_rows=0)
        return out
    out["received"] = stamp.isoformat()
    out["expiry"] = x.get("expiry")
    out["symbol"] = x.get("symbol")
    out["spot"] = x.get("spot")
    if asof is not None and stamp > asof:
        issues.append("FUTURE_SNAPSHOT")
        detail.append(f"received {stamp.isoformat()} > asof {asof.isoformat()}")

    try:
        expiry = date.fromisoformat(str(x.get("expiry")))
        if not (str(stamp.date()) == path.parent.name and
                path.name == f"{x.get('symbol')}_{expiry}_{stamp:%H%M%S%f}.json"):
            issues.append("FILENAME_OR_RECEIVED_MISMATCH")
        if close_minutes(expiry) != 960:
            issues.append("NON_SESSION_EXPIRY")
        if not 1 <= (expiry - stamp.date()).days <= 7:
            issues.append("EXPIRY_DTE_OUT_OF_RANGE")
    except (ValueError, TypeError):
        issues.append("INVALID_EXPIRY")

    spot = x.get("spot")
    if not _finite_pos(spot):
        issues.append("MISSING_UNDERLYING")
    elif _regular(stamp):
        # scanner._load applies the spot freshness rule only for regular-session receipts
        si = _fresh_spot(stamp, x.get("spot_time"))
        if si:
            issues.append(si)
            detail.append(f"spot_time={x.get('spot_time')} received={stamp.isoformat()}")

    rows = x.get("rows")
    out["n_rows"] = len(rows) if isinstance(rows, dict) else 0
    out["fresh_legs"] = 0
    out["stale_legs"] = 0
    leg_codes: dict[str, int] = {}
    examples: list[str] = []
    if not isinstance(rows, dict):
        issues.append("MISSING_ROWS")
    else:
        for code, row in rows.items():
            if not isinstance(row, dict):
                leg_codes["MISSING_LEG"] = leg_codes.get("MISSING_LEG", 0) + 1
                continue
            k, side = row.get("strike"), row.get("side")
            if side not in ("call", "put") or not _numeric(k) or k <= 0 or code != row.get("contractSymbol"):
                leg_codes["INVALID_SERIES"] = leg_codes.get("INVALID_SERIES", 0) + 1
                continue
            if deep:
                li = _leg_issue(row, stamp)
                if li is None:
                    out["fresh_legs"] += 1
                else:
                    leg_codes[li] = leg_codes.get(li, 0) + 1
                    if li == "STALE_LEG_TIMESTAMP":
                        out["stale_legs"] += 1
                    if len(examples) < 5:
                        examples.append(f"{code}:{li}")
    if leg_codes.get("STALE_LEG_TIMESTAMP"):
        issues.append("STALE_LEG_TIMESTAMP")
    if leg_codes.get("FUTURE_LEG_TIMESTAMP"):
        issues.append("FUTURE_LEG_TIMESTAMP")
    if leg_codes.get("LEG_UNDATED"):
        issues.append("LEG_UNDATED")
    if leg_codes.get("INVALID_SERIES"):
        issues.append("INVALID_SERIES")
    # stable unique list
    out["issues"] = list(dict.fromkeys(issues))
    out["leg_codes"] = leg_codes
    out["leg_examples"] = examples
    out["ok"] = not out["issues"]
    out["detail"] = detail
    return out


def _timestamp_key(path: Path) -> str:
    return path.stem.split("_")[-1]


def diagnose_window(root: Path, day: date, symbol: str, start: datetime,
                    asof: datetime | None = None) -> dict:
    """Inspect the 3-minute receipt window without filling anything."""
    folder = root / "options" / str(day)
    fmt = "%H%M%S%f"
    lo, hi = start.strftime(fmt), (start + timedelta(minutes=STAGE_WINDOW_MIN)).strftime(fmt)
    files = []
    if folder.is_dir():
        files = sorted((p for p in folder.glob(f"{symbol}_*.json")
                        if lo <= _timestamp_key(p) < hi), key=_timestamp_key)
    result = dict(window_start=start.isoformat(), files=[], issues=[], dominant=None,
                  n_files=len(files))
    if not files:
        result["issues"] = ["MISSING_SNAPSHOT"]
        result["dominant"] = "MISSING_SNAPSHOT"
        return result
    agg: dict[str, int] = {}
    for p in files:
        info = inspect_snapshot(p, asof=asof)
        result["files"].append(dict(file=p.name, ok=info.get("ok"), issues=info.get("issues", []),
                                    fresh_legs=info.get("fresh_legs"), n_rows=info.get("n_rows"),
                                    stale_legs=info.get("stale_legs")))
        for code in info.get("issues", []):
            agg[code] = agg.get(code, 0) + 1
    result["issues"] = sorted(agg)
    # priority: structural receipt failures first, then timestamp freshness
    for code in ("DUPLICATE_KEY", "INVALID_JSON", "FUTURE_SNAPSHOT", "FUTURE_TIMESTAMP",
                 "FUTURE_LEG_TIMESTAMP", "MISSING_UNDERLYING", "STALE_UNDERLYING",
                 "NO_FRESH_LEG", "STALE_LEG_TIMESTAMP", "LEG_UNDATED",
                 "MISSING_OR_CROSSED_QUOTE", "EXPIRY_DTE_OUT_OF_RANGE",
                 "NON_SESSION_EXPIRY", "INVALID_SERIES"):
        if code in agg:
            result["dominant"] = code
            break
    if result["dominant"] is None:
        result["dominant"] = "OK"
    return result


# --------------------------------------------------------------------------- decision

def _vol_from_log(root: Path, day: date, at: datetime) -> dict | None:
    p = root / f"vol_{day}.jsonl"
    if not p.exists():
        return None
    best = None
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            rec = json.loads(line)
            rts = parse_stamp(rec["received"])
        except (ValueError, KeyError, TypeError, json.JSONDecodeError):
            continue
        if rts <= at and (best is None or rts > best[0]):
            best = (rts, rec)
    return best[1] if best else None


def diagnose_inputs(obs: dict | None, vol_rec: dict | None, at: datetime) -> dict:
    """Classify why a decision locked UNKNOWN (or check a valid record's inputs)."""
    codes: list[str] = []
    evidence: dict = {}
    if obs is None:
        return dict(codes=["NO_OBSERVATION_EVIDENCE"], evidence={})
    ret = obs.get("returns_bp")
    if not isinstance(ret, dict) or set(ret) != set(NAMES) or not all(_numeric(v) for v in ret.values()):
        codes.append("MISSING_BREADTH")
    else:
        try:
            hh, mm = str(obs.get("asof")).split(":")
            label = at.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
            age = (at - label).total_seconds()
            evidence["price_age_s"] = age
            if obs.get("bar_day") != str(at.date()):
                codes.append("STALE_UNDERLYING")
            elif label > at:
                codes.append("FUTURE_TIMESTAMP")
            elif not 60 <= age <= 150:
                codes.append("STALE_UNDERLYING")
        except (ValueError, AttributeError, TypeError):
            codes.append("STALE_UNDERLYING")

    vol = (obs.get("vol") if isinstance(obs, dict) else None) or vol_rec
    if not isinstance(vol, dict):
        codes.append("MISSING_VIX_VIX3M")
        evidence["vol"] = "no vol record"
        return dict(codes=list(dict.fromkeys(codes)), evidence=evidence)
    intraday = vol.get("intraday")
    evidence["daily_date"] = (vol.get("daily") or {}).get("date") if isinstance(vol.get("daily"), dict) else None
    evidence["vol_issues"] = vol.get("issues")
    if not isinstance(intraday, dict) or not intraday:
        codes.append("MISSING_VIX_VIX3M")
        evidence["vix_evidence"] = "intraday empty/missing"
        return dict(codes=list(dict.fromkeys(codes)), evidence=evidence)
    raw_bar = intraday.get("bar")
    try:
        vbar = parse_stamp(raw_bar)
        evidence["vix_bar_age_s"] = (at - vbar).total_seconds()
        if vbar > at:
            codes.append("FUTURE_TIMESTAMP")
        elif vbar.date() != at.date() or not 60 <= (at - vbar).total_seconds() <= 240:
            codes.append("STALE_VIX_VIX3M")
    except (ValueError, TypeError, AttributeError, OverflowError):
        codes.append("STALE_VIX_VIX3M")
    vix, vix3m = intraday.get("vix"), intraday.get("vix3m")
    if not _finite_pos(vix):
        codes.append("MISSING_VIX_VALUE")
    if not _finite_pos(vix3m):
        codes.append("MISSING_VIX3M_VALUE")
    if _finite_pos(vix) and _finite_pos(vix3m):
        evidence["vix"] = vix
        evidence["vix3m"] = vix3m
    return dict(codes=list(dict.fromkeys(codes)), evidence=evidence)


def primary_input_code(codes: list[str]) -> str:
    if any(c in codes for c in ("MISSING_VIX_VIX3M", "MISSING_VIX_VALUE", "MISSING_VIX3M_VALUE")):
        return "INPUT_GAP_MISSING_VIX_VIX3M"
    if "STALE_VIX_VIX3M" in codes:
        return "INPUT_GAP_STALE_VIX_VIX3M"
    if "MISSING_BREADTH" in codes:
        return "INPUT_GAP_MISSING_BREADTH"
    if "STALE_UNDERLYING" in codes:
        return "INPUT_GAP_STALE_UNDERLYING"
    if "FUTURE_TIMESTAMP" in codes:
        return "FUTURE_TIMESTAMP"
    if codes == ["NO_OBSERVATION_EVIDENCE"]:
        return "INPUT_GAP_UNSPECIFIED"
    return "INPUT_GAP_OTHER"


def expected_routes(record: dict) -> dict | None:
    """lab.routes() reproduction — only used to cross-check a saved plan (no writes)."""
    if record.get("status") != "LOCKED" or record.get("regime") == "UNKNOWN":
        return dict.fromkeys(ARMS, "GAP")
    if record.get("regime") == "INVERTED":
        return dict.fromkeys(ARMS, "CASH")
    try:
        r = record["returns_bp"]
        a, b = r["SPY"], r["QQQ"]
        trend = record["route"]
        momentum = "CALL" if min(a, b) >= 35 else "PUT" if max(a, b) <= -35 else "CASH"
        theta = "FLY" if max(abs(a), abs(b)) <= 10 and max(record["up"], record["down"]) <= 7 else "CASH"
        bccs = "CREDIT" if max(a, b) <= -20 else "CASH"
    except (KeyError, TypeError, ValueError):
        return None
    return dict(Trend=trend, Theta=theta, Momentum=momentum, BCCS=bccs,
                TTM=next((v for v in (momentum, trend, theta) if v != "CASH"), "CASH"))


def audit_decision(root: Path, day: date, asof: datetime, obs: dict | None) -> dict:
    rec_path = root / f"regime_{day}.json"
    out = dict(record=str(rec_path.name), exists=rec_path.exists(), classification=None,
               findings=[], record_data=None, input_check=None)
    if not rec_path.exists():
        out["classification"] = "NO_DECISION"
        out["findings"].append(dict(code="NO_DECISION", detail="regime file missing"))
        return out
    try:
        rec = json.loads(rec_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        out["classification"] = "INVALID_DECISION_RECORD"
        out["findings"].append(dict(code="INVALID_DECISION_RECORD", detail=type(exc).__name__))
        return out
    out["record_data"] = rec
    status = rec.get("status")
    if status == "NO FULL SESSION":
        out["classification"] = "NO_FULL_SESSION"
        return out
    if status == "WAITING":
        out["classification"] = "WAITING_DECISION"
        return out
    if status == "MISSED":
        out["classification"] = "MISSED_DECISION"
        out["findings"].append(dict(code="MISSED_DECISION", detail=rec.get("reason")))
        return out
    if status != "LOCKED":
        out["classification"] = "DECISION_NOT_LOCKED"
        out["findings"].append(dict(code="DECISION_NOT_LOCKED", detail=str(status)))
        return out
    try:
        at = parse_stamp(rec["at"])
    except (KeyError, ValueError, TypeError, OverflowError):
        out["classification"] = "INVALID_DECISION_TIMESTAMP"
        return out
    out["at"] = at.isoformat()
    day_status = None
    try:
        day_status = close_minutes(at.date())
    except ValueError:
        out["findings"].append(dict(code="CALENDAR_OUT_OF_RANGE", detail=str(at.date())))
    if at > asof:
        out["classification"] = "FUTURE_DECISION"
        out["findings"].append(dict(code="FUTURE_TIMESTAMP", detail=f"decision {at.isoformat()} > asof {asof.isoformat()}"))
        return out
    if day_status != 960 or at.date() != day:
        out["findings"].append(dict(code="DECISION_DAY_MISMATCH", detail=f"at={at.isoformat()} day={day}"))
    if not 631 <= minute_of(at) < 634:
        out["findings"].append(dict(code="DECISION_OUTSIDE_WINDOW", detail=at.strftime("%H:%M:%S")))

    regime = rec.get("regime")
    route = rec.get("route")
    if regime == "UNKNOWN":
        vol_rec = _vol_from_log(root, day, at)
        chk = diagnose_inputs(obs, vol_rec, at)
        out["input_check"] = chk
        out["classification"] = primary_input_code(chk["codes"])
        for c in chk["codes"]:
            out["findings"].append(dict(code=c, scope="decision", detail=str(chk["evidence"])))
        return out

    # Locked non-UNKNOWN: verify the stored decision was made under the frozen gates.
    try:
        ret = rec["returns_bp"]
        up, down = rec["up"], rec["down"]
        vix, vix3m = rec["vix"], rec["vix3m"]
        pbar = parse_stamp(rec["price_bar"])
        vbar = parse_stamp(rec["vol_bar"])
    except (KeyError, ValueError, TypeError, AttributeError, OverflowError):
        out["classification"] = "DECISION_INCOMPLETE_EVIDENCE"
        out["findings"].append(dict(code="DECISION_INCOMPLETE_EVIDENCE", detail="locked record lacks inputs"))
        return out
    probs = []
    if not (isinstance(ret, dict) and set(ret) == set(NAMES) and all(_numeric(v) for v in ret.values())):
        probs.append("breadth invalid")
    if not (_finite_pos(vix) and _finite_pos(vix3m)):
        probs.append("VIX values invalid")
    if pbar.date() != at.date() or not 60 <= (at - pbar).total_seconds() <= 150:
        probs.append(f"price bar age {(at - pbar).total_seconds():.0f}s")
    if vbar.date() != at.date() or not 60 <= (at - vbar).total_seconds() <= 240:
        probs.append(f"vol bar age {(at - vbar).total_seconds():.0f}s")
    if isinstance(ret, dict) and set(ret) == set(NAMES):
        calc_up = sum(v > 0 for v in ret.values())
        calc_down = sum(v < 0 for v in ret.values())
        if calc_up != up or calc_down != down:
            probs.append("breadth counts mismatch")
        if _finite_pos(vix) and _finite_pos(vix3m):
            want = ("INVERTED" if vix >= vix3m else
                    "UP" if up >= 8 and min(ret["SPY"], ret["QQQ"]) >= 20 else
                    "DOWN" if down >= 8 and max(ret["SPY"], ret["QQQ"]) <= -20 else "MIXED")
            if want != regime:
                probs.append(f"regime should be {want}")
    out["input_check"] = dict(codes=[], evidence=dict(price_age_s=(at - pbar).total_seconds(),
                                                      vol_age_s=(at - vbar).total_seconds(),
                                                      vix=vix, vix3m=vix3m))
    if probs:
        out["classification"] = "REGIME_RULE_MISMATCH"
        out["findings"].append(dict(code="REGIME_RULE_MISMATCH", scope="decision", detail="; ".join(probs)))
        return out
    if regime == "INVERTED":
        out["classification"] = "NO_SIGNAL_INVERTED"
    elif route == "CASH":
        out["classification"] = "NO_SIGNAL_MIXED"
    elif route in ("CALL", "PUT"):
        out["classification"] = "SIGNAL_ROUTE_" + route
    else:
        out["classification"] = "DECISION_INVALID_ROUTE"
        out["findings"].append(dict(code="DECISION_INVALID_ROUTE", detail=str(route)))
    return out


# --------------------------------------------------------------------------- arms

def _read_lab(root: Path, day: date, arm: str, stage: str, asof: datetime | None):
    p = root / f"lab_{day}_{arm}_{stage}.json"
    if not p.exists():
        return None, None
    try:
        rec = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return None, dict(code="INVALID_LAB_RECORD", detail=type(exc).__name__)
    flag = None
    try:
        if asof is not None and parse_stamp(rec["recorded"]) > asof:
            flag = dict(code="FUTURE_RECORD", detail=f"{stage} recorded {rec.get('recorded')} > asof")
    except (KeyError, ValueError, TypeError, OverflowError):
        pass
    return rec, flag


def _classify_skip(reason: str | None, window: dict | None, stage: str) -> tuple[str, str]:
    r = (reason or "").lower()
    dom = (window or {}).get("dominant")
    if dom == "MISSING_SNAPSHOT":
        return "SKIPPED_MISSING_SNAPSHOT", f"{stage} window has no SPY receipt"
    if dom == "DUPLICATE_KEY":
        return "SKIPPED_DUPLICATE_KEY", f"{stage} receipt has duplicate JSON keys"
    if dom in ("FUTURE_SNAPSHOT", "FUTURE_TIMESTAMP", "FUTURE_LEG_TIMESTAMP"):
        return "SKIPPED_FUTURE_TIMESTAMP", f"{stage} receipt/timestamp lies in the future"
    if dom == "MISSING_UNDERLYING":
        return "SKIPPED_MISSING_UNDERLYING", f"{stage} spot/spot_time missing"
    if dom == "STALE_UNDERLYING":
        return "SKIPPED_STALE_UNDERLYING", f"{stage} spot_time outside 60-150s freshness"
    if "missing or stale spot reference" in r:
        return "SKIPPED_STALE_UNDERLYING", reason or ""
    if "stale or undated trade" in r:
        return "SKIPPED_STALE_LEG_TIMESTAMP", reason or ""
    if "missing contract" in r or "exact contract absent" in r:
        return "SKIPPED_MISSING_LEG", reason or ""
    if "spread too wide" in r:
        return "SKIPPED_WIDE_SPREAD", reason or ""
    if "missing or crossed market" in r:
        return "SKIPPED_MISSING_OR_CROSSED_QUOTE", reason or ""
    if any(s in r for s in ("different centers", "strikes coincide", "insufficient strikes",
                            "no otm wings", "collapsed wings")):
        return "SKIPPED_STRUCTURE_UNAVAILABLE", reason or ""
    if any(s in r for s in ("wrong expiry", "expiry changed", "non-session expiry", "wrong ticker")):
        return "SKIPPED_EXPIRY_OR_TICKER", reason or ""
    if "late choice" in r or "missed receipt window" in r:
        return "SKIPPED_LATE_WINDOW", reason or ""
    if dom == "STALE_LEG_TIMESTAMP" or dom == "NO_FRESH_LEG" or dom == "LEG_UNDATED":
        return "SKIPPED_STALE_LEG_TIMESTAMP", f"{stage} legs stale/undated at receipt"
    if dom == "MISSING_OR_CROSSED_QUOTE":
        return "SKIPPED_MISSING_OR_CROSSED_QUOTE", f"{stage} bid/ask missing or crossed"
    if "invalid quote" in r:
        return "SKIPPED_INVALID_QUOTE_DATA", reason or ""
    return "SKIPPED_OTHER", reason or ""


def _classify_unpriced(reason: str | None, window: dict | None) -> tuple[str, str]:
    sub, detail = _classify_skip(reason, window, "exit")
    return "UNPRICED_POSITION", sub.replace("SKIPPED_", "UNPRICED_") + " | " + detail


def audit_arm(root: Path, day: date, arm: str, route: str | None, plan: dict | None,
              asof: datetime, obs: dict | None) -> dict:
    out = dict(arm=arm, route=route, classification=None, subcategory=None, findings=[],
               stages={}, recorded_times={})
    sig, flag = _read_lab(root, day, arm, "signal", asof)
    if flag:
        out["findings"].append(flag)
    if route is None:
        out["classification"] = "NO_PLAN_ROUTE"
        return out
    if route in ("CASH", "GAP", "BLOCKED"):
        out["stages"] = {"signal": None, "entry": None, "exit": None}
        # A cash/gap route should never have an opened lab record; flag if it does.
        opened = []
        for stage, _ in STEPS:
            rec, fl = _read_lab(root, day, arm, stage, asof)
            if fl:
                out["findings"].append(fl)
            if rec and rec.get("state") in ("OPEN", "CLOSED", "UNPRICED", "SELECTED"):
                opened.append(stage)
        if opened:
            out["classification"] = "INCONSISTENT_OPEN_ON_NON_SIGNAL_ROUTE"
            out["findings"].append(dict(code="INCONSISTENT_OPEN_ON_NON_SIGNAL_ROUTE",
                                        detail=f"stages with position state: {opened}"))
        else:
            out["classification"] = {"CASH": "NO_SIGNAL_CASH",
                                     "GAP": "GAP_NO_TRADE",
                                     "BLOCKED": "BLOCKED"}[route]
        return out

    # Non-cash route: a position is expected to be attempted in the frozen windows.
    if sig is None:
        min_now = minute_of(asof) if asof.date() == day else 999
        if asof.date() > day or min_now >= 631 + STAGE_WINDOW_MIN:
            win = diagnose_window(root, day, "SPY", _stage_start(day, 631), asof)
            out["classification"] = "NO_SIGNAL_RECORD_AFTER_WINDOW"
            out["findings"].append(dict(code="NO_SIGNAL_RECORD_AFTER_WINDOW",
                                        stage="signal", detail="no lab signal record; window dominant=" + str(win.get("dominant"))))
        else:
            out["classification"] = "WAITING_FOR_SIGNAL_WINDOW"
        return out

    out["stages"]["signal"] = dict(state=sig.get("state"), route=sig.get("route"),
                                   expiry=sig.get("expiry"), reason=sig.get("reason"))
    out["recorded_times"]["signal"] = sig.get("recorded")
    if sig.get("route") != route:
        out["findings"].append(dict(code="SIGNAL_ROUTE_MISMATCH",
                                    detail=f"plan {route} vs lab signal {sig.get('route')}"))
    state = sig.get("state")
    if state == "SKIPPED":
        win = diagnose_window(root, day, "SPY", _stage_start(day, 631), asof)
        cls, detail = _classify_skip(sig.get("reason"), win, "signal")
        out["classification"] = cls
        out["subcategory"] = detail
        out["findings"].append(dict(code=cls, stage="signal", detail=detail,
                                    window=win.get("issues"), raw_reason=sig.get("reason")))
        return out
    if state not in ("SELECTED",):
        out["classification"] = "SIGNAL_STATE_" + str(state).upper()
        out["findings"].append(dict(code="UNEXPECTED_SIGNAL_STATE", stage="signal", detail=str(state)))
        return out

    ent, flag = _read_lab(root, day, arm, "entry", asof)
    if flag:
        out["findings"].append(flag)
    if ent is None:
        min_now = minute_of(asof) if asof.date() == day else 999
        if asof.date() > day or min_now >= 636 + STAGE_WINDOW_MIN:
            out["classification"] = "SELECTED_NO_ENTRY_RECORD"
            out["subcategory"] = "SELECTED_NO_ENTRY_RECORD"
        else:
            out["classification"] = "WAITING_FOR_ENTRY_WINDOW"
        return out
    out["stages"]["entry"] = dict(state=ent.get("state"), reason=ent.get("reason"),
                                  expiry=ent.get("expiry"), paid=ent.get("paid"),
                                  max_loss=ent.get("max_loss"))
    out["recorded_times"]["entry"] = ent.get("recorded")
    estate = ent.get("state")
    if estate == "BLOCKED":
        out["classification"] = "BLOCKED_ENTRY_GUARD"
        out["subcategory"] = str(ent.get("reason"))
        return out
    if estate == "SKIPPED":
        win = diagnose_window(root, day, "SPY", _stage_start(day, 636), asof)
        cls, detail = _classify_skip(ent.get("reason"), win, "entry")
        out["classification"] = cls
        out["subcategory"] = detail
        out["findings"].append(dict(code=cls, stage="entry", detail=detail,
                                    window=win.get("issues"), raw_reason=ent.get("reason")))
        return out
    if estate == "UNPRICED":
        win = diagnose_window(root, day, "SPY", _stage_start(day, 696), asof)
        sub, detail = _classify_unpriced(ent.get("reason"), win)
        out["classification"] = "UNPRICED_POSITION"
        out["subcategory"] = sub + " | " + detail
        return out
    if estate != "OPEN":
        out["classification"] = "ENTRY_STATE_" + str(estate).upper()
        return out

    ex, flag = _read_lab(root, day, arm, "exit", asof)
    if flag:
        out["findings"].append(flag)
    if ex is None:
        min_now = minute_of(asof) if asof.date() == day else 999
        if asof.date() > day or min_now >= 696 + STAGE_WINDOW_MIN:
            out["classification"] = "UNPRICED_POSITION"
            out["subcategory"] = "UNPRICED_NO_EXIT_RECORD"
            out["findings"].append(dict(code="UNPRICED_POSITION", stage="exit",
                                        detail="entry OPEN but no exit record after the 11:36 window"))
        else:
            out["classification"] = "OPEN_AWAITING_EXIT"
        return out
    out["stages"]["exit"] = dict(state=ex.get("state"), reason=ex.get("reason"),
                                 net=ex.get("net"), proceeds=ex.get("proceeds"))
    out["recorded_times"]["exit"] = ex.get("recorded")
    xstate = ex.get("state")
    if xstate == "CLOSED":
        out["classification"] = "CLOSED"
        return out
    if xstate == "UNPRICED":
        win = diagnose_window(root, day, "SPY", _stage_start(day, 696), asof)
        sub, detail = _classify_unpriced(ex.get("reason"), win)
        out["classification"] = "UNPRICED_POSITION"
        out["subcategory"] = sub + " | " + detail
        out["findings"].append(dict(code="UNPRICED_POSITION", stage="exit", detail=detail,
                                    window=win.get("issues"), raw_reason=ex.get("reason")))
        return out
    out["classification"] = "EXIT_STATE_" + str(xstate).upper()
    return out


# --------------------------------------------------------------------------- session

def audit_session(root: Path, day: str | date, obs: dict | None = None,
                  asof: datetime | str | None = None) -> dict:
    root = Path(root)
    if isinstance(day, str):
        day = date.fromisoformat(day)
    if asof is None:
        asof = datetime(day.year, day.month, day.day, 16, 0, tzinfo=ET)
    elif isinstance(asof, str):
        asof = parse_stamp(asof)
    else:
        asof = asof.astimezone(ET)

    # If no observation record was supplied, look for one in observations.jsonl (read-only).
    obs_source = None
    if obs is None:
        obs_path = root / "observations.jsonl"
        if obs_path.exists():
            target_prefix = f"{day}T"
            try:
                with obs_path.open(encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        if target_prefix not in line:
                            continue
                        try:
                            o = json.loads(line)
                        except ValueError:
                            continue
                        t = o.get("time", "")
                        if isinstance(t, str) and t.startswith(target_prefix):
                            # first observation at/after 10:31 on that day is the candidate
                            try:
                                ts = parse_stamp(t)
                            except ValueError:
                                continue
                            if 631 <= minute_of(ts) < 640:
                                obs = o
                                obs_source = "observations.jsonl"
                                break
            except OSError:
                pass

    decision = audit_decision(root, day, asof, obs)
    result = dict(day=str(day), root=str(root), asof=asof.isoformat(), read_only=True,
                  decision=decision, observations_source=obs_source,
                  plan=None, arms={}, pairwise={}, findings=list(decision["findings"]),
                  snapshot_integrity=None, counts={}, classification=None,
                  positions_opened=0, unpriced_positions=0)

    plan_path = root / f"plan_{day}.json"
    plan = None
    if plan_path.exists():
        try:
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            result["plan"] = plan
        except (OSError, ValueError) as exc:
            result["findings"].append(dict(code="INVALID_PLAN_RECORD", detail=type(exc).__name__))
    if plan is not None:
        # Cross-check locked plan routes against routes() and the saved decision.
        exp = expected_routes(decision.get("record_data") or {})
        got = plan.get("arms") if isinstance(plan.get("arms"), dict) else {}
        if exp is not None and set(got) == set(ARMS) and any(got.get(a) != exp[a] for a in ARMS):
            result["findings"].append(dict(code="PLAN_ROUTE_MISMATCH", detail=dict(expected=exp, plan=got)))
        try:
            pat = parse_stamp(plan["at"])
            if pat > asof:
                result["findings"].append(dict(code="FUTURE_TIMESTAMP", scope="plan",
                                               detail=f"plan at {pat.isoformat()} > asof"))
        except (KeyError, ValueError, TypeError, OverflowError):
            pass
    routes = (plan or {}).get("arms") if isinstance((plan or {}).get("arms"), dict) else {}

    for arm in ARMS:
        res = audit_arm(root, day, arm, routes.get(arm), plan, asof, obs)
        result["arms"][arm] = res
        for f in res["findings"]:
            result["findings"].append(dict(f, arm=arm))

    # Snapshot integrity for the whole saved session (informational, read-only).
    folder = root / "options" / str(day)
    snap_files = sorted(folder.glob("SPY_*.json")) if folder.is_dir() else []
    integ = dict(n_files=len(snap_files), files_with_issues=0, issue_counts={},
                 examples=[], files=[])
    for p in snap_files:
        info = inspect_snapshot(p, asof=asof)
        if info.get("issues"):
            integ["files_with_issues"] += 1
            for c in info["issues"]:
                integ["issue_counts"][c] = integ["issue_counts"].get(c, 0) + 1
            if len(integ["examples"]) < 8:
                integ["examples"].append(dict(file=p.name, issues=info["issues"],
                                              fresh_legs=info.get("fresh_legs"),
                                              n_rows=info.get("n_rows")))
        if len(integ["files"]) < 400:
            integ["files"].append(dict(file=p.name, ok=info.get("ok"),
                                       issues=info.get("issues", []),
                                       fresh_legs=info.get("fresh_legs")))
    integ["leg_fresh_total"] = sum(f.get("fresh_legs") or 0 for f in integ["files"])
    integ["leg_rows_total"] = sum(1 for _ in snap_files)  # file count; row totals below
    result["snapshot_integrity"] = integ

    # Counts and primary classification.
    counts: dict[str, int] = {}
    for arm in ARMS:
        c = result["arms"][arm]["classification"]
        counts[c] = counts.get(c, 0) + 1
        if (result["arms"][arm].get("stages", {}).get("entry") or {}).get("state") == "OPEN":
            result["positions_opened"] += 1
        if c == "UNPRICED_POSITION":
            result["unpriced_positions"] += 1
    result["counts"] = counts

    arm_classes = [result["arms"][a]["classification"] for a in ARMS]
    dcls = decision["classification"]

    def _first(pred):
        return next((c for c in arm_classes if pred(c)), None)

    primary = None
    if (p := _first(lambda c: c == "UNPRICED_POSITION")):
        primary = p
    elif (p := _first(lambda c: c.startswith("INCONSISTENT"))):
        primary = p
    elif dcls.startswith("INPUT_GAP"):
        primary = dcls
    elif (p := _first(lambda c: c.startswith("FUTURE") or c.startswith("SKIPPED_FUTURE"))):
        primary = p
    elif (p := _first(lambda c: c.startswith("SKIPPED_DUPLICATE"))):
        primary = p
    elif (p := _first(lambda c: c in ("SKIPPED_STALE_UNDERLYING",))):
        primary = p
    elif (p := _first(lambda c: c in ("SKIPPED_STALE_LEG_TIMESTAMP",))):
        primary = p
    elif (p := _first(lambda c: c.startswith("SKIPPED_"))):
        primary = p
    elif (p := _first(lambda c: c in ("CLOSED", "OPEN_AWAITING_EXIT"))):
        primary = "SIGNAL_POSITION_" + p
    elif dcls in ("NO_SIGNAL_MIXED", "NO_SIGNAL_INVERTED"):
        primary = dcls
    elif dcls in ("MISSED_DECISION", "WAITING_DECISION", "NO_FULL_SESSION", "NO_DECISION"):
        primary = dcls
    elif dcls in ("FUTURE_DECISION", "INVALID_DECISION_RECORD", "INVALID_DECISION_TIMESTAMP",
                  "DECISION_NOT_LOCKED", "REGIME_RULE_MISMATCH", "DECISION_INCOMPLETE_EVIDENCE"):
        primary = dcls
    elif all(c == "GAP_NO_TRADE" for c in arm_classes) and not routes:
        primary = "NO_PLAN"
    elif (p := _first(lambda c: c == "GAP_NO_TRADE")):
        primary = "GAP_NO_TRADE"
    else:
        primary = dcls or "UNCLASSIFIED"
    result["classification"] = primary
    return result


def audit_root(root: Path, asof_map: dict | None = None) -> list[dict]:
    root = Path(root)
    days = sorted(p.stem[7:] for p in root.glob("regime_*.json"))
    out = []
    for d in days:
        asof = (asof_map or {}).get(d)
        out.append(audit_session(root, d, asof=asof))
    return out


# --------------------------------------------------------------------------- output

def _guard_out(path: Path) -> Path:
    p = Path(path).resolve()
    wd = WORKDIR.resolve()
    if wd not in p.parents and p != wd:
        raise ValueError(f"refusing to write outside {wd}: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def text_report(result: dict) -> str:
    d = result["decision"]
    lines = []
    lines.append(f"US-R15 Stage 1 replay audit — {result['day']} (READ-ONLY, no fills computed)")
    lines.append(f"root: {result['root']}")
    lines.append(f"asof: {result['asof']}")
    lines.append(f"PRIMARY CLASSIFICATION: {result['classification']}")
    lines.append(f"decision: status={d.get('record_data', {}).get('status') if d.get('record_data') else None} "
                 f"regime={d.get('record_data', {}).get('regime') if d.get('record_data') else None} "
                 f"route={d.get('record_data', {}).get('route') if d.get('record_data') else None} "
                 f"at={d.get('at')} class={d['classification']}")
    if d.get("record_data"):
        lines.append(f"decision reason: {d['record_data'].get('reason')}")
    if d.get("input_check"):
        lines.append(f"input check: codes={d['input_check'].get('codes')} evidence={d['input_check'].get('evidence')}")
    lines.append("")
    lines.append("Arms:")
    for arm in ARMS:
        a = result["arms"][arm]
        lines.append(f"  {arm:8s} route={str(a.get('route')):7s} class={a['classification']}"
                     + (f" sub={a['subcategory']}" if a.get("subcategory") else ""))
    lines.append(f"positions opened: {result['positions_opened']}; unpriced positions: {result['unpriced_positions']}")
    integ = result.get("snapshot_integrity") or {}
    lines.append("")
    lines.append(f"SPY snapshot receipts audited: {integ.get('n_files')} files; "
                 f"with issues: {integ.get('files_with_issues')}; issue counts: {integ.get('issue_counts')}")
    for ex in integ.get("examples", []):
        lines.append(f"  - {ex['file']}: {ex['issues']} (fresh legs {ex.get('fresh_legs')}/{ex.get('n_rows')})")
    lines.append("")
    lines.append(f"counts: {result['counts']}")
    if result.get("findings"):
        lines.append("findings:")
        for f in result["findings"][:40]:
            lines.append("  " + json.dumps(f, default=str))
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="C:/USA Trading/jobs/paper_watch")
    ap.add_argument("--day")
    ap.add_argument("--all-days", action="store_true")
    ap.add_argument("--asof")
    ap.add_argument("--out-json")
    ap.add_argument("--out-txt")
    ap.add_argument("--out-csv")
    args = ap.parse_args(argv)

    root = Path(args.root)
    if args.all_days or not args.day:
        results = audit_root(root)
        if args.out_csv:
            import csv
            p = _guard_out(Path(args.out_csv))
            with p.open("w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(["day", "classification", "decision", "regime", "route", "arms",
                            "positions_opened", "unpriced_positions", "snapshot_issues"])
                for r in results:
                    dr = r["decision"].get("record_data") or {}
                    w.writerow([r["day"], r["classification"], r["decision"]["classification"],
                                dr.get("regime"), dr.get("route"),
                                json.dumps(r["counts"], sort_keys=True),
                                r["positions_opened"], r["unpriced_positions"],
                                json.dumps((r.get("snapshot_integrity") or {}).get("issue_counts") or {})])
        for r in results:
            print(text_report(r))
    else:
        r = audit_session(root, args.day, asof=args.asof)
        if args.out_json:
            p = _guard_out(Path(args.out_json))
            p.write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
        if args.out_txt:
            p = _guard_out(Path(args.out_txt))
            p.write_text(text_report(r), encoding="utf-8")
        print(text_report(r))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
