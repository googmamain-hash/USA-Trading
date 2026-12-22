#!/usr/bin/env python3
"""Network-free ENTRY-path tests for the six forward paper logs (PAPER ONLY).

Proves each log can actually open a trade before its next scheduled fire: every
data/quote/state entry point is monkeypatched with fabricated frames and temp
state/ledger files under the scratch dir, then the module's real main() runs.
No network, no yfinance calls, and jobs/discord_send.py is never imported
(every notify() is replaced by a recorder; vrp_forward_log gets a stub module).

Run:  cd "/c/USA Trading" && <venv-python> tests/test_forward_logs.py
"""
from __future__ import annotations

import contextlib
import importlib
import io
import json
import shutil
import sys
import traceback
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
JOBS, DATA = REPO / "jobs", REPO / "data"
for _p in (str(DATA), str(JOBS), str(REPO)):
    while _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)

import numpy as np
import pandas as pd

SCRATCH = Path(r"C:\Users\HOME\AppData\Local\hermes\cache\scratch") / "test_forward_logs"
shutil.rmtree(SCRATCH, ignore_errors=True)
SCRATCH.mkdir(parents=True, exist_ok=True)

RESULTS: list[tuple[str, str, str]] = []   # (status, name, detail)
FAILED: list[str] = []


# ------------------------------------------------------------------ helpers

@contextlib.contextmanager
def patched(obj, **attrs):
    """Temporarily set attributes on a module (or sys) and restore them."""
    orig = {k: getattr(obj, k) for k in attrs}
    for k, v in attrs.items():
        setattr(obj, k, v)
    try:
        yield obj
    finally:
        for k, v in orig.items():
            setattr(obj, k, v)


def fresh(path: Path) -> Path:
    if path.exists():
        path.unlink()
    return path


def run_case(name: str, fn):
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            detail = fn() or "ok"
        RESULTS.append(("PASS", name, detail))
    except Exception:
        FAILED.append(name)
        RESULTS.append(("FAIL", name, traceback.format_exc(limit=12).strip().splitlines()[-1]))
        sys.stderr.write(f"\n----- captured output for {name} -----\n{buf.getvalue()}\n")
        sys.stderr.write(traceback.format_exc())
        sys.stderr.write("----- end captured output -----\n")


def install_discord_stub():
    """vrp_forward_log imports `discord_send` at module import time; a stub in
    sys.modules makes that resolve without ever loading jobs/discord_send.py."""
    if "discord_send" in sys.modules:
        return sys.modules["discord_send"]
    stub = types.ModuleType("discord_send")
    stub.__file__ = str(SCRATCH / "discord_send_stub.py")
    stub._calls = []
    stub.post = lambda text: (stub._calls.append(text), True)[1]
    sys.modules["discord_send"] = stub
    return stub


# ------------------------------------------------------------------ synthetic data

LAST30_SESSIONS = ["2026-12-17", "2026-12-18", "2026-12-21"]
LAST30_LAST = LAST30_SESSIONS[-1]


def last30_frame() -> pd.DataFrame:
    """3 sessions x 390 one-minute RTH bars; last session close[359]=100,
    close[389]=99 -> R30 = 99/100-1 = -1% < 0 (entry trigger)."""
    rows = []
    n = len(LAST30_SESSIONS)
    for si, day in enumerate(LAST30_SESSIONS):
        stamps = pd.date_range(f"{day} 09:30:00", periods=390, freq="min",
                               tz="America/New_York")
        for i in range(390):
            close = 99.0 if (si == n - 1 and i == 389) else 100.0
            rows.append({"time": stamps[i], "et": stamps[i], "date": day, "idx": i,
                         "open": 100.0, "close": close})
    return pd.DataFrame(rows)


def vrp_daily(last_date: str, n: int = 10) -> pd.DataFrame:
    dates = pd.bdate_range(end=last_date, periods=n).strftime("%Y-%m-%d").tolist()
    assert dates[-1] == last_date, dates
    vix = np.linspace(22.0, 14.0, n)      # strictly falling -> last is min -> vrank = 1/n
    spx = np.linspace(5900.0, 6000.0, n)
    return pd.DataFrame({"date": dates, "spx": spx, "vix": vix})


