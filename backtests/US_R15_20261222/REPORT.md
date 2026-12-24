# US-R15 — REPORT (22 December 2026 IST)

Workdir: `C:/USA Trading/backtests/US_R15_20261222`. Offline follow-up to US-R14; local Python only;
no network, credentials, accounts, broker, orders, notifications, installs, schedules, production
edits or monitor changes exist in this batch. All reads of `jobs/paper_watch`, `data/` and US_R14
were read-only; every new file is inside this folder. **All Stage 1–3 numbers are retrospective
or paper-shadow data checks, not forward evidence and not a promotion.**

## Reproduce

```bash
cd "C:/USA Trading/backtests/US_R15_20261222"
PY="C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe"

# Stage 1 — read-only replay audit of the US SPY paper records
$PY stage1_replay_audit.py --day 2026-12-21 \
    --out-json stage1_audit_2026-12-21.json --out-txt stage1_audit_2026-12-21.txt

# Stage 2 — PEAD R14 reproduction + volume-pass/fail/unknown split, concentration, robustness
$PY stage2_pead_audit.py > stage2_run.out

# Stage 3 — local shadow input snapshot, one forward-only shadow run, idempotence rerun,
#           and the separate retrospective replay on the same snapshot
$PY stage3_prepare_input.py
rm -rf shadow_state
$PY pead_shadow.py --manifest shadow_input_2026-12-18/manifest.json \
    --state-dir shadow_state --out shadow_run_2026-12-18.json > stage3_run.out
$PY pead_shadow.py --manifest shadow_input_2026-12-18/manifest.json \
    --state-dir shadow_state --out shadow_run_2026-12-18_rerun.json > stage3_run_rerun.out
$PY pead_historical_replay.py --bars shadow_input_2026-12-18/bars.csv \
    --events shadow_input_2026-12-18/events.csv --start 2026-11-25 --end 2026-12-18 \
    --out-json stage3_historical_replay.json > stage3_historical_replay.out

# Tests (36 tests, all offline; full log in tests_run.out)
$PY -m unittest -v test_stage1_audit test_stage2_outputs test_stage3_shadow
```

Test result: **36/36 OK** (20 Stage 1, 3 Stage 2 output invariants, 13 Stage 3). Stage 1 and Stage 3
fixtures are synthetic and live under `fixtures_stage1/` and `fixtures_stage3/`; the real
`jobs/paper_watch` tree was never a fixture root and was not written to.

---

## Stage 1 — R14 correction and read-only SPY TTM/BCCS replay audit

### Correction to R14's "TTM / BCCS: BLOCKED — NSE strategies"

That sentence in US-R14 is wrong for this US desk. `jobs/paper_watch/lab.py` defines five US
SPY-only paper arms — `Trend`, `Theta`, `Momentum`, **`BCCS`**, **`TTM`** — and the V13 README
documents their US rules. The NSE TTM/BCCS (NIFTY/SENSEX options in `C:\TradingAgent`) is a
*different* implementation; what R14 called "NSE-only" is that other system, not the US SPY arms.
`STAGE1_RULES.md` records the actual US SPY rules from `lab.py`, `regime.py`, `simulator.py`,
`books.py` and `scanner.py`:

- SPY only, full US session only, first observation 10:31:00–10:33:59.999 ET locks the day; later
  launch = `MISSED`. Missing/invalid breadth or same-day aligned VIX/VIX3M intraday bars (price bar
  aged 60–150 s, VIX pair aged 60–240 s) lock `UNKNOWN/CASH`; `VIX >= VIX3M` → `INVERTED/CASH`.
  `UP` needs ≥8/11 rising and SPY & QQQ ≥ +20 bp; `DOWN` mirror. OI ratio is context only.
- Routes: Trend = regime route; Momentum = CALL if `min(SPY,QQQ) ≥ +35 bp`, PUT if `max ≤ −35 bp`;
  Theta = FLY if `max(|SPY|,|QQQ|) ≤ 10 bp` and `max(up,down) ≤ 7`; **BCCS = CREDIT if
  `max(SPY,QQQ) ≤ −20 bp`** (sell call ≈101 % spot, buy call ≈102 %, ≥2 OTM calls, strikes
  distinct); **TTM = first non-CASH of Momentum, Trend, Theta** (at most one spread); BCCS stays
  separate. If the decision is not LOCKED or is UNKNOWN, every arm is `GAP`; INVERTED → `CASH`.
