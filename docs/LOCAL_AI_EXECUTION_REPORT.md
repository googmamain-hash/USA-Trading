# LOCAL AI EXECUTION REPORT — 20 December 2026

Assignment: `C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\docs\HERMES_START_HERE.md`
Scope: research and paper simulation only. No orders, no account changes, no subscriptions,
no outbound alerts, no changes to running strategies, no persistent scheduling, no secrets printed.

---

## 1. Files preserved and copied (no overwrites)

| item | destination | note |
|---|---|---|
| `LOCAL_AI_PROPOSALS.md` | `docs/LOCAL_AI_PROPOSALS.md` | was **absent** in the repo → copied; no conflict, bundled frozen version used for this run |
| bundle copy | `backtests/local_ai_20261220/LOCAL_AI_PROPOSALS.bundle.md` | kept alongside run artifacts |
| `research.py`, `results.txt`, `stock.csv`, `macro_proxy.csv`, `macro_matched.csv` | `backtests/local_ai_20261220/` (CSVs also in `bundle/`) | fresh run directory, prior results untouched |
| new verification artifacts | `backtests/local_ai_20261220/verify_signals.py`, `verify_signals.txt`, `rerun.txt`, `results_bundle_utf8.txt` | this run's outputs |

## 2. Independent reproduction of Codex's backtests — EXACT

```
& 'C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe' .\research.py > rerun.txt
```

- `rerun.txt` vs bundled `results.txt` (UTF-16 decoded): **0 diff lines — identical**.
- Regenerated `stock.csv`, `macro_proxy.csv`, `macro_matched.csv` vs bundled: **byte-identical** (3/3).

All headline numbers confirmed: #1 pooled −2.69 bp t −1.03 (lift −2.18 t −0.98); #5 daily proxy
pooled −11.31 bp t −2.49; #5 matched = 3+3 signal days; #4 earnings audit = 0/65 and 0/115
common 15:40 C&P strikes.

## 3. Data verification (vintages, duplicates, joins, adjustments, dividends, constituents, borrow)

| dataset | result |
|---|---|
| `sp500_daily` | 4,393,652 rows / 503 symbols / 1962-01-02 → 2026-12-18; 0 duplicate (symbol,date); 0 nulls. Close is **split-adjusted** (NVDA 10:1 2024-06-10 continuous) but **NOT dividend-adjusted** |
| `underlying_daily_long` | 11 symbols; SPY 3,006 sessions (first-20 warmup ends 2015-01-30); 0 duplicates |
| VIX ↔ VIX3M join | 3,761/3,761 dates, 0 nulls |
| `earnings_sp500` | 43,540 rows; **98 duplicate rows**; 246 null estimates; 847 null surprises; 501 future releases |
| option tapes | SPY 45,602 rows/54 dates, SPXW-0DTE 17,928/20, SPXW-condor 23,652/45 — **OHLC only, no bid/ask**; SPXW ranges overlap |
| `finra_shortvol` | 118,414 rows, 0 duplicates, no null ratios |
| MT5 macro legs | **CORRECTED after external audit (2026-12-20):** research.py's convention (UTC-normalized session dates over raw M1 timestamps) matches only **40 / 2,191 common sessions (1.83%)** on both first and last M1 bars — Codex's independent count confirmed. ET-normalized dates → 2,088 / 2,633 (79.3%). Root cause of the earlier "100%" claim: my verification snippet grouped by the normalized date and then aggregated that same column, so min==max==date trivially; `research.py` itself is correct. Consequence: the strict `aligned` mask is what starves `macro_matched` (6 signal days) — the earlier "alignment is not the #5 failure" statement is **retracted**. |
| **MISSING** | historical S&P membership/constituents, delistings, borrow availability, dividend schedule → all confirmation gates for #1/#5 short legs remain unverified (documented, not assumed) |

## 4. Failed strategies recorded

Full evidence and limitations: **`docs/dna/12_local_ai_20261220.md`**.