def spx_quotes(expiry: str = "") -> pd.DataFrame:
    strikes = [5000.0, 5200.0, 5400.0, 5600.0, 5700.0, 5800.0, 6000.0]
    return pd.DataFrame({"mid": [s * 0.01 for s in strikes]},
                        index=pd.Index(strikes, name="strike"))


def spy_quotes(ticker: str = "SPY", expiry: str = "") -> pd.DataFrame:
    strikes = [float(s) for s in range(500, 601, 10)]
    return pd.DataFrame({"mid": [s * 0.05 for s in strikes]},
                        index=pd.Index(strikes, name="strike"))


def quiet_quotes(ticker: str, expiry: str) -> pd.DataFrame:
    return spx_quotes(expiry) if ticker == "^SPX" else spy_quotes(ticker, expiry)


# PEAD / PEAD500: 16:00 ET after-close release on 2026-12-03 (21:00 UTC),
# reaction session D = 2026-12-04 closes +5% over D-1.
PEAD_EDATE = "2026-12-03"
PEAD_D = "2026-12-04"
PEAD_NEXT = "2026-12-07"          # pead_us_paper enters at open(D+1)
PEAD_EVENT = pd.DataFrame({"symbol": ["AAPL"], "datetime": ["2026-12-03 21:00:00"]})


def pead_dates(end: str) -> list[str]:
    return pd.bdate_range("2026-11-02", end).strftime("%Y-%m-%d").tolist()


def pead_daily(end: str) -> pd.DataFrame:
    """daily bars: close jumps +5% on D; open of D+1 = 106."""
    dates = pead_dates(end)
    close = [100.0] * len(dates)
    opn = [100.0] * len(dates)
    close[dates.index(PEAD_D)] = 105.0
    if PEAD_NEXT in dates:
        opn[dates.index(PEAD_NEXT)] = 106.0
    return pd.DataFrame({"date": dates, "open": opn,
                         "high": [100.5] * len(dates), "low": [99.5] * len(dates),
                         "close": close})


# ------------------------------------------------------------------ cases

def case_preclose():
    assert "discord_send" not in sys.modules, "discord_send already imported"
    m = importlib.import_module("last30_preclose")
    frame = pd.DataFrame({
        "et": pd.DatetimeIndex(pd.to_datetime(
            ["2026-12-18 15:00", "2026-12-18 15:24",
             "2026-12-18 15:30", "2026-12-18 15:54",
             "2026-12-18 15:59"])).tz_localize("America/New_York"),
        "close": [110.0, 100.0, 99.5, 99.0, 99.2],   # 15:54/15:24 = -1% -> R30 < 0
    })
    buf = io.StringIO()
    with patched(m, bars_for=lambda sym, day: frame.copy()), \
            patched(sys, argv=["last30_preclose.py", "--test", "2026-12-18"]):
        with contextlib.redirect_stdout(buf):
            rc = m.main()
    out = buf.getvalue()
    assert rc == 0, f"main() returned {rc}"
    assert "DRY" in out and "would post" in out, out
    sig_lines = [l for l in out.splitlines() if l.startswith("- **")]
    assert len(sig_lines) == len(m.SYMS), f"{len(sig_lines)} signals, want {len(m.SYMS)}: {out}"
    assert "discord_send" not in sys.modules, "dry run imported discord_send"
    return f"{len(sig_lines)} dry signals, DRY printed, discord_send not imported"


