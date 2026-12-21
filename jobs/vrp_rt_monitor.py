#!/usr/bin/env python3
"""15-minute real-time risk monitor for the SPX VRP forward paper position (paper only).

Quiet unless there is an open paper entry (watchdog pattern: empty stdout -> no message).
Logs every snapshot to logs/vrp_forward_rt.jsonl and posts a Discord advisory when a NEW
flag appears (deduped per expiry):
  VIX_SPIKE_20  VIX >= +20% vs entry-day VIX
  SPX_BELOW_K1  SPX at/below the short put strike
  COST_2X       spread mark >= 2x entry credit
Advisory only - the frozen mechanical exits (TP50 / stop 3x / 21 DTE) stay untouched.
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


import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yfinance as yf

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")          # when run from HERMES_HOME/scripts
sys.path.insert(0, str(HERE / "jobs"))
sys.path.insert(0, str(HERE))

STATE = HERE / "jobs" / "vrp_forward_state.json"
RT = HERE / "logs" / "vrp_forward_rt.jsonl"
RTSTATE = HERE / "jobs" / "vrp_rt_state.json"
IST = timezone(timedelta(hours=5, minutes=30))


def notify(text):
    try:
        from discord_send import post
        post(text)
    except Exception as err:
        print("discord ERR", repr(err)[:100])


def rh_quotes(expiry, strikes):
    """Return {strike: quote dict} via Robinhood MCP (open_interest, mark, delta, iv)."""
    try:
        from mcp_client import RobinhoodMCP
        c = RobinhoodMCP()
        out = {}
        for k in strikes:
            r = c.call("get_option_instruments", {"chain_symbol": "SPX", "expiration_dates": expiry,
                                                  "type": "put", "strike_price": f"{float(k):.4f}"})
            inst = (r.get("data") or {}).get("instruments") or []
            if not inst:
                continue
            q = c.call("get_option_quotes", {"instrument_ids": [inst[0]["id"]]})
            res = (q.get("data") or {}).get("results") or []
            if res:
                out[float(k)] = res[0].get("quote", {})
        return out
    except Exception as err:
        print("rh quote ERR", repr(err)[:120])
        return {}


def px(tk):
    try:
        d = yf.download(tk, period="1d", interval="1m", progress=False, auto_adjust=False)
        if d is not None and not d.empty:
            return float(d["Close"].dropna().iloc[-1])
    except Exception as err:
        print("yf ERR", repr(err)[:100])
    return None


def main():
    if not STATE.exists():
        return
    st = json.loads(STATE.read_text())
    opens = [e for e in st.get("entries", []) if e.get("status") == "open"]
    if not opens:
        return
    rts = json.loads(RTSTATE.read_text()) if RTSTATE.exists() else {}
    now = datetime.now(IST)
    for e in opens:
        expiry = e["expiry"]
        k1 = float(e["k1"])
        k2 = float(e["k2"])
        try:
            E = datetime.strptime(expiry, "%Y-%m-%d").date()
            dte = (E - now.date()).days
            spx = px("^GSPC")
            vix = px("^VIX")
            oq = rh_quotes(expiry, [k1, k2])
            q1 = oq.get(k1) or {}
            q2 = oq.get(k2) or {}
            m1, m2 = q1.get("mark_price"), q2.get("mark_price")
            cost = None
            if m1 is not None and m2 is not None:
                cost = float(m1) - float(m2)
            vix_entry = float(e.get("vix") or (vix or 0))
            vix_move = (vix / vix_entry - 1.0) if (vix and vix_entry) else None
            flags = []
            if vix_move is not None and vix_move >= 0.20:
                flags.append("VIX_SPIKE_20")
            if spx is not None and spx <= k1:
                flags.append("SPX_BELOW_K1")
            if cost is not None and e.get("credit") and cost >= 2.0 * float(e["credit"]):
                flags.append("COST_2X")
            rec = {"ts": now.isoformat(timespec="seconds"), "expiry": expiry, "dte": dte,
                   "spx": spx, "vix": vix,
                   "vix_move": round(vix_move, 3) if vix_move is not None else None,
                   "cost": round(cost, 2) if cost is not None else None,
                   "credit": e.get("credit"),
                   "oi_k1": q1.get("open_interest"), "oi_k2": q2.get("open_interest"),
                   "flags": flags}
            RT.parent.mkdir(exist_ok=True)
            with RT.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + chr(10))
            prev = rts.get(expiry, {}).get("flags", [])
            new = [f for f in flags if f not in prev]
            if new:
                notify("VRP PAPER RT ADVISORY " + expiry + " " + now.strftime("%Y-%m-%d %H:%M IST")
                       + " | SPX " + str(round(spx, 1) if spx else None)
                       + " VIX " + str(round(vix, 1) if vix else None)
                       + " (" + str(round(vix_move * 100, 1) if vix_move is not None else None) + "% vs entry)"
                       + " | spread " + str(round(cost, 2) if cost is not None else None)
                       + " vs credit " + str(e.get("credit"))
                       + " | flags " + ",".join(new) + " | advisory only - frozen exits unchanged")
            rts[expiry] = {"flags": flags, "last": rec["ts"]}
        except Exception as err:
            print("err", expiry, repr(err)[:150])
    RTSTATE.write_text(json.dumps(rts, indent=1))


if __name__ == "__main__":
    main()
