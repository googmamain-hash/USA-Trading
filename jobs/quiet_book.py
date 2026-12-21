#!/usr/bin/env python3
"""Quiet book — PAPER-ONLY forward book for the abandoned high-win-rate VRP family.

Frozen rule source: strategies/spx_vrp_low_stop3_candidate.md (RANK_LOW + stop3 candidate).
Quoting / daily-series / DTE plumbing copied from jobs/vrp_forward_log.py — but this module
NEVER imports discord_send and NEVER posts anywhere (no notify(), no webhook). All output is
print() for the local cron to capture.

Three arms on the SAME SPX monthly (3rd-Friday) cycle stream so they are directly comparable:
  STOP3     SPX : frozen candidate rule — VIX-rank < 0.50 gate, first session DTE<=45 entry,
                  short put highest listed <=0.95S / long put highest listed <=0.90S,
                  TP when cost <= 0.50x credit, STOP when cost >= 3.00x credit, exit DTE<=21.
  NOSTOP    SPX : identical entry/gate/TP/21-DTE exit but NO stop (measures what the stop
                  does to max drawdown).
  SPY_SMALL SPY : identical to STOP3 but width = round(0.05 * SPY price) points
                  (the 5%-wide small-account version from the spec).

Sizing: 1 contract per trade per arm. $ per point: SPX = 100 (same as vrp_forward_log);
SPY = 100 too — the spec sizes "1 contract ~= $3k buying power at SPY ~$600" for a 5%-wide
(=30 point) spread, which only works at $100/point. Cost model 0.64 pts/round trip (spec).

State : jobs/quiet_book_state.json      (dedupe by (arm, expiry, entry_date))
Ledger: logs/quiet_book_trades.jsonl
Status: logs/quiet_book_status.json     (rewritten every non-test run)

--test : run detection + printing but write NOTHING (dry).
"""
from __future__ import annotations

import os as _os
import sys as _sys
try:
    import pandas  # noqa: F401
except Exception:
    _py = r"C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
    if _os.path.exists(_py):
        import subprocess as _sp
        raise SystemExit(_sp.run([_py, _os.path.abspath(__file__)] + _sys.argv[1:]).returncode)
    raise

import argparse
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")   # when run from HERMES_HOME/scripts
STATE = HERE / "jobs" / "quiet_book_state.json"
LEDGER = HERE / "logs" / "quiet_book_trades.jsonl"
STATUS = HERE / "logs" / "quiet_book_status.json"

ET = timezone(timedelta(hours=-5))
COST_PTS = 0.64      # spec cost model: points per spread round trip
PV = 100.0           # $ per point: SPX 100 (vrp_forward_log convention); SPY 100 (spec BP math)
VRANK_GATE = 0.50    # VIX percentile rank over trailing 252 sessions, entry requires < 0.50
ENTRY_DTE = 45       # first session with DTE <= 45 is the entry session
EXIT_DTE = 21        # time exit: first session with DTE <= 21
TP_FRAC = 0.50       # take profit when cost-to-close <= 0.50 x credit
STOP_MULT = 3.00     # stop when cost >= 3.00 x credit

# name -> (yfinance ticker, broker symbol, strike mode, stop multiple or None)
ARM_CFG = {
    "STOP3":     {"ticker": "^SPX", "symbol": "SPX", "mode": "pct",    "stop": STOP_MULT},
    "NOSTOP":    {"ticker": "^SPX", "symbol": "SPX", "mode": "pct",    "stop": None},
    "SPY_SMALL": {"ticker": "SPY",  "symbol": "SPY", "mode": "round5", "stop": STOP_MULT},
}
ARM_ORDER = ["STOP3", "NOSTOP", "SPY_SMALL"]


# ---------------------------------------------------------------- state / ledger (no discord)

def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text(encoding="utf-8"))
    return {"entries": []}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(st, indent=1), encoding="utf-8")


