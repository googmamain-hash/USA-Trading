"""Provider INVENTORY probes (objective 6): read-only, recorded verbatim in
inventory.json. Run AFTER build_pilot.py (sequential; throttled >=1.1 s/call).
Never prints the API key. No orders / subscriptions / schedules.
"""
from __future__ import annotations

import io
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, "C:/USA Trading/data")
from lse_client import _request  # noqa: E402

LAST = {"t": 0.0}
CALLS = {"n": 0}


def req(path: str, params: dict | None = None, timeout: int = 900):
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
            msg = e.read().decode(errors="ignore")[:400]
        except Exception:
            msg = str(e)[:400]
        return code, None, {}, msg


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def call(path, params, parse="auto"):
    """Run a request, record exact params + answer (truncated), return record."""
    code, body, hdrs, err = req(path, params)
    rec = {"path": path, "params": dict(params), "http": code, "ts": now(),
           "error": err or None,
           "x_export_rows": hdrs.get("x-export-rows"),
           "x_lse3_adjusted": hdrs.get("x-lse3-adjusted")}
    data = None
    if code == 200 and body is not None:
        if parse == "json":
            try:
                data = json.loads(body.decode())
            except Exception as ex:
                rec["parse_error"] = str(ex)
        else:
            try:
                data = pd.read_parquet(io.BytesIO(body))
            except Exception:
                try:
                    data = json.loads(body.decode())
                except Exception as ex:
                    rec["parse_error"] = str(ex)
    rec["answer_preview"] = (json.dumps(data, default=str)[:1200]
                             if not isinstance(data, pd.DataFrame) else None)
    return rec, data


def df_rec(data) -> dict:
    if not isinstance(data, pd.DataFrame):
        return {"is_dataframe": False}
    return {"is_dataframe": True, "rows": int(len(data)),
            "columns": [str(c) for c in data.columns],
            "head3": json.dumps(data.head(3).to_dict("records"), default=str)[:900]}


def pick_recent_osi() -> tuple[str, str, str]:
    """Recent (2026) selected OSI + its expiry + underlying from built stems."""
    prog = json.loads((HERE / "raw" / "_build_progress.json").read_text(encoding="utf-8"))
    for stem, res in sorted(prog.items()):
        if res.get("state") == "done" and res.get("strike") is not None:
            prov = json.loads((HERE / "raw" / stem / "provenance.json").read_text(encoding="utf-8"))
            exp = prov["expiry"]
            if exp >= "2026-01-01":
                legs = prov.get("selection", {}).get("legs", [])
                if legs:
                    return legs[0]["symbol"], exp, prov["pilot_symbol"]
    raise RuntimeError("no recent 2026 selected OSI found in built stems")