- Receipts: 3-minute windows starting 10:31 (signal), 10:36 (entry), 11:36 (exit); earliest SPY
  receipt in-window only; no later fill. Quote gates: `REGULAR/USD`, positive uncrossed bid/ask,
  dated same-day regular last trade ≤300 s old; spread ≤10 % of mid except at exit; expiry
  1–7 days and full-session. Fees $5.28 two-leg / $10.56 four-leg round trip. Exit missing/invalid
  → `UNPRICED`; signal/entry reject → `SKIPPED`; TTM-only risk guard can return `BLOCKED`.

R14 noted TTM/BCCS as "NSE strategies" and blocked them. This batch does not run either forward;
it corrects the claim and audits the saved records read-only.

### Read-only replay audit (`stage1_replay_audit.py`)

Classifies a saved session without loosening any gate or computing a fill:
`INPUT_GAP_MISSING_VIX_VIX3M` (and missing VIX/VIX3M value separately), `INPUT_GAP_STALE_VIX_VIX3M`,
`INPUT_GAP_STALE_UNDERLYING`, `SKIPPED_STALE_LEG_TIMESTAMP`, `SKIPPED_FUTURE_TIMESTAMP`,
`SKIPPED_DUPLICATE_KEY`, `SKIPPED_MISSING_SNAPSHOT`, `SKIPPED_MISSING_LEG`, `SKIPPED_WIDE_SPREAD`,
`SKIPPED_MISSING_OR_CROSSED_QUOTE`, `NO_SIGNAL_MIXED`, `NO_SIGNAL_INVERTED`, `MISSED_DECISION`,
`FUTURE_DECISION`, `REGIME_RULE_MISMATCH`, `OPEN_AWAITING_EXIT`, `CLOSED`, `UNPRICED_POSITION`
(subcategories for stale exit legs / missing exit record), etc. It also mirrors `lab.routes()` to
cross-check a saved plan and re-checks the saved regime record's own inputs against the frozen
thresholds (a forged/stale `UP` record is flagged `REGIME_RULE_MISMATCH`, not accepted).

**Saved 2026-12-21 records** (`stage1_audit_2026-12-21.json/.txt`):
- `regime_2026-12-21.json`: LOCKED at 10:31:06.493 ET, `regime=UNKNOWN, route=CASH`, reason
  "Missing or stale price or volatility bar".
- Input evidence from the 10:31:06 observation: breadth complete for 11/11 names, price bar
  as-of 10:30 same day, age **66.49 s** (fresh, inside 60–150 s). Volatility: intraday `{}` with
  issue "No aligned fresh minute"; daily object dated **2026-12-18** (prior session) → no
  same-day VIX/VIX3M pair. Primary classification: **`INPUT_GAP_MISSING_VIX_VIX3M`**.
- Arms: Trend, Theta, Momentum, BCCS, TTM all route `GAP`, class `GAP_NO_TRADE` (because the
  decision was UNKNOWN, not because their signal conditions were tested). Positions opened **0**;
  unpriced positions **0**; no fills exist or were invented.
- Option receipts saved that day: 68 SPY snapshot files audited. **67/68** carry stale leg
  timestamps (`STALE_LEG_TIMESTAMP` + undated rows; >300 s at receipt) and **0 leg rows across all
  68 receipts pass the 300 s fresh-trade test**; the remaining premarket receipt has no fresh
  legs and missing/crossed quotes. No duplicate-key or future-dated receipt was found on this day.
  So 21 Dec had two distinct facts: the *decision* was stopped by the missing VIX/VIX3M pair, and
  separately the option receipts would not have priced legs cleanly anyway. Auditing them as
  separate facts is the point — the snapshot staleness is not the reason the arms are `GAP`.
