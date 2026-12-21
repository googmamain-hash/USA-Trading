# local_ai_20261220 — read-only options quote collector

Read-only observation build for proposals **#2** (correlation shock convexity)
and **#3** (inverted-curve downside acceleration) from
`docs/LOCAL_AI_PROPOSALS.md`, plus the **#4** earnings capture scaffolding.
Frozen conventions O / Q / gate apply. **No orders, no broker connections, no
payments, no scraping, no scheduling was created by this build.**

Status: **offline fixtures only — live capture is NOT activated.**

## Files

| file | purpose |
|---|---|
| `calendar.py` | official US equity sessions 2026–2033, `America/New_York` DST, NYSE holidays (easter-based Good Friday), 13:00 ET half-day flags, `is_session` / `session_open` / `session_close` / `prev_session`, ET↔UTC helpers |
| `signals.py` | frozen pre-open signals from **prior completed closes only**: #2 mean of 45 Pearson pairs (HIGH ≥ 0.60, LOW ≤ 0.20) and #3 VIX/VIX3M (INVERTED ≥ 1.00, STEEP ≤ 0.85); `unknown` + reason when input is missing/stale; raw inputs, as-of time and eligibility flag kept in the record |
| `providers.py` | `Provider.snapshot(at_utc, contracts)` + `entitlement` record: `FixtureProvider` (deterministic, seeded by date/window/contract, byte-identical replays), `LseChainProvider` (read-only `/v3/options/chain`, **no bid/ask**, `--live` default OFF, try/except guarded), `RobinhoodProvider` stub (MCP-only, raises), `RobinhoodFileProvider` (parses an agent-saved `get_option_quotes` file; never calls MCP itself) |
| `collector.py` | one-session orchestrator: pre-open signals → 09:40 / 15:50 ET ±30 s captures → validation (age ≤ 2 s, uncrossed, size, first snapshot ≤ 30 s, debit only, payoff cap) → immutable raw snapshots + derived decisions + disconnect log + exit ledger; #4 earnings module; `--emit-contracts` (print the contracts + MCP resolve hint) and `--provider robinhood --ingest <file>` (validate a saved MCP response through the same rules) |
| `tests.py` | network-free tests (fixture provider + Robinhood file ingest + the 2026-12-20 audit-correction regressions: strict 0DTE, live `--spot-json`/`--strikes-json` reference, ingest validation checklist), one PASS/FAIL line each, non-zero exit on failure |
| `fixtures/` | deterministic JSON quote fixtures: `session_2026-12-17.json` (contract universe), `golden_2026-12-17_094000.json` (byte-identical replay target), `mcp_quotes_sample.json` (verbatim-shape MCP `get_option_quotes` response, 4 quotes, `updated_at` exactly 3 s before receipt) + `mcp_quotes_sample.map.json` (contract_id → instrument_id + `receipt_utc`) |
| `schedule.example.cmd` | OPTIONAL Windows `schtasks` definition — **example only, never executed** |
| `test_results.txt` / `dry_run_output.txt` | saved outputs of the runs below |

## Start / stop

There is no daemon: each invocation processes its window(s) and exits.

```bash
# START — offline dry run (fixtures, writes only under collector/dry_run/)
cd "C:/USA Trading/backtests/local_ai_20261220/collector"
"C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe" collector.py \
    --date 2026-12-17 --provider fixture --out dry_run

# tests (network-free)
"C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe" tests.py
```

STOP: nothing to stop — the process exits on its own and no schedule exists.
If a user later approves scheduling and registers the example task, remove it
with:

```bat
schtasks /Delete /TN "local_ai_quotes_0940" /F
schtasks /Delete /TN "local_ai_quotes_1550" /F
```

`--provider lse --live` is the only real-data path and is **off by default**
(it returns last_price/IV/greeks only — no bid/ask). `--provider robinhood`
raises `MCP-only: callable from an agent, not a script` by design.

