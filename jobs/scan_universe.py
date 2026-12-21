#!/usr/bin/env python3
"""Live universe scanner: ORB30 state per symbol, read-only.
Usage: python jobs/scan_universe.py [--date YYYY-MM-DD]  (default: today IST)
For each of SPY/QQQ + 10 stocks: today's 5-min tape -> range / break state.
STALE guard: last bar > 20 min behind the session clock -> STALE, never a signal.
Prints compact lines + 6-line alert blocks for actionable breaks; saves JSON log.
Exit 0 always (scan problems are reported, not raised).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from mcp_client import RobinhoodMCP  # noqa: E402

HERE = Path(__file__).resolve().parents[1]
DATA = HERE / "data"
LOGS = HERE / "logs"
SYMS = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "TSLA",
        "AMZN", "GOOGL", "META", "AMD", "AVGO", "MU"]
IST = _dt.timezone(_dt.timedelta(hours=5, minutes=30))
ET = _dt.timezone(_dt.timedelta(hours=-5))  # EST for the whole span


def now_et():
    return _dt.datetime.now(_dt.timezone.utc).astimezone(ET)


def sess_state(hm: str) -> str:
    if hm < "09:30":
        return "PRE"
    if hm < "10:00":
        return "FORMING"
    if hm <= "15:55":
        return "OPEN"
    return "CLOSED"


def scan_day(c: RobinhoodMCP, sym: str, day: str, daily: pd.DataFrame) -> dict:
    out = {"symbol": sym, "date": day, "status": "NO_DATA"}
    try:
        res = c.call("get_equity_historicals", {
            "symbols": [sym], "start_time": day, "end_time": day,
            "interval": "5minute", "bounds": "regular", "adjustment_type": "split",
        })["data"]["results"][0]["bars"]
    except Exception as e:
        out["status"] = "FETCH_ERROR"
        out["detail"] = str(e)[:120]
        return out
    bars = [b for b in res if not b.get("interpolated")]
    if not bars:
        out["status"] = "NO_DATA"
        return out
    g = pd.DataFrame([{"ts": b["begins_at"],
                       "open": float(b["open_price"]), "high": float(b["high_price"]),
                       "low": float(b["low_price"]), "close": float(b["close_price"]),
                       "vol": b.get("volume") or 0} for b in bars]).sort_values("ts")
    g["hm"] = pd.to_datetime(g.ts).dt.tz_convert("US/Eastern").dt.strftime("%H:%M")
    g = g[(g.hm >= "09:30") & (g.hm < "16:00")].reset_index(drop=True)
    if g.empty:
        out["status"] = "NO_DATA"
        return out
    last_hm = g.hm.iloc[-1]
    today_et = _dt.datetime.now(_dt.timezone.utc).astimezone(ET).strftime("%Y-%m-%d")
    out["state"] = "CLOSED" if day < today_et else sess_state(last_hm)
    out["last_bar_et"] = last_hm
    # staleness vs session clock
    now = now_et()
    if now.strftime("%Y-%m-%d") == day and out["state"] == "OPEN":
        last_ts = pd.Timestamp(g.ts.iloc[-1])
        lag_min = (now - last_ts).total_seconds() / 60
        out["lag_min"] = round(lag_min, 1)
        if lag_min > 20:
            out["status"] = "STALE"
            return out
    # prior close / ATR context
    try:
        prow = daily[(daily.symbol == sym)]
        closes = prow.set_index("date")["close"]
        atr = float((((prow.set_index("date")["high"] - prow.set_index("date")["low"])
                      / prow.set_index("date")["close"]).rolling(20).mean().loc[day]))
        prev = [d for d in closes.index if d < day]
        out["prev_close"] = round(float(closes.loc[prev[-1]]), 2) if prev else None
        out["atr_pct"] = round(atr * 100, 2) if pd.notna(atr) else None
        out["gap_pct"] = round((float(g.open.iloc[0]) / out["prev_close"] - 1) * 100, 2) \
            if out["prev_close"] else None
    except Exception:
        out["atr_pct"] = None
    rb = g[(g.hm >= "09:30") & (g.hm < "10:00")]
    if out["state"] in ("PRE", "FORMING") or len(rb) < 2:
        out["status"] = "FORMING" if out["state"] == "FORMING" else out["state"]
        return out
    hi, lo = float(rb.high.max()), float(rb.low.min())
    rng = hi - lo
    out["range"] = [round(lo, 2), round(hi, 2)]
    if out["atr_pct"]:
        atr_d = out["atr_pct"] / 100 * float(g.close.iloc[-1])
        out["range_atr"] = round(rng / atr_d, 2) if atr_d else None
        if rng < 0.25 * atr_d:
            out["status"] = "SKIP_TIGHT"
            return out
    cands = g[g.ts > rb.ts.max()].reset_index(drop=True)
    for i, r in cands.iterrows():
        if r.close > hi or r.close < lo:
            dd = 1 if r.close > hi else -1
            entry, stop = float(r.close), (lo if dd == 1 else hi)
            risk = abs(entry - stop)
            out.update({"status": "BREAK", "dir": "LONG" if dd == 1 else "SHORT",
                        "entry": round(entry, 2), "stop": round(stop, 2),
                        "risk_pts": round(risk, 2),
                        "target2R": round(entry + dd * 2 * risk, 2),
                        "target1R": round(entry + dd * risk, 2),
                        "break_ts_et": r.hm,
                        "bars_since_break": int((g.ts > r.ts).sum()),
                        "late_break": bool(r.hm >= "15:25"),
                        "vol_ratio": round(float(r.vol) / float(g.vol.mean()), 2)
                        if g.vol.mean() else None})
            last = float(g.close.iloc[-1])
            out["live_R"] = round(((last - entry) * dd) / risk, 2) if risk else None
            out["live_px"] = round(last, 2)
            return out
    out["status"] = "WATCH_NO_BREAK"
    return out


def alert_block(s: dict) -> str:
    dd = s["dir"]
    live = s["live_R"]
    if live is not None and live <= -1.0:
        verdict = "DEAD STOPPED (flat, do not chase)"
    elif s.get("late_break"):
        verdict = f"WATCH {dd} (late break {s['break_ts_et']} ET, untested setup)"
    elif live is not None and -0.25 <= live <= 0.75:
        verdict = f"TRADE {dd} (fade dead; size 500/risk; flat 15:55)"
    else:
        verdict = f"WATCH {dd} (fade dead; size 500/risk; flat 15:55)"
    return "\n".join([
        f"{s['symbol']} ORB30_BREAK {dd} {s['date']} ({s['break_ts_et']} ET, live {s['live_px']})",
        f"Range {s['range'][0]}–{s['range'][1]} ({s.get('range_atr', '?')}xATR) | gap {s.get('gap_pct', '?')}%",
        f"Entry {s['entry']} | Stop {s['stop']} ({s['risk_pts']}pts) | T1R {s['target1R']} T2R {s['target2R']}",
        f"Live {live:+}R ({s.get('bars_since_break', '?')} bars since break) | vol x{s.get('vol_ratio', '?')} | ATR {s.get('atr_pct', '?')}%",
        f"Risk $500 fixed | costs in | session {s['state']}",
        f"VERDICT: {verdict}",
    ])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    a = ap.parse_args()
    day = a.date or _dt.datetime.now(IST).date().isoformat()
    c = RobinhoodMCP()
    daily = pd.read_parquet(DATA / "underlying_daily.parquet")
    results = [scan_day(c, s, day, daily) for s in SYMS]
    stamp = _dt.datetime.now(IST).strftime("%Y%m%d_%H%M%S")
    (LOGS / f"scan_{day}_{stamp}.json").write_text(json.dumps(results, indent=1))
    n_break = 0
    for s in results:
        st = s["status"]
        if st == "BREAK":
            n_break += 1
            print(alert_block(s))
            print("---")
        else:
            extra = {"SKIP_TIGHT": f"range {s.get('range')}", "STALE": f"lag {s.get('lag_min')}m",
                     "WATCH_NO_BREAK": "", "FORMING": "", "PRE": "", "CLOSED": "",
                     "NO_DATA": "", "FETCH_ERROR": s.get("detail", "")}.get(st, "")
            print(f"{s['symbol']} {st} {extra}")
    print(f"[{day}] {n_break} actionable breaks / {len(results)} symbols")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