- **#1 volume-shock reversal — FAILS**: pooled −2.69 bp (t −1.03), lift −2.18 (t −0.98), sign flips
  between halves (H1 +0.48 / H2 −5.59). Not optimized, not inverted.
- **#5 gold-vs-equity rotation — FAILS**: daily proxy −11.31 bp (t −2.49) with negative lift in both
  halves; session-matched arm has only 6 signal days. Not optimized.
- **#4 pre-announcement insurance — UNTESTABLE**: 0/65 event and 0/115 control days have any
  identical-strike C&P bar at both required 15:40 stamps → blocked on quotes, not refuted.

## 5. Priority options research (correlation convexity, VIX/VIX3M inversion, pre-earnings, delta-hedged)

All four recomputed independently (`backtests/local_ai_20261220/verify_signals.py` → `verify_signals.txt`):

| proposal | independent verification | status |
|---|---|---|
| **#2 correlation shock convexity** | census 259/366 high-corr days (H1/H2), 96/123 low; move-size table reproduced **exactly** (80.71/88.03 bp vs 51.58/60.65 baseline; P(\|move\|≥100bp) 27.8/33.1% vs 13.0/17.4%); short leg loses money (t −1.03) | blocked on quotes; **new incremental test**: within each prior VIX band the high-corr state adds only ~5–12 bp (VIX<15: 23.6 vs 30.0 baseline) → the move-size story is largely VIX in disguise → do not spend on quote capture for #2 yet |
| **#3 VIX/VIX3M inversion** | 154/76 inverted days; abs move 123.65/133.39 bp (2.4× baseline); P(≥100bp) 45.5/51.3% vs 13.0/17.4%; unconditional short t −0.98 | blocked on quotes (needs same-day SPY 99.5/98 put vertical); underpowered by construction (230 obs, F ≈ 115) |
| **#4 pre-earnings premium** | 0/65 + 0/115 required bars (above); manifest 180 ok/185, DTE 1:52 / 2:76 / 3:52 | blocked on quotes + as-known schedule |
| **#6 delta-hedged stock options** | census **894 name-days** (H1 380 / H2 514) of 3,821 eligible, ~75/year; low-tail control 551/418 | blocked on quotes + greeks model; census consistent with the proposal's 150–450 forward estimate |

No proposal passed any gate. No parameters were changed. No VRP grid was re-run.

## 6. Data-provider inspection for synchronized option bid/ask (read-only, no credentials exposed)

| provider | bid/ask + sizes | quote timestamp | consolidated (NBBO) | historical | callable from a script |
|---|---|---|---|---|---|
| Robinhood MCP `get_option_quotes` | yes (bid/ask/size, OI, IV, greeks) | yes (`updated_at`, UTC) | **no** (single venue) | **no** (current only) | **no** (MCP/agent only) |
| LSE `/v3/options/chain` | **no** (last_price, IV, greeks only) | partial (`greeks_as_of`, `underlying_at`) | no | IV/greeks snapshots | yes |
| LSE `/v3/export data=quotes` | advertised in docs; **HTTP 400** for every parameter shape tried (symbol/pair_id/underlying × quotes/candles/book/trades) | — | unknown | unknown | unverified |
| yfinance option chain | bid/ask | **no** | no | no | yes |
| Cboe/OPRA consolidated | — | — | **yes** | paid | **HTTP 403 — not entitled** |

**Exactly which entitlement is missing:** a consolidated (OPRA/NBBO) US option quote feed with
sizes and exchange timestamps, plus any *historical* option quote archive. Everything we are
authorized for is either single-venue, current-only, or trade/IV snapshots without quotes.

Per the assignment: because no authorized source provides timestamped consolidated quotes, the
build stopped at a **provider interface with deterministic offline fixtures** — no live activation.

## 7. Read-only collector build (fixtures + tests, scheduling DISABLED)

Built under `backtests/local_ai_20261220/collector/` — no existing files in
`jobs/`, `data/*.py` or `backtests/*.py` were modified; `data/local_ai_quotes/`
was never created (guard-tested).