def append_ledger(rec, test: bool):
    if test:
        return
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def has_record(st, arm, expiry):
    """Dedupe: one spread per expiry per arm, ever (covers re-runs on the same day)."""
    return any(e.get("arm") == arm and e.get("expiry") == expiry for e in st["entries"])


# ---------------------------------------------------------------- data / quotes (from vrp_forward_log)

def close_series(t):
    d = yf.download(t, period="2y", interval="1d", auto_adjust=False, progress=False)
    if isinstance(d.columns, pd.MultiIndex):
        d.columns = [c[0] for c in d.columns]
    d = d.reset_index()
    d["date"] = pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")
    return d[["date", "Close"]].rename(columns={"Close": t})


def daily_series():
    spx = close_series("^GSPC").rename(columns={"^GSPC": "spx"})
    vix = close_series("^VIX").rename(columns={"^VIX": "vix"})
    return spx.merge(vix, on="date").dropna().reset_index(drop=True)


def monthly_expiries(ticker="^SPX"):
    """Sorted monthly (3rd-Friday) expiry strings from the chain."""
    out = []
    for e in yf.Ticker(ticker).options:
        d = date.fromisoformat(e)
        if d.weekday() == 4 and 15 <= d.day <= 21:
            out.append(e)
    return sorted(out)


def put_quotes(ticker, expiry):
    """yfinance put chain -> DataFrame[strike, mid, bid, ask] indexed by strike."""
    ch = yf.Ticker(ticker).option_chain(expiry)
    p = ch.puts.copy()
    p["mid"] = np.where((p.bid > 0) & (p.ask > 0), (p.bid + p.ask) / 2, p.lastPrice)
    return p[["strike", "mid", "bid", "ask"]].dropna().set_index("strike").sort_index()


def rh_leg_mids(ticker, expiry, strikes):
    """Robinhood MCP fallback quotes (same approach as vrp_forward_log.rh_option_quotes)."""
    try:
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        from mcp_client import RobinhoodMCP  # local helper, optional
        c = RobinhoodMCP()
        out = {}
        for k in strikes:
            r = c.call("get_option_instruments", {"chain_symbol": ticker.lstrip("^"),
                                                  "expiration_dates": expiry,
                                                  "type": "put",
                                                  "strike_price": f"{float(k):.4f}"})
            inst = (r.get("data") or {}).get("instruments") or []
            if not inst:
                continue
            q = c.call("get_option_quotes", {"instrument_ids": [inst[0]["id"]]})
            res = (q.get("data") or {}).get("results") or []
            if not res:
                continue
            qq = res[0].get("quote", {})
            bid, ask = qq.get("bid_price"), qq.get("ask_price")
            mid = (float(bid) + float(ask)) / 2 if (bid and ask) else qq.get("mark_price") \
                or qq.get("lastPrice")
            if mid is not None:
                out[float(k)] = float(mid)
        return out
    except Exception as err:
        print("rh quote ERR", repr(err)[:150])
        return {}


def leg_mids(ticker, expiry, strikes):
    """Mid per strike: yfinance chain first, Robinhood MCP as fallback."""
    try:
        p = put_quotes(ticker, expiry)
        return {float(k): float(p.loc[float(k), "mid"]) for k in strikes}, "yfinance"
    except Exception as err:
        print(f"yf quotes ERR {ticker} {expiry}", repr(err)[:130])
    m = rh_leg_mids(ticker, expiry, strikes)
    if m:
        return m, "robinhood"
    return {}, "none"


def select_strikes(ks, spot, mode):
    """ks: sorted ndarray of listed put strikes. Returns (k1 short, k2 long)."""
    ks = np.asarray(ks, float)
    below95 = ks[ks <= 0.95 * spot]
    if below95.size == 0:
        raise ValueError(f"no listed strike <= 0.95*{spot:.2f}")
    k1 = float(below95.max())
    if mode == "pct":                      # frozen spec: long = highest strike <= 0.90S
        below90 = ks[ks <= 0.90 * spot]
        if below90.size == 0:
            raise ValueError("no listed strike <= 0.90*spot")
        k2 = float(below90.max())
    else:                                  # round5: width = round(0.05 * spot) points
        w = round(0.05 * spot)
        sub = ks[ks <= k1 - w]
        if sub.size == 0:
            raise ValueError(f"no listed strike <= k1-{w}")
        k2 = float(sub.max())
    if not k2 < k1:
        raise ValueError(f"bad spread k1 {k1} k2 {k2}")
    return k1, k2


