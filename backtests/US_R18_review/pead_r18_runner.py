#!/usr/bin/env python3
"""US-R16–18 reusable forward-only PEAD runner around US_R15_20261222/pead_shadow.py.

Writes only under its own US_R18_review root (or a test root inside it). Reads the
R15 evaluator read-only (bytecode writes disabled), never modifies R15 state/files.

What it does
------------
* Prepares a fresh dated input (bars.csv, events.csv, manifest.json) directly from
  local project parquet files for a supplied completed NYSE session (`--asof`).
* Requires a COMPLETE SPY benchmark over the lookback window: exactly one valid
  finite positive open/close SPY row on every session through as_of. Missing,
  duplicate, invalid, or stale SPY data fails closed before any state write.
* Keeps a separate immutable forward boundary that must be strictly after
  2026-12-21 (minimum 2026-12-22). The boundary is persisted by pead_shadow's
  immutable `forward_start`; changing it later is refused.
* Skips rows/events after as_of (no lookahead), refuses a stale as_of, and fails
  closed without creating/altering state or prepared files on any validation error.
* Forward-only: no retrospective replay, no network, no broker, no orders, no LLM.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
R15_DIR = BASE_DIR.parent / "US_R15_20261222"
R15_SHADOW = R15_DIR / "pead_shadow.py"
DEFAULT_DATA_DIR = Path("C:/USA Trading/data")
MIN_FORWARD_START = date(2026, 12, 22)  # strictly after 2026-12-21
BAR_LOOKBACK_DAYS = 90
EVENT_LOOKBACK_DAYS = 30
CALENDAR_MIN = date(2026, 1, 1)
CALENDAR_MAX = date(2028, 12, 31)
ET = ZoneInfo("America/New_York")
_MOD = None


class PrepFailure(Exception):
    def __init__(self, status: str, error: str, details: dict | None = None):
        super().__init__(error)
        self.status = status
        self.error = error
        self.details = details or {}


def load_pead_shadow(path: Path = R15_SHADOW):
    """Load R15 pead_shadow.py read-only without creating bytecode in R15."""
    global _MOD
    if _MOD is not None:
        return _MOD
    if not Path(path).exists():
        raise FileNotFoundError(f"R15 pead_shadow.py missing: {path}")
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("r15_pead_shadow_readonly", str(path))
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    _MOD = mod
    return mod


def _parse_date(v) -> date:
    if isinstance(v, date) and not isinstance(v, datetime):
        return v
    if isinstance(v, datetime):
        return v.date()
    return date.fromisoformat(str(v)[:10])


def _inside(root: Path, path: Path) -> bool:
    r = Path(root).resolve()
    p = Path(path).resolve()
    return p == r or r in p.parents


def _check_inside(root: Path, path: Path, label: str) -> Path:
    p = Path(path)
    if not _inside(root, p):
        raise PrepFailure("OUTPUT_OUTSIDE_ROOT", f"{label} must be inside {Path(root).resolve()}: {p}")
    return p


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def _fail(status: str, asof: str | None, forward_start: str | None, error: str,
          extra: dict | None = None) -> dict:
    out = dict(mode="R18_FORWARD_RUNNER", status=status, asof=asof,
               forward_start=forward_start, boundary_min=MIN_FORWARD_START.isoformat(),
               state_written=False, error=error)
    if extra:
        out.update(extra)
    return out


def _parse_event_et(raw) -> datetime:
    if isinstance(raw, pd.Timestamp):
        if raw.tzinfo is None:
            raise ValueError("naive datetime rejected")
        return raw.tz_convert("America/New_York").to_pydatetime()
    s = str(raw).strip()
    if not s or s.lower() == "nat":
        raise ValueError("empty datetime")
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("naive datetime rejected")
    return t.astimezone(ET)


def _read_parquet_table(path: Path, needed: tuple[str, ...], start: date | None = None,
                        end: date | None = None, symbol: str | None = None,
                        columns_extra: tuple[str, ...] = ()) -> pd.DataFrame:
    if not path.exists():
        raise PrepFailure("DATA_MISSING", f"missing input file: {path}")
    try:
        import pyarrow.parquet as pq
        names = pq.ParquetFile(path).schema_arrow.names
    except Exception as exc:
        raise PrepFailure("DATA_MISSING", f"unreadable parquet {path.name}: {type(exc).__name__}: {exc}")
    missing_cols = [c for c in needed if c not in names]
    if missing_cols:
        raise PrepFailure("INPUT_SCHEMA_ERROR", f"{path.name} missing columns {missing_cols}")
    cols = list(dict.fromkeys([*needed, *columns_extra]))
    cols = [c for c in cols if c in names]
    filters = []
    if start is not None and end is not None and "date" in cols:
        filters.append(("date", ">=", start.isoformat()))
        filters.append(("date", "<=", end.isoformat()))
    if symbol is not None and "symbol" in cols:
        filters.append(("symbol", "==", symbol))
    try:
        df = pd.read_parquet(path, columns=cols, filters=filters or None)
    except Exception:
        # fallback read then filter in pandas (keeps failure semantics for corrupt files)
        try:
            df = pd.read_parquet(path, columns=cols)
        except Exception as exc:
            raise PrepFailure("DATA_MISSING", f"unreadable input file {path.name}: {type(exc).__name__}: {exc}")
        if start is not None and end is not None and "date" in df.columns:
            dt = pd.to_datetime(df["date"], errors="coerce")
            df = df[(dt >= pd.Timestamp(start)) & (dt <= pd.Timestamp(end))]
        if symbol is not None and "symbol" in df.columns:
            df = df[df["symbol"].astype(str).str.strip().str.upper() == symbol]
    df = df.copy()
    if "symbol" in df.columns:
        df["symbol"] = df["symbol"].astype(str).str.strip().str.upper()
    if "date" in df.columns:
        dt = pd.to_datetime(df["date"], errors="coerce")
        df["date"] = dt.dt.strftime("%Y-%m-%d")
        df = df[df["date"].notna()]
    if "symbol" in df.columns:
        df = df[df["symbol"].notna() & (df["symbol"] != "")]
    for c in ("open", "close", "volume"):
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
        elif c == "volume":
            df["volume"] = np.nan
    return df


def build_prepared(asof: date, data_dir: Path, forward_start: date) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Validate local data and build fresh input frames for asof. No writes here."""
    mod = load_pead_shadow()
    if not (CALENDAR_MIN <= asof <= CALENDAR_MAX):
        raise PrepFailure("CALENDAR_UNSUPPORTED", f"as_of {asof} outside frozen calendar 2026-2028")
    try:
        if not mod.is_session(asof):
            raise PrepFailure("NOT_A_SESSION", f"{asof} is not an NYSE session in frozen calendar")
    except Exception as exc:
        if isinstance(exc, PrepFailure):
            raise
        raise PrepFailure("CALENDAR_UNSUPPORTED", str(exc))

    data_dir = Path(data_dir)
    bar_start = max(asof - timedelta(days=BAR_LOOKBACK_DAYS), CALENDAR_MIN)
    event_start = max(asof - timedelta(days=EVENT_LOOKBACK_DAYS), CALENDAR_MIN)
    asof_s = asof.isoformat()

    stocks_path = data_dir / "sp500_daily.parquet"
    spy_path = data_dir / "underlying_daily_long.parquet"
    events_path = data_dir / "earnings_sp500.parquet"

    # ---- stocks (freshness checked before benchmark) ----
    stocks = _read_parquet_table(stocks_path, ("symbol", "date", "open", "close"),
                                 start=bar_start, end=asof, columns_extra=("volume",))
    stock_spy_excluded = int((stocks["symbol"] == "SPY").sum())
    stocks = stocks[stocks["symbol"] != "SPY"].copy()
    if "volume" not in stocks.columns:
        stocks["volume"] = np.nan
    stocks = stocks[(stocks["date"] >= bar_start.isoformat()) & (stocks["date"] <= asof_s)].copy()
    stock_rows_on_asof = int((stocks["date"] == asof_s).sum())
    if stock_rows_on_asof == 0:
        max_stock_date = str(stocks["date"].max()) if len(stocks) else None
        raise PrepFailure(
            "STALE_INPUT",
            f"no stock bars dated {asof_s} in {stocks_path.name}; refusing stale input",
            dict(source_max_date_in_window=max_stock_date, bar_start=bar_start.isoformat(),
                 rows_in_window=len(stocks)),
        )
    stock_dup_rows = int(stocks.duplicated(["symbol", "date"], keep=False).sum())

    # ---- complete SPY benchmark ----
    spy = _read_parquet_table(spy_path, ("symbol", "date", "open", "close"),
                              start=bar_start, end=asof, symbol="SPY", columns_extra=("volume",))
    if "volume" not in spy.columns:
        spy["volume"] = np.nan
    spy = spy[(spy["date"] >= bar_start.isoformat()) & (spy["date"] <= asof_s)].copy()
    expected_sessions = [d.isoformat() for d in mod.session_list(bar_start, asof)]
    dup_mask = spy.duplicated("date", keep=False)
    dup_dates = sorted(set(spy.loc[dup_mask, "date"].tolist()))
    bad_mask = (~np.isfinite(spy["open"].to_numpy(dtype=float))) | (~np.isfinite(spy["close"].to_numpy(dtype=float))) \
        | (spy["open"].to_numpy(dtype=float) <= 0) | (spy["close"].to_numpy(dtype=float) <= 0)
    bad_dates = sorted(set(spy.loc[bad_mask, "date"].tolist())) if len(spy) else []
    present = set(spy["date"].tolist())
    missing_dates = [d for d in expected_sessions if d not in present]
    if dup_dates or missing_dates or bad_dates:
        details = dict(expected_sessions=len(expected_sessions),
                       spy_rows=len(spy),
                       missing_spy_sessions=missing_dates,
                       duplicate_spy_sessions=dup_dates,
                       invalid_spy_sessions=bad_dates,
                       first_missing=missing_dates[:5],
                       benchmark_start=bar_start.isoformat(),
                       benchmark_end=asof_s)
        raise PrepFailure("SPY_BENCHMARK_INCOMPLETE",
                          f"complete valid SPY benchmark required for {bar_start}..{asof}; "
                          f"missing={len(missing_dates)} duplicate={len(dup_dates)} invalid={len(bad_dates)}",
                          details)
    if len(spy) != len(expected_sessions):
        # extra non-session rows are still not a complete benchmark issue, but fail closed on ambiguity
        raise PrepFailure("SPY_BENCHMARK_INCOMPLETE",
                          f"SPY benchmark row count {len(spy)} != sessions {len(expected_sessions)}",
                          dict(benchmark_start=bar_start.isoformat(), benchmark_end=asof_s))

    # ---- events ----
    if not events_path.exists():
        raise PrepFailure("DATA_MISSING", f"missing input file: {events_path}")
    try:
        import pyarrow.parquet as pq
        names = pq.ParquetFile(events_path).schema_arrow.names
    except Exception as exc:
        raise PrepFailure("DATA_MISSING", f"unreadable parquet {events_path.name}: {type(exc).__name__}: {exc}")
    for c in ("symbol", "datetime"):
        if c not in names:
            raise PrepFailure("INPUT_SCHEMA_ERROR", f"{events_path.name} missing column {c}")
    try:
        ev_raw = pd.read_parquet(events_path, columns=["symbol", "datetime"])
    except Exception as exc:
        raise PrepFailure("DATA_MISSING", f"unreadable input file {events_path.name}: {type(exc).__name__}: {exc}")

    good_events = []
    invalid_events = 0
    naive_events = 0
    before_window = 0
    after_asof = 0
    for row in ev_raw.itertuples(index=False):
        try:
            rel = _parse_event_et(getattr(row, "datetime"))
            sym = str(getattr(row, "symbol")).strip().upper()
            if not sym:
                raise ValueError("empty symbol")
        except (ValueError, TypeError) as exc:
            invalid_events += 1
            if "naive" in str(exc):
                naive_events += 1
            continue
        ed = rel.date()
        if ed < event_start:
            before_window += 1
            continue
        if ed > asof:
            after_asof += 1
            continue
        good_events.append(dict(symbol=sym, datetime=rel.isoformat(), release_et=rel))
    good_events.sort(key=lambda e: (e["release_et"], e["symbol"]))
    events = pd.DataFrame({"symbol": [e["symbol"] for e in good_events],
                           "datetime": [e["datetime"] for e in good_events]}).reset_index(drop=True)

    # ---- assemble fresh bars (<= as_of only; no future rows) ----
    bars = pd.concat([
        stocks[["symbol", "date", "open", "close", "volume"]],
        spy[["symbol", "date", "open", "close", "volume"]],
    ], ignore_index=True)
    bars = bars.sort_values(["date", "symbol"]).reset_index(drop=True)
    if len(bars) and str(bars["date"].max()) > asof_s:
        raise PrepFailure("LOOKAHEAD_LEAK", f"prepared bars exceed as_of {asof_s}")

    manifest = dict(
        schema="r18_prepared_input_v1",
        as_of=asof_s,
        forward_start=forward_start.isoformat(),
        bars="bars.csv",
        events="events.csv",
        source=dict(
            stocks=str(stocks_path),
            spy=str(spy_path),
            events=str(events_path),
            stocks_parquet="sp500_daily.parquet",
            spy_parquet="underlying_daily_long.parquet",
            events_parquet="earnings_sp500.parquet",
        ),
        lookback=dict(bar_days=BAR_LOOKBACK_DAYS, event_days=EVENT_LOOKBACK_DAYS,
                      bar_start=bar_start.isoformat(), event_start=event_start.isoformat()),
        spy_benchmark=dict(status="COMPLETE", sessions=len(expected_sessions),
                           first=expected_sessions[0] if expected_sessions else None,
                           last=expected_sessions[-1] if expected_sessions else None,
                           rows=len(spy)),
        row_counts=dict(
            stocks_rows=int(len(stocks)),
            spy_rows=int(len(spy)),
            bars_rows=int(len(bars)),
            events_rows=int(len(events)),
            stock_rows_on_asof=stock_rows_on_asof,
            spy_rows_on_asof=int((spy["date"] == asof_s).sum()),
            stock_duplicate_rows_excluded_by_pead=stock_dup_rows,
            stock_spy_rows_excluded=stock_spy_excluded,
            events_rows_raw=int(len(ev_raw)),
            events_invalid_dropped=invalid_events,
            events_naive_dropped=naive_events,
            events_before_window_excluded=before_window,
            events_after_asof_excluded=after_asof,
        ),
        notes=[
            "fresh input built from local project parquet files only; no network",
            "rows/events after as_of excluded (no lookahead)",
            "complete SPY benchmark required on every session from bar_start through as_of",
            f"forward boundary is separate and immutable; minimum {MIN_FORWARD_START.isoformat()}",
            "paper forward shadow only; not a live order or performance claim",
        ],
    )
    return bars, events, manifest


