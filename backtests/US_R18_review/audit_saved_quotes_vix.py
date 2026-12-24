#!/usr/bin/env python3
"""US-R16–18 independent saved-file audit: SPY option quotes + VIX/VIX3M fallback.

Reads only existing local files; writes only its JSON output inside US_R18_review.
No network, no broker, no MCP, no installs. Records exact schema, coverage and gaps.
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
PROJECT = BASE.parent.parent
DATA = PROJECT / "data"
BT = PROJECT / "backtests"

HOLIDAYS_2026 = set("2026-01-01 2026-01-19 2026-02-16 2026-04-03 2026-05-25 "
                    "2026-06-19 2026-07-03 2026-09-07 2026-11-26 2026-12-25".split())


def sessions(a: date, b: date) -> list[str]:
    out = []
    d = a
    while d <= b:
        if d.weekday() < 5 and d.isoformat() not in HOLIDAYS_2026:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def meta(path: Path) -> dict:
    if not path.exists():
        return dict(path=str(path.relative_to(PROJECT)), exists=False)
    st = path.stat()
    return dict(path=str(path.relative_to(PROJECT)), exists=True, bytes=int(st.st_size),
                mtime=datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"))


def py(d: dict) -> dict:
    return {k: (int(v) if isinstance(v, (np.integer,)) else
                float(v) if isinstance(v, (np.floating,)) else v)
            for k, v in d.items()}


def audit_spy_option_tape() -> dict:
    p = DATA / "spy_option_tape.parquet"
    df = pd.read_parquet(p)
    dates = sorted(df["date"].unique())
    exp = sessions(date(2026, 9, 17), date(2026, 12, 21))
    exp_tbl = (df.groupby("expiry").agg(dates=("date", "nunique"), first_date=("date", "min"),
                                        last_date=("date", "max"), rows=("date", "size"))
               .reset_index().sort_values("expiry"))
    per_date = df.groupby("date").size()
    return dict(
        file=meta(p),
        schema=[dict(column=c, dtype=str(df[c].dtype)) for c in df.columns],
        rows=int(len(df)),
        date_min=str(df["date"].min()), date_max=str(df["date"].max()),
        unique_dates=int(df["date"].nunique()),
        symbols=sorted(df["symbol"].unique().tolist()),
        intervals=df["interval"].value_counts().to_dict(),
        types=df["type"].value_counts().to_dict(),
        expiries=exp_tbl.to_dict("records"),
        strikes=dict(count=int(df["strike"].nunique()), min=float(df["strike"].min()),
                     max=float(df["strike"].max())),
        rows_per_date=dict(min=int(per_date.min()), max=int(per_date.max()),
                           median=float(per_date.median()),
                           last5={k: int(v) for k, v in per_date.tail(5).items()}),
        ts_utc_min=str(df["ts_utc"].min()), ts_utc_max=str(df["ts_utc"].max()),
        null_counts={c: int(v) for c, v in df.isna().sum().items()},
        duplicate_ts_expiry_strike_type_rows=int(df.duplicated(["ts_utc", "expiry", "strike", "type"]).sum()),
        fields_present=[c for c in df.columns],
        has_bid_ask=False, has_volume=False, has_open_interest=False,
        has_implied_volatility=False, has_greeks=False, has_ohlc=True,
        missing_sessions_within_2026_09_17_to_2026_12_21=sorted(set(exp) - set(dates)),
        dates_not_in_exchange_sessions=sorted(set(dates) - set(exp)),
        gap_notes=[
            "10-minute OHLC bar tape only (some 5-minute rows); no bid/ask, size, volume, OI, IV or Greeks",
            "last date 2026-12-15; no stored rows for 2026-12-16, 2026-12-17, 2026-12-18, 2026-12-21",
            "also missing 2026-11-23..2026-12-04 inclusive exchange sessions",
            "expiry coverage only 7 expiries (2026-09-18,10-09,10-16,11-06,11-20,12-11,12-18) and strikes 725..785 (13 strikes)",
            "no SPY option quotes exist for a forward session after 2026-12-21",
        ],
    )


def audit_local_ai_quotes() -> dict:
    cap = DATA / "local_ai_quotes" / "captures" / "2026-12-21"
    emit = json.loads((cap / "emit.json").read_text(encoding="utf-8"))
    quotes = json.loads((cap / "quotes.json").read_text(encoding="utf-8"))
    qmap = json.loads((cap / "quotes.json.map.json").read_text(encoding="utf-8"))
    raw = json.loads((DATA / "local_ai_quotes" / "2026-12-21" / "raw" / "r420a852c307c_155000.json").read_text(encoding="utf-8"))
    decisions = json.loads((DATA / "local_ai_quotes" / "2026-12-21" / "derived" / "decisions.json").read_text(encoding="utf-8"))
    spot = json.loads((cap / "spot.json").read_text(encoding="utf-8"))
    contracts = {c["contract_id"]: c for c in emit.get("contracts", [])}
    inv_map = {v: k for k, v in qmap.get("instrument_map", {}).items()}
    results = []
    for r in quotes["data"]["results"]:
        q = r["quote"]
        cid = inv_map.get(q["instrument_id"])
        spec = contracts.get(cid, {})
        cl = r.get("close", {})
        results.append(dict(
            contract_id=cid, symbol=cl.get("symbol") or spec.get("chain_symbol"),
            underlying=spec.get("underlying"), expiry=spec.get("expiry"),
            strike=spec.get("strike"), right=spec.get("right"),
            package_id=spec.get("package_id"), role=spec.get("role"),
            instrument_id=q.get("instrument_id"),
            quote=dict(bid=float(q["bid_price"]), ask=float(q["ask_price"]),
                       bid_size=int(q["bid_size"]), ask_size=int(q["ask_size"]),
                       mark=float(q["mark_price"]), adjusted_mark=float(q["adjusted_mark_price"]),
                       implied_volatility=float(q["implied_volatility"]),
                       delta=float(q["delta"]), gamma=float(q["gamma"]),
                       theta=float(q["theta"]), vega=float(q["vega"]), rho=float(q["rho"]),
                       open_interest=int(q["open_interest"]), volume=int(q["volume"]),
                       updated_at=q.get("updated_at"), previous_close_price=float(q["previous_close_price"]),
                       previous_close_date=q.get("previous_close_date")),
            close=cl,
        ))
    spy_results = [r for r in results if r["symbol"] == "SPY"]
    raw_records = [dict(contract_id=rec.get("contract_id"), strike=rec.get("strike"),
                        right=rec.get("right"), expiry=rec.get("expiry"),
                        bid=rec.get("bid"), ask=rec.get("ask"),
                        bid_size=rec.get("bid_size"), ask_size=rec.get("ask_size"),
                        present=rec.get("present"), quote_kind=rec.get("quote_kind"),
                        captured_at_utc=rec.get("captured_at_utc"),
                        utc_exchange_ts=rec.get("utc_exchange_ts"),
                        reject_reason=rec.get("reject_reason"))
                   for rec in raw.get("records", [])]
    return dict(
        capture_date="2026-12-21",
        files=[meta(cap / "emit.json"), meta(cap / "quotes.json"), meta(cap / "quotes.json.map.json"),
               meta(cap / "spot.json"), meta(DATA / "local_ai_quotes" / "2026-12-21" / "raw" / "r420a852c307c_155000.json"),
               meta(DATA / "local_ai_quotes" / "2026-12-21" / "derived" / "decisions.json")],
        quote_schema=list(quotes["data"]["results"][0]["quote"].keys()),
        close_schema=list(quotes["data"]["results"][0]["close"].keys()),
        results_count=len(results),
        spy_results_count=len(spy_results),
        spy_contracts=[r["contract_id"] for r in spy_results],
        spxw_contracts=[r["contract_id"] for r in results if r["symbol"] == "SPXW"],
        results=results,
        raw_records=raw_records,
        raw_capture=raw.get("capture"),
        raw_window=dict(window=raw.get("window"), window_key=raw.get("window_key"),
                        scheduled_utc=raw.get("scheduled_utc"), written_utc=raw.get("written_utc"),
                        signal_date=raw.get("signal_date")),
        entitlement=raw.get("entitlement"),
        spot=spot,
        decisions=[dict(package_id=d.get("package_id"), status=d.get("status"),
                        reject_reason=d.get("reject_reason"), contract_ids=d.get("contract_ids"),
                        fees_usd=d.get("fees_usd"), qty=d.get("qty"))
                   for d in decisions.get("decisions", [])],
        coverage_notes=[
            "single capture date 2026-12-21 only; one 15:50 ET window (20:50 UTC) with window_missed status (16.760s delayed)",
            "only 2 SPY contracts quoted: 716 and 727 puts expiring 2026-12-21 (deep OTM; bids 0.00 and 0.01)",
            "no SPY call quote, no ATM SPY contract, no other SPY strike/expiry, no SPY spot/quote history beyond this snapshot",
            "close object references prior session 2026-12-18 from ddb-market-snapshot, not a live quote",
            "raw file has the same 4 records as quotes.json (2 SPXW + 2 SPY); no other capture dates in data/local_ai_quotes",
            "no saved SPY option quotes for 2026-12-16, 2026-12-17, 2026-12-18, or 2026-12-22",
        ],
    )


def audit_chains() -> dict:
    p = DATA / "chains.json"
    j = json.loads(p.read_text(encoding="utf-8"))
    spy = j["chains"].get("SPY", [])
    return dict(
        file=meta(p), as_of=j.get("as_of"), chain_roots=sorted(j["chains"].keys()),
        spy_entries=[dict(id=e.get("id"), symbol=e.get("symbol"),
                          multiplier=e.get("multiplier"), settle_on_open=e.get("settle_on_open"),
                          extended_hours=e.get("extended_hours"),
                          n_expirations=len(e.get("expiration_dates", [])),
                          first_expiration=(e.get("expiration_dates") or [None])[0],
                          last_expiration=(e.get("expiration_dates") or [None])[-1],
                          fields=sorted(e.keys()))
                      for e in spy],
        has_quotes=False, has_strikes=False, has_open_interest=False,
        notes=["expiry calendar metadata only; no strikes, quotes, OI, IV or Greeks"],
    )


def audit_historical_eod() -> dict:
    files = []
    for folder in ["spy_lab_history_20261221", "spy_2024_pilot_20261220"]:
        for p in sorted((BT / folder).glob("options_20*.parquet")):
            import pyarrow.parquet as pq
            pf = pq.ParquetFile(p)
            d = pd.read_parquet(p, columns=["date", "symbol"])
            files.append(dict(
                file=str(p.relative_to(PROJECT)), bytes=int(p.stat().st_size),
                rows=int(pf.metadata.num_rows), rowgroups=int(pf.metadata.num_row_groups),
                columns=pf.schema_arrow.names,
                date_min=str(d["date"].min()), date_max=str(d["date"].max()),
                unique_dates=int(d["date"].nunique()),
                symbols=sorted(d["symbol"].dropna().unique().tolist()),
            ))
    spy_dubach = DATA / "dubach" / "spy"
    return dict(
        files=files,
        schema_21=[ "contract_id","symbol","expiration","strike","type","last","mark","bid","bid_size","ask","ask_size","volume","open_interest","date","implied_volatility","delta","gamma","theta","vega","rho","in_the_money" ],
        data_dubach_spy_files=sorted([p.name for p in spy_dubach.iterdir()]) if spy_dubach.exists() else [],
        data_dubach_iwm_qqq_option_files=sorted([p.name for p in (DATA / "dubach" / "iwm").glob("options_*.parquet")]) + sorted([p.name for p in (DATA / "dubach" / "qqq").glob("options_*.parquet")]),
        notes=[
            "SPY EOD 4pm ET chain snapshots (bid/ask/IV/Greeks/OI) exist for 2020-2025 only, split across two backtest folders; not in data/",
            "2024 file is in backtests/spy_2024_pilot_20261220; 2020,2021,2022,2023,2025 in backtests/spy_lab_history_20261221",
            "2025 file ends 2025-12-12 (238 unique dates), not a full year; no 2026 EOD file exists",
            "data/dubach/spy has only underlying_prices.parquet; iwm/qqq have options_2020..2025, spy does not",
            "these are historical daily research snapshots, not live intraday SPY option quotes",
        ],
    )


def audit_vix() -> dict:
    files = {}
    for name in ["spx_vix_daily.parquet", "spx_vix_daily.backup_20261220.parquet",
                 "vix3m_daily.parquet", "vix3m_daily.backup_20261220.parquet"]:
        p = DATA / name
        df = pd.read_parquet(p)
        d26 = sorted(df[(df.date >= "2026-01-01")]["date"].unique())
        exp26 = sessions(date(2026, 1, 2), date(2026, 12, 18))
        value_cols = [c for c in df.columns if c != "date"]
        files[name] = dict(
            file=meta(p),
            schema=[dict(column=c, dtype=str(df[c].dtype)) for c in df.columns],
            rows=int(len(df)), date_min=str(df["date"].min()), date_max=str(df["date"].max()),
            null_counts={c: int(v) for c, v in df.isna().sum().items()},
            duplicate_date_rows=int(df.duplicated("date").sum()),
            rows_2026=int((df.date >= "2026-01-01").sum()),
            unique_dates_2026=len(d26),
            missing_2026_sessions_through_2026_12_18=sorted(set(exp26) - set(d26)),
            extra_2026_dates=sorted(set(d26) - set(exp26)),
            last_5_rows=df.tail(5).to_dict("records"),
            nonpositive_values={c: int((df[c] <= 0).sum()) for c in value_cols},
        )
    a = pd.read_parquet(DATA / "spx_vix_daily.parquet")
    b = pd.read_parquet(DATA / "vix3m_daily.parquet")
    ab = pd.read_parquet(DATA / "spx_vix_daily.backup_20261220.parquet")
    bb = pd.read_parquet(DATA / "vix3m_daily.backup_20261220.parquet")
    m_vix = a.merge(ab, on="date", suffixes=("_main", "_back"))
    m_3m = b.merge(bb, on="date", suffixes=("_main", "_back"))
    u = pd.read_parquet(DATA / "underlying_daily.parquet")
    uv = u[u.symbol == "VIX"]
    expected_after = [d for d in sessions(date(2026, 12, 19), date(2026, 12, 22))]
    # scan saved parquet schemas/names under data for any other vix data
    vix_scan = []
    for p in sorted(DATA.rglob("*.parquet")):
        if p.name.startswith("spx_vix") or p.name.startswith("vix3m"):
            continue
        try:
            import pyarrow.parquet as pq
            cols = pq.ParquetFile(p).schema_arrow.names
        except Exception:
            cols = []
        if "vix" in p.name.lower() or any("vix" in c.lower() for c in cols):
            vix_scan.append(dict(file=str(p.relative_to(PROJECT)), columns=cols))
    spx5 = pd.read_parquet(DATA / "spx_5min.parquet")
    return dict(
        files=files,
        vix_vix3m_date_sets_equal=bool(set(a.date) == set(b.date)),
        vix_vix3m_rows_equal=bool(len(a) == len(b)),
        backup_vix_values_identical_on_overlap=bool((m_vix["vix_main"] == m_vix["vix_back"]).all()),
        backup_vix3m_values_identical_on_overlap=bool((m_3m["vix3m_main"] == m_3m["vix3m_back"]).all()),
        backup_overlap_rows=dict(vix=int(len(m_vix)), vix3m=int(len(m_3m))),
        last_values=dict(
            vix=float(a.loc[a.date == a.date.max(), "vix"].iloc[0]),
            vix3m=float(b.loc[b.date == b.date.max(), "vix3m"].iloc[0]),
            spx=float(a.loc[a.date == a.date.max(), "spx"].iloc[0]),
            date=str(a.date.max()),
        ),
        missing_sessions_after_last_through_2026_12_22=expected_after,
        underlying_daily_vix=dict(
            rows=int(len(uv)), date_min=str(uv.date.min()), date_max=str(uv.date.max()),
            columns=list(u.columns), has_vix3m_symbol=bool("VIX3M" in set(u.symbol)),
            last_3_rows=uv.tail(3).to_dict("records"),
        ),
        vix_named_other_parquet_files=vix_scan,
        spx_5min=dict(columns=list(spx5.columns), has_vix_column=any("vix" in c.lower() for c in spx5.columns),
                      rows=int(len(spx5))),
        intraday_vix_vix3m_available=False,
        notes=[
            "only daily close VIX/VIX3M files exist (no intraday timeline anywhere under data)",
            "daily files cover 2012-01-03 through 2026-12-18; 2026 rows=243 equals every NYSE session 2026-01-02..2026-12-18 (no gaps to 12-18)",
            "both VIX and VIX3M end 2026-12-18; 2026-12-21 and 2026-12-22 are absent; no forward-date values",
            "backup files end 2026-12-16 (2 sessions behind main) and match main values on overlap",
            "underlying_daily.parquet has a daily VIX series 2024-08-01..2026-12-18 but no VIX3M",
        ],
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(BASE / "saved_quotes_vix_audit.json"))
    args = ap.parse_args()
    out = dict(
        generated_local=datetime.now().isoformat(timespec="seconds"),
        scope="read-only saved files under C:/USA Trading; no network/MCP/broker calls",
        spy_option_quotes=dict(
            intraday_ohlc_tape=audit_spy_option_tape(),
            local_ai_quotes_2026_12_21=audit_local_ai_quotes(),
            chains_json=audit_chains(),
            historical_eod_2020_2025=audit_historical_eod(),
        ),
        vix_vix3m=audit_vix(),
    )
    out["summary"] = dict(
        spy_option_quote_status="PARTIAL / NOT ENOUGH FOR A FULLY QUOTED RECENT CHAIN",
        spy_option_quote_available=[
            "data/spy_option_tape.parquet: 2026-09-17..2026-12-15 10-min/5-min OHLC bars (no bid/ask/OI/IV/volume), 54 dates, 7 expiries, 13 strikes",
            "data/local_ai_quotes/captures/2026-12-21/quotes.json: one 20:50:34Z snapshot, 4 contracts (2 SPXW + 2 OTM SPY puts 716/727 exp 2026-12-21) with bid/ask/sizes/mark/IV/Greeks/OI/volume; 16.76s delayed; window_missed",
            "data/chains.json as_of 2026-12-21: SPY expiry calendar (32 expirations 2026-12-21..2029-06-15) metadata only",
            "backtests spy_lab_history_20261221 + spy_2024_pilot_20261220: 2020-2025 EOD chain snapshots; 2025 ends 2025-12-12; no 2026",
        ],
        spy_option_quote_gaps=[
            "no SPY option quotes for 2026-12-16..2026-12-18 or 2026-12-22 in saved files",
            "only 2 SPY contracts quoted on 2026-12-21 at one instant (both deep OTM puts), no SPY calls/ATM/full chain",
            "no continuous SPY bid/ask quote history for 2026 (only OHLC bars through 12-15)",
            "no intraday VIX/VIX3M; no VIX/VIX3M on 2026-12-21 or 2026-12-22",
        ],
        vix_vix3m_status="DAILY FALLBACK AVAILABLE THROUGH 2026-12-18 ONLY; NO INTRADAY",
        vix_vix3m_available=[
            "data/spx_vix_daily.parquet: date,spx,vix; 3763 rows 2012-01-03..2026-12-18; 243/243 2026 sessions through 12-18; last vix 17.39",
            "data/vix3m_daily.parquet: date,vix3m; 3763 rows 2012-01-03..2026-12-18; exact same dates; 243/243 2026 sessions; last vix3m 20.29",
            "backups through 2026-12-16; underlying_daily VIX daily copy through 2026-12-18 (no VIX3M)",
        ],
        vix_vix3m_gaps=[
            "no 2026-12-21 or 2026-12-22 VIX/VIX3M values (and nothing after 2026-12-18)",
            "no intraday VIX/VIX3M bars/quotes saved anywhere under data; spx_5min is SPX price bars only",
            "backup files lag main by two sessions (2026-12-16)",
        ],
    )
    Path(args.out).write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(out["summary"], indent=1, sort_keys=True))


if __name__ == "__main__":
    main()