- **Files:** `calendar.py` (US sessions 2026–2033, zoneinfo DST, NYSE
  holidays + easter Good Friday, 13:00 ET half-day flags, ET↔UTC),
  `signals.py` (frozen #2/#3 from prior completed closes, `unknown` on
  missing/stale input, raw inputs + as-of + eligibility kept),
  `providers.py` (`FixtureProvider` deterministic byte-identical replays,
  `LseChainProvider` read-only with `--live` default OFF and
  `entitlement.quotes=false`, `RobinhoodProvider` MCP-only stub),
  `collector.py` (windows 09:40/15:50 ET ±30 s, validation age ≤2 s /
  uncrossed / size / ≤30 s first snapshot / debit-only / payoff cap,
  immutable raw + derived decisions + disconnect log + exit ledger at full
  debit loss `pending_review`, #4 earnings module with `TODO_UNVERIFIED`
  corporate-action/multiplier checks), `tests.py`, `README.md`,
  `schedule.example.cmd` (example only, **never executed**),
  `fixtures/session_2026-12-17.json` + `fixtures/golden_2026-12-17_094000.json`.
- **Test battery:** `python tests.py` → **28/28 PASS, 0 failed**
  (`collector/test_results.txt`), network-free, fixture provider only:
  DST spring-forward/fall-back, holiday skip, half-day flag, stale quote,
  missing leg, duplicate packet dedupe, restart-after-entry no double-enter,
  strike tie → lower + distinct vertical strikes, fees ($0.64 RT + half
  spread each way + $0.01/share each way), no lookahead (incl. frozen
  parquet: reference session 2026-12-16 for 2026-12-17), split boundary /
  exact-contract retention, missing exit → full-debit-loss ledger, crossed /
  cap / credit / size rejects, disconnect logging without gap fill,
  byte-identical fixture replay vs golden, entitlement records, #4 earnings
  module, real-storage-root guard.
- **Dry run:** `python collector.py --date 2026-12-17 --provider fixture
  --out dry_run` → `collector/dry_run_output.txt`. Signals failed closed as
  designed (#2 `unknown`: 7 of 10 Ten names missing on 2026-12-16; #3
  NEUTRAL, VIX 23.77 / VIX3M 24.51 = 0.9698, as-of 2026-12-16); both windows
  captured 4/4 contracts within 30 s, 0 rejects; decisions recorded
  `SIGNAL_UNKNOWN` / `SIGNAL_NEUTRAL` (no entry, nothing fabricated);
  ledger empty; #4 planned the MU 2026-12-17 E-day capture
  (`schedule=TODO_UNVERIFIED`, no offline expiry source) plus the non-event
  control capture; 0 disconnects; outputs under `collector/dry_run/` only.
- **Start/stop commands:** start (offline dry run, no daemon — exits after
  the windows):
  `cd "C:\USA Trading\backtests\local_ai_20261220\collector" && "C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe" collector.py --date <YYYY-MM-DD> --provider fixture --out dry_run`;
  tests: same interpreter, `tests.py`. Stop: nothing runs persistently — the
  process exits on its own; if a schedule were ever registered, remove with
  `schtasks /Delete /TN "local_ai_quotes_0940" /F` (and `..._1550`).
- **Deviation flagged for review:** per build spec, July 3 is a 13:00 early
  close when July 4 falls on a Saturday (only 2026-07-03 in range); recent
  NYSE practice instead closes that Friday — reconcile before activation.
- Windows schedule definition: written to `schedule.example.cmd` — **NOT executed; persistent scheduling left disabled pending user approval.**

### 7b. Independent verification + stale-input fixes (parent, 2026-12-20)

- **Re-ran the test battery outside the build:** `python tests.py` → **28/28 PASS** again;
  `schtasks /Query` contains **no** local_ai task (scheduling genuinely not created);
  `data/local_ai_quotes/` was never created (guard held).
