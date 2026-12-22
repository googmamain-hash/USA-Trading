#!/usr/bin/env python3
"""Frozen pre-open signals for proposals #2 and #3 (LOCAL_AI_PROPOSALS.md).

All inputs are PRIOR COMPLETED CLOSES ONLY.  Nothing in this module may look
at the signal date itself: the reference session is always
``calendar.prev_session(signal_date)``.  If any required input is missing or
is not present for that last completed session the state is ``unknown`` -
never a guess, never a forward fill.

Signal #2  correlation shock convexity
    Mean of the 45 unique Pearson correlations of the trailing-20 daily
    simple returns of Ten = AAPL AMD AMZN AVGO GOOGL META MSFT MU NVDA TSLA
    (20 returns from 21 consecutive completed sessions).
    state HIGH if mean >= 0.60, LOW if mean <= 0.20, else NEUTRAL.

Signal #3  inverted-curve downside acceleration
    VIX / VIX3M from data/spx_vix_daily.parquet joined by date to
    data/vix3m_daily.parquet at the last completed session.
    state INVERTED if ratio >= 1.00, STEEP if ratio <= 0.85, else NEUTRAL.

Every record keeps the raw inputs, the as-of timestamp and an eligibility
flag per signal plus a combined ``eligible`` flag.
"""
from __future__ import annotations

import importlib.util as _ilu
import math
import os as _os
import sys as _sys
import sysconfig as _sysconfig
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence


def _bootstrap_calendar():
    """Import our local calendar.py under the alias `ny_cal` while keeping
    the STDLIB `calendar` module importable.

    This directory is sys.path[0] for collector scripts, so a plain
    `import calendar` would resolve to this folder's calendar.py and break
    every third-party module that needs calendar.day_abbr / timegm (pandas
    does).  We therefore (1) force the stdlib calendar into sys.modules and
    (2) load our module under a private alias.
    """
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

TEN: tuple[str, ...] = (
    "AAPL", "AMD", "AMZN", "AVGO", "GOOGL", "META", "MSFT", "MU", "NVDA", "TSLA",
)
N_RETURNS = 20            # trailing window
N_SESSIONS = N_RETURNS + 1  # closes required
N_PAIRS = 45              # 10 choose 2 unique pairs
CORR_HIGH = 0.60
CORR_LOW = 0.20
RATIO_INVERTED = 1.00
RATIO_STEEP = 0.85

STATE_UNKNOWN = "unknown"
STATE_NEUTRAL = "NEUTRAL"
STATE_HIGH = "HIGH"
STATE_LOW = "LOW"
STATE_INVERTED = "INVERTED"
STATE_STEEP = "STEEP"

UTC = timezone.utc