def prepare_input(asof: date, data_dir: Path, prepared_dir: Path, forward_start: date) -> dict:
    """Validate and atomically write fresh prepared input. Returns manifest dict."""
    bars, events, manifest = build_prepared(asof, data_dir, forward_start)
    prepared_dir = Path(prepared_dir)
    prepared_dir.mkdir(parents=True, exist_ok=True)
    _atomic_write_text(prepared_dir / "bars.csv", bars.to_csv(index=False))
    _atomic_write_text(prepared_dir / "events.csv", events.to_csv(index=False))
    _atomic_write_text(prepared_dir / "manifest.json",
                       json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    manifest = dict(manifest)
    manifest["prepared_dir"] = str(prepared_dir.resolve())
    manifest["manifest_path"] = str((prepared_dir / "manifest.json").resolve())
    return manifest


def _precheck_state(state_dir: Path, asof: date, forward_start: date):
    """Early fail-closed checks before writing prepared input."""
    sp = Path(state_dir) / "state.json"
    if not sp.exists():
        return None
    try:
        st = json.loads(sp.read_text(encoding="utf-8"))
    except Exception as exc:
        return _fail("STATE_CORRUPT", asof.isoformat(), forward_start.isoformat(),
                     f"unreadable state: {exc}")
    if not isinstance(st, dict) or st.get("schema") != "pead_shadow_v1":
        return _fail("STATE_SCHEMA_MISMATCH", asof.isoformat(), forward_start.isoformat(),
                     f"unexpected state schema: {st.get('schema') if isinstance(st, dict) else type(st).__name__}")
    try:
        saved_fs = _parse_date(st.get("forward_start"))
    except Exception as exc:
        return _fail("STATE_CORRUPT", asof.isoformat(), forward_start.isoformat(),
                     f"invalid saved forward_start: {exc}")
    if saved_fs < MIN_FORWARD_START:
        return _fail("FORWARD_BOUNDARY_INVALID", asof.isoformat(), forward_start.isoformat(),
                     f"saved forward_start {saved_fs} is not after {date(2026,12,21)}")
    if saved_fs != forward_start:
        return _fail("FORWARD_START_IMMUTABLE", asof.isoformat(), forward_start.isoformat(),
                     f"saved forward_start={saved_fs}, requested={forward_start}")
    try:
        saved_asof = _parse_date(st.get("asof"))
    except Exception as exc:
        return _fail("STATE_CORRUPT", asof.isoformat(), forward_start.isoformat(),
                     f"invalid saved asof: {exc}")
    if asof < saved_asof:
        return _fail("ASOF_BEFORE_STATE", asof.isoformat(), forward_start.isoformat(),
                     f"as_of {asof} < saved as_of {saved_asof}")
    return None


def run_runner(asof, forward_start=MIN_FORWARD_START, data_dir=DEFAULT_DATA_DIR,
               root=BASE_DIR, state_dir=None, prepared_dir=None, out_path=None) -> dict:
    """Runner entry: validate boundary -> precheck state -> prepare -> call R15 shadow."""
    root = Path(root)
    try:
        root.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass
    asof_s = str(asof)
    fs_s = str(forward_start)
    try:
        asof_d = _parse_date(asof)
    except Exception as exc:
        return _fail("INPUT_ERROR", asof_s, fs_s, f"invalid as_of: {exc}")
    asof_s = asof_d.isoformat()
    try:
        fs_d = _parse_date(forward_start)
    except Exception as exc:
        return _fail("INPUT_ERROR", asof_s, fs_s, f"invalid forward_start: {exc}")
    fs_s = fs_d.isoformat()
    if fs_d < MIN_FORWARD_START:
        return _fail("FORWARD_BOUNDARY_INVALID", asof_s, fs_s,
                     f"forward boundary must be strictly after 2026-12-21 "
                     f"(min {MIN_FORWARD_START.isoformat()}), got {fs_d}")

    state_dir = Path(state_dir) if state_dir is not None else root / "shadow_state"
    prepared_dir = Path(prepared_dir) if prepared_dir is not None else root / "prepared" / asof_s
    try:
        _check_inside(root, state_dir, "state_dir")
        _check_inside(root, prepared_dir, "prepared_dir")
        if out_path is not None:
            _check_inside(root, Path(out_path), "out_path")
    except PrepFailure as exc:
        return _fail(exc.status, asof_s, fs_s, exc.error)

    pre = _precheck_state(state_dir, asof_d, fs_d)
    if pre is not None:
        if out_path is not None:
            try:
                _atomic_write_text(Path(out_path), json.dumps(pre, indent=1, sort_keys=True, allow_nan=False) + "\n")
            except Exception:
                pass
        return pre

    # prepare fresh input (validation failure writes nothing: no prepared dir, no state)
    try:
        manifest = prepare_input(asof_d, Path(data_dir), prepared_dir, fs_d)
    except PrepFailure as exc:
        out = _fail(exc.status, asof_s, fs_s, exc.error, extra=dict(details=exc.details))
        if out_path is not None:
            try:
                _atomic_write_text(Path(out_path), json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n")
            except Exception:
                pass
        return out

    mod = load_pead_shadow()
    mod.WORKDIR = root.resolve()  # runtime-only guard root; R15 file untouched
    try:
        shadow_rep = mod.run_shadow(
            manifest_path=Path(manifest["manifest_path"]),
            asof=asof_s,
            forward_start=fs_s,
            state_dir=str(state_dir),
            out_path=None,
        )
    except Exception as exc:
        out = _fail("SHADOW_EXCEPTION", asof_s, fs_s, f"{type(exc).__name__}: {exc}",
                    extra=dict(prepared=manifest))
        if out_path is not None:
            try:
                _atomic_write_text(Path(out_path), json.dumps(out, indent=1, sort_keys=True, allow_nan=False) + "\n")
            except Exception:
                pass
        return out

    status = shadow_rep.get("status", "SHADOW_UNKNOWN")
    result = dict(
        mode="R18_FORWARD_RUNNER",
        status=status,
        asof=asof_s,
        forward_start=fs_s,
        boundary_min=MIN_FORWARD_START.isoformat(),
        data_dir=str(Path(data_dir)),
        root=str(root.resolve()),
        state_dir=str(Path(state_dir).resolve()),
        prepared_dir=str(Path(prepared_dir).resolve()),
        state_written=bool(shadow_rep.get("state_written", False)),
        prepared=manifest,
        shadow=shadow_rep,
    )
    if status != "OK":
        result["error"] = shadow_rep.get("error", f"pead_shadow status={status}")
    if out_path is not None:
        _atomic_write_text(Path(out_path), json.dumps(result, indent=1, sort_keys=True, allow_nan=False) + "\n")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="US-R18 forward PEAD runner (offline, fail-closed, paper only)")
    ap.add_argument("--asof", required=True, help="supplied completed NYSE session YYYY-MM-DD")
    ap.add_argument("--forward-start", default=MIN_FORWARD_START.isoformat(),
                    help="immutable forward boundary; must be >= 2026-12-22")
    ap.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    ap.add_argument("--root", default=str(BASE_DIR))
    ap.add_argument("--state-dir", default=None)
    ap.add_argument("--prepared-dir", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)
    rep = run_runner(
        asof=args.asof, forward_start=args.forward_start, data_dir=Path(args.data_dir),
        root=Path(args.root), state_dir=Path(args.state_dir) if args.state_dir else None,
        prepared_dir=Path(args.prepared_dir) if args.prepared_dir else None,
        out_path=Path(args.out) if args.out else None,
    )
    print(json.dumps(rep, indent=1, sort_keys=True, allow_nan=False))
    return 0 if rep.get("status") == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