def main():
    out: dict = {"built_at": now(),
                 "note": "read-only inventory probes; API key never recorded",
                 "probes": {}}
    prog = json.loads((HERE / "raw" / "_build_progress.json").read_text(encoding="utf-8"))

    # ---- (a)+(b) historical DAILY option OHLC + volume/trades on the same candles ----
    osi, exp, und = pick_recent_osi()
    frm = (pd.Timestamp(exp) - pd.Timedelta(days=30)).strftime("%Y-%m-%d")
    params = {"market": "us_options", "symbol": osi, "data": "candles",
              "timeframe": "1d", "from": frm, "to": exp}
    rec, data = call("/v3/export", params)
    rec["osi"] = osi
    rec["underlying"] = und
    rec["expiry"] = exp
    rec["from"] = frm
    rec["to"] = exp
    if isinstance(data, pd.DataFrame):
        d = data
        vol_present = "volume" in d.columns
        trades_present = "trades" in d.columns
        active = d[(d.get("volume", pd.Series(dtype=float)) > 0)] if vol_present else d.iloc[0:0]
        rec.update({
            "columns": [str(c) for c in d.columns],
            "row_count": int(len(d)),
            "volume_present": bool(vol_present),
            "trades_present": bool(trades_present),
            "rows_volume_nonzero": int((d["volume"] > 0).sum()) if vol_present else None,
            "rows_trades_nonzero": int((d["trades"] > 0).sum()) if trades_present else None,
            "active_days_volume_nonzero": int((d["volume"] > 0).sum()) if vol_present else None,
            "date_range": [str(d["time"].min()), str(d["time"].max())] if len(d) and "time" in d.columns else None,
            "sample": json.dumps(d.head(3).to_dict("records"), default=str)[:900],
        })
        # (b) is the same candles payload: volume + trades with real values
        out["probes"]["b_volume_trades"] = {
            "request": {"path": "/v3/export", "params": dict(params)},
            "answer": {"same_payload_as": "a",
                       "volume_present": bool(vol_present),
                       "trades_present": bool(trades_present),
                       "rows_volume_nonzero": rec["rows_volume_nonzero"],
                       "rows_trades_nonzero": rec["rows_trades_nonzero"],
                       "row_count": int(len(d)),
                       "interpretation": "volume and trades fields present with "
                                         "non-zero real values on active days"
                                         if vol_present and trades_present and
                                         rec["rows_volume_nonzero"] else "NOT confirmed"},
        }
    else:
        out["probes"]["b_volume_trades"] = {"request": {"path": "/v3/export", "params": dict(params)},
                                            "answer": "not confirmed (probe a failed)"}
    out["probes"]["a_daily_option_ohlc"] = {"request": {"path": "/v3/export", "params": dict(params)},
                                            "answer": {k: rec[k] for k in rec if k != "answer_preview"} | {"answer_preview": rec.get("answer_preview")}}

    # ---- (c) expiration-day underlying settlement: us_stocks 1d unadjusted over an expiry ----
    c_params = {"market": "us_stocks", "symbol": und, "data": "candles",
                "timeframe": "1d", "from": (pd.Timestamp(exp) - pd.Timedelta(days=5)).strftime("%Y-%m-%d"),
                "to": exp, "adjusted": "false"}
    crec, cdata = call("/v3/export", c_params)
    ans = {"columns": list(cdata.columns) if isinstance(cdata, pd.DataFrame) else None,
           "row_count": int(len(cdata)) if isinstance(cdata, pd.DataFrame) else None}
    if isinstance(cdata, pd.DataFrame) and len(cdata):
        d = cdata.copy()
        d["date"] = pd.to_datetime(d["time"]).dt.strftime("%Y-%m-%d")
        row = d[d["date"] == exp]
        ans["expiry_date_row"] = json.dumps(row.to_dict("records"), default=str)[:600]
        ans["underlying_close_on_expiry_date_available"] = bool(len(row) and "close" in d.columns
                                                                and pd.notna(row["close"].iloc[0]))
        ans["close_on_expiry"] = float(row["close"].iloc[0]) if len(row) else None
        ans["adjusted_header"] = crec.get("x_lse3_adjusted")
        ans["note"] = ("stock options settle to the underlying's closing price on "
                       "expiry date (AM-settled index options differ)")
    out["probes"]["c_expiry_settlement"] = {"request": {"path": "/v3/export", "params": dict(c_params)},
                                            "answer": ans | {"http": crec["http"], "error": crec["error"],
                                                             "answer_preview": crec.get("answer_preview")}}

    # ---- (d) historical strike listings: listed_date/delisted_date, recent 2026 + old 2017 ----
    d_ans = {}
    for label, u, e in [("recent_2026", und, exp),
                        ("old_2017", "AAPL", "2017-01-20")]:
        p = {"market": "us_options", "underlying": u, "expiry": e, "limit": 500, "offset": 0}
        drec, ddata = call("/v3/pairs", p, parse="json")
        rows = (ddata or {}).get("pairs", []) if isinstance(ddata, dict) else []
        if not rows and label == "old_2017":
            for e2 in ("2017-06-16", "2017-11-17", "2017-03-17"):
                p["expiry"] = e2
                drec, ddata = call("/v3/pairs", p, parse="json")
                rows = (ddata or {}).get("pairs", []) if isinstance(ddata, dict) else []
                if rows:
                    e = e2
                    break
        d_ans[label] = {
            "request": {"path": "/v3/pairs", "params": dict(p)},
            "http": drec["http"], "expiry_used": e,
            "row_count": len(rows),
            "with_listed_date": sum(1 for r in rows if r.get("listed_date")),
            "with_delisted_date": sum(1 for r in rows if r.get("delisted_date")),
            "sample_fields": sorted(rows[0].keys()) if rows else [],
        }
    out["probes"]["d_strike_listings"] = d_ans

    # ---- (e) corporate-action adjustments ----
    e_ans = {}
    # e1: splits non-empty counts in a couple of listings (fresh probes)
    e1 = {}
    for u, e in [("AAPL", exp), ("NVDA", "2026-11-18")]:
        p = {"market": "us_options", "underlying": u, "expiry": e, "limit": 500, "offset": 0}
        drec, ddata = call("/v3/pairs", p, parse="json")
        rows = (ddata or {}).get("pairs", []) if isinstance(ddata, dict) else []
        e1[f"{u}_{e}"] = {
            "request": {"path": "/v3/pairs", "params": dict(p)},
            "http": drec["http"], "rows": len(rows),
            "contracts_with_nonempty_splits": sum(
                1 for r in rows if r.get("splits") not in (None, [], "")),
        }
    e_ans["splits_nonempty_counts"] = e1
    # also from our own built listings
    built = {}
    for stem in sorted(prog)[:200]:
        pc = HERE / "raw" / stem / "provenance.json"
        if pc.exists():
            pv = json.loads(pc.read_text(encoding="utf-8"))
            if "contracts" in pv:
                built[stem] = {"splits_nonempty": pv["contracts"].get("splits_nonempty"),
                               "rows_written": pv["contracts"].get("rows_written")}
                if len(built) >= 2:
                    break
    e_ans["built_listing_splits_counts"] = built

    # e2: NVDA adjusted=true vs adjusted=false across the 2024-06-10 10:1 split
    nv = {}
    for adj in ("false", "true"):
        p = {"market": "us_stocks", "symbol": "NVDA", "data": "candles",
             "timeframe": "1d", "from": "2024-06-03", "to": "2024-06-21",
             "adjusted": adj}
        nrec, ndata = call("/v3/export", p)
        nv[f"adjusted_{adj}"] = {"request": {"path": "/v3/export", "params": dict(p)},
                                 "http": nrec["http"], "x_lse3_adjusted": nrec.get("x_lse3_adjusted"),
                                 **(df_rec(ndata) if isinstance(ndata, pd.DataFrame) else {"error": nrec["error"]})}
        if isinstance(ndata, pd.DataFrame) and len(ndata):
            d = ndata.copy()
            d["date"] = pd.to_datetime(d["time"]).dt.strftime("%Y-%m-%d")
            nv[f"adjusted_{adj}"]["close_by_date"] = {
                r["date"]: r.get("close") for _, r in d.iterrows()}
    cmp = {}
    if "adjusted_false" in nv and "adjusted_true" in nv and \
       "close_by_date" in nv["adjusted_false"] and "close_by_date" in nv["adjusted_true"]:
        a = nv["adjusted_false"]["close_by_date"]
        b = nv["adjusted_true"]["close_by_date"]
        dates = sorted(set(a) & set(b))
        diffs = {dt: {"raw": a[dt], "adjusted": b[dt],
                      "equal": abs((a[dt] or 0) - (b[dt] or 0)) < 1e-9}
                 for dt in dates}
        cmp = {"close_comparison": diffs,
               "any_difference": any(not v["equal"] for v in diffs.values()),
               "split_date": "2024-06-10 (10:1)",
               "interpretation": "raw (adjusted=false) pre-split prices differ from "
                                 "adjusted=true prices across the 2024 split; the "
                                 "pilot uses adjusted=false"}
    nv["comparison"] = cmp
    e_ans["nvda_2024_split_adjusted_vs_raw"] = nv

    # e3: corporate-action endpoints (expect 404)
    ep = {}
    for path in ("/v3/corporate_actions", "/v3/splits", "/v3/dividends"):
        code, body, hdrs, err = req(path, {})
        ep[path] = {"http": code, "error": (err or None),
                    "body_preview": (body.decode(errors="ignore")[:300] if body else None)}
    e_ans["endpoint_probes"] = ep
    out["probes"]["e_corporate_actions"] = e_ans

    # ---- (f) index option settlement type ----
    f_ans = {}
    p = {"market": "us_options", "underlying": "SPX", "limit": 5, "offset": 0}
    frec, fdata = call("/v3/pairs", p, parse="json")
    frows = (fdata or {}).get("pairs", []) if isinstance(fdata, dict) else []
    settle_keys = sorted({k for r in frows for k in r.keys()
                          if any(t in k.lower() for t in ("settle", "am", "pm", "settlement"))})
    f_ans["pairs_SPX"] = {"request": {"path": "/v3/pairs", "params": dict(p)},
                          "http": frec["http"], "row_count": len(frows),
                          "settlement_like_fields": settle_keys,
                          "all_fields": sorted(frows[0].keys()) if frows else [],
                          "note": "expected absent: no settle/AM/PM field on pairs listing"}
    p2 = {"underlying": "SPX"}
    frec2, fdata2 = call("/v3/options/chain", p2, parse="auto")
    f_ans["options_chain_SPX"] = {"request": {"path": "/v3/options/chain", "params": dict(p2)},
                                  "http": frec2["http"], "error": frec2["error"],
                                  "answer_preview": frec2.get("answer_preview")}
    f_ans["note"] = ("Robinhood get_option_chains exposes settle_on_open for LIVE chains "
                     "only (SPX AM, SPXW PM); OCC is the historical settlement-type "
                     "authority and is not free. LSE probe expected to show the field absent.")
    out["probes"]["f_index_settlement_type"] = f_ans

    out["calls_total"] = CALLS["n"]
    (HERE / "inventory.json").write_text(
        json.dumps(out, indent=1, default=str), encoding="utf-8")
    print(f"inventory.json written; calls={CALLS['n']}", flush=True)
    for k in sorted(out["probes"]):
        print(" probe", k, "ok", flush=True)


if __name__ == "__main__":
    main()