# ---------------------------------------------------------------------------
# pure maths (no pandas, no network)
# ---------------------------------------------------------------------------
def pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Pearson r; None when either series has zero variance."""
    n = len(x)
    if n != len(y) or n < 2:
        return None
    mx = math.fsum(x) / n
    my = math.fsum(y) / n
    sxy = sxx = syy = 0.0
    for xi, yi in zip(x, y):
        dx = xi - mx
        dy = yi - my
        sxy += dx * dy
        sxx += dx * dx
        syy += dy * dy
    if sxx <= 0.0 or syy <= 0.0:
        return None
    return sxy / math.sqrt(sxx * syy)


def simple_returns(closes: Sequence[float]) -> list[float]:
    """Daily simple returns; needs len(closes) == N_SESSIONS."""
    if len(closes) != N_SESSIONS:
        raise ValueError(f"expected {N_SESSIONS} closes, got {len(closes)}")
    return [closes[i + 1] / closes[i] - 1.0 for i in range(N_RETURNS)]


def mean_correlation(closes_by_symbol: Mapping[str, Sequence[float]]) -> tuple[float | None, int, str | None]:
    """Mean Pearson correlation over all unique symbol pairs.

    Returns (mean, n_pairs, error).  error is None on success, otherwise a
    short reason string and mean is None.  n_pairs counts attempted pairs.
    """
    symbols = sorted(closes_by_symbol)
    if len(symbols) != len(TEN):
        return None, 0, f"need exactly {len(TEN)} symbols, got {len(symbols)}"
    missing = [s for s in TEN if s not in closes_by_symbol]
    if missing:
        return None, 0, f"missing symbols: {','.join(missing)}"
    rets = {}
    for s in symbols:
        try:
            rets[s] = simple_returns(list(closes_by_symbol[s]))
        except ValueError as exc:
            return None, 0, str(exc)
    total = 0.0
    pairs = 0
    for i, a in enumerate(symbols):
        for b in symbols[i + 1:]:
            r = pearson(rets[a], rets[b])
            if r is None:
                return None, pairs, f"zero-variance return series for pair {a}/{b}"
            total += r
            pairs += 1
    if pairs != N_PAIRS:
        return None, pairs, f"expected {N_PAIRS} pairs, got {pairs}"
    return total / pairs, pairs, None


def correlation_state(mean: float | None) -> str:
    if mean is None:
        return STATE_UNKNOWN
    if mean >= CORR_HIGH:
        return STATE_HIGH
    if mean <= CORR_LOW:
        return STATE_LOW
    return STATE_NEUTRAL


def ratio_state(ratio: float | None) -> str:
    if ratio is None or not math.isfinite(ratio):
        return STATE_UNKNOWN
    if ratio >= RATIO_INVERTED:
        return STATE_INVERTED
    if ratio <= RATIO_STEEP:
        return STATE_STEEP
    return STATE_NEUTRAL


# ---------------------------------------------------------------------------
# loaders (parquet -> plain python structures; only local files, no network)
# ---------------------------------------------------------------------------
def _as_date(v: Any) -> date:
    """Parquet may hand back str / datetime / Timestamp - normalise to date."""
    if isinstance(v, str):
        return date.fromisoformat(v[:10])
    if hasattr(v, "date"):
        return v.date()
    return v


def closes_from_parquet(data_root: str | Path) -> list[tuple[date, dict[str, float]]]:
    """data/underlying_daily_long.parquet -> [(date, {symbol: close}), ...]."""
    import pandas as p

    path = Path(data_root) / "underlying_daily_long.parquet"
    frame = p.read_parquet(path)
    frame = frame[frame["date"].notna()]
    out: dict[date, dict[str, float]] = {}
    for row in frame.itertuples(index=False):
        d = _as_date(row.date)
        out.setdefault(d, {})[str(row.symbol)] = float(row.close)
    return sorted(out.items())


def ratio_from_parquet(data_root: str | Path) -> list[tuple[date, float, float]]:
    """spx_vix_daily.parquet joined by date to vix3m_daily.parquet."""
    import pandas as p

    v = p.read_parquet(Path(data_root) / "spx_vix_daily.parquet")
    v3 = p.read_parquet(Path(data_root) / "vix3m_daily.parquet")
    merged = v.merge(v3, on="date", how="inner")
    out: list[tuple[date, float, float]] = []
    for row in merged.itertuples(index=False):
        out.append((_as_date(row.date), float(row.vix), float(row.vix3m)))
    out.sort(key=lambda t: t[0])
    return out


def _default_data_root() -> Path:
    return Path(__file__).resolve().parents[3] / "data"


# ---------------------------------------------------------------------------
# signal computation
# ---------------------------------------------------------------------------
def compute_correlation(signal_date: date,
                        closes: Sequence[tuple[date, Mapping[str, float]]],
                        source: str = "data/underlying_daily_long.parquet") -> dict[str, Any]:
    """Correlation state from closes strictly before signal_date only."""
    ref = cal.prev_session(signal_date)
    rows = dict(closes)
    block: dict[str, Any] = {
        "name": "#2 correlation shock convexity",
        "state": STATE_UNKNOWN,
        "eligible": False,
        "reason": None,
        "source": source,
        "as_of": None,
        "raw": {
            "thresholds": {"high": CORR_HIGH, "low": CORR_LOW},
            "n_sessions_required": N_SESSIONS,
            "n_returns": N_RETURNS,
            "n_pairs_expected": N_PAIRS,
            "n_pairs": 0,
            "mean_pearson": None,
            "symbols": list(TEN),
            "reference_session": ref.isoformat(),
            "window": None,
            "last_data_date": None,
            "missing_on_reference": [],
        },
    }
    raw = block["raw"]

    if not rows:
        block["reason"] = "no input data"
        return block

    last_data = max(rows)
    raw["last_data_date"] = last_data.isoformat()
    if last_data < ref:
        block["reason"] = (f"stale: last completed close in input is {last_data.isoformat()}, "
                           f"expected {ref.isoformat()}")
        raw["missing_on_reference"] = [ref.isoformat()]
        return block
    if ref not in rows:
        block["reason"] = f"reference session {ref.isoformat()} missing from input"
        return block

    present = rows.get(ref, {})
    missing = [s for s in TEN if s not in present]
    raw["missing_on_reference"] = missing
    if missing:
        block["reason"] = (f"incomplete: {len(missing)} of {len(TEN)} Ten names missing on "
                           f"reference session {ref.isoformat()}: {','.join(missing)}")
        return block

    # 21 consecutive completed sessions ending at ref (calendar-based, so a
    # hole in the data table cannot be silently skipped)
    window_dates = cal.prior_sessions(ref + cal.timedelta(days=1), N_SESSIONS)
    series: dict[str, list[float]] = {s: [] for s in TEN}
    for d in window_dates:
        row = rows.get(d)
        if row is None:
            block["reason"] = f"missing session {d.isoformat()} in trailing window"
            return block
        absent = [s for s in TEN if s not in row]
        if absent:
            block["reason"] = (f"incomplete: {','.join(absent)} missing on "
                               f"{d.isoformat()} within trailing window")
            return block
        for s in TEN:
            series[s].append(float(row[s]))

    mean, pairs, err = mean_correlation(series)
    raw["window"] = [window_dates[0].isoformat(), window_dates[-1].isoformat()]
    raw["n_pairs"] = pairs
    raw["mean_pearson"] = mean
    if err is not None:
        block["reason"] = err
        return block

    block["state"] = correlation_state(mean)
    block["eligible"] = True
    block["as_of"] = ref.isoformat()
    block["reason"] = None
    return block


def compute_ratio(signal_date: date,
                  ratio_rows: Sequence[tuple[date, float, float]],
                  source: str = "data/spx_vix_daily.parquet join data/vix3m_daily.parquet") -> dict[str, Any]:
    """VIX/VIX3M state from the prior completed session only."""
    ref = cal.prev_session(signal_date)
    block: dict[str, Any] = {
        "name": "#3 inverted-curve downside acceleration",
        "state": STATE_UNKNOWN,
        "eligible": False,
        "reason": None,
        "source": source,
        "as_of": None,
        "raw": {
            "thresholds": {"inverted": RATIO_INVERTED, "steep": RATIO_STEEP},
            "reference_session": ref.isoformat(),
            "last_data_date": None,
            "vix": None,
            "vix3m": None,
            "ratio": None,
        },
    }
    raw = block["raw"]
    rows = sorted(ratio_rows, key=lambda t: t[0])
    if not rows:
        block["reason"] = "no input data"
        return block
    last_data = rows[-1][0]
    raw["last_data_date"] = last_data.isoformat()
    if last_data < ref:
        block["reason"] = (f"stale: last VIX/VIX3M row is {last_data.isoformat()}, "
                           f"expected {ref.isoformat()}")
        return block
    ref_rows = [r for r in rows if r[0] == ref]
    if not ref_rows:
        block["reason"] = f"no VIX/VIX3M row for reference session {ref.isoformat()}"
        return block
    _, vix, vix3m = ref_rows[-1]
    if vix3m == 0 or not math.isfinite(vix) or not math.isfinite(vix3m):
        block["reason"] = "non-finite VIX/VIX3M inputs"
        return block
    ratio = vix / vix3m
    raw["vix"] = vix
    raw["vix3m"] = vix3m
    raw["ratio"] = ratio
    block["state"] = ratio_state(ratio)
    block["eligible"] = True
    block["as_of"] = ref.isoformat()
    block["reason"] = None
    return block


def compute_signals(signal_date: date,
                    data_root: str | Path | None = None,
                    closes: Sequence[tuple[date, Mapping[str, float]]] | None = None,
                    ratio_rows: Sequence[tuple[date, float, float]] | None = None,
                    now_utc: datetime | None = None) -> dict[str, Any]:
    """Build the full pre-open signal record for `signal_date`.

    `closes` / `ratio_rows` may be injected (tests); otherwise they are read
    from local parquet files under `data_root`.
    """
    if (closes is None) != (ratio_rows is None):
        # allow one-sided injection for focused tests
        pass
    root = Path(data_root) if data_root is not None else _default_data_root()
    if closes is None:
        closes = closes_from_parquet(root)
    if ratio_rows is None:
        ratio_rows = ratio_from_parquet(root)

    corr = compute_correlation(signal_date, closes)
    ratio = compute_ratio(signal_date, ratio_rows)
    as_of_utc = now_utc if now_utc is not None else datetime.now(UTC)
    if as_of_utc.tzinfo is None:
        raise ValueError("now_utc must be timezone-aware")

    open_et = cal.session_open(signal_date)
    record = {
        "signal_date": signal_date.isoformat(),
        "signal_definition": "computed BEFORE open from prior completed closes only",
        "prior_completed_session": cal.prev_session(signal_date).isoformat(),
        "session_open_et": cal.iso_z(open_et),
        "as_of_utc": cal.iso_z(as_of_utc),
        "correlation": corr,
        "ratio": ratio,
        "eligible": bool(corr["eligible"] and ratio["eligible"]),
        "note": ("states are unknown when any input is missing or not from the last "
                 "completed session; no forward fill, no guessing"),
    }
    return record


def summarize(record: Mapping[str, Any]) -> str:
    """One-line human summary used by the dry run and the report."""
    c = record["correlation"]
    r = record["ratio"]
    c_state = c["state"] if c["eligible"] else f"{c['state']}({c['reason']})"
    r_state = r["state"] if r["eligible"] else f"{r['state']}({r['reason']})"
    return (f"signals for {record['signal_date']}: #2 correlation={c_state}; "
            f"#3 ratio={r_state}")