def case_last30():
    """V13.1 interface: run_batch() after US close (day == last session), bounded_fetch patched."""
    import datetime as _dt

    class _FakeDT(_dt.datetime):
        @classmethod
        def now(cls, tz=None):
            return _dt.datetime(2026, 12, 21, 17, 0, tzinfo=tz)

    m = importlib.import_module("last30_overnight_paper")
    state, ledger = fresh(SCRATCH / "last30_state.json"), fresh(SCRATCH / "last30_trades.jsonl")
    fresh(SCRATCH / "last30_state.transaction")
    notified = []
    with patched(m, STATE=state, LEDGER=ledger, datetime=_FakeDT,
                 bounded_fetch=lambda sym, dfrom, dto: last30_frame(),
                 notify=lambda text: notified.append(text)):
        m.run_batch()
    assert state.exists(), "state file not written"
    st = json.loads(state.read_text())
    pend = st["pending"]
    assert len(pend) == len(m.SYMS), f"{len(pend)} pending, want {len(m.SYMS)}"
    assert all(p["symbol"] in m.SYMS for p in pend), pend
    assert all(p["date"] == LAST30_LAST for p in pend), pend
    assert all(p["entry_close"] == 99.0 for p in pend), pend
    assert all(p["r30"] == -1.0 for p in pend), pend
    lines = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    assert len(lines) == len(m.SYMS), f"{len(lines)} ledger rows"
    assert all(l.get("entry_close") == 99.0 for l in lines), lines
    assert any("LAST30 PAPER OPEN" in t for t in notified), notified
    return f"{len(pend)} pending entries entry_close=99.0, state+ledger written"


def _quiet_book_inner():
    m = importlib.import_module("quiet_book")
    state = fresh(SCRATCH / "quiet_state.json")
    ledger = fresh(SCRATCH / "quiet_trades.jsonl")
    status = fresh(SCRATCH / "quiet_status.json")
    dates = pd.bdate_range(end="2027-01-05", periods=10).strftime("%Y-%m-%d").tolist()
    with patched(m, STATE=state, LEDGER=ledger, STATUS=status,
                 daily_series=lambda: vrp_daily("2027-01-05"),
                 monthly_expiries=lambda ticker="^SPX": ["2027-02-19"],
                 put_quotes=quiet_quotes,
                 close_series=lambda t: pd.DataFrame({"date": dates, "SPY": 600.0})), \
            patched(sys, argv=["quiet_book.py"]):
        m.main()
    assert state.exists(), "state not written"
    st = json.loads(state.read_text())
    ents = st["entries"]
    arms = [e["arm"] for e in ents]
    assert sorted(arms) == ["NOSTOP", "SPY_SMALL", "STOP3"], f"arms={arms}"
    assert all(e["status"] == "open" for e in ents), ents
    assert all(e["expiry"] == "2027-02-19" and e["entry_date"] == "2027-01-05"
               and e["dte"] == 45 for e in ents), ents
    by_arm = {e["arm"]: e for e in ents}
    assert by_arm["STOP3"]["k1"] == 5700.0 and by_arm["STOP3"]["k2"] == 5400.0, by_arm
    assert by_arm["SPY_SMALL"]["k1"] == 570.0 and by_arm["SPY_SMALL"]["k2"] == 540.0, by_arm
    assert all(e["credit"] > 0 for e in ents), ents
    lines = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    assert len(lines) == 3, f"{len(lines)} ledger rows"
    assert status.exists(), "status not written"
    assert json.loads(status.read_text())["mode"] == "paper"
    return "STOP3/NOSTOP/SPY_SMALL all opened 2027-02-19 on session 2027-01-05 (DTE 45)"


