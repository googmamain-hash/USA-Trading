"""Build the 38 Phase-3 pilot inputs into raw/<stem>/ per the handoff contract.

Read-only against the provider (data/lse_client._request). Never modifies
pilot.csv / pilot_check.py / phase3.py / coverage.py / FREEZE.md.
Resumable: raw/_build_progress.json records per-stem completion.
Usage: python build_pilot_inputs.py [--limit N]
"""
from __future__ import annotations

import io
import json
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
PROGRESS = RAW / "_build_progress.json"
LOG = RAW / "_build_log.json"
SESSION_INITIAL_USAGE = {  # observed at session start, before any build call
    "bytes_since_start": 917978799,
    "calls_per_minute": 60,
    "plan": "free",
    "data_history": {"first": "2016-12-20", "months": 120,
                     "plan": "Global Markets Free"},
    "observed_at": "session start (pre-build probes followed)",
}

sys.path.insert(0, "C:/USA Trading/data")
from lse_client import _request  # noqa: E402

LAST = {"t": 0.0}
CALLS = {"n": 0}


def req(path: str, params: dict | None = None, timeout: int = 900):
    """Throttled provider request. Returns (http_status, body|None, headers, error)."""
    gap = 1.1 - (time.time() - LAST["t"])
    if gap > 0:
        time.sleep(gap)
    CALLS["n"] += 1
    LAST["t"] = time.time()
    try:
        body, hdrs = _request(path, params, timeout=timeout)
        return 200, body, hdrs, ""
    except Exception as e:
        code = getattr(e, "code", None)
        try:
            msg = e.read().decode(errors="ignore")[:300]
        except Exception:
            msg = str(e)[:300]
        return code, None, {}, msg


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def parse_osi(sym: str) -> dict | None:
    """ROOT<sp><YYMMDD><C/P><strike*1000 8d> parsed from the right, no guessing."""
    if not isinstance(sym, str) or len(sym) < 15:
        return None
    strike8, side, ymd = sym[-8:], sym[-9], sym[-15:-9]
    if not (strike8.isdigit() and side in "CP" and ymd.isdigit() and len(ymd) == 6):
        return None
    return {"strike": int(strike8) / 1000.0, "side": side, "yymmdd": ymd}


def day_minus_plus(day: str, n: int) -> str:
    return (pd.Timestamp(day) + pd.Timedelta(days=n)).strftime("%Y-%m-%d")


def write_prov(folder: Path, prov: dict) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "provenance.json").write_text(
        json.dumps(prov, indent=1, default=str), encoding="utf-8")


def fetch_pairs(underlying: str, expiry: str):
    """Page /v3/pairs with offset until exhausted.
    Returns (rows, request_records, err, underlying_object)."""
    rows, recs, offset, und_obj = [], [], 0, None
    while True:
        params = {"market": "us_options", "underlying": underlying, "expiry": expiry,
                  "limit": 500, "offset": offset}
        code, body, hdrs, err = req("/v3/pairs", params)
        rec = {"path": "/v3/pairs", "params": dict(params), "http": code,
               "ts": now(), "error": err or None}
        if code != 200:
            recs.append(rec)
            return rows, recs, {"http": code, "error": err}, und_obj
        r = json.loads(body.decode())
        batch = r.get("pairs", [])
        if und_obj is None and r.get("underlying"):
            und_obj = r["underlying"]
        rec.update({"count": r.get("count"), "total": r.get("total"),
                    "has_more": r.get("has_more"), "rows_returned": len(batch)})
        recs.append(rec)
        rows.extend(batch)
        if not r.get("has_more") or not batch:
            return rows, recs, None, und_obj
        offset += len(batch)
        if offset > (r.get("total") or 0):
            return rows, recs, None, und_obj


def fetch_candles(market: str, symbol: str, dfrom: str, dto: str,
                  extra: dict | None = None):
    params = {"market": market, "symbol": symbol, "data": "candles",
              "timeframe": "1m", "from": dfrom, "to": dto}
    if extra:
        params.update(extra)
    code, body, hdrs, err = req("/v3/export", params, timeout=1800)
    rec = {"path": "/v3/export", "params": dict(params), "http": code, "ts": now(),
           "error": err or None,
           "x_export_rows": hdrs.get("x-export-rows"),
           "x_lse3_adjusted": hdrs.get("x-lse3-adjusted")}
    if code != 200:
        return None, rec
    try:
        df = pd.read_parquet(io.BytesIO(body))
    except Exception as ex:
        rec["error"] = f"parquet parse failed: {ex}"
        return None, rec
    rec["parsed_rows"] = len(df)
    rec["columns"] = list(df.columns)
    return df, rec


