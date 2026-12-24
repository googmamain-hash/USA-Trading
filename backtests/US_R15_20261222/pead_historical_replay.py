#!/usr/bin/env python3
"""US-R15 Stage 3 companion — HISTORICAL REPLAY for next-open strong PEAD (read-only).

Deliberately separate from pead_shadow.py:
  * this module is retrospective/in-sample only;
  * it never reads or writes shadow state/ledger and has no forward_start concept;
  * it never places orders, sends notifications or schedules anything.

Same frozen event rule as US-R14 for comparability:
  release ET hour >= 16 -> D = next session strictly after release date, else first session
  on/after release date; reaction = close(D)/close(D-1)-1; strong = reaction >= +2%;
  entry = open(D+1); exit = close(D+10); excess = stock return - SPY open(D+1)->close(D+10).

CLI:
  python pead_historical_replay.py --bars shadow_input_2026-12-18/bars.csv \
      --events shadow_input_2026-12-18/events.csv --start 2026-11-01 --end 2026-12-18 \
      --out-json stage3_historical_replay.json
"""
from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ET = ZoneInfo("America/New_York")
WORKDIR = Path(__file__).resolve().parent
MODE = "HISTORICAL_REPLAY_NOT_FORWARD"


def _load(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"missing input: {path}")
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path)


def _et_dt(raw) -> datetime:
    t = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    if t.tzinfo is None:
        raise ValueError("timezone required")
    return t.astimezone(ET)


def replay_events(bars: pd.DataFrame, events: pd.DataFrame, start: date, end: date,
                  strong: float = 0.02, hold: int = 10) -> pd.DataFrame:
    """Pure retrospective event table. Inputs are already-loaded local frames."""
    b = bars.copy()
    b["symbol"] = b["symbol"].astype(str).str.upper().str.strip()
    b["date"] = pd.to_datetime(b["date"]).dt.date
    for c in ("open", "close"):
        b[c] = pd.to_numeric(b[c], errors="coerce")
    spy = b[b.symbol == "SPY"].drop_duplicates("date", keep=False).sort_values("date")
    if spy.empty:
        raise ValueError("SPY bars required for the historical calendar/benchmark")
    cal = [d for d in spy.date.tolist() if start <= d <= end]
    lookup = {}
    for r in b.itertuples(index=False):
        lookup[(r.symbol, r.date)] = (r.open, r.close)
    spy_px = {r.date: (r.open, r.close) for r in spy.itertuples(index=False)}

    rows = []
    seen = set()
    for ev in events.itertuples(index=False):
        try:
            rel = _et_dt(getattr(ev, "datetime"))
        except (ValueError, TypeError):
            continue
        sym = str(getattr(ev, "symbol")).strip().upper()
        ed = rel.date()
        if not (start <= ed <= end):
            continue
        # first session on/after release date, or strictly after if release >= 16:00 ET
        cand = [i for i, d in enumerate(cal) if (d > ed if rel.hour >= 16 else d >= ed)]
        if not cand:
            continue
        i = cand[0]
        if i < 1 or i + hold >= len(cal):
            continue
        D = cal[i]
        key = (sym, D)
        if key in seen:
            continue
        seen.add(key)
        dprev = cal[i - 1]
        dentry = cal[i + 1]
        dexit = cal[i + hold]
        if (sym, D) not in lookup or (sym, dprev) not in lookup or (sym, dentry) not in lookup or (sym, dexit) not in lookup:
            continue
        cD, cDm = lookup[(sym, D)][1], lookup[(sym, dprev)][1]
        op_e, cl_x = lookup[(sym, dentry)][0], lookup[(sym, dexit)][1]
        if not all(np.isfinite([cD, cDm, op_e, cl_x])) or min(cD, cDm, op_e, cl_x) <= 0:
            continue
        react = cD / cDm - 1.0
        if react < strong:
            continue
        spy_entry, spy_exit = spy_px.get(dentry), spy_px.get(dexit)
        if not spy_entry or not spy_exit or not np.isfinite(spy_entry[0]) or not np.isfinite(spy_exit[1]):
            continue
        stock_ret = cl_x / op_e - 1.0
        spy_ret = spy_exit[1] / spy_entry[0] - 1.0
        rows.append(dict(date=D, symbol=sym, reaction=react, entry=dentry, exit=dexit,
                         entry_open=op_e, exit_close=cl_x, stock_ret=stock_ret,
                         spy_ret=spy_ret, ex=stock_ret - spy_ret))
    return pd.DataFrame(rows, columns=["date", "symbol", "reaction", "entry", "exit",
                                       "entry_open", "exit_close", "stock_ret", "spy_ret", "ex"])


def summarize(ev: pd.DataFrame, costs=(2, 5, 10)) -> dict:
    """Retrospective metrics per project rules (no state, no forward claim)."""
    out = dict(mode=MODE, events=int(len(ev)), dates=int(ev.date.nunique()) if len(ev) else 0,
               costs={})
    if ev.empty:
        return out
    ev = ev.sort_values(["date", "symbol"]).reset_index(drop=True)
    mid = ev.date.iloc[len(ev) // 2]
    for c in costs:
        z = ev.ex.to_numpy(float) * 1e4 - c
        bydate = ev.assign(z=z).groupby("date").z.mean()
        neg = z[z < 0]
        out["costs"][str(c)] = dict(
            events=int(len(z)), dates=int(bydate.size),
            mean_bp=float(z.mean()), win_pct=float(100 * (z > 0).mean()),
            profit_factor=float(z[z > 0].sum() / -neg.sum()) if len(neg) and neg.sum() < 0 else None,
            eqdate_bp=float(bydate.mean()),
            first_bp=float(z[(ev.date <= mid).to_numpy()].mean()) if (ev.date <= mid).any() else None,
            second_bp=float(z[(ev.date > mid).to_numpy()].mean()) if (ev.date > mid).any() else None,
            cost_line=f"{c} bp round-trip deducted from excess; SPY same-times benchmark; no borrow/slippage beyond cost")
    out["buyhold_note"] = "Historical replay only; no forward evidence created."
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Historical PEAD replay (separate from forward shadow)")
    ap.add_argument("--bars", required=True)
    ap.add_argument("--events", required=True)
    ap.add_argument("--start", required=True)
    ap.add_argument("--end", required=True)
    ap.add_argument("--out-json")
    args = ap.parse_args(argv)
    bars = _load(Path(args.bars))
    events = _load(Path(args.events))
    ev = replay_events(bars, events, date.fromisoformat(args.start), date.fromisoformat(args.end))
    res = summarize(ev)
    res["window"] = [args.start, args.end]
    res["events_preview"] = ev.assign(date=ev.date.astype(str), entry=ev.entry.astype(str),
                                      exit=ev.exit.astype(str)).round(6).to_dict("records") if len(ev) <= 50 else []
    if args.out_json:
        p = Path(args.out_json).resolve()
        if WORKDIR.resolve() not in p.parents and p != WORKDIR.resolve():
            raise ValueError(f"refusing to write outside {WORKDIR}: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    print(json.dumps(res, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
