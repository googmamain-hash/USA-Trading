# US-R14 — REPORT (22 December 2026 IST)

Workdir: `C:/USA Trading/backtests/US_R14_20261222`. Offline, local data only; new files only
in this folder; no broker/orders/secrets/schedules/production edits; existing monitors and
paper_watch V13.2 untouched. All results below are **retrospective** (in-sample on the same
local history); no forward evidence is created or claimed here.

## Reproduce

```
cd "C:/USA Trading/backtests/US_R14_20261222"
PY="C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe"
$PY stage1_repro.py && $PY stage1_compare.py && $PY stage1_audit.py
$PY stage2_frozen_tests.py
$PY stage3_audit.py
$PY -m unittest -v test_offline_regressions
cd iso/jobs/paper_watch && $PY -B -m unittest discover      # installed paper_watch copy: 111 tests OK
```

## Stage 1 — independent reproduction of TimingReview (`stage1_repro.py`, `stage1_compare.py`)

Matched all four reference CSVs: earnings 0.0 max diff; overnights 0.0 on 2,483 rows;
breadth ≤0.0004; portfolio ≤0.005 (two half-ulp rounding cells). Counts/reconciliation:
- PEAD in-window rows 22,846 → 27 price-missing → 10,963 reaction ≤ 0 → 11,856 kept → 8
  duplicate (date,symbol) removed → **11,848 positive; 7,876 strong (≥2%) / 3,972 mild**;
  1,873 / 1,684 / 1,217 dates.
- Strong, 5 bp, D+1 open→D+10 close vs SPY same times: **+17.124 bp**, first 28.627 / second
  5.609, win 50.597 %, PF 1.090, equal-date 21.203, HAC10 1.806; same-close 19.712; old
  (mismatched SPY close-D) 12.418. Portfolio long-only 5 bp 3.923 bp/day, DD −24.75 %.
- LAST30 revised marks (15:24/15:54 closes, 15:57 open → next 09:30 open): **2,483 valid of
  2,511 sessions; 13,651 signals; 2,236 active nights**. 5 bp: delayed 7.396 bp (halves 7.630 /
  7.156), all-names same nights 5.946, opposite 6.211, paired +1.450 bp HAC10 1.042, DD
  −39.93 %; 2 bp: 10.396; 10 bp: 2.396. Old 15:59/15:29 panel: 13,393 signals, +13.879 bp.
- Note: old "7,884 events / 13,393" figures come from earlier windows/timing; this batch's
  exact reproduction targets are 7,876 / 13,651 (reconciled above).

### Audit (`stage1_audit.txt`)
- Timestamps: 0 non-zero-second rows, 0 duplicate (day,minute) rows; bar time = minute start;
  09:30 bar open matches official open (median 0.26 bp; 09:29 1.56 bp; 09:31 3.95 bp). Exit
  lookup uses the exact next-session 09:30 open.
- Missing bars: **28 invalid days = 21 official early closes + 7 single-bar holes** (GOOGL.lo
  on 2017-09-14, 2018-08-13, 2019-06-17, 2019-11-18, 2021-07-09, 2022-02-16; TSLA.lo
  2018-08-07). The all-11 × all-4 completeness mask therefore discards 7 ordinary sessions for
  one illiquid minute. No half-day is counted valid.
- Corporate actions: 1-minute series is split-adjusted and level-consistent with `sp500_daily`
  (TSLA 2020-08-31 15:54 165.52 vs close 166.11; NVDA 2024-06-10 122.33 vs 121.79; AAPL 129.56
  vs 129.04). Overnight gross across the 10 dolt split rows is normal (−2.33 % … +2.45 %).
  (dolt `split` has duplicate rows for AMZN 2022-05-26/06-06 and GOOGL 2022-06-30/07-18.)
  Only 6/27,313 name-nights exceed |20 %| (largest AMD +37.45 % 2025-10-03). Dividends are not
  adjusted (ex-date gap remains in overnight returns; small, unfixed).
- Overlap: mean 39.7 concurrent open events (max 181); 100 % of event-date windows overlap
  another window; 99.1 % of sessions carry ≥1 open event.
- Survivorship: universe = **503 current index members only** (earnings set == sp500_daily
  set); none of 37 known removed/acquired tickers present; no delisted names.
- Benchmark: old mismatched formula (SPY close D→D+10 while stock D+1 open→D+10 close)
  includes +4.706 bp of SPY overnight drift on strong events (5 bp: 17.124 same-times vs
  12.418 old). Lookahead: event reaction/entry timing rule correct (ET hour ≥16 → next
  session); 42.5 % of announcements ≥16:00 ET, 66 weekend dates.

## Stage 2 — frozen rules (FROZEN_RULES.md written before results) and outcomes

### Rule A — PEAD-V: reaction-day volume > prior-20-session median (strong events)
Funnel: A_ORIG 7,876; **A_FILTER 7,759**; A_PLACEBO (fail) 117 (66 volume-insufficient).
Filter passes 98.5 % — the condition almost always holds for ≥2 % reaction days.

