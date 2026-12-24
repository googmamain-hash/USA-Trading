# LOCAL AI COLLECTOR AUDIT — 20 December 2026

Scope: external (Codex) audit of `docs/LOCAL_AI_EXECUTION_REPORT.md` and
`backtests/local_ai_20261220/collector/`. This document records root causes, changes,
regression tests, counts, limitations, and the first real-session capture when available.
No orders. No live-strategy changes. No subscriptions. No frozen-parameter changes.
Synthetic observations are never stored as real data.

---

## 1. Discrepancy: MT5 session alignment (audit item 1) — CORRECTED

**Claim under audit:** "2,191 common GOLD/US500 sessions have 100% identical first and last
M1 timestamps."

**Independent recount from the original M1 parquets:** Codex = **40 / 2,191 (1.83%)**.

**Recalculation (both conventions, from `data/mt5/GOLD_i_m1.parquet` + `US500Cash_m1.parquet`):**

| session key | common sessions | both boundaries identical |
|---|---:|---:|
| UTC-normalized date (research.py's convention) | 2,191 | **40 (1.83%)** — matches Codex |
| America/New_York-normalized date | 2,633 | 2,088 (79.30%) |

**Root cause of our wrong claim:** the verification snippet grouped by the *normalized date*
and then aggregated **that same column** — `series.groupby(series.normalize()).agg(['min','max'])`
— so `min == max == date` for every group and every comparison was trivially true. The error was
in the audit snippet, **not** in `research.py`, which groups *raw* timestamps by a normalized key
(`m.groupby(m.dt.normalize()).agg(['min','max'])`) and is correct. `research.py` was **not modified**
(the frozen strategy is unchanged).

**Consequence:** the strict `aligned` mask — the reason `macro_matched` sees only 6 signal days —
really is this 1.83% boundary match. Our earlier statement "alignment is not the #5 failure" is
**retracted**; alignment starves the matched arm. (#5's verdict is unchanged: the daily proxy is
negative in both halves, so it stays killed.)

**Files corrected:** `docs/LOCAL_AI_EXECUTION_REPORT.md` (§3 table row), `docs/dna/12_local_ai_20261220.md`
(#5 limitations paragraph).

---

## 2. Strict 0DTE enforcement (audit item 2) — IMPLEMENTED

- Both strategies #2 (SPXW same-day ATM C+P) and #3 (SPY 99.5/98% put vertical) now require
  **contract expiry == intended trading session date**. The old "nearest SPY expiry with DTE ≥ 1"
  rule (which produced `SPY 261223` for a 2026-12-22 session) is retired.
- Ingest validates every contract; wrong expiry → **`EXPIRY_MISMATCH`** for that arm only.
  No substitution, ever. If a same-day expiry is unavailable the arm emits a `selection_errors`
  entry and no contracts.
- Verified live: `--emit-contracts --date 2026-12-22` now returns expiries
  `[('SPXW','2026-12-22'), ('SPY','2026-12-22')]`.

## 3. Live underlying reference (audit item 3) — IMPLEMENTED

- New `--spot-json` ({"SPX":{"value","ts_utc"},"SPY":{...}}) and `--strikes-json`
  ({"SPXW":[...],"SPY":[...]}) apply to `--emit-contracts` and `--ingest`.
- **Real mode** (`--allow-real-root`) **requires both**; daily-close fallback is refused:
  `REFERENCE_UNAVAILABLE` (missing/stale-source/no-timestamp) and `LISTED_STRIKES_REQUIRED`.
- Reference age > 30 s (or >2 s future-dated, allowing provider-clock lead) → `REFERENCE_STALE`, exit non-zero, **no contracts emitted**.
- Strike selection resolves only against the provided listed strikes: nearest, ties lower
  (SPXW ATM = nearest $5 strike to live SPX; SPY legs = floor of 0.995×spot / 0.98×spot, distinct).
- Dry mode may still use calendar-derived strikes, explicitly labeled dry-only.
- Exit legs must quote **exactly the entry contract ids** (`EXIT_CONTRACT_MISMATCH` otherwise).

## 4. Timestamp and execution validation (audit item 4) — IMPLEMENTED

One validation checklist in the ingest path, one reject code per rule:

| check | code |
|---|---|
| intended trading session date | `SESSION_MISMATCH` |
| exchange timestamp + receipt timestamp present, parseable, receipt ≥ updated_at | `TIMESTAMP_FABRICATED` |
| quote age ≤ 2 s | `STALE_QUOTE` |
| receipt within ±30 s of the scheduled window | `WINDOW_MISSED` |
| synchronized legs / leg present | `LEGS_UNSYNCHRONIZED` / `MISSING_LEG` |
| contract multiplier == 100 | `MULTIPLIER_MISMATCH` |
| option right (C/P) == expected | `TYPE_MISMATCH` |
| expiry == session date | `EXPIRY_MISMATCH` |
| bid < ask, sizes cover legs, debit < finite payoff cap | `CROSSED_MARKET` / `SIZE_INSUFFICIENT` / `DEBIT_CAP_EXCEEDED` |
| exit uses the original entry contracts | `EXIT_CONTRACT_MISMATCH` |
| missing/invalid exit | ledger at **FULL DEBIT LOSS** `pending_review` (frozen rule) |

No timestamp is ever reconstructed: every timestamp is read verbatim from the source file.

---

## 5. Scheduler verification and the 30-second window (audit item 5)

**Jobs verified (no duplicates created):**

| job id | name | schedule | tz | next fire |
|---|---|---|---|---|
| `59c8727ab6b5` | USA SPXW/SPY quote capture 0940 ET | `40 9 * * 1-5` | America/New_York | 2026-12-21 09:40 ET |
| `dfd89e5c18b8` | USA SPXW/SPY quote capture 1550 ET | `50 15 * * 1-5` | America/New_York | 2026-12-21 15:50 ET |

Full job list scanned: 495 jobs, 18 named `USA *`, **zero duplicate names**, exactly 2 jobs touch
the collector, none paused unexpectedly.

**Timing trial result (manual run of the 0940 job):** FAILED before executing —
`HTTP 400: insufficient credits` on the cron's model
(`nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free`, OpenRouter, confirmed via `hermes model`),
0 API calls, 6.4 s. **All agent-mode crons are blocked until the model/credits issue is resolved**
(user decision: top up, switch `hermes model`, or explicitly pin a funded model). Script-only jobs
(paper logs, data pulls, health check) are unaffected.

**Measured component timings (this machine):** python startup 0.17 s · `--emit-contracts` 1.98 s ·
fixture ingest 1.95 s · full test suite 3.43 s.

**Agent-mode feasibility:** the agent path needs fresh-session boot + 7 sequential LLM/MCP steps
(spot ×2, emit, instruments ×4, quotes, saves, ingest) ≈ 20–50 s estimated → **±30 s not reliably
achievable in agent mode**.

**Deterministic alternative built and proven:** `collector/mcp_direct.py` speaks MCP JSON-RPC
directly to the authorized remote HTTPS endpoint
(`config.yaml → mcp_servers.robinhood-trading`, `https://agent.robinhood.com/mcp/trading`,
OAuth token from `mcp-tokens/robinhood-trading.json`, never printed):

- live `--smoke` → `{"n_chains": 2, "ok": true, "symbols": ["SPX","SPXW"]}` in **1.83 s**
- full resolve + quotes chain → **5.54 s** (resolve 4.29 s incl. 4 instrument calls, quotes 1.25 s)
- integration: files ingest cleanly through `collector.py --ingest` (quoted=4, STALE on Saturday)
- read allowlist enforced; secret-never-printed test included

→ A deterministic capture inside ±30 s is achievable; the plan is to **update** (not duplicate)
the two existing jobs to run the one-command wrapper once its build completes.

**RESOLVED (same day):** both jobs were **updated in place** (ids unchanged, no duplicates) to
`no_agent` script mode, which also sidesteps the model-credits blocker entirely:

| job id | script (under `hermes/scripts/`) | schedule |
|---|---|---|
| `59c8727ab6b5` | `capture_session_0940.py` → `capture_session.py --window 094000` | `40 9 * * 1-5` America/New_York |
| `dfd89e5c18b8` | `capture_session_1550.py` → `capture_session.py --window 155000` | `50 15 * * 1-5` America/New_York |

`capture_session.py` runs the whole deterministic chain with no LLM: probe emit → listed strikes
(paged `get_option_instruments`) → live spot (`get_index_quotes` SPX + `get_equity_quotes` SPY
midpoint, provider timestamps only) → emit with `--spot-json`/`--strikes-json` → resolve → quotes →
ingest (`--allow-real-root` only when the target IS `data/local_ai_quotes`). Holiday/weekend prints
nothing and exits 0 (empty stdout → no delivery); a stale spot on a real root is **refused**
(`REFERENCE_STALE`), never silently replaced — only dry roots may fall back to the daily close,
with an explicit stderr note.

**Measured live (Saturday dry run, from the scripts dir):** total **25.96 s**, receipt **24.1 s**
after start → inside the ±30 s window when fired at :00 (margin ≈ 6 s; the strikes listing at
12.6 s is the dominant phase). Weekend evidence shown, never hidden: spot carries provider
timestamps (SPX `updated_at` 2026-12-18T17:55:04-05:00), all 4 raw records `STALE_QUOTE`
(age ≈136,880 s), decisions `SESSION_MISMATCH` (checklist rule 1 fires first on a weekend receipt),
signals `unknown`. `data/local_ai_quotes/` verified still empty — no backfill.

---

## 6. Files changed (this audit round)

| file | change |
|---|---|
| `docs/LOCAL_AI_EXECUTION_REPORT.md` | §3 MT5 row corrected (100% → 40/2,191 = 1.83%, retraction) |
| `docs/dna/12_local_ai_20261220.md` | #5 limitations paragraph corrected |
| `collector/collector.py` | strict 0DTE, `--spot-json`/`--strikes-json`, real-mode requirements, validation checklist + codes |
| `collector/mcp_direct.py` | new: direct JSON-RPC client, 3→5 tool allowlist, `--smoke/--resolve/--quotes` (+ `--spot`/`--strikes` in final build) |
| `collector/tests.py` | audit regression tests (see §7) |
| `collector/fixtures/mcp_quotes_sample.map.json` | keys updated to same-day 0DTE contracts |
| `collector/README.md`, `test_results.txt` | documented, dated sections appended |
| `collector/capture_session.py` | new: one-command deterministic wrapper (final build) |
| `backtests/local_ai_20261220/*` (rerun, verify_signals, smoke, timing_trial) | reproduction + verification artifacts |

## 7. Regression tests and counts

- baseline after initial build: **28/28**
- after Robinhood ingest path: **37/37**
- after audit corrections 2/3/4: **56/56 PASS, 0 failed** (independently re-run: `SUMMARY: 56/56 passed`)
  - 13 new audit tests: strict 0DTE both arms, `EXPIRY_MISMATCH` both arms, live-spot selection,
    `REFERENCE_STALE`, `REFERENCE_UNAVAILABLE`, real-mode requires spot+strikes, `SESSION_MISMATCH`,
    `TIMESTAMP_FABRICATED`, `LEGS_UNSYNCHRONIZED`, `MULTIPLIER_MISMATCH`, `TYPE_MISMATCH`,
    validation-checklist codes, exit-uses-entry-contracts
  - 6 `mcp_direct` tests: allowlist refusal, secret-never-printed, exit-2 config/auth errors,
    JSON-RPC shapes, file schemas vs ingest, exit-code mapping
  - 2 existing tests modified **only** to retire the DTE≥1 rule (`test_emit_contracts_both_arms`
    assertion → `dte == 0`; `RHO_UUIDS` fixture-map keys 261218 → 261217)
- final wrapper build (spot/strikes subcommands + `capture_session.py` + window launchers):
  **62/62 PASS, 0 failed** — independently re-run from this session. 6 new tests: spot uses
  provider timestamps (never the local clock, exit 4 on a bad leg), strikes schema + cursor
  paging + exit 4 on empty chain, allowlist is **exactly 5** read tools (6th refused before I/O),
  wrapper holiday prints nothing + exits 0, `--allow-real-root` only for the real root, fresh
  `--run-id` when a write-once raw file already exists.
  One existing test updated (`test_mcp_direct_allowlist_refuses_non_read_tools` asserted the old
  3-tool tuple; now asserts the mandated 5-tool tuple) — all other prior tests untouched.
  Launchers verified from `hermes/scripts/`: Sunday default → silent exit 0; session date in dry
  mode → full 3-line capture output; `capture_session.py` import order fixed so it resolves the
  collector package when invoked outside its own directory.

## 8. Remaining limitations

1. **Quotes are single-venue (Robinhood), current-only** — consolidated NBBO + historical archive
   remain unentitled (unchanged).
2. **Agent-mode capture is blocked** by the model-credits failure (`nemotron…:free`, HTTP 400) —
   **resolved for the two capture jobs** (now `no_agent` script mode, no LLM involved). The
   credit issue still affects the *other* agent crons (pre-close signal, VRP RT advisory, quiet
   book if agent-run) until the user tops up / switches `hermes model` / pins a funded model.
   Capture-window margin is ≈6 s (receipt 24.1 s of ±30 s); the strikes listing (12.6 s) is the
   phase to cache if margin ever becomes a problem.
3. **OAuth token `expires_at` 2026-12-23T22:00:14Z** — if `mcp_direct` does not refresh, captures
   fail with exit 2 after that date until the Hermes MCP client refreshes the token file (running
   any agent MCP call refreshes it). Must be verified before 2026-12-24.
4. Scored dates remain **2027–29 / 2030–32**; captures started now are forward QA only and are
   never backfilled as observed (receipt_utc recorded on every capture; Saturday trials were
   rejected `STALE_QUOTE`, never stored as real observations).
5. July 3 early-close convention flagged earlier still needs reconciliation before activation.

## 9. First successful real-session capture

_Pending — first trading session is Monday 2026-12-21. This section will be filled with the
verbatim capture summary (window, contracts quoted, reject reasons or decisions, receipt offsets,
and file paths) after the 09:40 ET and 15:50 ET runs._