- **Fail-closed proved correct on real data:** the first dry run reported `#2 unknown` because
  7 of 10 Ten names genuinely ended **2026-12-15** in `underlying_daily_long`, and later `#3 unknown`
  because VIX/VIX3M genuinely ended **2026-12-16**. Fixed by appending the missing sessions through
  **2026-12-18** (yfinance) after exact splice checks — 2026-12-15 closes identical to the cent for
  all 11 names; SPX/VIX/VIX3M identical to 4 dp — backups kept as `data/*.backup_20261220.parquet`
  (panel 33,099 rows; `spx_vix_daily` 3,763; `vix3m_daily` 3,763, all now through 2026-12-18).
- **Dry run after the refresh** (`--date 2026-12-18 --provider fixture --out dry_run3`):
  signal #2 = **NEUTRAL** mean 0.5479 (45 pairs, window 2026-11-18 → 12-17, as-of 12-17);
  signal #3 = **NEUTRAL** 20.38 / 22.01 = 0.9259 (as-of 12-17); both reference spots as-of 12-18;
  09:40 and 15:50 windows each captured 4/4 contracts within 30 s, 0 rejects;
  decisions `SIGNAL_NEUTRAL` → **no entry** (fail-closed on non-extreme states), ledger empty.

### 7c. Robinhood MCP capture activated (user-approved, 2026-12-20)

- **Ingest path added** (`--emit-contracts`, `--provider robinhood --ingest <file>`): suite now
  **37/37 PASS** (9 new tests: string-price parse, STALE_QUOTE/CROSSED_MARKET/MISSING_LEG rejects,
  delay_seconds, emit-contracts both arms with ties-lower ATM + floor vertical, byte-identical
  replay, entry/exit through the ledger, missing exit = full debit loss).
- **Real-data end-to-end proof:** resolved the 4 contracts for 2026-12-22 via
  `get_option_instruments` (SPXW 12/22 C/P 7300 tradable ×100 PM-settled; SPY 12/23 P723/P712),
  pulled **real quotes** via `get_option_quotes` (bid/ask/sizes/OI/IV/`updated_at`), saved verbatim,
  ingested → **4/4 quoted, 4/4 rejected STALE_QUOTE (age 129,795 s)** — correct: market closed,
  no fabrication. Smoke artifacts kept under `collector/smoke/` (never in real storage).
- **Two capture jobs scheduled** (agent-mode, `timezone America/New_York`, `deliver local`,
  workdir `C:\USA Trading`, MCP tools available, no `enabled_toolsets` restriction):
  `59c8727ab6b5` = **09:40 ET Mon–Fri** (entry) and `dfd89e5c18b8` = **15:50 ET Mon–Fri** (exit);
  first fires **2026-12-21** (both). Flow per fire: emit-contracts → resolve instruments →
  one `get_option_quotes` inside ±30 s → save verbatim + `receipt_utc` map → ingest with
  `--allow-real-root` into `data/local_ai_quotes/<date>/` (real observations only; the fixture
  guard still refuses synthetic files there). Output limited to 3 lines; holidays exit silent.
- Still **single-venue, current-only** capture (entitlement gap for consolidated NBBO unchanged);
  scored F dates remain 2027–29 / 2030–32 and nothing is backfilled as observed.

## 8. Blockers and next step

1. **Quotes (Q)** are the single blocker for #2/#3/#4/#6 → options: approve a paid consolidated
   quote source (Cboe DataShop / Polygon options / ORATS), or accept forward-only paper capture
   through the Robinhood MCP (agent-side, single venue, no history) at 09:40/15:50 windows.
2. Forward QA can start the moment a quote source is authorized: scored dates remain 2027–29 /
   2030–32; nothing may be backfilled as observed live.
3. Data fixes: **DONE this run** — daily panel and VIX/VIX3M panels refreshed through 2026-12-18
   (splice-verified, backups kept); still outstanding: dedupe `earnings_sp500` (98 rows), dividend
   adjustment for #1-class tests, historical constituents/delistings/borrow for short legs.

**No strategy in this batch is promoted.** Promotion still requires ≥300 completed packages,
positive net and lift in both halves, pooled t ≥ 2 on both, Holm adjustment across ten arms,
and portfolio-overlap review.
