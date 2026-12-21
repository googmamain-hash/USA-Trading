# LOCAL AI PHASE 2 REPORT — 20 December 2026

Source: `C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\study\` (`RESEARCH_UPDATE.md`,
`study.py`, `freeze.md`, `log.txt`, 4 CSVs). Project root `C:\USA Trading`.
Constraints honored: no optimization, no subscriptions purchased, no orders, no running-strategy
changes, no new schedules activated without approval, no frozen parameter changed, no synthetic
observation stored as real data.

---

## 1. Preserve and reproduce — EXACT

- Bundle copied to **`backtests/local_ai_phase2_20261220/`** (fresh directory; pre-run ledgers
  preserved in `original_ledgers/`; originals untouched).
- Run from inside that directory with the Hermes interpreter:
  `python .\study.py > rerun_stdout.txt` → **exit 0, 9.0 s**.
- `rerun_stdout.txt` vs bundled `log.txt`: **IDENTICAL — 60 lines, 0 differing lines**
  (container encoding differs: log.txt UTF-16-LE, rerun UTF-8).
- `study.py` produced exactly 4 files — `ETF.csv`, `matched.csv`, `past.csv`, `paths.csv` —
  each **byte-identical** to the bundled originals.
- Independent recomputation (separate implementation from `freeze.md` + proposal definitions):
  written to **`backtests/local_ai_phase2_20261220/VERIFY.md`**.

## 2. #7 Long QQQ / short SPY — **RECORDED AS FAILED**

All **25 headline values MATCHED** the independent recomputation: 261/296/557 trades;
net +0.66 / −0.70 / **−0.064 bp** (t 0.47 / −0.57 / **−0.07**); lift vs unconditional
2.24/1.03/**1.59** (lift t 1.75/0.95/**1.91**); mean prior beta 0.125/0.154/**0.141**;
max DD $332/$479/$510; pooled win 50.6%; missing paired sessions 9 & 16 Mar 2020 (excluded,
no fill substitution).

**Failure reasons:** gross edge 1.94 bp < 2 bp cost; H2 negative; lift vs SPY-down days t 0.45;
lift t 1.91 < 2; positive beta means the "hedge" hedges little. **No retuning** (per source).
Recorded in `docs/dna/13_local_ai_phase2.md` + `docs/IDEAS.md` dead list.

## 3. #6 Next-day stock volatility — **RECORDED AS A VOLATILITY PREDICTOR, OPTION PROFITABILITY EXPLICITLY UNVALIDATED**

Independent recomputation **MATCHED every published value**: all-usable non-earnings
9,215/152.47 and 14,009/166.37 bp; any-shock 1,209/202.03 and 1,466/206.68; ≤1%
316/165.12 and 325/181.82; ≥4% **244/290.92 and 378/264.97**; matched controls 212.17/225.21
(lifts 78.76/39.75, t 7.47/6.12); **strict within-10% prior-RV match 202/335, lift 21.29/21.34,
pooled 21.32 bp, t 3.88**; strict priors 270.10 vs 268.07 bp; next RV 258.08 vs 236.76;
all-inclusive 327/510 high events at 272.25/251.02 bp; count chain 622 observations / 510 dates.

**Definition ambiguity found (documented, not silently resolved):** `study.py`'s earnings window
opens **one session earlier** than the literal frozen wording ("from prior session close through
execution 15:40 inclusive"). Under `study.py`'s window every published number reproduces exactly;
under the literal window the same code yields 9,371/14,245 usable rows and 827 signal rows
(392 of 24,015 panel rows differ; 205 of 837 signal rows). Both routes converge at **622 on 510
dates** after exclusions. Two minor reconciliation components: 840 vs 839 eligible split-safe
rows and 3 vs 2 incomplete paths (the GOOGL row is both earnings-flagged and incomplete; `study.py`
prints 2 because it counts `~earnings & ~complete`). Full tables in `VERIFY.md`.

**Verdict:** a genuine, both-halves, matched **volatility predictor** (shock → next-day RV,
surviving a strict prior-RV match at ~t 3.9). **It is NOT evidence of option profitability:**
no option repricing, hedge cash flow or fee has been measured; the constant-IV dollar figures are
a model stress test only (split-adjusted scale, fixed costs, fractional strikes, flat IV).
**Label: volatility predictor only** until fresh price evidence exists. Scored dates 2027–29 /
2030–32 and original gates unchanged. Recorded in `docs/dna/13_local_ai_phase2.md` + `docs/IDEAS.md`.

## 4. Previous collector audit corrections — COMPLETE

Full detail in `docs/LOCAL_AI_COLLECTOR_AUDIT.md`. Summary:

- MT5 alignment claim corrected (40/2,191 = 1.83%, root cause = my snippet aggregated the group
  key; `research.py` untouched; "alignment is not the problem" retracted).
- Strict 0DTE both arms (`EXPIRY_MISMATCH`), live `--spot-json`/`--strikes-json` with
  `REFERENCE_STALE`/`REFERENCE_UNAVAILABLE`/`LISTED_STRIKES_REQUIRED` (no daily-close fallback in
  real mode), full timestamp/execution validation checklist with per-rule reject codes,
  exit-uses-entry-contracts.
- **Suite 62/62 PASS** (re-run independently).
- Scheduler: exactly 2 capture jobs, no duplicates; agent-mode timing infeasible (fresh boot +
  7 LLM/MCP steps ≈ 20–50 s) and the cron model is credit-blocked (HTTP 400) → both jobs
  **updated in place** to `no_agent` script mode (`capture_session_0940.py` / `capture_session_1550.py`,
  same ET schedules). Deterministic chain measured live: **25.96 s total, receipt 24.1 s**
  (inside ±30 s). Weekend run showed stale evidence honestly; `data/local_ai_quotes/` still empty.

## 5. Historical stock option prices + real-time collection for #6 (investigated, read-only)

| required input (brief §3) | historical | live | source / proof |
|---|---|---|---|
| 7–14 calendar DTE listed ATM **stock** straddles | **YES** | YES | LSE `/v3/pairs?market=us_options&underlying=X&expiry=Y` enumerates **expired** contracts (verified AAPL 2025-01-17 incl. strikes); exact OSI `symbol=` lookup works; Robinhood MCP chains (AAPL chain = 3,356 contracts) |
| 1-minute option prices | **YES** | n/a | LSE `/v3/export` `data=candles` → parquet `time,open,high,low,close,volume,trades` — **the `format` parameter was the cause of every prior 400**; 120-month history, 60 calls/min |
| timestamped underlying | **YES** | YES | LSE stock candles (`time`); RH `get_equity_quotes` midpoint + `updated_at` |
| **synchronized option NBBO + sizes + spread** | **NO — MISSING** | PARTIAL | `data=quotes/trades/tick/book/orders` → 400 for us_options (only candles exist). Live = Robinhood MCP bid/ask/sizes/`updated_at`, batch-synchronized, **single-venue, current-only** |
| entry / 30-min checkpoints / exit | YES (candle closes on the :40 grid) | needs 13 captures/session → **new schedules, approval required** | — |
| announcement schedule as known | PARTIAL (proxy) | same | `earnings_dates` (already flagged a proxy by source) |
| unadjusted spot | **YES** | raw live | LSE `adjusted=false` → NVDA 2024-06-07 = **1207.80 raw** vs 120.78 adjusted |

**Can our free providers supply the required observations?** For a *historical* #6 repricing study:
everything except **historical NBBO/sizes/spread** — that input does not exist in any free provider
we are entitled to, so spread must be assumed and flagged, never measured. For *forward* collection:
yes, through the authorized Robinhood MCP only (single venue), using the existing deterministic
collector — extended to stock straddles (new build) and with the 30-minute checkpoint cadence
awaiting your approval (no schedule created).

## 6. Read-only collection + offline testing infrastructure built

- `collector/mcp_direct.py` — direct MCP JSON-RPC to the authorized HTTPS endpoint; 5-tool read
  allowlist; `--smoke/--resolve/--quotes/--spot/--strikes`; secrets never printed; phase timings.
- `collector/capture_session.py` + `capture_session_0940/1550.py` launchers — one-command
  deterministic capture (holiday-silent, real-root-aware, idempotent write-once, fresh run-ids).
- `collector/tests.py` — **62/62 offline tests** (no network): DST/holidays/half-days, stale /
  crossed / missing-leg / fabricated-timestamp / window / multiplier / type / expiry / session
  rejects, 0DTE, live-spot refusal rules, allowlist, secret-leak, byte-identical replay,
  full-debit-loss missing exits, wrapper paths.
- Fixture vs real storage separated; fixture guard refuses synthetic files in
  `data/local_ai_quotes/` (verified empty after every run).

## 7. Data coverage, costs, dependencies

**Coverage:** Ten 1-minute 2016-12→2026-12 (11 names; S&P100 3-year batches growing ~14/day);
`underlying_daily_long` (11 symbols, refreshed through 2026-12-18); `earnings_dates` (50
quarters/10 names) + `earnings_sp500` (43,540 rows, 98 duplicates to dedupe); LSE options history
120 months (chains + per-contract 1m candles); SPY/SPXW index tapes (OHLC only).

**Costs this phase: $0.** No subscription purchased; LSE free plan consumed (~918 MB since start,
60 calls/min, 12.5M bar-rows/day); Robinhood MCP = existing authorized connection; OpenRouter
credits not topped up (capture no longer needs them).

**Remaining dependencies / decisions:**
1. **Historical option NBBO** — paid (Cboe DataShop / Polygon / ORATS); without it #6's historical
   repricing must assume spread. *(your decision)*
2. **30-minute checkpoint schedules** (13 captures/session for #6 forward) — *your approval needed;
   none created.*
3. **Agent-cron model credits** — other agent jobs (pre-close, VRP RT advisory) still fail with
   HTTP 400 until you top up / switch `hermes model` / pin a funded model. *(your decision)*
4. **OAuth token expires 2026-12-23T22:00:14Z** — must verify `mcp_direct` refresh behavior (or
   trigger a refresh via any agent MCP call) before 2026-12-24; exit 2 on expiry is the failure mode.
5. **First real-session capture** — Monday 2026-12-21, 09:40 & 15:50 ET
   (`docs/LOCAL_AI_COLLECTOR_AUDIT.md` §9 to be filled with the verbatim result).

**Nothing in this phase was promoted.** #7 is failed; #6 is a volatility predictor awaiting
option-price evidence; #2/#3 await quote capture; all frozen gates, scored dates (2027–29 /
2030–32) and the multiple-testing/portfolio-overlap requirements stand unchanged.
