#!/usr/bin/env python3
"""USA desk health check. Quiet when healthy (prints one line), posts a Discord report
only when something is broken. Checks: enabled USA cron statuses (post-fix errors),
paper-log state freshness, ledgers, required data files, LSE 1m freshness,
stuck paper positions. Usage: python jobs/health_check.py [--no-discord]
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "data").exists() and not (ROOT / "jobs").exists():
    ROOT = Path("C:/USA Trading")
JOBS = ROOT / "jobs"
CRON_JOBS = Path.home() / "AppData/Local/hermes/cron/jobs.json"
POST_FIX = datetime(2026, 12, 19, 7, 0, tzinfo=timezone.utc).timestamp()  # pandas/venv fix
# Job-specific known-failure epochs (failure at or before this instant was diagnosed and fixed later):
JOB_FIX = {
    "59c8727ab6b5": datetime(2026, 12, 21, 15, 0, tzinfo=timezone.utc).timestamp(),  # 09:40 capture failed on pre-V13.2 wrapper (calendar shadowing); V13.2 Pythons 3.12 pin; 1550 capture OK 02:20 IST
    "061ee59e0125": datetime(2026, 12, 21, 22, 0, tzinfo=timezone.utc).timestamp(),  # 12-22 03:00 IST LSE quota abort; reserve raised 800k->2M and 12-21 session caught up manually
}
HOUR = 3600

REQUIRED_DATA = [
    "data/sp100_daily.parquet", "data/sp500_daily.parquet", "data/finra_shortvol.parquet",
    "data/earnings_sp500.parquet", "data/last30_12names.parquet", "data/mt5/meta.json",
    "data/edgar/sp100/form4_transactions.parquet", "data/underlying_daily_long.parquet",
]
LEDGERS = ["logs/last30_trades.jsonl", "logs/pead_trades.jsonl"]
OPTIONAL_LEDGERS = ["logs/vrp_forward_trades.jsonl"]
STATES = ["jobs/last30_state.json", "jobs/pead_state.json", "jobs/vrp_forward_state.json"]


def main():
    fails: list[str] = []
    warns: list[str] = []
    no_discord = "--no-discord" in sys.argv

    # 1) cron statuses for enabled USA jobs
    try:
        jobs = json.loads(CRON_JOBS.read_text(encoding="utf-8"))["jobs"]
        usa = [j for j in jobs if str(j.get("name", "")).startswith("USA") and j.get("enabled", True)]
        for j in usa:
            if j.get("last_status") == "error" and j.get("last_run_at"):
                ts = datetime.fromisoformat(j["last_run_at"]).timestamp()
                cut = max(POST_FIX, JOB_FIX.get(j.get("id"), 0.0))
                tag = "POST-FIX FAILURE" if ts > cut else "pre-fix (known)"
                if ts > cut:
                    fails.append(f"cron {j['name']}: {tag} at {j['last_run_at'][:16]}")
                else:
                    warns.append(f"cron {j['name']}: {tag} at {j['last_run_at'][:16]} (next {str(j.get('next_run_at',''))[:16]})")
            if j.get("last_run_at") is None and j.get("next_run_at"):
                warns.append(f"cron {j['name']}: never run yet (next {str(j['next_run_at'])[:16]})")
    except Exception as e:  # noqa: BLE001
        fails.append(f"cannot read jobs.json: {e!r}")

    # 2) state freshness (jobs run Tue-Sat 03:00; >96h quiet = suspicious)
    now = time.time()
    for rel in STATES:
        p = ROOT / rel
        if not p.exists():
            fails.append(f"missing {rel}")
        else:
            age = (now - p.stat().st_mtime) / HOUR
            if age > 96:
                fails.append(f"{rel} stale {age:.0f}h")

    # 3) ledgers exist + last line parses
    for rel in LEDGERS:
        p = ROOT / rel
        if not p.exists():
            warns.append(f"missing {rel} (no trades yet)")
            continue
        lines = [x for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        if not lines:
            warns.append(f"{rel} empty")
            continue
        try:
            json.loads(lines[-1])
        except Exception as e:  # noqa: BLE001
            fails.append(f"{rel} last line corrupt: {e!r}")

    for rel in OPTIONAL_LEDGERS:
        if not (ROOT / rel).exists():
            warns.append(f"missing {rel} (no trades yet)")

    # 4) required data files
    for rel in REQUIRED_DATA:
        p = ROOT / rel
        if not p.exists():
            fails.append(f"missing {rel}")
        elif p.suffix == ".parquet" and p.stat().st_size < 10000:
            fails.append(f"{rel} suspiciously small ({p.stat().st_size}B)")

    # 5) LSE 1m freshness (newest file < 96h)
    lse = sorted((ROOT / "data" / "lse").glob("*_1m*.parquet"), key=lambda p: p.stat().st_mtime)
    if not lse:
        fails.append("no LSE 1m files")
    else:
        age = (now - lse[-1].stat().st_mtime) / HOUR
        if age > 96:
            fails.append(f"newest LSE 1m file is {age:.0f}h old")

    # 6) stuck paper positions (PEAD exit_date far past, no settle)
    try:
        st = json.loads((JOBS / "pead_state.json").read_text(encoding="utf-8"))
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        opened = st.get("open", [])
        items = opened.values() if isinstance(opened, dict) else opened
        for pos in items:
            sym = pos.get("symbol", "?")
            if pos.get("exit_date") and pos["exit_date"] < today:
                warns.append(f"PEAD {sym} exit_date {pos['exit_date']} not settled (data gap?)")
            elif pos.get("entry_date") and pos["entry_date"] < (datetime.now(timezone.utc).strftime("%Y-%m-%d"))[:0] + "2026-01-01":
                warns.append(f"PEAD {sym} open since {pos.get('entry_date')}")
    except Exception as e:  # noqa: BLE001
        warns.append(f"pead_state unreadable: {e!r}")

    # 7) forward-log entry unit tests (regression guard for unreachable-entry bugs)
    tests = ROOT / "tests" / "test_forward_logs.py"
    if tests.exists():
        import subprocess as _sp
        venv_py = Path.home() / "AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe"
        try:
            r = _sp.run([str(venv_py), str(tests)], capture_output=True, text=True, timeout=420, cwd=str(ROOT))
            if r.returncode != 0:
                tail = (r.stdout + r.stderr).strip().splitlines()[-4:]
                fails.append("forward-log tests FAILED: " + " | ".join(tail))
        except Exception as e:  # noqa: BLE001
            warns.append(f"forward-log tests could not run: {e!r}")
    else:
        warns.append("tests/test_forward_logs.py missing")

    # 8) Hermes MCP token expiry (Robinhood option-quote capture depends on it)
    tok = Path.home() / "AppData/Local/hermes/mcp-tokens/robinhood-trading.json"
    try:
        if tok.exists():
            exp = float(json.loads(tok.read_text(encoding="utf-8")).get("expires_at", 0))
            left_h = (exp - time.time()) / 3600
            if left_h <= 0:
                fails.append(f"Robinhood MCP token EXPIRED ({-left_h:.1f}h ago)")
            elif left_h < 48:
                warns.append(f"Robinhood MCP token expires in {left_h:.1f}h — re-auth before then")
    except Exception as e:  # noqa: BLE001
        warns.append(f"token expiry unreadable: {e!r}")

    # 9) cron script copies under HERMES_HOME/scripts must match jobs/ (a stale copy caused the
    #    2026-12-19 pandas outage: jobs/ had the venv bootstrap, the copy did not)
    sdir = Path.home() / "AppData/Local/hermes/scripts"
    try:
        cj = json.loads(CRON_JOBS.read_text(encoding="utf-8"))["jobs"]
        for j in cj:
            if not str(j.get("name", "")).startswith("USA") or not j.get("enabled", True):
                continue
            if str(j.get("no_agent", "")).lower() not in ("true", "1"):
                continue
            sn = Path(str(j.get("script") or "")).name
            src, dst = JOBS / sn, sdir / sn
            if sn.endswith(".py") and src.exists() and dst.exists() and src.read_bytes() != dst.read_bytes():
                fails.append(f"stale script copy: {sn} (hermes/scripts differs from jobs/)")
    except Exception as e:  # noqa: BLE001
        warns.append(f"script drift check failed: {e!r}")

    # report
    if not fails and not warns:
        print("health OK — all USA desk checks green")
        return 0
    head = ("HEALTH CHECK: " + (f"{len(fails)} FAIL, {len(warns)} warn" if fails else f"{len(warns)} warn"))
    body = head + "\n" + "\n".join("FAIL " + x for x in fails) + "\n" + "\n".join("warn " + x for x in warns)
    print(body)
    if fails and not no_discord:
        try:
            sys.path.insert(0, str(JOBS))
            from discord_send import post  # noqa: E402
            post(f"**USA desk health — {len(fails)} FAIL / {len(warns)} warn**\n" +
                 "\n".join(f"FAIL: {x}" for x in fails[:8]) +
                 ("\n" + "\n".join(f"warn: {x}" for x in warns[:6]) if warns else ""))
        except Exception as e:  # noqa: BLE001
            print("discord post failed:", repr(e))
    return 0  # always: FAILs are reported via stdout/Discord, not exit code


if __name__ == "__main__":
    raise SystemExit(main())