def _pead_inner():
    m = importlib.import_module("pead_us_paper")
    root = SCRATCH / "pead_root"
    (root / "data").mkdir(parents=True, exist_ok=True)
    PEAD_EVENT.to_parquet(root / "data" / "earnings_dates.parquet", index=False)
    state = fresh(SCRATCH / "pead_state.json")
    ledger = fresh(SCRATCH / "pead_trades.jsonl")
    daily = pead_daily("2026-12-09")     # ends before D+10 -> entry stays open
    notified = []
    with patched(m, HERE=root, STATE=state, LEDGER=ledger,
                 bars=lambda sym: daily.copy(),
                 notify=lambda text: notified.append(text)):
        m.main()                                    # run 1: detect the +5% reaction
        st = json.loads(state.read_text())
        sig = st["to_enter"]
        assert len(sig) == 1, f"signals={sig}"
        assert sig[0]["symbol"] == "AAPL" and sig[0]["D"] == PEAD_D, sig
        assert abs(sig[0]["react"] - 0.05) < 1e-9, sig
        assert sig[0]["status"] == "to_enter"
        m.main()                                    # run 2: enter at open(D+1)
        st = json.loads(state.read_text())
        opens = st["open"]
        assert len(opens) == 1, f"open={opens}"
        o = opens[0]
        assert o["status"] == "open" and o["symbol"] == "AAPL", o
        assert o["entry_date"] == PEAD_NEXT and o["entry"] == 106.0, o
        assert o["exit_date"] is None, f"position exited immediately: {o}"
        assert any("PEAD PAPER OPEN" in t for t in notified), notified
    lines = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    assert len(lines) == 2, f"{len(lines)} ledger rows (signal + open)"
    assert lines[-1]["status"] == "open" and lines[-1]["entry"] == 106.0, lines
    return "reaction +5.0% at close(D) detected, paper long opened at open(D+1)=106.0"


def _pead500_inner():
    m = importlib.import_module("pead500_paper")
    root = SCRATCH / "pead500_root"
    (root / "data").mkdir(parents=True, exist_ok=True)
    PEAD_EVENT.to_parquet(root / "data" / "earnings_sp500.parquet", index=False)
    dates = pead_dates("2026-12-18")              # 35 sessions -> D+10 exists
    close = [100.0] * len(dates)
    close[dates.index(PEAD_D)] = 105.0
    pd.DataFrame({"symbol": ["AAPL"] * len(dates), "date": dates,
                  "close": close}).to_parquet(root / "data" / "sp500_daily.parquet",
                                              index=False)
    pd.DataFrame({"symbol": ["SPY"] * len(dates), "date": dates,
                  "close": [600.0] * len(dates)}).to_parquet(
        root / "data" / "underlying_daily_long.parquet", index=False)
    state, ledger = fresh(SCRATCH / "pead500_state.json"), fresh(SCRATCH / "pead500_trades.jsonl")
    state.write_text(json.dumps({"processed": [], "open": [], "done": []}))   # state file exists in prod -> no forward-only init
    notified = []
    with patched(m, HERE=root, STATE=state, LEDGER=ledger,
                 notify=lambda text: notified.append(text)):
        m.main()
    st = json.loads(state.read_text())
    opens = st["open"]
    assert len(opens) == 1, f"open={opens}"
    o = opens[0]
    assert o["symbol"] == "AAPL" and o["D"] == PEAD_D, o
    assert o["react"] == 5.0, o
    assert o["status"] == "open" and o["entry_date"] == PEAD_D, o
    assert o["entry"] == 105.0, f"entry should be close(D)=105.0, got {o['entry']}"
    assert o["exit_date"] == dates[dates.index(PEAD_D) + 10], o
    assert ("AAPL", PEAD_EDATE) in [tuple(p) for p in st["processed"]], st["processed"]
    assert any("PEAD500 PAPER OPEN" in t for t in notified), notified
    lines = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    assert len(lines) == 1 and lines[0]["entry"] == 105.0, lines
    return "reaction +5.0% at close(D) -> paper long opened at close(D)=105.0"


def _vrp_setup(case: str, last_date: str, exps: list[str]):
    m = importlib.import_module("vrp_forward_log")
    state = fresh(SCRATCH / f"vrp_{case}_state.json")
    ledger = fresh(SCRATCH / f"vrp_{case}_trades.jsonl")
    notified = []
    ctx = patched(m, STATE=state, LEDGER=ledger,
                  ADV=fresh(SCRATCH / f"vrp_{case}_adv.jsonl"),
                  OI=fresh(SCRATCH / f"vrp_{case}_oi.jsonl"),
                  daily_series=lambda: vrp_daily(last_date),
                  monthly_expiries=lambda: list(exps),
                  put_quotes=spx_quotes,
                  rh_option_quotes=lambda *a, **k: {},
                  notify=lambda text: notified.append(text))
    return m, state, ledger, notified, ctx


