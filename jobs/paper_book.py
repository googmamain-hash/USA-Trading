#!/usr/bin/env python3
"""Paper book for the one surviving rule: ORB30_BREAK, 1R target, flat 15:55.
State: jobs/paper_state.json ; ledger: logs/paper_trades.jsonl
Equity starts at $100,000; risk $500/trade; costs 1.5c/share/side.
All paper — the broker agentic account holds $0; nothing here places orders.
"""
from __future__ import annotations

import datetime as _dt
import json
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
STATE = HERE / "jobs" / "paper_state.json"
LEDGER = HERE / "logs" / "paper_trades.jsonl"
RISK = 500.0
COST_PS = 0.015  # per share per side

IST = _dt.timezone(_dt.timedelta(hours=5, minutes=30))
ET = _dt.timezone(_dt.timedelta(hours=-5))


def _now_hm_et() -> str:
    return _dt.datetime.now(_dt.timezone.utc).astimezone(ET).strftime("%H:%M")


def load(day: str) -> dict:
    if STATE.exists():
        try:
            st = json.loads(STATE.read_text())
            if st.get("day") == day:
                return st
        except ValueError:
            pass
    return {"day": day, "equity": 100_000.0, "open": {}, "closed": [], "next_id": 1}


def save(st: dict) -> None:
    STATE.write_text(json.dumps(st, indent=1))


def _append(rec: dict) -> None:
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def _close(st: dict, sym: str, exit_px: float, reason: str, hm: str) -> tuple[dict, str]:
    pos = st["open"].pop(sym)
    r_mult = pos["dir"] * (exit_px - pos["entry"]) / pos["risk_pts"]
    pnl = pos["dir"] * (exit_px - pos["entry"]) * pos["shares"] - pos["shares"] * COST_PS * 2
    st["equity"] = round(st["equity"] + pnl, 2)
    rec = {**pos, "exit": round(exit_px, 2), "exit_reason": reason, "closed_et": hm,
           "r": round(r_mult, 3), "pnl": round(pnl, 2), "equity_after": st["equity"]}
    st["closed"].append(rec)
    _append(rec)
    side = "LONG" if pos["dir"] == 1 else "SHORT"
    verdict = ("PAPER WIN" if pnl > 0 else "PAPER LOSS")
    msg = "\n".join([
        f"PAPER CLOSE #{pos['id']} {sym} {side} {reason} @ {hm} ET {pos['date']}",
        f"Entry {pos['entry']} -> {exit_px:.2f} | R {r_mult:+.2f} | P&L ${pnl:+.2f} net fees",
        f"Paper equity ${st['equity']:,.2f} | open {len(st['open'])}",
        f"VERDICT: {verdict} ({reason}, ORB30_BREAK TP1R book)",
    ])
    return rec, msg


def tick(results: list[dict], day: str, dry: bool = False) -> list[str]:
    """Manage open paper trades and open new ones from scan results.
    Returns Discord-ready messages (one per open/close event)."""
    st = load(day)
    msgs: list[str] = []
    by = {r["symbol"]: r for r in results}
    closed_today = {c["symbol"] for c in st["closed"] if c["date"] == day}

    # 1) manage open positions
    for sym in list(st["open"].keys()):
        r = by.get(sym)
        if not r or r.get("status") != "BREAK":
            continue
        pos = st["open"][sym]
        live = r.get("live_px")
        if live is None:
            continue
        rm = pos["dir"] * (live - pos["entry"]) / pos["risk_pts"]
        if rm <= -1.0:
            _, msg = _close(st, sym, pos["stop"], "STOPPED", r.get("last_bar_et", ""))
            msgs.append(msg)
        elif rm >= 1.0:
            _, msg = _close(st, sym, pos["t1r"], "TARGET", r.get("last_bar_et", ""))
            msgs.append(msg)
        elif r.get("last_bar_et", "") >= "15:55":
            _, msg = _close(st, sym, live, "TIME", r.get("last_bar_et", ""))
            msgs.append(msg)

    # 2) open new positions
    for r in results:
        if r.get("status") != "BREAK":
            continue
        sym = r["symbol"]
        live = r.get("live_R")
        if r.get("late_break"):
            continue
        if (r.get("bars_since_break") or 999) > 18:
            continue
        if live is None or not (-0.25 <= live <= 0.75):
            continue
        if sym in st["open"] or sym in closed_today:
            continue
        d = 1 if r.get("dir") == "LONG" else -1
        risk_pts = float(r["risk_pts"])
        shares = math.floor(RISK / risk_pts) if risk_pts > 0 else 0
        if shares < 1:
            continue
        pos = {"id": st["next_id"], "date": day, "symbol": sym,
               "dir": d, "entry": r["entry"], "stop": r["stop"],
               "risk_pts": risk_pts, "t1r": r["target1R"], "t2r": r["target2R"],
               "shares": shares, "opened_et": r.get("break_ts_et", "")}
        st["next_id"] += 1
        st["open"][sym] = pos
        side = "LONG" if d == 1 else "SHORT"
        msgs.append("\n".join([
            f"PAPER OPEN #{pos['id']} {sym} ORB30_BREAK {side} {day} ({pos['opened_et']} ET)",
            f"Entry {pos['entry']} | Stop {pos['stop']} ({risk_pts:.2f}pt) | "
            f"T1R {pos['t1r']} | T2R {pos['t2r']}",
            f"Shares {shares} | Risk ${shares*risk_pts:.2f} | 1R target, flat 15:55",
            f"Paper equity ${st['equity']:,.2f} | open {len(st['open'])}",
            f"VERDICT: PAPER {side} (ORB30_BREAK TP1R; exploratory — forward record only)",
        ]))

    if not dry:
        save(st)
    return msgs


def eod(results: list[dict], day: str, dry: bool = False) -> str:
    """Close whatever is still open at the day's last print; daily summary."""
    st = load(day)
    by = {r["symbol"]: r for r in results}
    for sym in list(st["open"].keys()):
        r = by.get(sym)
        if not r:
            continue
        live = r.get("live_px")
        if live is None:
            continue
        _close(st, sym, live, "EOD_TIME", r.get("last_bar_et", "16:00"))
    closed = [c for c in st["closed"] if c["date"] == day]
    n = len(closed)
    pnl_day = round(sum(c["pnl"] for c in closed), 2)
    wins = sum(1 for c in closed if c["pnl"] > 0)
    # hold-shadow for today's trades
    shadows = []
    for c in closed:
        r = by.get(c["symbol"])
        if r and r.get("live_px") is not None:
            hr = c["dir"] * (r["live_px"] - c["entry"]) / c["risk_pts"]
            shadows.append((c["symbol"], round(hr, 2)))
    shadow_txt = " ".join(f"{s}:{h:+.2f}R" for s, h in shadows) if shadows else "n/a"
    msg = "\n".join([
        f"PAPER EOD {day}: {n} closed | wins {wins}/{n} | P&L ${pnl_day:+.2f}",
        f"Paper equity ${st['equity']:,.2f} | open {len(st['open'])}",
        f"Hold-shadow (close vs entry): {shadow_txt}",
        f"VERDICT: PAPER DAY {'GREEN' if pnl_day > 0 else ('FLAT' if pnl_day == 0 else 'RED')} "
        f"(book: ORB30_BREAK TP1R, $500 risk)",
    ])
    if not dry:
        save(st)
    return msg