| arm (5 bp) | n | mean bp | eq-date bp | HAC10 | first | second | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| A_ORIG | 7,876 | 17.124 | 21.203 | 1.806 | 28.627 | 5.609 | 1.090 |
| A_FILTER | 7,759 | 17.921 | 21.732 | 1.834 | 29.155 | 6.913 | 1.094 |
| A_PLACEBO | 117 | −35.733 | −115.031 | −1.398 | 8.341 | −294.990 | 0.839 |

FILTER−PLACEBO equal-date: 14.244 bp (HAC 2.126; 2 bp 15.864/2.367; 10 bp 11.546/1.725).
**Gate: NOT SUPPORTED** — A_FILTER HAC 1.834 < 2; it adds only ~+0.8 bp over ORIG; the
incremental test is driven by 117 complement events (second half dominated by extremes).
Annual and LOO tables: `stage2_earnings_annual.csv`, `stage2_earnings_loo.csv`.

### Rule B — LAST30-CAP: per-name cap 20 % + cash remainder (2,236 active nights)
| arm (5 bp) | mean bp | first | second | win % | PF | maxDD |
|---|---:|---:|---:|---:|---:|---:|
| B_ORIG | 7.396 | 7.788 | 6.995 | 54.96 | 1.211 | −39.93 % |
| **B_CAP** | **5.677** | 5.579 | 5.778 | 54.96 | 1.207 | **−24.75 %** |
| B_CTRL_ALL (all 11 equal, same nights) | 5.946 | 8.295 | 3.542 | 55.73 | 1.185 | −30.06 % |
| B_CTRL_CASH (same cash fraction) | 5.098 | 5.760 | 4.421 | 55.73 | 1.192 | −24.65 % |
| B_PLACEBO (opposite names, cap rule) | 2.977 | 6.376 | −0.457 | 54.02 | 1.099 | −33.81 % |

CAP−ORIG paired: −1.719 bp active / −1.548 full (HAC −1.470), halves −2.014 / −1.082; at
2 bp CAP 8.090 vs 10.396 (DD −21.32 vs −34.71), at 10 bp 1.657 vs 2.396 (DD −35.63 vs
−54.51). LOO CAP 4.61–5.99 vs ORIG 5.47–8.27 bp.
**Gate: NOT SUPPORTED** — drawdown is lower at all costs, but net mean is lower in both
halves (paired HAC10 −1.47 < 2). The DD reduction is nearly matched by the cash-exposure
control (CTRL_CASH −24.65 vs CAP −24.75) → the gain is from holding cash, not from the
signal.
Retrospective only; frozen rules not promoted; forward records (if any) must be new data.

## Stage 3 — data/timestamp/ops audit (`stage3_audit.txt`, `stage3_audit.json`)

