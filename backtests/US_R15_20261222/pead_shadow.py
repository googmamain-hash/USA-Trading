#!/usr/bin/env python3
"""US-R15 Stage 3 — standalone FORWARD-ONLY paper shadow evaluator for next-open strong PEAD.

PAPER SHADOW ONLY: reads local dated input files, writes only its own state directory,
places no orders, sends no notifications, schedules nothing, uses no network or LLM.

Frozen rule (same as US-R14, no tuning):
  event release ET hour >= 16 -> reaction session D = next session strictly after release date,
  else D = first session on/after release date.
  reaction = close(D) / close(D-1) - 1.  Strong = reaction >= +2%.
  Entry = open(D+1) (the exact next session's open), exit = close(D+10).
  Excess benchmark = SPY open(D+1) -> close(D+10). Costs 2/5/10 bp round trip.
  The reaction-day volume filter is recorded only as a TAG (PASS / FAIL_VALID / UNKNOWN);
  it is NOT a gate (US-R14 Rule A gate: NOT SUPPORTED).

Forward-only guarantees:
  * Signals are generated only on a run whose as_of == D. Events with D < as_of that were
    not signalled that day are counted and ignored — never back-filled.
  * State is initialised with an immutable forward_start (defaults to the first as_of).
    Events with D < forward_start are rejected as historical.
  * All bars dated after as_of are ignored (counted as future rows). Entry/exit prices are
    read only from the exact scheduled session date; if that date's bar is missing or
    invalid the position becomes ENTRY_UNAVAILABLE / EXIT_UNAVAILABLE — no later bar,
    no forward-fill, no synthetic price.
  * A pending entry is priced at the exact next-session open once as_of has reached that
    session (restart-safe paper shadow; it is not a live-order claim).
  * State + ledger are canonical JSON rewritten deterministically; re-running the same
    as_of with the same inputs is byte-identical (restart idempotence).
  * as_of earlier than the saved state is refused (ASOF_BEFORE_STATE).

CLI:
  python pead_shadow.py --manifest shadow_input_2026-12-18/manifest.json \
      --state-dir shadow_state [--asof YYYY-MM-DD] [--out shadow_run.json]
  python pead_shadow.py --bars bars.csv --events events.csv --asof 2026-12-18 \
      --state-dir shadow_state [--forward-start 2026-12-18]
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo("America/New_York")
WORKDIR = Path(__file__).resolve().parent
SCHEMA = "pead_shadow_v1"
STRONG = 0.02
HOLD = 10
COSTS = (2, 5, 10)

# NYSE calendar, same frozen table as jobs/paper_watch/books.py (2026-2028).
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


class DataMissing(Exception):
    pass


class InputError(Exception):
    pass


def is_session(d: date) -> bool:
    if not 2026 <= d.year <= 2028:
        raise InputError(f"calendar covers 2026-2028 only, got {d}")
    if d.weekday() >= 5 or str(d) in _HOLIDAYS:
        return False
    return True


def session_list(start: date, end: date) -> list[date]:
    """All NYSE sessions from start through end inclusive."""
    out = []
    d = start
    one = timedelta(days=1)
    while d <= end:
        if is_session(d):
            out.append(d)
        d += one
    return out


def _parse_date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _parse_event_et(raw) -> datetime:
    """Parse timezone-aware release timestamp; naive timestamps are rejected."""
    if isinstance(raw, pd.Timestamp):
        if raw.tzinfo is None:
            raise ValueError("naive datetime rejected")
        return raw.tz_convert("America/New_York").to_pydatetime()
    if isinstance(raw, datetime):
        if raw.tzinfo is None:
            raise ValueError("naive datetime rejected")
        return raw.astimezone(ET)
    s = str(raw).strip()
    if not s:
        raise ValueError("empty datetime")
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("naive datetime rejected")
    return t.astimezone(ET)


def _read_table(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise DataMissing(f"missing input file: {path}")
    try:
        if path.suffix.lower() == ".parquet":
            return pd.read_parquet(path)
        return pd.read_csv(path)
    except Exception as exc:  # parse errors fail closed
        raise DataMissing(f"unreadable input file {path.name}: {type(exc).__name__}: {exc}") from exc


def load_bars(path: Path) -> tuple[pd.DataFrame, dict]:
    df = _read_table(path)
    need = {"symbol", "date", "open", "close"}
    if not need.issubset(df.columns):
        raise DataMissing(f"bars missing columns {sorted(need - set(df.columns))}")
    meta = {}
    df = df.copy()
    df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    try:
        dt = pd.to_datetime(df["date"], errors="coerce")
    except Exception as exc:
        raise DataMissing(f"invalid bars date column: {exc}") from exc
    df["date"] = dt.dt.date
    for c in ("open", "close"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    if "volume" not in df.columns:
        df["volume"] = np.nan
    else:
        df["volume"] = pd.to_numeric(df["volume"], errors="coerce").astype(float)
    before = len(df)
    df = df[df["symbol"].notna() & df["date"].notna()]
    meta["bars_rows_raw"] = before
    meta["bars_rows_invalid_dropped"] = before - len(df)
    # Duplicate (symbol, date): exclude ALL copies — never silently pick one price.
    dups = df.duplicated(["symbol", "date"], keep=False)
    meta["duplicate_bar_rows_excluded"] = int(dups.sum())
    meta["duplicate_bar_keys"] = sorted({f"{s}|{d}" for s, d in
                                         df.loc[dups, ["symbol", "date"]].itertuples(index=False)})[:20]
    df = df[~dups].copy()
    meta["bars_rows_usable"] = len(df)
    return df, meta


def load_events(path: Path) -> tuple[list[dict], dict]:
    df = _read_table(path)
    need = {"symbol", "datetime"}
    if not need.issubset(df.columns):
        raise DataMissing(f"events missing columns {sorted(need - set(df.columns))}")
    meta = {"events_rows_raw": len(df), "invalid_event_time_rows": 0,
            "naive_event_time_rows": 0, "events": []}
    good = []
    for r in df.itertuples(index=False):
        try:
            t = _parse_event_et(getattr(r, "datetime"))
            sym = str(getattr(r, "symbol")).strip().upper()
            if not sym:
                raise ValueError("empty symbol")
            good.append(dict(symbol=sym, release_et=t))
        except (ValueError, TypeError) as exc:
            meta["invalid_event_time_rows"] += 1
            if "naive" in str(exc):
                meta["naive_event_time_rows"] += 1
    meta["events_valid"] = len(good)
    meta["events"] = good
    return good, meta


def _load_manifest(path: Path) -> dict:
    if not path.exists():
        raise DataMissing(f"missing manifest: {path}")
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DataMissing(f"unreadable manifest: {exc}") from exc
    if not isinstance(m, dict):
        raise DataMissing("manifest must be a JSON object")
    return m


def _guard_out(path: Path) -> Path:
    p = Path(path).resolve()
    wd = WORKDIR.resolve()
    if wd not in p.parents and p != wd:
        raise ValueError(f"refusing to write outside {wd}: {p}")
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def _volume_tag(price_rows: dict, symbol: str, d: date, cal: list[date]) -> dict:
    """TAG ONLY (not a gate): same R14 volume classification where data exist."""
    try:
        ix = cal.index(d)
    except ValueError:
        return dict(vclass="UNKNOWN", volume_ratio=None, volume_unknown_reason="D_not_in_calendar")
    if ix < 20:
        return dict(vclass="UNKNOWN", volume_ratio=None, volume_unknown_reason="short_history_lt20")
    hist = []
    for k in range(ix - 20, ix):
        bar = price_rows.get((symbol, cal[k]))
        if bar is None:
            return dict(vclass="UNKNOWN", volume_ratio=None, volume_unknown_reason="history_missing")
        v = bar.get("volume")
        if v is None or not math.isfinite(v) or v <= 0:
            return dict(vclass="UNKNOWN", volume_ratio=None, volume_unknown_reason="history_nonpositive")
        hist.append(v)
    bar = price_rows.get((symbol, d))
    vd = None if bar is None else bar.get("volume")
    if vd is None or not math.isfinite(vd) or vd <= 0:
        return dict(vclass="UNKNOWN", volume_ratio=None, volume_unknown_reason="reaction_volume_missing")
    med = float(np.median(hist))
    ratio = round(float(vd / med), 6)
    return dict(vclass="PASS" if vd > med else "FAIL_VALID", volume_ratio=ratio,
                volume_unknown_reason=None)


def _num(x):
    return x if (x is not None and isinstance(x, (int, float)) and math.isfinite(x)) else None


def _rec_transition(rec: dict, event: str, asof: str):
    """Append a transition only if it is not already the last/first recorded one."""
    for h in rec["history"]:
        if h["event"] == event and h["asof"] == asof:
            return False
    rec["history"].append(dict(event=event, asof=asof))
    return True


def _dump_json(obj) -> str:
    return json.dumps(obj, sort_keys=True, indent=1, allow_nan=False) + "\n"


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def build_ledger(state: dict) -> str:
    """Deterministic flat event log derived from state (same state -> same bytes)."""
    lines = []
    for key in sorted(state["positions"]):
        rec = state["positions"][key]
        for i, h in enumerate(rec["history"]):
            lines.append(dict(
                schema=SCHEMA, key=key, symbol=rec["symbol"], event=h["event"], seq=i,
                asof=h["asof"], D=rec["D"], status=rec.get("status"),
                reaction=rec.get("reaction"),
                entry_date=rec.get("entry_date"), entry=rec.get("entry"),
                exit_date=rec.get("exit_date"), exit=rec.get("exit"),
                net_return_pct_5bp=rec.get("net_return_pct_5bp"),
                net_excess_bp_5=rec.get("net_excess_bp_5"),
            ))
    lines.sort(key=lambda x: (x["asof"], x["key"], x["seq"]))
    return "".join(json.dumps(x, sort_keys=True, allow_nan=False) + "\n" for x in lines)


def _count_status(state: dict) -> dict:
    c = {k: 0 for k in ("PENDING_ENTRY", "OPEN", "CLOSED", "REACTION_UNAVAILABLE",
                        "ENTRY_UNAVAILABLE", "EXIT_UNAVAILABLE")}
    for rec in state["positions"].values():
        c[rec["status"]] = c.get(rec["status"], 0) + 1
    return c


def _run_report(state: dict | None, status: str, asof: date, forward_start: date | None,
                input_meta: dict, events_meta: dict, changes: list, extra: dict | None = None) -> dict:
    rep = dict(mode="FORWARD_SHADOW", schema=SCHEMA, status=status,
               asof=asof.isoformat(), forward_start=forward_start.isoformat() if forward_start else None,
               input=input_meta, events=dict(events_rows_raw=events_meta.get("events_rows_raw"),
                                             events_valid=events_meta.get("events_valid"),
                                             invalid_event_time_rows=events_meta.get("invalid_event_time_rows"),
                                             naive_event_time_rows=events_meta.get("naive_event_time_rows")),
               counts=dict(new_signals=0, weak_ignored=0, future_events_ignored=0,
                           missed_signal_window_ignored=0, historical_rejected=0,
                           duplicate_events_deduped=0, entries_recorded=0, exits_recorded=0,
                           entry_unavailable=0, exit_unavailable=0, reaction_unavailable=0),
               changes=changes,
               positions_status=_count_status(state) if state else {},
               state_positions=len(state["positions"]) if state else 0,
               state_written=False, note="Forward-only paper shadow. No orders, network, schedule or LLM.")
    if extra:
        rep.update(extra)
    return rep


def run_shadow(bars_path=None, events_path=None, asof=None, state_dir=None,
               forward_start=None, manifest_path=None, out_path=None) -> dict:
    """Run one forward-only shadow evaluation. Returns a report dict.

    state_dir defaults to WORKDIR/shadow_state and must live under R15 (guard).
    """
    state_dir = Path(state_dir) if state_dir else WORKDIR / "shadow_state"
    if WORKDIR.resolve() not in state_dir.resolve().parents and state_dir.resolve() != WORKDIR.resolve():
        raise ValueError(f"state_dir must be inside {WORKDIR}")
    bars_path = Path(bars_path) if bars_path else None
    events_path = Path(events_path) if events_path else None
    asof_d = _parse_date(asof) if asof else None

    manifest_used = None
    if manifest_path:
        mp = Path(manifest_path)
        try:
            man = _load_manifest(mp)
        except DataMissing as exc:
            return _run_report(None, "DATA_MISSING", asof_d or date(2026, 1, 1), None, {},
                               {}, [], extra=dict(error=str(exc)))
        manifest_used = str(mp)
        base = mp.parent
        if not bars_path:
            bars_path = base / man.get("bars", "bars.csv")
        if not events_path:
            events_path = base / man.get("events", "events.csv")
        if asof_d is None and man.get("as_of"):
            asof_d = _parse_date(man["as_of"])
        if forward_start is None and man.get("forward_start"):
            forward_start = _parse_date(man["forward_start"])
    if asof_d is None:
        return dict(mode="FORWARD_SHADOW", status="INPUT_ERROR",
                    error="as_of is required (CLI --asof or manifest as_of)")
    if not bars_path or not events_path:
        return dict(mode="FORWARD_SHADOW", status="INPUT_ERROR",
                    error="bars and events paths are required")

    # ---- load inputs (missing/unreadable -> DATA_MISSING, no state touched) --------
    try:
        bars, bars_meta = load_bars(Path(bars_path))
        events, events_meta = load_events(Path(events_path))
    except DataMissing as exc:
        return _run_report(None, "DATA_MISSING", asof_d, None, {}, {}, [],
                           extra=dict(error=str(exc)))

    T = asof_d
    # Future rows are rejected, not used.
    future_rows = int((bars["date"] > T).sum())
    usable = bars[bars["date"] <= T].copy()
    bars_meta["future_bar_rows_ignored"] = future_rows
    bars_meta["bars_rows_used_le_asof"] = len(usable)
    bars_meta["manifest"] = manifest_used
    bars_meta["bars_max_date_used"] = str(max(usable["date"])) if len(usable) else None
    events_meta_light = dict(events_rows_raw=events_meta["events_rows_raw"],
                             events_valid=events_meta["events_valid"],
                             invalid_event_time_rows=events_meta["invalid_event_time_rows"],
                             naive_event_time_rows=events_meta["naive_event_time_rows"])

    if len(usable) == 0:
        return _run_report(None, "DATA_STALE", T, _parse_date(forward_start) if forward_start else None,
                           bars_meta, events_meta_light, [],
                           extra=dict(error="no bars dated on/before as_of"))

    # Fail closed if the as_of session itself has no bar for any instrument (stale feed).
    if not (usable["date"] == T).any():
        return _run_report(None, "DATA_STALE", T, _parse_date(forward_start) if forward_start else None,
                           bars_meta, events_meta_light, [],
                           extra=dict(error=f"no bar rows dated {T}; refusing to act on stale data"))

    # ---- calendar: frozen NYSE sessions, bounded by earliest input and as_of --------
    min_d = min(min(usable["date"]), min((e["release_et"].date() for e in events), default=T))
    try:
        horizon_end = min(T + timedelta(days=45), date(2028, 12, 31))
        cal = session_list(min_d, horizon_end)
    except InputError as exc:
        return _run_report(None, "CALENDAR_UNSUPPORTED", T, None, bars_meta, events_meta_light, [],
                           extra=dict(error=str(exc)))
    cal_index = {d: i for i, d in enumerate(cal)}

    # price rows usable (nonduplicate, <= as_of)
    price_rows = {}
    for r in usable.itertuples(index=False):
        v = _num(getattr(r, "volume"))
        price_rows[(r.symbol, r.date)] = dict(open=_num(r.open), close=_num(r.close), volume=v)

    def bar(sym: str, d: date):
        return price_rows.get((sym, d))

    # ---- state load / initialise ---------------------------------------------------
    sp = state_dir / "state.json"
    new_state = not sp.exists()
    if new_state:
        fs = _parse_date(forward_start) if forward_start else T
        state = dict(schema=SCHEMA, forward_start=fs.isoformat(), asof=T.isoformat(), positions={})
    else:
        try:
            state = json.loads(sp.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            return _run_report(None, "STATE_CORRUPT", T, None, bars_meta, events_meta_light, [],
                               extra=dict(error=str(exc)))
        if state.get("schema") != SCHEMA:
            return _run_report(None, "STATE_SCHEMA_MISMATCH", T, None, bars_meta, events_meta_light, [],
                               extra=dict(error=f"schema {state.get('schema')}"))
        fs = _parse_date(state["forward_start"])
        if forward_start is not None and _parse_date(forward_start) != fs:
            return _run_report(state, "FORWARD_START_IMMUTABLE", T, fs, bars_meta, events_meta_light, [],
                               extra=dict(error=f"saved forward_start={fs}, requested={forward_start}"))
        saved_asof = _parse_date(state["asof"])
        if T < saved_asof:
            return _run_report(state, "ASOF_BEFORE_STATE", T, fs, bars_meta, events_meta_light, [],
                               extra=dict(error=f"as_of {T} < saved as_of {saved_asof}"))
    fs = _parse_date(state["forward_start"])
    positions = state["positions"]
    changes: list[dict] = []
    counts = dict(new_signals=0, weak_ignored=0, future_events_ignored=0,
                  missed_signal_window_ignored=0, historical_rejected=0,
                  duplicate_events_deduped=0, entries_recorded=0, exits_recorded=0,
                  entry_unavailable=0, exit_unavailable=0, reaction_unavailable=0)

    # ---- new signals: ONLY events whose reaction session D == as_of ----------------
    # Deduplicate events deterministically by (symbol, D) keeping the earliest release.
    cand = {}
    seen_event_keys = set()
    for ev in events:
        rel = ev["release_et"]
        ed = rel.date()
        if str(ed) > T.isoformat() or rel > datetime(T.year, T.month, T.day, 23, 59, 59, tzinfo=ET):
            if ed > T:
                counts["future_events_ignored"] += 1
                continue
        # reaction session per frozen ET rule (calendar bounded at as_of)
        if rel.hour >= 16:
            idx = bisect.bisect_right(cal, ed)
        else:
            idx = bisect.bisect_left(cal, ed)
        if idx >= len(cal):
            counts["future_events_ignored"] += 1
            continue
        D = cal[idx]
        if D > T:
            counts["future_events_ignored"] += 1
            continue
        if D < fs:
            counts["historical_rejected"] += 1
            continue
        if D < T:
            # forward-only: no backfill of a signal whose D already passed
            if f"{ev['symbol']}|{D.isoformat()}" not in positions:
                counts["missed_signal_window_ignored"] += 1
            continue
        key = f"{ev['symbol']}|{D.isoformat()}"
        ekey = (ev["symbol"], ed)
        if ekey in seen_event_keys:
            counts["duplicate_events_deduped"] += 1
            continue
        seen_event_keys.add(ekey)
        if key in positions:
            continue
        cand[key] = (ev, D, idx)

    for key in sorted(cand):
        ev, D, idx = cand[key]
        sym = ev["symbol"]
        # exact D and D-1 closes required; no substitution
        bD, bDm = bar(sym, D), bar(sym, cal[idx - 1]) if idx >= 1 else None
        if (bD is None or bDm is None or bD["close"] is None or bDm["close"] is None
                or bD["close"] <= 0 or bDm["close"] <= 0):
            rec = dict(key=key, symbol=sym, release_et=ev["release_et"].isoformat(),
                       event_day=ev["release_et"].date().isoformat(), D=D.isoformat(),
                       reaction=None, strong=None, status="REACTION_UNAVAILABLE",
                       entry_date=None, entry=None, exit_date=None, exit=None,
                       volume_ratio=None, vclass="UNKNOWN", volume_unknown_reason="unavailable",
                       history=[dict(event="REACTION_UNAVAILABLE", asof=T.isoformat())])
            positions[key] = rec
            counts["reaction_unavailable"] += 1
            changes.append(dict(key=key, event="REACTION_UNAVAILABLE"))
            continue
        react = float(bD["close"] / bDm["close"] - 1.0)
        if react < STRONG:
            counts["weak_ignored"] += 1
            continue
        vt = _volume_tag(price_rows, sym, D, cal)
        entry_date = cal[idx + 1].isoformat() if idx + 1 < len(cal) else None
        exit_date = cal[idx + HOLD].isoformat() if idx + HOLD < len(cal) else None
        rec = dict(key=key, symbol=sym, release_et=ev["release_et"].isoformat(),
                   event_day=ev["release_et"].date().isoformat(), D=D.isoformat(),
                   reaction=round(react, 8), strong=True, status="PENDING_ENTRY",
                   entry_date=entry_date, entry=None, exit_date=exit_date, exit=None,
                   volume_ratio=vt["volume_ratio"], vclass=vt["vclass"],
                   volume_unknown_reason=vt["volume_unknown_reason"],
                   signal_asof=T.isoformat(),
                   history=[dict(event="SIGNAL", asof=T.isoformat())])
        positions[key] = rec
        counts["new_signals"] += 1
        changes.append(dict(key=key, event="SIGNAL", reaction=round(react, 8)))

    # ---- update pending entries and open positions (exact scheduled dates only) ----
    for key in sorted(positions):
        rec = positions[key]
        D = _parse_date(rec["D"])
        if D not in cal_index:
            continue
        ixD = cal_index[D]
        if rec["status"] == "PENDING_ENTRY":
            ed = cal[ixD + 1] if ixD + 1 < len(cal) else None
            if ed is None:
                continue
            rec["entry_date"] = ed.isoformat()
            if ed > T:
                continue
            b = bar(rec["symbol"], ed)
            if b is None or b["open"] is None or b["open"] <= 0:
                rec["status"] = "ENTRY_UNAVAILABLE"
                rec["entry"] = None
                _rec_transition(rec, "ENTRY_UNAVAILABLE", T.isoformat())
                counts["entry_unavailable"] += 1
                changes.append(dict(key=key, event="ENTRY_UNAVAILABLE"))
                continue
            rec["entry"] = round(float(b["open"]), 6)
            rec["entry_asof"] = T.isoformat()
            rec["status"] = "OPEN"
            _rec_transition(rec, "ENTRY", T.isoformat())
            counts["entries_recorded"] += 1
            changes.append(dict(key=key, event="ENTRY", entry=rec["entry"]))
            sb = bar("SPY", ed)
            rec["spy_entry"] = round(float(sb["open"]), 6) if (sb and sb["open"] and sb["open"] > 0) else None
        if rec["status"] == "OPEN":
            xd = cal[ixD + HOLD] if ixD + HOLD < len(cal) else None
            if xd is None:
                continue
            rec["exit_date"] = xd.isoformat()
            if xd > T:
                continue
            b = bar(rec["symbol"], xd)
            if b is None or b["close"] is None or b["close"] <= 0:
                rec["status"] = "EXIT_UNAVAILABLE"
                rec["exit"] = None
                _rec_transition(rec, "EXIT_UNAVAILABLE", T.isoformat())
                counts["exit_unavailable"] += 1
                changes.append(dict(key=key, event="EXIT_UNAVAILABLE"))
                continue
            entry = rec.get("entry")
            rec["exit"] = round(float(b["close"]), 6)
            rec["exit_asof"] = T.isoformat()
            gross = float(b["close"]) / float(entry) - 1.0
            rec["gross_return_pct"] = round(gross * 100, 6)
            for c in COSTS:
                rec[f"net_return_pct_{c}bp"] = round((gross - c / 1e4) * 100, 6)
            sb = bar("SPY", xd)
            se = rec.get("spy_entry")
            sx = round(float(sb["close"]), 6) if (sb and sb["close"] and sb["close"] > 0) else None
            rec["spy_exit"] = sx
            if se is not None and sx is not None and se > 0:
                spy_ret = sx / se - 1.0
                rec["spy_return_pct"] = round(spy_ret * 100, 6)
                gex = (gross - spy_ret) * 1e4
                rec["gross_excess_bp"] = round(gex, 6)
                for c in COSTS:
                    rec[f"net_excess_bp_{c}"] = round(gex - c, 6)
                rec["benchmark_status"] = "OK"
            else:
                rec["spy_return_pct"] = None
                rec["gross_excess_bp"] = None
                for c in COSTS:
                    rec[f"net_excess_bp_{c}"] = None
                rec["benchmark_status"] = "SPY_BAR_UNAVAILABLE"
            rec["status"] = "CLOSED"
            _rec_transition(rec, "EXIT", T.isoformat())
            counts["exits_recorded"] += 1
            changes.append(dict(key=key, event="EXIT", exit=rec["exit"]))

    # ---- persist (canonical; same inputs + same as_of => identical bytes) ---------
    state["asof"] = T.isoformat()
    state["positions"] = {k: positions[k] for k in sorted(positions)}
    state_text = _dump_json(state)
    ledger_text = build_ledger(state)
    _atomic_write(sp, state_text)
    _atomic_write(state_dir / "ledger.jsonl", ledger_text)
    state_written = True

    rep = _run_report(state, "OK", T, fs, bars_meta, events_meta_light, changes,
                      extra=dict(state_written=state_written,
                                 data_stale=False,
                                 positions_summary={
                                     k: dict(symbol=v["symbol"], D=v["D"], status=v["status"],
                                             reaction=v.get("reaction"), entry_date=v.get("entry_date"),
                                             entry=v.get("entry"), exit_date=v.get("exit_date"),
                                             exit=v.get("exit"), vclass=v.get("vclass"),
                                             volume_ratio=v.get("volume_ratio"),
                                             net_return_pct_5bp=v.get("net_return_pct_5bp"),
                                             net_excess_bp_5=v.get("net_excess_bp_5"))
                                     for k, v in state["positions"].items()}))
    rep["counts"].update(counts)
    if out_path is not None:
        p = _guard_out(Path(out_path))
        p.write_text(json.dumps(rep, indent=1, sort_keys=True, allow_nan=False), encoding="utf-8")
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Forward-only PEAD paper shadow evaluator (no orders/network)")
    ap.add_argument("--manifest")
    ap.add_argument("--bars")
    ap.add_argument("--events")
    ap.add_argument("--asof")
    ap.add_argument("--forward-start")
    ap.add_argument("--state-dir", default=str(WORKDIR / "shadow_state"))
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    try:
        rep = run_shadow(bars_path=args.bars, events_path=args.events, asof=args.asof,
                         state_dir=args.state_dir, forward_start=args.forward_start,
                         manifest_path=args.manifest, out_path=args.out)
    except (ValueError, InputError) as exc:
        print(json.dumps(dict(mode="FORWARD_SHADOW", status="INPUT_ERROR", error=str(exc)), indent=1))
        return 2
    slim = {k: v for k, v in rep.items() if k != "positions_summary"}
    slim["positions_summary"] = rep.get("positions_summary", {})
    print(json.dumps(slim, indent=1, sort_keys=True, allow_nan=False))
    return 0 if rep.get("status") == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