- Audit is read-only (verified by hashing the fixture tree before/after in tests); #20 fixtures
  include valid controls, missing VIX, stale VIX, stale price bar, stale spot receipt, stale leg,
  future snapshot/decision, duplicate keys, missing snapshot, missing leg, unpriced exit (stale
  leg and no record), awaiting-exit, a loosened-gate mismatch, and a future saved session 2027-01-04
  with an `observations.jsonl`. Tests 20/20 OK.

---

## Stage 2 — PEAD R14 reproduction, 7,759 / 51 / 66 split, concentration, robustness

Frozen definition unchanged from R14: strong = reaction ≥ +2 % at close(D) (ET ≥16:00 release →
next session, else same session), entry open(D+1), exit close(D+10), same-times SPY benchmark,
dedupe (date, symbol), 2015-01-01..2026-11-30 events, complete prices, reaction > 0.
Costs 2/5/10 bp. Fixed halves split at the R14 median strong-event date **2021-05-07**.

**Exact reproduction (`stage2_r14_reconciliation.json`):** 7,876 strong events; volume filter
(20 prior sessions finite positive, `volume_D > median`) gives **7,759 PASS**, **51 valid FAIL**,
**66 UNKNOWN** (65 short history <20, 1 history non-positive). PASS + valid FAIL = 7,810 eligible;
51 + 66 = 117 = R14 `A_PLACEBO`. Mean excess at 2/5/10 bp matches R14 `A_ORIG` (20.124078967 /
17.124078967 / 12.124078967) and `A_FILTER` (20.921120922 / 17.921120922 / 12.921120922) to 0.0,
and `(51·FAIL + 66·UNKNOWN)/117` equals R14 `A_PLACEBO` (−32.732746 / −35.732746 / −40.732746) to
float roundoff (≤2.1e-14). Outputs: `stage2_pead_arms.csv`, `stage2_pead_incremental.csv`,
`stage2_pead_annual.csv`, `stage2_pead_symbols.csv`, `stage2_pead_dates.csv`,
`stage2_pead_outliers.csv`, `stage2_pead_robustness.csv`, `stage2_pead_events.csv`,
`stage2_volume_funnel.csv`, `stage2_volume_unknown_reasons.csv`, `stage2_pead_baseline.csv`,
`stage2_summary.json`, `stage2_run.out`.

**Logged intermediate bug (both numbers):** the first baseline print showed mean stock return
10,074.73 bp and SPY same-times 10,052.60 bp because the ratio columns were multiplied by 1e4
without subtracting 1; corrected to **74.73 bp** and **52.60 bp** (excess 22.12 bp unchanged).
The old numbers were never used as a finding; all saved baseline outputs are the corrected ones.

### Arms at 5 bp (retrospective)

| arm | n | dates | mean bp | eq-date bp | HAC10 | win % | PF | 1st half bp | 2nd half bp | port active bp/day | port DD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| ALL_STRONG | 7,876 | 1,684 | 17.124 | 21.203 | 1.806 | 50.60 | 1.090 | 28.627 | 5.609 | 3.923 | −24.75 % |
| VOL_ELIGIBLE (baseline) | 7,810 | 1,673 | 16.712 | 20.769 | 1.758 | 50.51 | 1.088 | 27.992 | 5.609 | 3.912 | −24.77 % |
| **VOL_PASS** | 7,759 | 1,670 | **17.921** | 21.732 | 1.834 | 50.52 | 1.094 | 29.155 | 6.913 | 3.950 | −24.61 % |
| VOL_FAIL_VALID | 51 | 43 | **−167.236** | −170.776 | −1.660 | 49.02 | 0.482 | −103.359 | −294.990 | −0.892 | −8.70 % |
| VOL_UNKNOWN | 66 | 12 | 65.883 | 84.720 | 1.106 | 60.61 | 1.455 | 65.883 | n/a (0 events) | 7.762 | −1.84 % |

Costs (mean bp / HAC10): PASS 2 bp 20.921 / 2.086, 10 bp 12.921 / 1.413; ELIGIBLE 19.712 / 2.012
and 11.712 / 1.336; ALL 20.124 / 2.061 and 12.124 / 1.381; FAIL_VALID −164.236 and −172.236.