**VIX / VIX3M daily**: both 3,763 rows, 2012-01-03 → 2026-12-18, 0 gaps vs SPY calendar, 0
dups/nulls/future dates; last pair 2026-12-18 VIX 17.39 / VIX3M 20.29. During the 2026-12-21
session yfinance intraday pairs never aligned: `paper_watch/vol_latest.json` intraday empty
(`No aligned fresh minute`), `vol_2026-12-21.jsonl` 217 readings / **0 with intraday** (162
No aligned fresh minute, 36 Minute AttributeError, 15 empty). `regime_2026-12-21.json` locked
10:31:06 ET = UNKNOWN/CASH; outcome **INPUT GAP**. Daily data sufficient; intraday VIX pair is
not available (so selector's intraday gate never passes on this evidence).

**Saved SPY quote receipts (FeedReview, 13 receipts 13:31–14:31 ET on 2026-12-21)**:
`index pair unavailable` 13/13; side checks: primary `stale or undated trade` 26, alternate
`old or future quote` 22, `QUALITY PASS ONLY` 3, `leg times differ` 1; Yahoo index last
completed label 900.7–909.7 s behind chain time (0 future labels). `audit_summary.txt`: 468
chain checks, youngest trade 900.2 s, median 907.9 s → 936/936 fail the 300 s trade-age rule;
118 volatility checks → 0 aligned. These are repeated diagnostics, not independent trades.

**LAST30 timeout** (job `061ee59e0125`): last run **2026-12-21 13:18 IST** ended "Script timed
out after 3600s". That run was on the old (pre‑V13.1) scheduled script — the script's
unbounded LSE call slept on quota Retry-After (~hours; `lse_client` timeout 900 s × 6 retries).
Current code: `lse_client.py` has `MAX_RETRY_WAIT_S=300` (comment names the 3600 s cron hang);
V13.1 script has 75 s per-symbol `--bars` subprocess, rc 42 on quota, exact-timestamp marks
(no forward-fill; duplicate row → None), skips `close != 960`, 09:30 open from
`books.following`, `.transaction` replay file, ledger duplicate-key guard (`Duplicate ledger
key`), adjacent lock. Copies in jobs/ and hermes/scripts identical. Ledger now: 10 rows, 10
unique `(symbol,date,status)` keys, pending 7 / closed 3; state pending 4 (all 2026-12-18),
done 3; ledger max date 2026-12-18. Earlier 12-19 03:00 failure was the stale `pandas` copy
(since fixed); 12-18 records were caught up manually. **Record dates affected: none lost** —
the 13:18 timeout was a pre-open (02:48 ET) run on already-logged 12-18 data; at-risk session
was the next one (2026-12-21, scheduled 03:00 IST 12-22). Pre-close job `380180734503` has
never run yet (next 01:25 IST 12-22); its script has no retry/fetch timeout and uses "latest
bar ≤ 15:54 / ≤ 15:24" (this forward-fill-ish estimate remains a risk to report, not edited).

**09:40 capture failure** (job `59c8727ab6b5`): scheduled 2026-12-21 09:40 ET ran the new
direct script and exited 1: `capture_session_0940.py` (pre‑V13.2 wrapper, no runtime pin) →
`capture_session.py` → `collector._bootstrap_calendar()` → stdlib `calendar.py` under Hermes
Python 3.14.9 → enum `KeyError: 'calendar'` (collector's local `calendar.py` shadowing
stdlib). It post-dates the switch to direct script (the 2026-12-20 15:16 HTTP 400 "insufficient
credits" record predates it and is an LLM-budget failure, not provider/scheduler). V13.2
wrapper (20:59 IST) pins `Programs/Python/Python312/python.exe` (present, 3.12.10);
`before_v13_2` wrapper has no pin. Next scheduled 09:40 run: 2026-12-22 09:40 ET; 15:50 capture
`dfd89e5c18b8` has not run yet (next 15:50 ET 12-21).

**Offline regression tests** (`test_offline_regressions.py`, 26 tests, all pass, no network):
input gaps (missing breadth name, NaN, stale price bar >150 s, wrong day, stale/future vol
bar, non-positive VIX, inverted curve → CASH), decision window (WAITING/MISSED/early-close
NO FULL SESSION, replay same record, future stamp rejected, outside-window stamp rejected,
naive timestamp rejected), exact-bar lookup (exact hit, missing 15:59 not forward-filled,
duplicate row rejected, non-positive/NaN rejected, 09:30 open slot), calendar (`close`,
`following`), ledger duplicate-run idempotence (second run adds nothing), interrupted
transaction replay (`.transaction` batch applied once, settles, removed, rerun adds nothing).
Installed `paper_watch` isolated copy: **111 tests OK** (3.5 s).

## Blocked / out of scope
- **TTM / BCCS: BLOCKED** — NSE strategies; no valid NSE inputs in this US-only offline batch
  and no NSE work permitted. Next data requirements (see `TTM_REQUIREMENTS.md`): timestamped
  historical NIFTY/SENSEX option chains (bid/ask sizes, OI, volume, IV by strike/expiry),
  underlying/futures 1-min bars, India VIX, expiry/calendar and corporate-action files, plus a
  separately frozen rule; do not run or proxy them here.

## Next paper-only steps (proposals, not done)
1. Treat Rule A and Rule B as NOT SUPPORTED; no threshold edits. If either is to be tracked,
   write new forward-only logs on post-2026-12-01 events (no backfill).
2. For LAST30 records, keep forward ledger; watch first scheduled runs of 12-22 03:00 IST and
   the never-run pre-close job; the pre-close estimate should be checked against exact bars
   (its "latest bar ≤" behavior can silently shorten the window).
3. Data: 7 single-bar holes (GOOGL/TSLA) argue for a per-name imputation-free rule that does
   not discard the whole night; decide in a new frozen spec only.
4. Ops: confirm 12-22 09:40 capture under the Python 3.12-pinned wrapper; intraday VIX/VIX3M
   alignment and option last-trade staleness remain unavailable on Yahoo — treat as data gaps.

## Files (all under this workdir)
`STATUS.md`, `FROZEN_RULES.md`, `REPORT.md`, `TTM_REQUIREMENTS.md`,
`stage1_repro.py`, `stage1_compare.py`, `stage1_audit.py`, `stage3_audit.py`,
`stage2_frozen_tests.py`, `test_offline_regressions.py`, `tests_run.out`,
`stage1_{earnings,portfolio,overnights,breadth,comparison}.csv`, `stage1_key.json`,
`stage1_audit.txt`, `stage1_audit_run.out`, `stage1_invalid_days.csv`,
`stage1_extreme_overnights.csv`, `stage2_{earnings_arms,earnings_annual,earnings_incremental,
earnings_loo,last30_arms,last30_paired,last30_annual,last30_loo}.csv`, `stage2_run.out`,
`stage2_summary.json`, `stage3_audit.{txt,json}`, `iso/` (isolated paper_watch + LAST30 script
copies + lse_client stub).
