#!/usr/bin/env python3
"""One-command deterministic capture session for local_ai_20261220 (no LLM).

    python capture_session.py --window 094000|155000 [--date YYYY-MM-DD] \\
        [--out <root>] [--dry-out <root>]

``--date`` defaults to TODAY in America/New_York, so a recurring 09:40 ET
no_agent cron needs no shell date substitution; an explicit date is honoured
verbatim.

This is the single command a no_agent cron runs.  Every step is a plain
subprocess (or the collector's own emit function): no model, no broker, no
orders, no payments, and only the five allowlisted read-only MCP tools are
ever reached - always through mcp_direct.py.

Steps
-----
  (0)   session gate via the collector's calendar: a holiday/weekend date
        prints NOTHING and exits 0 (silent), before any other work
  (1)   probe emit (collector.emit_contracts, dry reference) -> the
        (chain_symbol, expiry) pairs the strike listing needs
  (2)   mcp_direct --strikes  -> <captures>/strikes.json (ACTUAL listed
        strikes; chain-wide get_option_instruments pages, data.next cursor)
  (3)   mcp_direct --spot     -> <captures>/spot.json (SPX level + SPY
        midpoint; ts_utc is the PROVIDER's quote timestamp, never the local
        clock - the local receipt time never enters the file)
  (4)   collector --emit-contracts --spot-json ... --strikes-json ...
        -> <captures>/emit.json.  A stale spot is refused with
        REFERENCE_STALE; a DRY root falls back to the collector's documented
        daily-close reference with an explicit stderr note, a REAL root
        never falls back and propagates the refusal
  (5)   mcp_direct --resolve  -> <captures>/emit.map.json
  (6)   mcp_direct --quotes   -> <captures>/quotes.json (+ .map.json sidecar)
  (7)   collector --provider robinhood --ingest ... with --allow-real-root
        ONLY when the storage root IS data/local_ai_quotes; a fresh --run-id
        is passed when the write-once raw file for (date, window) already
        exists, so immutable storage is never overwritten (existing rows win)

Output: EXACTLY three short lines on stdout (signal states, window summary,
decisions) and nothing else; a holiday prints zero lines.  Per-phase
wall-clock timings and every subprocess's stderr go to stderr.  Exit codes:
0 on success/holiday, otherwise the failing step's code (propagated).

Files: <root>/captures/<date>/{emit_probe,strikes,spot,emit,quotes}*.json.
The ingest storage keeps collector.py's normal <root>/<date>/{raw,derived}
layout - captures never mix into it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any, Callable, Sequence

HERE = Path(__file__).resolve().parent
# When the script is run from the Hermes scripts dir (no_agent cron), resolve the
# collector package at its real location BEFORE importing it.
if not (HERE / "collector.py").exists():
    HERE = Path(r"C:/USA Trading/backtests/local_ai_20261220/collector")
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import collector as col

COLLECTOR = HERE / "collector.py"
MCP_DIRECT = HERE / "mcp_direct.py"
DEFAULT_OUT_ROOT = col.DEFAULT_OUT_ROOT        # data/local_ai_quotes
WINDOW_KEYS: tuple[str, ...] = tuple(col.WINDOW_KEYS)

EXIT_OK = 0
EXIT_UNEXPECTED = 1
EXIT_USAGE = 2

Runner = Callable[[list[str]], Any]
Preparer = Callable[[Path, date], Path]


class _RobinhoodProviderName:
    """collector.default_run_id() only reads ``provider.name``."""

    name = "robinhood_mcp"


# --------------------------------------------------------------------------- #
# run ids (write-once idempotency)                                             #
# --------------------------------------------------------------------------- #
def default_run_id(signal_date: date) -> str:
    """The deterministic run id collector.py would use for this session."""
    return col.default_run_id(signal_date, _RobinhoodProviderName())


def fresh_run_id(signal_date: date) -> str:
    """A unique run id: passes --run-id when the write-once raw file for
    (date, window) already exists, so the immutable file is never touched."""
    key = (f"{signal_date.isoformat()}|robinhood_mcp|local_ai_capture|"
           f"{time.time_ns()}")
    return "r" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


# --------------------------------------------------------------------------- #
# plumbing                                                                     #
# --------------------------------------------------------------------------- #
def default_runner(argv: list[str]) -> Any:
    return subprocess.run(argv, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", cwd=str(HERE))


def prepare_captures(root: Path, signal_date: date) -> Path:
    """<root>/captures/<date>/ - every capture artifact lives here."""
    p = root / "captures" / signal_date.isoformat()
    p.mkdir(parents=True, exist_ok=True)
    return p


def is_real_root(root: Path) -> bool:
    """True only for the real storage root data/local_ai_quotes."""
    try:
        return Path(root).resolve() == DEFAULT_OUT_ROOT.resolve()
    except OSError:
        return False


def strip_spot_arg(argv: Sequence[str]) -> list[str]:
    """Drop ``--spot-json <path>`` from an argv (dry fallback)."""
    out: list[str] = []
    skip = False
    for a in argv:
        if skip:
            skip = False
            continue
        if a == "--spot-json":
            skip = True
            continue
        out.append(a)
    return out


def _write_json(path: Path, doc: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


# --------------------------------------------------------------------------- #
# main                                                                         #
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None, *,
         runner: Runner | None = None,
         prepare: Preparer | None = None,
         stdout: Any = None,
         stderr: Any = None) -> int:
    out = stdout if stdout is not None else sys.stdout
    err = stderr if stderr is not None else sys.stderr
    runner = runner if runner is not None else default_runner
    prepare = prepare if prepare is not None else prepare_captures

    ap = argparse.ArgumentParser(
        prog="capture_session.py",
        description="Deterministic read-only capture session (no LLM): "
                    "spot -> strikes -> emit -> resolve -> quotes -> ingest.")
    ap.add_argument("--date", default=None,
                    help="session date YYYY-MM-DD (default: TODAY in "
                         "America/New_York, so a recurring 09:40 cron needs no "
                         "shell date substitution; a holiday/weekend prints "
                         "nothing and exits 0)")
    ap.add_argument("--window", required=True, choices=list(WINDOW_KEYS),
                    help="capture window key")
    ap.add_argument("--out", default=None,
                    help=f"storage root (default {DEFAULT_OUT_ROOT})")
    ap.add_argument("--dry-out", default=None,
                    help="dry-run storage root; wins over --out and never "
                         "receives --allow-real-root")
    args = ap.parse_args(list(argv) if argv is not None else None)

    if args.date:
        try:
            signal_date = date.fromisoformat(args.date)
        except ValueError:
            print(f"[capture_session] invalid --date {args.date!r} "
                  "(expected YYYY-MM-DD)", file=err, flush=True)
            return EXIT_USAGE
    else:
        # recurring cron form: today's calendar date in America/New_York
        signal_date = datetime.now(col.cal.NY).date()

    # (0) session gate: holiday/weekend -> print NOTHING, exit 0
    if not col.cal.is_session(signal_date):
        return EXIT_OK

    root = (Path(args.dry_out) if args.dry_out
            else (Path(args.out) if args.out else DEFAULT_OUT_ROOT))
    try:
        root = root.resolve()
    except OSError as exc:
        print(f"[capture_session] cannot resolve storage root: {exc}",
              file=err, flush=True)
        return EXIT_UNEXPECTED
    real_root = is_real_root(root)
    window = args.window
    label = col.WINDOW_LABELS[window]
    d_iso = signal_date.isoformat()

    t0 = time.perf_counter()

    def phase(name: str, since: float) -> None:
        now = time.perf_counter()
        print(f"[capture_session] phase={name} elapsed_s={now - since:.3f} "
              f"total_s={now - t0:.3f}", file=err, flush=True)

    def step(name: str, step_argv: list[str]) -> Any:
        since = time.perf_counter()
        r = runner(list(step_argv))
        if getattr(r, "stderr", None):
            text = r.stderr
            err.write(text if text.endswith("\n") else text + "\n")
            err.flush()
        phase(name, since)
        return r

    def fail(name: str, rc: Any, detail: str = "") -> int:
        code = rc if isinstance(rc, int) and rc != 0 else EXIT_UNEXPECTED
        extra = f" {detail}" if detail else ""
        print(f"[capture_session] FAIL step={name} rc={code}{extra}",
              file=err, flush=True)
        return code

    try:
        captures = prepare(root, signal_date)
    except OSError as exc:
        return fail("prepare", EXIT_UNEXPECTED, str(exc))

    # (1) probe emit: the (chain_symbol, expiry) pairs the listing needs
    #     (the REAL emit in step 4 needs --strikes-json, which needs these
    #     pairs - this dry probe breaks that cycle; only the pairs are used)
    since = time.perf_counter()
    try:
        probe_doc = col.emit_contracts(signal_date, window)
    except SystemExit as exc:
        phase("probe_emit", since)
        return fail("probe_emit", exc.code if isinstance(exc.code, int) else 1,
                    str(exc))
    except Exception as exc:                                   # noqa: BLE001
        phase("probe_emit", since)
        return fail("probe_emit", EXIT_UNEXPECTED,
                    f"{type(exc).__name__}: {exc}")
    probe_path = captures / "emit_probe.json"
    try:
        _write_json(probe_path, probe_doc)
    except OSError as exc:
        phase("probe_emit", since)
        return fail("probe_emit", EXIT_UNEXPECTED, str(exc))
    phase("probe_emit", since)

    # (2) actual listed strikes for the probe's chains/expiries
    r = step("strikes", [sys.executable, str(MCP_DIRECT), "--strikes",
                         "--emit", str(probe_path),
                         "--out", str(captures / "strikes.json")])
    if r.returncode != 0:
        return fail("strikes", r.returncode)
    strikes_path = captures / "strikes.json"

    # (3) live spot reference (provider timestamps only)
    r = step("spot", [sys.executable, str(MCP_DIRECT), "--spot",
                      "--out", str(captures / "spot.json")])
    if r.returncode != 0:
        return fail("spot", r.returncode)
    spot_path = captures / "spot.json"

    # (4) final emit: live reference + listed strikes
    emit_argv = [sys.executable, str(COLLECTOR), "--emit-contracts",
                 "--date", d_iso, "--window", window,
                 "--spot-json", str(spot_path),
                 "--strikes-json", str(strikes_path)]
    r = step("emit", emit_argv)
    used_spot = True
    if (r.returncode != 0 and not real_root
            and "--spot-json" in emit_argv
            and "REFERENCE_STALE" in (r.stderr or "")):
        # dry root only: the collector's documented daily-close fallback;
        # the stale spot itself stays visible on stderr and in spot.json
        print("[capture_session] phase=emit_spot_fallback "
              "note=REFERENCE_STALE dry_root -> daily-close reference",
              file=err, flush=True)
        r = step("emit", strip_spot_arg(emit_argv))
        used_spot = False
    if r.returncode != 0:
        return fail("emit", r.returncode)
    try:
        emit_doc = json.loads(r.stdout)
    except ValueError:
        return fail("emit", EXIT_UNEXPECTED, "emit stdout is not JSON")
    if not emit_doc.get("contracts"):
        return EXIT_OK                    # no contracts: print NOTHING, exit 0
    emit_path = captures / "emit.json"
    try:
        _write_json(emit_path, emit_doc)
    except OSError as exc:
        return fail("emit", EXIT_UNEXPECTED, str(exc))

    # (5) resolve contracts to instrument UUIDs
    r = step("resolve", [sys.executable, str(MCP_DIRECT), "--resolve",
                         "--emit", str(emit_path),
                         "--out", str(captures / "emit.map.json")])
    if r.returncode != 0:
        return fail("resolve", r.returncode)
    map_path = captures / "emit.map.json"

    # (6) quotes inside the capture window (raw response VERBATIM)
    quotes_path = captures / "quotes.json"
    r = step("quotes", [sys.executable, str(MCP_DIRECT), "--quotes",
                        "--map", str(map_path), "--out", str(quotes_path)])
    if r.returncode != 0:
        return fail("quotes", r.returncode)
    quotes_map = Path(str(quotes_path) + ".map.json")

    # (7) ingest through the collector's own validation/persistence pipeline
    ingest_argv = [sys.executable, str(COLLECTOR), "--provider", "robinhood",
                   "--ingest", str(quotes_path), "--map", str(quotes_map),
                   "--date", d_iso, "--window", window,
                   "--out", str(root), "--strikes-json", str(strikes_path)]
    if used_spot:
        ingest_argv += ["--spot-json", str(spot_path)]
    if real_root:
        ingest_argv += ["--allow-real-root"]
    run_id = default_run_id(signal_date)
    raw_path = root / d_iso / "raw" / f"{run_id}_{window}.json"
    if raw_path.exists():
        # write-once storage: hand ingest a fresh run-id, existing rows win
        ingest_argv += ["--run-id", fresh_run_id(signal_date)]
        print("[capture_session] phase=idempotency "
              f"note=raw_exists run_id_fresh=1 default_run_id={run_id}",
              file=err, flush=True)
    r = step("ingest", ingest_argv)
    if r.returncode != 0:
        return fail("ingest", r.returncode)

    # ---- exactly three short lines ----------------------------------------
    def _field(line: str, key: str) -> str:
        m = re.search(rf"\b{re.escape(key)}=(\S+)", line)
        return m.group(1) if m else "?"

    states = emit_doc.get("signal_states") or {}
    line1 = (f"signals: correlation={states.get('correlation')} "
             f"ratio={states.get('ratio')}")
    win_line = next((ln for ln in (r.stdout or "").splitlines()
                     if ln.startswith("window ")), None)
    if win_line is None:
        line2 = f"window {label} ({window}): summary unavailable"
    else:
        line2 = (f"window {label} ({window}): "
                 f"status={_field(win_line, 'status')} "
                 f"capture={_field(win_line, 'capture')} "
                 f"within_30s={_field(win_line, 'within_30s')} "
                 f"contracts={_field(win_line, 'contracts')} "
                 f"quoted={_field(win_line, 'quoted')} "
                 f"rejected={_field(win_line, 'rejected')}")
    decisions: list[str] = []
    for ln in (r.stdout or "").splitlines():
        m = re.match(r"\s+\S+ (\S+): signal=\S+ status=(\S+) reason=(\S+)", ln)
        if m is None or not ln.startswith("  " + label + " "):
            continue
        pkg, status, reason = m.group(1), m.group(2), m.group(3)
        decisions.append(pkg if reason == "None"
                         else f"{pkg}={status}/{reason}")
    line3 = "decisions: " + (" | ".join(decisions) if decisions else "none")
    print(line1, file=out)
    print(line2, file=out)
    print(line3, file=out)
    out.flush()
    phase("total", t0)
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