**Eligible-only comparison (the key separation):** PASS − ELIGIBLE (equal-date, 2/5/10 bp) =
+0.514 / +0.517 / +0.522 bp, HAC10 1.166 / **1.173** / 1.184; halves at 5 bp +0.364 / +0.691;
paired on the 1,670 common dates +0.960 bp, HAC 1.505. Event-level mean difference +1.209 bp.
PASS − ALL_STRONG equal-date at 5 bp is +0.196 bp (HAC 0.363; first half −0.238). So the filter
adds roughly **+0.5–1 bp** against the like-for-like eligible baseline and does not clear HAC 2.

PASS − FAIL_VALID equal-date at 2/5/10 bp = +16.216 / +14.584 / +11.865 bp, HAC 2.423 / 2.180 /
1.775; at 5 bp halves +14.473 / +14.711; paired on 40 common dates +193.07 bp but HAC 1.674;
event-level mean difference 185.16 bp. This looks large, but see the fail-arm fragility below;
it is not enough to overturn the frozen gate.

**Concentration and outliers:**
- **PASS**: 7,759 events on 1,670 dates and 501 symbols; mean 4.65 events/date; max 35 on one
  date (2023-11-02, equal-date mean −214.1 bp); top date 0.45 % of events, top 10 dates 3.74 %;
  67.7 % of dates carry ≥2 events; top symbol 0.36 %, top 5 symbols 1.75 %; 273/501 symbols have
  positive mean. Single-event tails: worst negatives APA 2020-02-27 −5,365.7 bp, PCG 2018-11-05
  −5,094.0, OXY 2020-02-28 −4,789.6; best BE 2024-11-08 +9,007.9, PLTR 2020-11-13 +6,951.3,
  SMCI 2024-01-30 +5,546.1. Sensitivity: 1 % trimmed mean 12.32 bp, 5 % trimmed 7.02 bp, 1 %
  winsorised 14.96 bp, drop top-5 events 13.90 bp, drop best 1 date 17.29 bp (eq-date 18.80),
  drop best 5 dates 15.20 bp (eq-date 14.08); leave-one-symbol-out range 16.31–18.93 bp. Positive
  mean is broad but materially tail-sensitive (trimmed mean roughly half to two-thirds of 17.92).
- **VOL_FAIL_VALID**: 51 events, 43 dates, 44 symbols (38 symbols once, 5 twice, 1 three times);
  top date share 5.88 %, top 10 dates 35.29 %; top symbol share 5.88 %, top 5 21.57 %. Mean
  −167.24 bp but **median −84.16 bp**; the 5 worst events are CEG 2025-02-18 −2,306.6 bp, AMT
  2025-04-29 −1,508.2, NEE 2020-04-22 −1,102.2, MRNA 2019-05-10 −1,093.0, O 2017-02-23 −971.4.
  Drop the worst 5 events → mean **−33.65 bp**; 5 % trimmed −130.45 bp; drop worst 1 → −124.45;
  LOO range −190.44 to −124.45. 16/51 are from 2020. So the fail arm is negative but its size is
  driven by a handful of single-name crash events; it is not a stable cross-sectional law.
- **VOL_UNKNOWN**: 66 events, 12 dates, 66 distinct symbols; **65/66 are in 2015** and 1 on
  2019-11-08 (short history before the 2015 data start / one non-positive history). Top date
  2015-01-29 has 20 events (30.3 %); top 10 dates 96.97 %. Mean +65.88 bp at 5 bp, but all dates
  precede the 2021-05-07 mid → second half empty. It is a data-availability cohort, not a filter
  verdict. Separating it explains R14's odd placebo half: R14's `A_PLACEBO` second-half −294.990 bp
  is exactly the 17 valid-fail second-half events, while the 66 early unknowns contribute only to
  the first half and inflated it.