def _vrp_crossing_inner():
    """Entry session: first (only) monthly expiry hits DTE == 45 with vrank < 0.5."""
    m, state, ledger, notified, ctx = _vrp_setup("cross", "2027-01-05", ["2027-02-19"])
    with ctx:
        m.main()
    st = json.loads(state.read_text())
    ents = st["entries"]
    assert len(ents) == 1, f"entries={ents}"
    e = ents[0]
    assert e["status"] == "open", e
    assert e["expiry"] == "2027-02-19" and e["entry_date"] == "2027-01-05", e
    assert e["dte"] == 45, e
    assert e["k1"] == 5700.0 and e["k2"] == 5400.0 and e["credit"] == 3.0, e
    assert e["vrank"] < 0.5, e
    lines = [json.loads(l) for l in ledger.read_text().splitlines() if l.strip()]
    assert len(lines) == 1 and lines[0]["status"] == "open", lines
    assert any("VRP PAPER OPEN" in t for t in notified), notified
    return "paper entry opened on the DTE==45 crossing session (k1=5700 k2=5400 credit=3.0)"


def _vrp_target_fix_inner():
    """Target selection: 1st expiry DTE=15 (<45) -> target must be the 2nd (DTE=49 >45)."""
    m, state, ledger, notified, ctx = _vrp_setup(
        "target", "2027-01-01", ["2027-01-16", "2027-02-19"])
    with ctx:
        m.main()
    st = json.loads(state.read_text())
    assert st["watching"] == "2027-02-19", f"target={st['watching']} (want 2nd expiry)"
    assert st["entries"] == [], st["entries"]

    # ...and the real fix: when the 1st expiry is exactly at DTE 45 it must be
    # selectable (old ">45" target scan skipped it -> entry could never fire).
    m2, state2, ledger2, notified2, ctx2 = _vrp_setup(
        "fix", "2026-12-02", ["2027-01-16", "2027-02-19"])
    with ctx2:
        m2.main()
    st2 = json.loads(state2.read_text())
    ents = st2["entries"]
    assert len(ents) == 1, f"entries={ents}"
    assert ents[0]["expiry"] == "2027-01-16" and ents[0]["dte"] == 45, ents
    assert ents[0]["status"] == "open", ents
    assert st2["watching"] == "2027-01-16", st2["watching"]
    return ("1st DTE=15 -> target 2027-02-19 (2nd); 1st DTE=45 -> entry "
            "fired on 2027-01-16")


def case_no_discord():
    real = (JOBS / "discord_send.py").resolve()
    loaded = []
    for mod in list(sys.modules.values()):
        f = getattr(mod, "__file__", None)
        if not f:
            continue
        try:
            if Path(str(f)).resolve() == real:
                loaded.append(str(f))
        except Exception:
            continue
    assert not loaded, f"jobs/discord_send.py WAS imported: {loaded}"
    stub = sys.modules.get("discord_send")
    assert stub is not None and stub.__name__ == "discord_send", "discord stub missing"
    assert not getattr(stub, "_calls", []), f"stub post() called: {stub._calls}"
    return "jobs/discord_send.py never loaded, stub post() never called"


# ------------------------------------------------------------------ main

def main() -> int:
    run_case("PRE-CLOSE", case_preclose)          # must run before any discord stub exists
    install_discord_stub()                        # vrp_forward_log imports discord_send at import
    run_case("LAST30", case_last30)
    run_case("QUIET-BOOK", _quiet_book_inner)
    run_case("PEAD", _pead_inner)
    run_case("PEAD500", _pead500_inner)
    run_case("VRP-FORWARD", _vrp_crossing_inner)
    run_case("VRP-TARGET-FIX", _vrp_target_fix_inner)
    run_case("NO-DISCORD", case_no_discord)

    for status, name, detail in RESULTS:
        print(f"{status} {name}: {detail}")
    print(f"TOTAL: {sum(1 for s, _, _ in RESULTS if s == 'PASS')} passed, "
          f"{len(FAILED)} failed" + (f" -> {FAILED}" if FAILED else ""))
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
