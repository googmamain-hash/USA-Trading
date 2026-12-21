"""Aggregate the recent-period pilot: per-stem table + per-year/per-symbol
coverage. Reads only local files (pilot.csv, raw/, pilot_status.csv).
Definitions:
  entry coverage  = both legs have open>0 & volume>0 at ET minute 580 (09:40)
  exit coverage   = both legs have open>0 & volume>0 at ET minute 940 (15:40)
  both endpoints  = entry AND exit covered on that session
  full session    = pilot_check COMPLETE_CANDIDATES (all 13 checkpoints, both legs)
  traded minutes (per leg) = distinct ET minutes on the entry day with open>0 and
                    volume>0 for that leg
  traded minutes (both-leg) = distinct ET minutes on the entry day where BOTH
                    legs have open>0 and volume>0  <- the median definition used
  matched pair    = both stems (event + control) of one manifest row are
                    COMPLETE_CANDIDATES ("both dates complete")
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
RAW = HERE / "raw"
GRID = set(range(580, 941, 30))
DAY = "1m"


def et_minutes(df: pd.DataFrame) -> pd.Series:
    dt = df.time.dt.tz_convert("America/New_York")
    return dt.dt.hour * 60 + dt.dt.minute, dt.dt.strftime("%Y-%m-%d")


def leg_minutes(folder: Path, day: str, symbol: str) -> set[int]:
    p = folder / "bars.parquet"
    if not p.exists():
        return set()
    b = pd.read_parquet(p)
    if not len(b) or "symbol" not in b.columns:
        return set()
    b = b[b.symbol == symbol]
    if not len(b):
        return set()
    mins, dates = et_minutes(b)
    m = (dates == day) & (b.open > 0) & (b.volume > 0)
    return set(mins[m].tolist())


def main():
    pilot = pd.read_csv(HERE / "pilot.csv")
    status = pd.read_csv(HERE / "pilot_status.csv")
    status = status.set_index("stem")

    sessions = []
    for row in pilot.itertuples():
        for role, day, exp in [("event", str(row.date), str(row.expiry)),
                               ("control", str(row.control), str(row.ctrl_expiry))]:
            stem = f"{row.symbol}_{day}_{exp}"
            folder = RAW / stem
            st = status.loc[stem]
            prov = {}
            pp = folder / "provenance.json"
            if pp.exists():
                prov = json.loads(pp.read_text(encoding="utf-8"))
            rejection = prov.get("rejection") or {}
            legs = prov.get("selection", {}).get("legs", [])
            c_sym = next((l["symbol"] for l in legs if l["side"] == "C"), None)
            p_sym = next((l["symbol"] for l in legs if l["side"] == "P"), None)
            c_min = leg_minutes(folder, day, c_sym) if c_sym else set()
            p_min = leg_minutes(folder, day, p_sym) if p_sym else set()
            both = c_min & p_min
            sessions.append({
                "stem": stem, "symbol": row.symbol, "role": role,
                "year": day[:4], "day": day, "expiry": exp,
                "status": st.status,
                "strike": (None if pd.isna(st.strike) else float(st.strike)),
                "checkpoints": int(st.checkpoints),
                "endpoints": int(st.endpoints),
                "entry_580_present": int(580 in both),
                "exit_940_present": int(940 in both),
                "traded_min_C": len(c_min), "traded_min_P": len(p_min),
                "traded_min_both": len(both),
                "rejection": rejection.get("reason_code"),
                "reject_reason": rejection.get("detail"),
                "missing": json.dumps(prov.get("missing", []))[:400],
                "selection_reason": (prov.get("selection") or {}).get("reason"),
            })
    ss = pd.DataFrame(sessions)

    # ---- pairs ----
    pairs = []
    for row in pilot.itertuples():
        e = f"{row.symbol}_{row.date}_{row.expiry}"
        c = f"{row.symbol}_{row.control}_{row.ctrl_expiry}"
        er, cr = ss[ss.stem == e].iloc[0], ss[ss.stem == c].iloc[0]
        pairs.append({
            "symbol": row.symbol, "year": str(row.date)[:4],
            "event_stem": e, "control_stem": c,
            "event_complete": int(er.status == "COMPLETE_CANDIDATES"),
            "control_complete": int(cr.status == "COMPLETE_CANDIDATES"),
            "event_both_endpoints": int(er.entry_580_present and er.exit_940_present),
            "control_both_endpoints": int(cr.entry_580_present and cr.exit_940_present),
            "both_dates_complete": int(er.status == "COMPLETE_CANDIDATES"
                                       and cr.status == "COMPLETE_CANDIDATES"),
            "both_dates_both_endpoints": int(er.entry_580_present and er.exit_940_present
                                             and cr.entry_580_present
                                             and cr.exit_940_present),
        })
    pr = pd.DataFrame(pairs)

    def block(g: pd.DataFrame, gp: pd.DataFrame | None = None) -> dict:
        out = {
            "sessions": int(len(g)),
            "entry_coverage_580": int(g.entry_580_present.sum()),
            "exit_coverage_940": int(g.exit_940_present.sum()),
            "both_endpoints": int(((g.entry_580_present == 1) & (g.exit_940_present == 1)).sum()),
            "full_13_checkpoint_sessions": int((g.status == "COMPLETE_CANDIDATES").sum()),
            "median_traded_minutes_both_legs": float(g.traded_min_both.median()),
            "median_traded_minutes_C": float(g.traded_min_C.median()),
            "median_traded_minutes_P": float(g.traded_min_P.median()),
            "status_counts": {k: int(v) for k, v in g.status.value_counts().items()},
            "rejections": {k: int(v) for k, v in
                           g[g.rejection.notna()].rejection.value_counts().items()},
        }
        if gp is not None and len(gp):
            out.update({
                "pairs": int(len(gp)),
                "matched_pairs_both_dates_complete": int(gp.both_dates_complete.sum()),
                "pairs_both_dates_both_endpoints": int(gp.both_dates_both_endpoints.sum()),
            })
        return out

    agg = {
        "overall": block(ss, pr),
        "by_year": {y: block(g, pr[pr.year == y]) for y, g in ss.groupby("year")},
        "by_symbol": {s: block(g, pr[pr.symbol == s]) for s, g in ss.groupby("symbol")},
        "complete_pairs": int(pr.both_dates_complete.sum()),
        "pairs_both_dates_both_endpoints": int(pr.both_dates_both_endpoints.sum()),
        "missing_or_rejected": [
            {"stem": r.stem, "status": r.status, "rejection": r.rejection,
             "reason": (r.reject_reason or
                        (r.selection_reason if isinstance(r.selection_reason, str) else None)
                        or r.missing or "n/a")[:300]}
            for r in ss.itertuples()
            if r.status != "COMPLETE_CANDIDATES" and
            (r.rejection or r.status in ("INPUT_MISSING", "SPOT_INCOMPLETE",
                                         "NO_LISTINGS", "BAD_PAIR"))
            and r.status != "PARTIAL"],
        "selection_reasons": {r.stem: r.selection_reason for r in ss.itertuples()
                              if isinstance(r.selection_reason, str)},
    }
    (HERE / "aggregates.json").write_text(json.dumps(agg, indent=1, default=str),
                                          encoding="utf-8")
    ss.to_csv(HERE / "per_stem.csv", index=False)
    pr.to_csv(HERE / "per_pair.csv", index=False)

    print("=== PER-STEM (54) ===")
    print(ss[["stem", "role", "status", "strike", "checkpoints", "endpoints",
              "entry_580_present", "exit_940_present", "traded_min_C",
              "traded_min_P", "traded_min_both", "rejection"]].to_string(index=False))
    print("\n=== AGGREGATES ===")
    print(json.dumps(agg, indent=1, default=str))


if __name__ == "__main__":
    main()
