#!/usr/bin/env python3
"""Forward paper log for the SPX VRP RANK_LOW + stop3 candidate
(strategies/spx_vrp_low_stop3_candidate.md). PAPER ONLY — no orders.

Runs after the US close (cron 03:00 IST Tue-Sat). Each run:
 1. update SPX/VIX daily (yfinance), compute VIX percentile rank (252 sessions)
 2. if an entry is open -> manage it (TP 50% credit, STOP 3x credit, exit DTE<=21) using
    yfinance ^SPX option quotes (mid of bid/ask, fallback lastPrice)
 3. else watch the next monthly expiry (3rd Friday) whose DTE > 45; on the first session
    with DTE <= 45: if vrank < 0.50 open a paper spread (short put highest strike <=0.95S,
    long put highest <=0.90S), else record SKIP.
State: jobs/vrp_forward_state.json ; ledger: logs/vrp_forward_trades.jsonl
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
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parents[1]
if not (HERE / "jobs").exists():
    HERE = Path("C:/USA Trading")   # when run from HERMES_HOME/scripts
STATE = HERE / "jobs" / "vrp_forward_state.json"
LEDGER = HERE / "logs" / "vrp_forward_trades.jsonl"
ADV = HERE / "logs" / "vrp_forward_advisory.jsonl"
OI = HERE / "logs" / "vrp_forward_oi.jsonl"
ET = timezone(timedelta(hours=-5))
IST = timezone(timedelta(hours=5, minutes=30))
COST_PTS = 0.64

sys.path.insert(0, str(HERE / "jobs"))
try:
    from discord_send import post as _discord_post
except Exception:  # pragma: no cover
    _discord_post = None


def notify(text: str) -> None:
    if _discord_post is None:
        return
    try:
        _discord_post(text)
    except Exception as err:  # pragma: no cover
        print("discord post ERR", repr(err)[:120])


def load_state():
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"entries": [], "watching": None}


def save_state(st):
    STATE.write_text(json.dumps(st, indent=1))


def append(rec):
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")


def daily_series():
    def dl(t):
        d = yf.download(t, period="2y", interval="1d", auto_adjust=False, progress=False)
        if isinstance(d.columns, pd.MultiIndex):
            d.columns = [c[0] for c in d.columns]
        d = d.reset_index()
        d["date"] = pd.to_datetime(d["Date"]).dt.strftime("%Y-%m-%d")
        return d[["date", "Close"]].rename(columns={"Close": t})
    spx = dl("^GSPC").rename(columns={"^GSPC": "spx"})
    vix = dl("^VIX").rename(columns={"^VIX": "vix"})
    m = spx.merge(vix, on="date").dropna().reset_index(drop=True)
    return m


def monthly_expiries():
    """Return sorted monthly (3rd-Friday-ish) expiry strings from the ^SPX chain."""
    out = []
    for e in yf.Ticker("^SPX").options:
        d = date.fromisoformat(e)
        if d.weekday() == 4 and 15 <= d.day <= 21:
            out.append(e)
    return sorted(out)


def put_quotes(expiry):
    ch = yf.Ticker("^SPX").option_chain(expiry)
    p = ch.puts.copy()
    p["mid"] = np.where((p.bid > 0) & (p.ask > 0), (p.bid + p.ask) / 2, p.lastPrice)
    return p[["strike", "mid", "bid", "ask"]].dropna().set_index("strike").sort_index()


def rh_option_quotes(expiry: str, strikes):
    """Live option quotes via Robinhood MCP: open_interest, volume, iv, delta, mark."""
    try:
        sys.path.insert(0, str(HERE))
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
            if not res:
                continue
            qq = res[0].get("quote", {})
            out[float(k)] = {f: qq.get(f) for f in ("open_interest", "volume", "implied_volatility",
                                                    "delta", "mark_price", "bid_price", "ask_price")}
        return out
    except Exception as err:
        print("rh option quote ERR", repr(err)[:150])
        return {}



def main():
    st = load_state()
    d = daily_series()
    now_et = datetime.now(ET)
    if d["date"].iloc[-1] == now_et.strftime("%Y-%m-%d") and now_et.hour < 16:
        d = d.iloc[:-1].reset_index(drop=True)   # drop the in-progress US session
    dates = d["date"].tolist()
    sess = dates[-1]                      # last completed US session
    prev = dates[-2]
    vix = d["vix"].to_numpy(float)
    vrank = float((vix[-252:] <= vix[-1]).mean())
    spot = float(d["spx"].iloc[-1])
    print(f"session {sess} prev {prev} SPX {spot:.2f} VIX {vix[-1]:.2f} vrank {vrank:.2f}")

    # 1) manage an open entry (only if there is one for an expiry that is still alive)
    for e in st["entries"]:
        if e.get("status") == "open":
            E = date.fromisoformat(e["expiry"])
            dte = (E - date.fromisoformat(sess)).days
            try:
                q = put_quotes(e["expiry"])
                c1 = float(q.loc[e["k1"], "mid"]); c2 = float(q.loc[e["k2"], "mid"])
                cost = c1 - c2
            except Exception as err:
                print("quote ERR", repr(err)[:150]); continue
            reason = None
            if cost <= 0.5 * e["credit"]:
                reason = "TP"
            elif cost >= 3.0 * e["credit"]:
                reason = "STOP"
            elif dte <= 21:
                reason = "TIME"
            # shadow AI advisory: recorded only, never changes the mechanical exit
            try:
                vix_now = float(vix[-1]); vix_entry = float(e.get("vix") or vix_now)
                vix_move = vix_now / vix_entry - 1.0
                flags = []
                if vix_move >= 0.20: flags.append("VIX_SPIKE_20")
                if vrank >= 0.80: flags.append("VRANK_HIGH")
                if spot <= float(e["k1"]): flags.append("SPX_BELOW_K1")
                adv = {"ts": datetime.now(IST).isoformat(timespec="seconds"), "session": sess,
                       "expiry": e["expiry"], "dte": dte, "cost": round(cost, 2),
                       "credit": e["credit"], "vix": round(vix_now, 2),
                       "vix_entry": round(vix_entry, 2), "vix_move": round(vix_move, 3),
                       "vrank": round(vrank, 3), "spx": round(spot, 2),
                       "flags": flags, "would_exit": bool(flags)}
                ADV.parent.mkdir(exist_ok=True)
                with ADV.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(adv) + chr(10))
                e["adv_last"] = adv
            except Exception as err:
                print("advisory ERR", repr(err)[:120])
            # OI snapshot via Robinhood MCP (open interest for both legs + day change)
            try:
                oiq = rh_option_quotes(e["expiry"], [e["k1"], e["k2"]])
                if oiq:
                    q1 = oiq.get(float(e["k1"])) or {}; q2 = oiq.get(float(e["k2"])) or {}
                    o1 = q1.get("open_interest"); o2 = q2.get("open_interest")
                    prev_oi = e.get("oi_last") or {}
                    orec = {"session": sess, "expiry": e["expiry"], "dte": dte,
                            "oi_k1": o1, "oi_k2": o2,
                            "d_oi_k1": (o1 - prev_oi["oi_k1"]) if (o1 is not None and prev_oi.get("oi_k1") is not None) else None,
                            "d_oi_k2": (o2 - prev_oi["oi_k2"]) if (o2 is not None and prev_oi.get("oi_k2") is not None) else None,
                            "vol_k1": q1.get("volume"), "vol_k2": q2.get("volume"),
                            "iv_k1": q1.get("implied_volatility"), "delta_k1": q1.get("delta")}
                    OI.parent.mkdir(exist_ok=True)
                    with OI.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(orec) + chr(10))
                    e["oi_last"] = {"oi_k1": o1, "oi_k2": o2}
                    print("OI", sess, "k1", o1, "k2", o2)
            except Exception as err:
                print("oi ERR", repr(err)[:120])
            if reason:
                pnl = (e["credit"] - cost) * 100 - COST_PTS * 100
                e.update({"status": "closed", "exit_date": sess, "exit_cost": round(cost, 2),
                          "reason": reason, "pnl": round(pnl, 2)})
                append(e); print(f"CLOSE {e['expiry']} {reason} pnl ${pnl:.0f}")
                notify("VRP PAPER CLOSE " + str(e["expiry"]) + " " + reason + " @ " + sess + " | entry " + str(e["entry_date"]) + " | k1 " + str(e["k1"]) + " k2 " + str(e["k2"]) + " | credit " + str(e["credit"]) + " -> exit " + str(round(cost, 2)) + " | P&L $" + str(round(pnl, 0)) + " | DTE " + str(dte) + " | vrank " + str(e.get("vrank")) + " | VERDICT: PAPER " + ("WIN" if pnl > 0 else "LOSS"))
            else:
                print(f"OPEN {e['expiry']} dte {dte} cost {cost:.2f} credit {e['credit']:.2f}")
            continue

    # 2) any open? then done
    if any(e.get("status") == "open" for e in st["entries"]):
        save_state(st); return

    # 3) find next monthly expiry whose DTE > 45 (entry not yet passed)
    try:
        exps = monthly_expiries()
    except Exception as err:
        print("expiry list ERR", repr(err)[:150]); return
    target = None
    for x in exps:
        # first monthly expiry NOT YET ENTERED whose entry session is still ahead.
        # Was ">45", which excluded the expiry on the very session DTE hit 45 --
        # the exact day the "dte<=45 and dte_prev>45" entry test needs -- so the
        # log could never open a trade. ">=45" keeps it selectable on entry day.
        if any(e["expiry"] == x for e in st["entries"]):
            continue
        if (date.fromisoformat(x) - date.fromisoformat(sess)).days >= 45:
            target = x; break
    if target is None:
        print("no future monthly expiry found"); save_state(st); return
    E = date.fromisoformat(target)
    dte = (E - date.fromisoformat(sess)).days
    dte_prev = (E - date.fromisoformat(prev)).days
    print(f"watching {target} dte {dte} (prev {dte_prev})")
    st["watching"] = target
    # already handled this expiry?
    if any(e["expiry"] == target for e in st["entries"]):
        save_state(st); return
    # entry day: first session with DTE <= 45
    if dte <= 45 and dte_prev > 45:
        if vrank < 0.5:
            try:
                q = put_quotes(target)
                ks = q.index.to_numpy(float)
                k1 = float(ks[ks <= 0.95 * spot].max()); k2 = float(ks[ks <= 0.90 * spot].max())
                credit = float(q.loc[k1, "mid"] - q.loc[k2, "mid"])
                oi0 = rh_option_quotes(target, [k1, k2])
            except Exception as err:
                print("entry quote ERR", repr(err)[:200]); save_state(st); return
            rec = {"expiry": target, "entry_date": sess, "dte": dte, "spot": round(spot, 2),
                   "vix": round(float(vix[-1]), 2), "vrank": round(vrank, 3),
                   "k1": k1, "k2": k2, "credit": round(credit, 2), "status": "open",
                   "oi_entry": {str(k): (v or {}).get("open_interest") for k, v in oi0.items()} if oi0 else None}
            st["entries"].append(rec); append(rec)
            print(f"OPEN {target} k1 {k1} k2 {k2} credit {credit:.2f} (vrank {vrank:.2f})")
            notify("VRP PAPER OPEN SPX " + target + " " + sess + " | short put " + str(k1) + " / long put " + str(k2) + " | spot " + str(round(spot, 1)) + " | credit " + str(round(credit, 2)) + " pts (~$" + str(round(credit * 100)) + ") | VIX " + str(round(float(vix[-1]), 1)) + " rank " + str(round(vrank, 2)) + " (<0.5) | DTE " + str(dte) + " | exits TP50%/STOP3x/21DTE | VERDICT: PAPER OPEN")
        else:
            rec = {"expiry": target, "entry_date": sess, "dte": dte, "spot": round(spot, 2),
                   "vix": round(float(vix[-1]), 2), "vrank": round(vrank, 3), "status": "skipped",
                   "why": "vrank>=0.5"}
            st["entries"].append(rec); append(rec)
            print(f"SKIP {target} (vrank {vrank:.2f} >= 0.5)")
    save_state(st)


if __name__ == "__main__":
    main()