**Verdict (frozen Rule A gate, no tuning):** **NOT SUPPORTED**. A_FILTER HAC10 1.834 < 2; the
filter adds only ~+0.5 bp equal-date (+0.96 bp paired) over the eligible-only baseline with HAC
1.17 / 1.51; PASS − FAIL_VALID clears HAC 2 only at 2–5 bp equal-date (2.423 / 2.180), falls to
1.775 at 10 bp and 1.674 paired, and depends on 51 events dominated by 5 crash outliers. This
batch changes no threshold and promotes nothing.

**Baseline (project rules):** SPY buy-and-hold 2015-01-02..2026-11-30 total **+256.77 %**, daily
max DD **−34.10 %** (SPY over the strong-event span +258.94 %, DD −34.10 %). Ten-sleeve PEAD
portfolio active-day mean 3.950 bp/day, DD −24.61 % (cost 5 bp) — not directly comparable to
buy-and-hold, and the 10 sleeves mean "one 1/10 sleeve entry per session", not a single-position
one-entry-per-session claim. Costs are the stated bp round-trip line; no borrow, impact or size
modeling beyond that. Annual and per-symbol tables are in the CSVs.

---

## Stage 3 — standalone forward-only PEAD paper shadow (`pead_shadow.py`)

Spec written before the run: `STAGE3_SHADOW_SPEC.md`. The evaluator reads newly dated local input
snapshots (CSV/parquet bars + events + manifest `as_of`/`forward_start`), writes only its own
state directory (`shadow_state/` here: `state.json`, `ledger.jsonl`), places no orders, sends
nothing, imports no network/LLM library, and is not scheduled or deployed.

**Forward-only / lookahead rules:** signals are generated only when `as_of` equals the reaction
session D; earlier D events are counted and ignored (never back-filled) and events before the
immutable `forward_start` are `historical_rejected`. Bars dated after `as_of` are counted
(`future_bar_rows_ignored`) and never used. Entry is the exact `open(D+1)` and exit the exact
`close(D+10)`; a missing/invalid bar becomes `ENTRY_UNAVAILABLE`/`EXIT_UNAVAILABLE` (or
`REACTION_UNAVAILABLE` if close(D)/close(D−1) is missing) with no later-bar substitution and no
fabricated fill. Duplicate `(symbol,date)` bars are excluded entirely; duplicate events are
deduped; running with `as_of` before the saved state is refused (`ASOF_BEFORE_STATE`); a changed
`forward_start` is refused (`FORWARD_START_IMMUTABLE`); missing/unreadable inputs return
`DATA_MISSING` without creating state; bars with no row on `as_of` return `DATA_STALE` and write
nothing. Each position records net return at 2/5/10 bp and, when SPY bars exist, excess vs SPY
open(D+1)→close(D+10). Volume classification is recorded only as a tag, not a gate.

**Real local snapshot/run (`shadow_input_2026-12-18/`, `shadow_state/`):** built read-only from
`data/sp500_daily.parquet` (stocks 2026-09-01..2026-12-21), `data/underlying_daily_long.parquet`
(SPY through 2026-12-18) and `data/earnings_sp500.parquet` events dated 2026-11-25..2026-12-21.
Manifest `as_of=2026-12-18`, `forward_start=2026-12-18`. The snapshot intentionally contains
503 stock rows dated 2026-12-21 after `as_of` — the evaluator ignored all **503 future bar rows**.
33 events: 29 with D < 2026-12-18 counted `historical_rejected`, 2 weak ignored at D=2026-12-18,
and **2 strong signals**: `CCL` reaction **+6.510 %** (volume tag PASS, ratio 4.741) and `DRI`
**+5.987 %** (tag PASS, ratio 3.195). Both are `PENDING_ENTRY` with entry date 2026-12-21 and
scheduled exit 2027-01-05; **no entry price was recorded at as_of 2026-12-18** (2026-12-21 rows are
future). No positions opened/closed yet, no performance claim.

**Idempotence (`stage3_idempotence.txt`):** rerunning the same manifest/`as_of` gave changes `[]`
and byte-identical `state.json` (sha256 `03f860dd…830ae1`) and `ledger.jsonl` (`b4835846…42f52`).
Tests 13/13 cover the valid lifecycle to `CLOSED` (entry 106.0, exit 120.0, expected net/excess),
restart reruns, missing entry/exit/reaction bars, duplicate bars/events, future bars/events,
`ASOF_BEFORE_STATE`, `FORWARD_START_IMMUTABLE`, manifest/missing file/stale data, ledger/state
consistency.

