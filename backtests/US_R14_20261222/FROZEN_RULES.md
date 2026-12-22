# US-R14 — FROZEN RULES for Stage 2 (written before any Stage-2 results)

Date: 2026-12-22 (IST). These two rules are frozen as written, then tested once on the local
data used by Stage 1. Retrospective evidence only — not promotion, not forward-validated.
No tuning after results; any change is a new rule/batch.

## Common inputs (as Stage 1)

- Calendar: SPY sessions in `data/underlying_daily_long.parquet` (2015-01-02 → 2026-12-18).
- PEAD events: `data/earnings_sp500.parquet` with the Stage-1 ET rule (D = next session if ET
  hour ≥ 16, else same session; announcements 2015-01-01..2026-11-30), complete prices,
  reaction = close(D)/close(D−1) − 1 > 0, dedupe (date, symbol); **strong = reaction ≥ +2%**
  (7,876 events reproduced). Entry D+1 open, exit D+10 close; same-times SPY benchmark
  (SPY open(D+1) → close(D+10)); all costs are round-trip bp subtracted from event excess.
- LAST30 nights (revised timing, reproduced): 2,511 sessions 2016-12-19..2026-12-15; valid day
  requires all 4 marks (15:24 close, 15:54 close, 15:57 open, next-session 09:30 open) > 0 and
  finite for all 11 names (2,483 valid); signal name = close15:54 < close15:24; gross =
  exit09:30 / entry15:57 − 1.
- Costs tested: 2, 5, 10 bp round trip (deducted from returns as defined below).
- Chronological halves: PEAD = strong-event date median as in Stage 1 (fixed for all arms);
  LAST30 = the 2,483 valid days split at the midpoint of the index (2,482/2 + 1). Annual =
  calendar year by event/night date.
- Statistics per arm: n, net mean bp, win rate (net > 0), profit factor (sum positive net /
  |sum negative net|), equal-date mean bp, NW HAC(10) t on the equal-date series reindexed on
  the SPY calendar with 0 for empty dates; max drawdown from the compounded daily series
  (PEAD: Stage-1 ten-sleeve long-only daily simulation; LAST30: compounded nightly net series
  over the valid-day index with 0 on non-signal nights). Leave-one-symbol-out (LOO) on
  signal-day means. Report retrospective only; forward evidence is separate and not created here.

## Rule A — PEAD-V: reaction-day volume filter (one filter)

- Filter "PASS": `volume_D > median(volume of the 20 sessions D−20..D−1)`, where volumes are
  `data/sp500_daily.parquet` daily share volume for the same symbol; require 20 finite values
  and volume_D finite > 0; else the event is a FAIL (insufficient volume data counted separately).
- Arms:
  - `A_ORIG`  = all 7,876 strong events (original).
  - `A_FILTER`= strong events passing the volume filter.
  - `A_PLACEBO` = strong events failing the filter (complement; the "filter says no" control).
- Same exposures: all arms long at D+1 open → D+10 close, equal weight per event, same-times
  SPY benchmark (zero hedge cost assumed, as Stage 1).
- Buy-hold: SPY close-to-close buy-and-hold 2015-01-02 → 2026-11-30 (and the same-times SPY
  leg already in the excess).
- Pre-registered evaluation (retrospective):
  - Is A_FILTER positive net at 5 bp in both halves with HAC(10) t ≥ 2 on its equal-date series?
  - Does A_FILTER beat A_PLACEBO and A_ORIG in both halves (incremental equal-date mean > 0,
    HAC(10) t ≥ 2 on the FILTER − PLACEBO date series)?
  - PASS both → "promising retrospective lead, needs forward paper"; else NOT SUPPORTED.
- Also reported: LOO over the 11-name? No — over all symbols present in the filtered arm
  (503 universe; per-symbol min 1 event acceptable; report min/max/negative count); annual means;
  cost grid 2/5/10.

## Rule B — LAST30-CAP: 20% per-name cap with cash remainder (one risk variant)

- Universe/signals exactly Stage 1 revised timing (11 names, 2,483 valid sessions, signal
  close15:54 < close15:24; entry 15:57 open; exit next session 09:30 open). k = number of
  signal names that night.
- Weights (per night, fraction of one unit of capital; cash earns 0):
  - `B_ORIG`:  w_i = 1/k for each signal name (equal weight, fully invested; original).
  - `B_CAP`:   w_i = min(1/k, 0.20) for each signal name; cash = 1 − k·w_i (0 when k ≤ 5).
  - `B_CTRL_ALL`: all 11 names equal weight 1/11 on the same active nights (same-night market).
  - `B_CTRL_CASH`: cash fraction = that night's B_CAP cash; remaining 1/(11) share split equally
    across all 11 names (same cash-exposure control).
  - `B_PLACEBO`: opposite names (close15:54 ≥ close15:24 names) with the B_CAP weight rule
    (w=min(1/k_up,0.20), remaining cash); only nights with k_up ≥ 1 are defined.
- Night net: Σ_i w_i·(gross_i − c) + cash·0, where c = cost per unit invested (2/5/10 bp).
- Buy-hold: SPY close-to-close over 2016-12-19 → 2026-12-15 (compounded, max DD).
- Pre-registered evaluation (retrospective):
  - Paired difference B_CAP − B_ORIG per active night: mean > 0 in total and in BOTH halves?
    HAC(10) t ≥ 2?
  - Risk: B_CAP max drawdown magnitude < B_ORIG max drawdown at 2/5/10 bp?
  - PASS if CAP lowers drawdown at all three costs AND paired net mean ≥ 0 in both halves with
    pooled HAC(10) t ≥ 2; otherwise NOT SUPPORTED (retrospective). No tuning.
- Also reported: counts, win, PF, equal exposure controls, placebo, LOO (drop each symbol from
  the universe and recompute both ORIG & CAP), annual means, cost grid.