## Robinhood MCP capture path (agent-only, file ingest)

The MCP tools can only be called by an agent, so the collector never calls
MCP: the agent captures, the script reads the saved file.  Per window:

```bash
cd "C:/USA Trading/backtests/local_ai_20261220/collector"

# 1) what to capture (prints JSON: contracts + exact MCP tools/args)
"C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe" collector.py \
    --emit-contracts --date 2026-12-22 --window 094000

# 2) agent-side: resolve each contract with
#      mcp__robinhood_trading__get_option_instruments
#        (chain_symbol, expiration_dates, strike_price, type)
#    then pull all quotes in ONE call inside the capture window (±30 s ET):
#      mcp__robinhood_trading__get_option_quotes (instrument_ids=[...])

# 3) agent saves the RAW response verbatim to <name>.json (shape
#    {"data": {"results": [{"quote": ..., "close": ...}]}}) and saves the
#    emit document with instrument_id filled in as <name>.map.json
#    (auto-discovered; may also carry "receipt_utc")

# 4) ingest through the SAME validation/persistence pipeline
"C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe" collector.py \
    --provider robinhood --ingest <name>.json --date 2026-12-22 --window 094000 \
    --out dry_run_robinhood
```

*Contract selection*: `--emit-contracts` and `--ingest` share one selection
(`emit_packages`), so the ingest always requests exactly the emitted
contracts — #2 same-day SPXW ATM call+put and #3 SPY put debit vertical
(long = nearest listed ≤ 0.995·spot, short = nearest listed ≤ 0.98·spot,
distinct strikes).  **Strict 0DTE for both arms**: every contract's expiry
EQUALS the intended session date; if no same-day expiry exists the arm gets
a `selection_error` and its contracts are omitted (never another expiry),
and ingest rejects any other expiry with `EXPIRY_MISMATCH`.