**Historical replay kept separate:** `pead_historical_replay.py` is pure retrospective (no state,
no `forward_start`, labelled `HISTORICAL_REPLAY_NOT_FORWARD`). On the same local snapshot window
it finds 4 completed D+10 events on 2 dates (NTAP, COO, ULTA, VEEV; 5 bp mean −188.46 bp,
in-sample, tiny) — `stage3_historical_replay.json`. Its test confirms it writes no shadow state
and that the forward shadow rejects the same old strong event. The replay output is not a
forward result.

---

## Limitations / not done

- Everything here is retrospective or an initial paper-shadow state; no forward performance
  evidence exists. The real shadow state has two pending entries only and must not be read as a
  signal record yet.
- US-R14's universe remains current S&P 500 members (503; 501 with strong events) — survivorship
  drift and current-index membership are not adjusted; earnings timestamps/volume come from local
  vendor files (`earnings_sp500.parquet`, `sp500_daily.parquet`); 2026 events stop at 2026-11-30
  for Stage 2 as frozen in R14. Stage 3's snapshot includes 2026-11-25..2026-12-21 events only.
- Stage 2's excess assumes SPY same-times is a zero-cost hedge; costs are only the stated bp
  round trip (no borrow, spread impact, size, taxes). Events overlap and cluster on dates; the
  10-sleeve portfolio is an approximation of "one sleeve entry per session", and multiple names
  can be open at once. The 51-event fail arm and the 2015-only unknown cohort are small and
  fragile; no p-hacking or threshold change was attempted.
- Stage 1's audit reads whatever records exist in the given root; for future saved sessions it
  needs `regime_*.json` (and optionally observations.jsonl / vol_*.jsonl / options/ snapshots).
  It classifies and re-checks saved inputs; it does not re-price trades or modify them. The 300 s
  leg-freshness finding is a snapshot-integrity fact, not a claim that a particular contract was
  evaluated.
- `pead_shadow.py`'s session calendar is frozen 2026–2028 (same table as `paper_watch/books.py`)
  and requires bar rows dated exactly on `as_of`; it is a manual-run evaluator, deliberately not
  scheduled, and pending entries use the saved rule's exact next-session open when a later run
  reaches that session (paper shadow, not a live-fill claim). SPY benchmark fields are null when
  SPY bars are absent on exact dates.
- No network, broker, accounts, credentials, installs, cron/schedule changes, monitor changes, or
  NSE work were performed.

## Files (new, under `C:/USA Trading/backtests/US_R15_20261222`)

`STATUS.md`, `REPORT.md`, `STAGE1_RULES.md`, `STAGE3_SHADOW_SPEC.md`, `stage1_replay_audit.py`,
`stage1_audit_2026-12-21.{json,txt}`, `stage1_run.out`, `test_stage1_audit.py`,
`stage2_pead_audit.py`, `stage2_pead_{arms,annual,concentration,robustness,incremental,outliers,
symbols,dates,baseline,events}.csv`, `stage2_volume_{funnel,unknown_reasons}.csv`,
`stage2_r14_reconciliation.json`, `stage2_summary.json`, `stage2_run.out`, `test_stage2_outputs.py`,
`pead_shadow.py`, `pead_historical_replay.py`, `stage3_prepare_input.py`,
`shadow_input_2026-12-18/{manifest.json,bars.csv,events.csv}`, `shadow_state/{state.json,ledger.jsonl}`,
`shadow_run_2026-12-18.json`, `shadow_run_2026-12-18_rerun.json`, `stage3_run.out`,
`stage3_run_rerun.out`, `stage3_idempotence.txt`, `stage3_historical_replay.{json,out}`,
`test_stage3_shadow.py`, `tests_run.out`, `fixtures_stage1/`, `fixtures_stage3/` (synthetic test
fixtures only).