# ---------------------------------------------------------------- stats

def arm_stats(st, arm, open_marks):
    closed = [e for e in st["entries"] if e.get("arm") == arm and e.get("status") == "closed"]
    closed.sort(key=lambda e: (e.get("exit_date") or "", e.get("entry_date") or ""))
    pnls = [float(e.get("pnl") or 0.0) for e in closed]
    curve, peak, max_dd, run = [], 0.0, 0.0, 0.0
    for p in pnls:
        run += p
        peak = max(peak, run)
        max_dd = min(max_dd, run - peak)
        curve.append(round(run, 2))
    wins = sum(1 for p in pnls if p > 0)
    n = len(pnls)
    opens = [e for e in st["entries"] if e.get("arm") == arm and e.get("status") == "open"]
    return {
        "trades": n,
        "wins": wins,
        "win_rate": round(wins / n, 3) if n else None,
        "realized_pnl": round(sum(pnls), 2),
        "open_positions": [
            {"arm": arm, "expiry": e["expiry"], "entry_date": e["entry_date"],
             "k1": e["k1"], "k2": e["k2"], "credit": e["credit"],
             "mark": (open_marks.get(e["expiry"]) or {}).get("cost"),
             "dte": (open_marks.get(e["expiry"]) or {}).get("dte"),
             "tp_level": round(TP_FRAC * float(e["credit"]), 2),
             "stop_level": (round(STOP_MULT * float(e["credit"]), 2)
                            if ARM_CFG[arm]["stop"] else None)}
            for e in opens],
        "equity_curve_last20": curve[-20:],
        "max_drawdown": round(max_dd, 2),
        "current_dd": round(run - peak, 2) if curve else 0.0,
    }


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(description="Quiet book paper runner (no Discord, ever).")
    ap.add_argument("--test", action="store_true",
                    help="dry run: detect/print only, write no state, ledger or status")
    args = ap.parse_args()
    test = args.test

    st = load_state()
    d = daily_series()
    now_et = datetime.now(ET)
    if d["date"].iloc[-1] == now_et.strftime("%Y-%m-%d") and now_et.hour < 16:
        d = d.iloc[:-1].reset_index(drop=True)      # drop the in-progress US session
    dates = d["date"].tolist()
    sess = dates[-1]                                # last completed US session
    prev = dates[-2]
    vix = d["vix"].to_numpy(float)
    vrank = float((vix[-252:] <= vix[-1]).mean())
    spot = float(d["spx"].iloc[-1])

    mode = "TEST (no writes)" if test else "LIVE-PAPER (writes enabled)"
    print(f"=== quiet book | PAPER ONLY, zero Discord | mode {mode} ===")
    print(f"session {sess} prev {prev} SPX {spot:.2f} VIX {vix[-1]:.2f} "
          f"vrank {vrank:.2f} (gate < {VRANK_GATE})")

    # 1) manage open positions, one per arm at most
    open_marks = {}
    open_arms = set()
    for e in st["entries"]:
        if e.get("status") != "open":
            continue
        arm = e["arm"]
        cfg = ARM_CFG[arm]
        E = date.fromisoformat(e["expiry"])
        dte = (E - date.fromisoformat(sess)).days
        mids, src = leg_mids(cfg["ticker"], e["expiry"], [e["k1"], e["k2"]])
        cost = None
        if float(e["k1"]) in mids and float(e["k2"]) in mids:
            cost = mids[float(e["k1"])] - mids[float(e["k2"])]
        open_marks[e["expiry"]] = {"cost": (round(cost, 2) if cost is not None else None),
                                   "dte": dte, "src": src}
        if cost is None:
            print(f"OPEN {arm} {e['expiry']} dte {dte} — no quote ({src}), held as-is")
            open_arms.add(arm)
            continue
        reason = None
        if cost <= TP_FRAC * e["credit"]:
            reason = "TP"
        elif cfg["stop"] is not None and cost >= cfg["stop"] * e["credit"]:
            reason = "STOP"
        elif dte <= EXIT_DTE:
            reason = "TIME"
        if reason:
            pnl = (e["credit"] - cost) * PV - COST_PTS * PV
            e.update({"status": "closed", "exit_date": sess, "exit_cost": round(cost, 2),
                      "reason": reason, "pnl": round(pnl, 2)})
            append_ledger(e, test)
            print(f"CLOSE {arm} {e['expiry']} {reason} dte {dte} credit {e['credit']:.2f} "
                  f"-> cost {cost:.2f} pnl ${pnl:.0f}")
        else:
            open_arms.add(arm)
            tp_lv = TP_FRAC * e["credit"]
            st_lv = (cfg["stop"] * e["credit"]) if cfg["stop"] else None
            stop_txt = f"stop {st_lv:.2f} (dist {cost - st_lv:+.2f})" if st_lv else "stop NONE"
            print(f"OPEN {arm} {e['expiry']} k1 {e['k1']} k2 {e['k2']} dte {dte} "
                  f"credit {e['credit']:.2f} mark {cost:.2f} ({src}) | "
                  f"tp {tp_lv:.2f} (dist {cost - tp_lv:+.2f}) | {stop_txt}")

    # 2) entry scan — same SPX monthly stream for every arm.
    # NOTE: vrp_forward_log picked its target with "DTE > 45" while its entry test required
    # "DTE <= 45", so that entry branch was unreachable (its state has 0 entries to date).
    # Here the entry day is detected directly: first session with DTE <= 45 whose previous
    # session still had DTE > 45 (also survives weekend/holiday gaps in the DTE countdown).
    try:
        exps = monthly_expiries("^SPX")
    except Exception as err:
        print("expiry list ERR", repr(err)[:150])
        exps = []
    info = []
    for x in exps:
        dt = (date.fromisoformat(x) - date.fromisoformat(sess)).days
        dp = (date.fromisoformat(x) - date.fromisoformat(prev)).days
        if dt > 0:
            info.append((x, dt, dp))
    entry_target = None
    for x, dt, dp in info:
        if dt <= ENTRY_DTE and dp > ENTRY_DTE:
            entry_target = (x, dt, dp)
            break
    watch = next(((x, dt) for x, dt, dp in info if dt > ENTRY_DTE), None)
    entry_day = entry_target is not None
    target = entry_target[0] if entry_day else (watch[0] if watch else None)
    dte = entry_target[1] if entry_day else (watch[1] if watch else None)
    if target is None:
        print("no future monthly expiry found")
    else:
        # informational: monthlies whose <=45 entry window already passed with no record
        for x, dt, dp in info:
            if dt <= ENTRY_DTE and not (entry_day and x == entry_target[0]) \
                    and not any(e.get("expiry") == x for e in st["entries"]):
                print(f"note {x} dte {dt} <= {ENTRY_DTE}: entry window passed, no record")
        if entry_day:
            print(f"stream ^SPX monthly: ENTRY DAY {target} dte {dte} "
                  f"(prev {entry_target[2]}) — first session with DTE <= {ENTRY_DTE}")
        elif watch:
            print(f"stream ^SPX monthly: watching {watch[0]} dte {watch[1]}")
        if not entry_day:
            print(f"no entry: dte {dte if dte is not None else 'n/a'} > {ENTRY_DTE} "
                  f"(entry day = first session with DTE <= {ENTRY_DTE})")
        for arm in ARM_ORDER:
            cfg = ARM_CFG[arm]
            if arm in open_arms:
                print(f"{arm}: position open, no new entry")
                continue
            if has_record(st, arm, target):
                print(f"{arm}: {target} already handled, no re-entry")
                continue
            if not entry_day:
                continue
            if vrank >= VRANK_GATE:
                rec = {"arm": arm, "underlying": cfg["symbol"], "expiry": target,
                       "entry_date": sess, "dte": dte, "status": "skipped",
                       "why": f"vrank {vrank:.3f} >= {VRANK_GATE}"}
                st["entries"].append(rec)
                append_ledger(rec, test)
                print(f"SKIP {arm} {target} (vrank {vrank:.2f} >= {VRANK_GATE})")
                continue
            try:
                if cfg["ticker"] == "^SPX":
                    a_spot = spot
                else:
                    sc = close_series("SPY")
                    sc = sc[sc["date"] <= sess]
                    a_spot = float(sc["SPY"].iloc[-1])
                q = put_quotes(cfg["ticker"], target)
                k1, k2 = select_strikes(q.index.to_numpy(float), a_spot, cfg["mode"])
                credit = float(q.loc[k1, "mid"] - q.loc[k2, "mid"])
                if not credit > 0:
                    raise ValueError(f"non-positive credit {credit}")
            except Exception as err:
                print(f"entry quote ERR {arm} {target}", repr(err)[:180])
                continue
            rec = {"arm": arm, "underlying": cfg["symbol"], "expiry": target,
                   "entry_date": sess, "dte": dte, "spot": round(a_spot, 2),
                   "vix": round(float(vix[-1]), 2), "vrank": round(vrank, 3),
                   "mode": cfg["mode"], "stop": cfg["stop"],
                   "k1": k1, "k2": k2, "width": round(k1 - k2, 2),
                   "credit": round(credit, 2), "status": "open"}
            if has_record(st, arm, target):        # belt-and-braces idempotency
                print(f"{arm}: duplicate entry suppressed ({arm}, {target}, {sess})")
                continue
            st["entries"].append(rec)
            append_ledger(rec, test)
            print(f"OPEN {arm} {target} k1 {k1} k2 {k2} width {k1 - k2:.2f} "
                  f"credit {credit:.2f} (vrank {vrank:.2f}, spot {a_spot:.2f})")

    # 3) status snapshot + compact summary
    stats = {arm: arm_stats(st, arm, open_marks) for arm in ARM_ORDER}
    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    status = {"last_run": ts, "mode": "test" if test else "paper", "session": sess,
              "vrank": round(vrank, 3), "arms": stats}
    if not test:
        save_state(st)
        STATUS.parent.mkdir(parents=True, exist_ok=True)
        STATUS.write_text(json.dumps(status, indent=1), encoding="utf-8")

    print("--- summary -------------------------------------------------------")
    for arm in ARM_ORDER:
        s = stats[arm]
        wr = "n/a" if s["win_rate"] is None else f"{100 * s['win_rate']:.1f}%"
        print(f"{arm:<10} n={s['trades']:<3} win% {wr:<6} realized ${s['realized_pnl']:+,.2f} "
              f"open={len(s['open_positions'])} maxDD ${s['max_drawdown']:+,.2f} "
              f"curDD ${s['current_dd']:+,.2f}")
        for o in s["open_positions"]:
            mark = "n/a" if o["mark"] is None else f"{o['mark']:.2f}"
            st_txt = "n/a" if o["stop_level"] is None else f"{o['stop_level']:.2f}"
            print(f"    open {o['arm']} {o['expiry']} {o['entry_date']} k1 {o['k1']} "
                  f"k2 {o['k2']} credit {o['credit']:.2f} mark {mark} dte {o['dte']} "
                  f"tp {o['tp_level']:.2f} stop {st_txt}")
        if not s["open_positions"]:
            print(f"    open {arm}: none")
    if test:
        print("dry run: no state, ledger or status written")
    else:
        wrote = [STATE.name]
        if LEDGER.exists():
            wrote.append(LEDGER.name)
        wrote.append(STATUS.name)
        print("wrote " + " / ".join(wrote))


if __name__ == "__main__":
    main()