*Live underlying reference* (audit #3): strike selection uses the LIVE spot
from `--spot-json` (`{"SPX": {"value": …, "ts_utc": …}, "SPY": {…}}`,
agent-captured from `get_index_quotes` / `get_equity_quotes`) together with
the ACTUAL listed strikes from `--strikes-json`
(`{"SPXW": [...], "SPY": [...]}`), nearest with ties to the LOWER strike.
`ts_utc` must be ≤ 30 s old or the run refuses with `REFERENCE_STALE`;
a missing/unreadable reference refuses with `REFERENCE_UNAVAILABLE`, and a
missing strike list with `LISTED_STRIKES_REQUIRED` — all non-zero exits that
emit no contracts.  With `--allow-real-root` (real storage
`data/local_ai_quotes/`) both files are **required**; the daily-close
fallback is permitted only for dry/fixture output and is explicitly labeled
`dry_daily_close_synthetic` in the emitted document.

*Validation*: identical rules — age ≤ 2 s measured from `updated_at` to the
file's `receipt_utc`, uncrossed, sizes cover the legs, receipt within 30 s of
the scheduled time, debit only, debit < finite payoff cap, distinct strikes.
`entitlement.delay_seconds = receipt_utc - updated_at` is computed from the
file.  On top of that, `--ingest` runs one explicit checklist
(`validate_ingest_package`) with its own reject code per rule:
`SESSION_MISMATCH`, `TIMESTAMP_FABRICATED` (missing/unparseable
`updated_at`/`receipt_utc`, or receipt before `updated_at`), `STALE_QUOTE`
(age > 2 s), `WINDOW_MISSED`, `MISSING_LEG` / `LEGS_UNSYNCHRONIZED`,
`MULTIPLIER_MISMATCH` (≠ 100), `TYPE_MISMATCH` (wrong C/P),
`EXPIRY_MISMATCH`, `CROSSED_MARKET`, `EXIT_CONTRACT_MISMATCH` (the 15:50
exit must quote exactly the entry contract ids).  Every timestamp comes from
the source file verbatim — none is reconstructed.  Rejections keep their
reason codes; nothing is fabricated.  The
fixture sample is deliberately 3 s stale (delay 3.0 > age limit 2), so the
dry run shows `STALE_QUOTE` on every record — a real capture with fresh
`updated_at` passes (see the fresh-file tests in `tests.py`).

*Guards*: `--ingest` defaults to `--out dry_run_robinhood`; writing under
`data/local_ai_quotes/` requires `--allow-real-root` and is refused outright
for fixture-derived files.  No orders, no payments, no scheduling.

## Storage layout (created at runtime)

```
<root>/<date>/raw/<run_id>_<window>.json     IMMUTABLE: write-once, never overwritten
<root>/<date>/derived/decisions.json         derived: deduped by (run_id, window, contract_id)
<root>/<date>/derived/disconnects.log        structured disconnect events (JSON lines)
```

The real root `data/local_ai_quotes/` is **kept empty until activation**, and
`collector.py` refuses to write synthetic fixture output into it (hard guard).
Dry runs pass `--out dry_run`, so everything synthetic stays in
`collector/dry_run/`. Missing data is never filled: absent quotes are stored
as `present=false` with a reject reason (`NO_SNAPSHOT`, `MISSING_QUOTE`, …).

Reject reason codes: `STALE_QUOTE`, `FUTURE_TIMESTAMP`, `CROSSED_MARKET`,
`NON_POSITIVE_QUOTE`, `SIZE_INSUFFICIENT`, `MISSING_LEG`, `MISSING_QUOTE`,
`NO_TIMESTAMP`, `NO_SNAPSHOT`, `WINDOW_MISSED`, `NOT_DEBIT`,
`DEBIT_CAP_EXCEEDED`, `INVALID_SPREAD_STRUCTURE`, `SELECTION_ERROR`,
`SIGNAL_UNKNOWN`, `SIGNAL_NEUTRAL`, `NO_ENTRY`, `EXIT_MISSING`,
`EXIT_INVALID:*`, `DUPLICATE_RESTART`,
plus the audit-correction codes `EXPIRY_MISMATCH`, `SESSION_MISMATCH`,
`TIMESTAMP_FABRICATED`, `LEGS_UNSYNCHRONIZED`, `MULTIPLIER_MISMATCH`,
`TYPE_MISMATCH`, `EXIT_CONTRACT_MISMATCH` (ingest checklist) and the
reference refusals `REFERENCE_STALE`, `REFERENCE_UNAVAILABLE`,
`LISTED_STRIKES_REQUIRED` (non-zero exit, no contracts emitted).

Exit bookkeeping: a missing/invalid exit stays in the ledger at **full debit
loss** (`gross_pnl_usd = -debit × 100 × qty`) flagged `pending_review`.

## Entitlement gap (exactly what is missing)

A **consolidated OPRA/NBBO US option quote feed with sizes and exchange
timestamps**, plus **any historical option quote archive**. Everything we are
authorized for today is single-venue, current-only, or a trade/IV snapshot
without quotes:

* LSE `/v3/options/chain` — script-callable but **no bid/ask** (last_price,
  IV, greeks; `greeks_as_of`/`underlying_at` only) → `entitlement.quotes=false`,
  `delay_seconds=null` (unpublished).
* Robinhood MCP `get_option_quotes` — bid/ask/sizes/`updated_at` present, but
  single venue (`consolidated_nbbo=false`), current only (`historical=false`)
  and **agent-only** (`script_callable=false`).
* Cboe/OPRA consolidated — paid, HTTP 403, not entitled.

Until one of those is authorized, capture stays on deterministic offline
fixtures (Q = MISSING synchronized historical NBBO, collect forward).

## Deviation note (flagged for review)

Per this build's spec, **July 3 is a 13:00 early close when July 4 falls on a
Saturday** (the only such date in 2026–2033 is 2026-07-03). Recent NYSE
practice (2015, 2020, 2026) instead observes the holiday on that Friday and
stays shut. Reconcile before live activation.

Other conventions: ATM strikes reference the contemporaneous underlying
returned with each snapshot (probe → re-select → re-request), ties resolve to
the lower strike, distinct strikes are mandatory for the 99.5 %/98 % put
vertical, and corporate-action/multiplier verification is marked
`TODO_UNVERIFIED` (no source data).

Deviation note 2 (flagged for review): the **fixture** path
(`build_packages`) selects the #3 vertical with the frozen *nearest listed
strike* rule (ties lower), while the **Robinhood emit/ingest** path follows
this build's spec literally — *nearest listed strike ≤ 0.995·spot / ≤
0.98·spot* (a floor, where "ties lower" is vacuous).  The two paths
therefore can request different #3 *strikes* for the same spot; each path is
internally consistent (emit and ingest share `emit_packages`), and no
existing behaviour was changed.  The former expiry difference (DTE ≥ 1 vs
same-day) was **resolved by the 2026-12-20 audit correction**: both paths are
now strict 0DTE (expiry == session date) for #2 and #3.  Reconcile the
strike rule before live activation.

## Verified runs (2026-12-20)

```text
python tests.py           → 28/28 PASS  (see test_results.txt)
python collector.py --date 2026-12-17 --provider fixture --out dry_run
                          → see dry_run_output.txt

# Robinhood MCP file-ingest extension (same day)
python tests.py           → 37/37 PASS  (see test_results.txt, new section)
python collector.py --emit-contracts --date 2026-12-22 --window 094000
                          → JSON: SPXW 2026-12-22 7300 C/P (PM x100) +
                            SPY 2026-12-23 723/712 put vertical (DTE 1),
                            signal_state=unknown (fail-closed: parquet ends
                            2026-12-18, prior session 2026-12-21 not yet
                            completed)
python collector.py --provider robinhood --ingest fixtures/mcp_quotes_sample.json \
    --date 2026-12-17 --window 094000 --out dry_run_robinhood
                          → 4/4 quotes parsed, all STALE_QUOTE (fixture is
                            3 s old > 2 s rule), ledger empty, raw +
                            decisions written → see robinhood_ingest_dry.txt
```

## Verified runs (2026-12-20, audit corrections 2/3/4)

```text
python tests.py           → 56/56 PASS, 0 failed  (37 original + 13 new audit
                            regressions + 6 mcp_direct tests from a parallel
                            task in this folder) → test_results.txt (new dated
                            section appended; earlier sections kept)

# strict 0DTE: fixture dry run, both windows captured
python collector.py --date 2026-12-17 --provider fixture --out dry_run_verify
                          → exit 0; 4 contracts per window; SPY legs now
                            SPY 261217P00684000 / SPY 261217P00674000
                            (expiry == session date)

# robinhood fixture ingest (same validation pipeline, audit checklist on)
python collector.py --provider robinhood --ingest fixtures/mcp_quotes_sample.json \
    --date 2026-12-17 --window 094000 --out dry_run_verify_robinhood
                          → exit 0; 4/4 quotes parsed, all STALE_QUOTE
                            (3 s fixture), decisions rejected/STALE_QUOTE,
                            ledger empty → dry_run_verify_robinhood/

# emit-contracts: dry (daily-close fallback, labeled synthetic)
python collector.py --emit-contracts --date 2026-12-22 --window 094000
                          → SPXW 2026-12-22 7300 C/P + SPY 2026-12-22
                            723/712 put vertical (DTE 0 — was 2026-12-23,
                            DTE 1); reference.mode=dry_daily_close_synthetic

# emit-contracts: real mode without reference files → refuses, no output
python collector.py --emit-contracts --date 2026-12-22 --window 094000 \
    --allow-real-root
                          → exit 1, REFERENCE_UNAVAILABLE, 0 bytes on stdout
```