def validate_minute_index(df: pd.DataFrame, col: str = "time") -> dict:
    out = {"rows": int(len(df)), "tz": str(df[col].dt.tz) if len(df) else
           str(getattr(df[col].dtype, "tz", None))}
    if len(df) == 0:
        out["all_minute_aligned"] = True
        return out
    out["all_minute_aligned"] = bool((df[col].dt.second == 0).all()
                                     and (df[col].dt.microsecond == 0).all())
    return out


def et_series(s: pd.Series) -> pd.Series:
    return s.dt.tz_convert("America/New_York")


def empty_bars() -> pd.DataFrame:
    return pd.DataFrame({
        "time": pd.Series(dtype="datetime64[ms, UTC]"),
        "symbol": pd.Series(dtype="object"),
        "open": pd.Series(dtype="float64"),
        "volume": pd.Series(dtype="float64"),
    })


def process_stem(symbol: str, day: str, exp: str, role: str, half: str) -> dict:
    stem = f"{symbol}_{day}_{exp}"
    folder = RAW / stem
    prov: dict = {
        "stem": stem, "role": role, "half": half, "pilot_symbol": symbol,
        "entry_day": day, "expiry": exp, "built_at": now(),
        "requests": [], "missing": [], "notes": [],
    }
    result = {"stem": stem, "role": role, "half": half, "errors": []}

    # ---- ticker decision (META rows: probe both candidates for stock data) ----
    candidates = ["META", "FB"] if symbol == "META" else [symbol]
    spot_df, spot_rec, ticker, ticker_ev = None, None, None, []
    for cand in candidates:
        df, rec = fetch_candles("us_stocks", cand, day_minus_plus(day, -1),
                                day_minus_plus(day, 1), {"adjusted": "false"})
        prov["requests"].append(rec)
        has_day = False
        if df is not None and len(df):
            has_day = bool((et_series(df["time"]).dt.strftime("%Y-%m-%d") == day).any())
        ticker_ev.append({"candidate": cand, "http": rec["http"],
                          "rows": rec.get("parsed_rows", 0),
                          "covers_entry_day": has_day,
                          "error": rec.get("error")})
        if df is not None and len(df) and has_day and ticker is None:
            ticker, spot_df, spot_rec = cand, df, rec
    prov["ticker_investigation"] = {
        "reason": ("Facebook, Inc. renamed to Meta Platforms, Inc. in June 2022; "
                   "pilot control 2022-03-08 predates the rename" if symbol == "META"
                   else "pilot symbol used directly"),
        "candidates": ticker_ev, "chosen_ticker": ticker,
    }
    if ticker is None:
        prov["missing"].append({"item": "spot.parquet",
                                "reason": "no stock 1m data for any candidate ticker "
                                          f"covering {day}: {ticker_ev}"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": "spot data unavailable",
                       "ticker_evidence": ticker_ev})
        return result
    result["ticker"] = ticker

    # ---- spot.parquet: keep ALL rows from the raw response ----
    if "time" not in spot_df.columns or "open" not in spot_df.columns:
        prov["missing"].append({"item": "spot.parquet",
                                "reason": f"missing required columns: {list(spot_df.columns)}"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": "spot columns"})
        return result
    val = validate_minute_index(spot_df)
    if not val["all_minute_aligned"]:
        prov["missing"].append({"item": "spot.parquet",
                                "reason": f"timestamps not minute-aligned: {val}"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": "spot not minute-aligned"})
        return result
    if spot_df["time"].dt.tz is None:
        prov["missing"].append({"item": "spot.parquet", "reason": "time not tz-aware"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": "spot tz"})
        return result
    spot_et = et_series(spot_df["time"])
    day_mask = spot_et.dt.strftime("%Y-%m-%d") == day
    day_spot = spot_df[day_mask]
    day_et = spot_et[day_mask]
    minutes = day_et.dt.hour * 60 + day_et.dt.minute
    if minutes.duplicated().any():
        dups = sorted(set(minutes[minutes.duplicated()]))
        prov["missing"].append({"item": "spot.parquet",
                                "reason": f"duplicate ET minutes on {day}: {dups}"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": f"duplicate spot minutes {dups}"})
        return result
    folder.mkdir(parents=True, exist_ok=True)
    spot_df.to_parquet(folder / "spot.parquet", index=False)
    p580 = (float(day_spot.loc[minutes == 580, "open"].iloc[0])
            if (minutes == 580).any() else None)
    prov["spot"] = {
        "file": "spot.parquet", "request": {k: spot_rec[k] for k in
                                            ("path", "params", "http", "x_export_rows",
                                             "x_lse3_adjusted", "parsed_rows", "columns")},
        "rows": int(len(spot_df)), "validation": val,
        "time_utc": [str(spot_df["time"].min()), str(spot_df["time"].max())],
        "et_range": [str(spot_et.min()), str(spot_et.max())],
        "entry_day_rows": int(day_mask.sum()),
        "entry_day_first_last_et": ([str(day_et.iloc[0]), str(day_et.iloc[-1])]
                                    if len(day_et) else None),
        "entry_day_0940_open": p580,
        "adjusted_header": spot_rec.get("x_lse3_adjusted"),
    }

    # ---- contracts.csv ----
    rows, pair_recs, perr, und_obj = fetch_pairs(ticker, exp)
    prov["requests"].extend(pair_recs)
    prov["listing_underlying_object"] = und_obj
    # META rows: also fetch the alternate underlying's listing as issuer evidence
    if symbol == "META":
        alt = "FB" if ticker == "META" else "META"
        alt_rows, alt_recs, alt_err, alt_obj = fetch_pairs(alt, exp)
        prov["requests"].extend(alt_recs)
        prov["ticker_investigation"]["alternate_underlying_listing"] = {
            "underlying": alt, "expiry": exp, "rows": len(alt_rows),
            "http_error": alt_err,
            "underlying_object": alt_obj,
            "strike_range": ([min(x.get("strike", 0) for x in alt_rows),
                              max(x.get("strike", 0) for x in alt_rows)]
                             if alt_rows else None),
            "sample_symbols": [x.get("symbol") for x in alt_rows[:3]],
        }
    if perr:
        prov["missing"].append({"item": "contracts.csv",
                                "reason": f"listing request failed for underlying={ticker} "
                                          f"expiry={exp}: {perr}"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": f"listing failed {perr}"})
        return result
    if not rows:
        prov["missing"].append({"item": "contracts.csv",
                                "reason": f"no listing rows for underlying={ticker} "
                                          f"expiry={exp} (0 contracts returned)"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": f"no listing {ticker}/{exp}"})
        return result

    recs, anomalies = [], []
    for p in rows:
        sym = p.get("symbol")
        parsed = parse_osi(sym)
        if parsed is None:
            anomalies.append({"symbol": sym, "issue": "OSI parse failed; row excluded"})
            continue
        if abs(parsed["strike"] - float(p.get("strike", parsed["strike"]))) > 1e-9:
            anomalies.append({"symbol": sym, "issue": "OSI/provider strike mismatch",
                              "osi_strike": parsed["strike"],
                              "provider_strike": p.get("strike")})
        right = (p.get("right") or p.get("option_type") or "").lower()
        want = "call" if parsed["side"] == "C" else "put"
        if right and right != want:
            anomalies.append({"symbol": sym, "issue": "OSI/provider side mismatch",
                              "osi_side": parsed["side"], "provider_right": p.get("right")})
        splits = p.get("splits")
        standard = 1 if (splits is None or splits == [] or splits == "") else 0
        listed = p.get("listed_date")
        recs.append({
            "symbol": sym,
            "expiry": p.get("expiry", exp),
            "strike": parsed["strike"],
            "side": parsed["side"],
            "multiplier": 100,
            "standard": standard,
            "listed_at_entry": 1 if (listed is not None and str(listed) <= day) else 0,
        })
    if not recs:
        prov["missing"].append({"item": "contracts.csv",
                                "reason": f"all {len(rows)} listing rows failed OSI parse"})
        write_prov(folder, prov)
        result.update({"state": "missing", "reason": "OSI parse all failed"})
        return result
    contracts = pd.DataFrame(recs)
    for c in ("multiplier", "standard", "listed_at_entry"):
        contracts[c] = contracts[c].astype(int)
    listed_cols = ["symbol", "expiry", "strike", "side", "multiplier", "standard",
                   "listed_at_entry"]
    contracts[listed_cols].to_csv(folder / "contracts.csv", index=False)
    prov["contracts"] = {
        "file": "contracts.csv", "rows_raw": len(rows), "rows_written": int(len(contracts)),
        "parse_anomalies": anomalies,
        "eligible_after_filters": int(((contracts.expiry == exp)
                                       & (contracts.multiplier == 100)
                                       & (contracts.standard == 1)
                                       & (contracts.listed_at_entry == 1)).sum()),
        "strike_range": [float(contracts.strike.min()), float(contracts.strike.max())],
        "splits_nonempty": int((contracts.standard == 0).sum()),
    }

    # ---- ATM selection (identical rule to pilot_check) ----
    eligible = contracts[(contracts.expiry == exp) & (contracts.multiplier == 100)
                         & (contracts.standard == 1)
                         & (contracts.listed_at_entry == 1)]
    strike, legs = None, eligible.iloc[0:0]
    if p580 is None or not (p580 > 0):
        prov["selection"] = {"p580_spot_open": p580,
                             "reason": "09:40 (minute 580) spot open missing or <=0; "
                                       "no strike anchor; empty bars written"}
    elif eligible.empty:
        prov["selection"] = {"p580_spot_open": float(p580),
                             "reason": "no eligible contracts "
                                       "(expiry/multiplier/standard/listed_at_entry "
                                       "filter); empty bars written",
                             "eligible_pool": 0}
    else:
        strike = min(eligible.strike.unique(), key=lambda k: (abs(k - p580), k))
        legs = eligible[eligible.strike == strike]
        prov["selection"] = {
            "p580_spot_open": float(p580),
            "p580_basis": "spot.parquet open at ET minute 580 (09:40) on entry day",
            "eligible_strikes": int(eligible.strike.nunique()),
            "selected_strike": float(strike),
            "rule": "nearest to 09:40 open, ties lower",
            "legs": legs[["symbol", "side"]].to_dict("records"),
        }
        if len(legs) != 2 or set(legs.side) != {"C", "P"}:
            prov["notes"].append(
                f"selected strike {strike} has {len(legs)} eligible leg(s) "
                f"(sides={sorted(legs.side)}); pilot_check will report BAD_PAIR")

    # ---- bars.parquet (only selected legs; empty frame if none) ----
    bar_frames, bar_missing = [], []
    for _, leg in legs.iterrows():
        df, rec = fetch_candles("us_options", leg["symbol"], day, day)
        prov["requests"].append(rec)
        if df is None or not len(df):
            bar_missing.append({"symbol": leg["symbol"], "http": rec["http"],
                                "reason": rec.get("error") or "no rows"})
            continue
        if "time" not in df.columns or "open" not in df.columns:
            bar_missing.append({"symbol": leg["symbol"], "http": rec["http"],
                                "reason": f"bad columns {list(df.columns)}"})
            continue
        v = validate_minute_index(df)
        if not v["all_minute_aligned"]:
            bar_missing.append({"symbol": leg["symbol"], "http": rec["http"],
                                "reason": f"not minute-aligned: {v}"})
            continue
        if df["time"].dt.tz is None:
            bar_missing.append({"symbol": leg["symbol"], "http": rec["http"],
                                "reason": "time not tz-aware"})
            continue
        df = df.assign(symbol=leg["symbol"])
        keep = [c for c in ("time", "symbol", "open", "volume") if c in df.columns]
        bar_frames.append(df[keep])
    if bar_missing:
        prov["missing"].append({"item": "bars.parquet legs", "reason": bar_missing})
    bars = pd.concat(bar_frames, ignore_index=True) if bar_frames else empty_bars()
    if len(bars):
        bet = et_series(bars["time"])
        mins = bet.dt.hour * 60 + bet.dt.minute
        dup_mask = bars.assign(_m=mins.to_numpy()).duplicated(["symbol", "_m"])
        if dup_mask.any():
            prov["notes"].append(f"duplicate (symbol,minute) rows dropped: "
                                 f"{int(dup_mask.sum())} rows")
            bars = bars[~dup_mask]
            bet = et_series(bars["time"])
    bars.to_parquet(folder / "bars.parquet", index=False)
    bet = et_series(bars["time"]) if len(bars) else None
    prov["bars"] = {
        "file": "bars.parquet", "rows": int(len(bars)),
        "symbols_requested": list(legs["symbol"]) if len(legs) else [],
        "symbols_missing": bar_missing,
        "validation": validate_minute_index(bars),
        "et_range": ([str(bet.iloc[0]), str(bet.iloc[-1])] if len(bars) else None),
        "et_dates": sorted(set(bet.dt.strftime("%Y-%m-%d"))) if len(bars) else [],
    }

    # ---- timestamp semantics evidence ----
    ev = {"spot_all_minute_aligned": val["all_minute_aligned"],
          "spot_first_last_et": prov["spot"]["entry_day_first_last_et"]}
    if len(bars):
        first_et, last_et = bet.iloc[0], bet.iloc[-1]
        ev.update({
            "option_bars_all_minute_aligned": prov["bars"]["validation"][
                "all_minute_aligned"],
            "first_bar_et": str(first_et), "last_bar_et": str(last_et),
            "session_boundary_check": (
                f"first bar {first_et.strftime('%H:%M')} ET, last bar "
                f"{last_et.strftime('%H:%M')} ET; a start-labelled series opens at "
                "09:30 and its last regular-session bar is 15:59 (session ends "
                "16:00); an end-labelled series would start 09:31 and end 16:00"),
        })
    prov["timestamp_semantics"] = ev

    write_prov(folder, prov)
    result.update({"state": "done", "strike": strike, "bars_rows": int(len(bars)),
                   "contracts_rows": int(len(contracts)), "missing": prov["missing"]})
    return result


def load_json(p: Path, default):
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    RAW.mkdir(exist_ok=True)
    progress = load_json(PROGRESS, {})
    log = load_json(LOG, {"session_initial_usage": SESSION_INITIAL_USAGE,
                          "stems": {}})

    if "usage_before_build" not in log:
        code, body, hdrs, err = req("/v3/usage")
        if code == 200:
            u = json.loads(body.decode())
            log["usage_before_build"] = {
                "bytes_since_start": u.get("bytes_since_start"),
                "calls_per_minute": u.get("calls_per_minute"),
                "plan": u.get("plan"),
                "data_history": u.get("data_history"),
                "observed_at": now(),
            }
            LOG.write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")

    pilot = pd.read_csv(HERE / "pilot.csv")
    jobs = []
    for row in pilot.itertuples():
        for role, day, exp in [("event", row.date, row.expiry),
                               ("control", row.control, row.ctrl_expiry)]:
            stem = f"{row.symbol}_{day}_{exp}"
            jobs.append((stem, row.symbol, str(day), str(exp), role, row.half))

    pending = [j for j in jobs if progress.get(j[0], {}).get("state") != "done"]
    if limit is not None:
        pending = pending[:limit]
    print(f"jobs={len(jobs)} pending={len(pending)} limit={limit}", flush=True)
    for i, (stem, symbol, day, exp, role, half) in enumerate(pending, 1):
        print(f"[{i}/{len(pending)}] {stem} ...", flush=True)
        try:
            res = process_stem(symbol, day, exp, role, half)
        except Exception as ex:
            res = {"stem": stem, "role": role, "half": half, "state": "error",
                   "errors": [f"{type(ex).__name__}: {ex}"],
                   "trace": traceback.format_exc()[-800:]}
            print("   ERROR:", res["errors"][0], flush=True)
        progress[stem] = res
        log["stems"][stem] = res
        PROGRESS.write_text(json.dumps(progress, indent=1, default=str), encoding="utf-8")
        LOG.write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
        print(f"   -> {res.get('state')} {res.get('reason', '')} "
              f"strike={res.get('strike')} bars_rows={res.get('bars_rows')}", flush=True)

    log["calls_this_run"] = log.get("calls_this_run", 0) + CALLS["n"]
    LOG.write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
    done = sum(1 for v in progress.values() if v.get("state") == "done")
    print(f"DONE progress: {done}/{len(jobs)} stems; calls this run={CALLS['n']}",
          flush=True)


if __name__ == "__main__":
    main()
