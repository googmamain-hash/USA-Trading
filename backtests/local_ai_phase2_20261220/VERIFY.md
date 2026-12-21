# Independent verification - Local AI phase 2 (strategies #6 and #7)

Date: 20 December 2026 (Asia/Kolkata). Verifier: Hermes subagent, own
implementation written only from `freeze.md` and
`docs/LOCAL_AI_PROPOSALS.md` frozen sections #6 and #7. `study.py` was never
imported or called by the verification scripts; its bundled output was used
only for the reproduction diff and for one labelled diagnostic (see 4.9).

## 1. Reproduction of `study.py`

- Fresh directory created (it did not exist): `C:\USA Trading\backtests\local_ai_phase2_20261220\`
- Whole source bundle copied in (read-only source untouched). Pre-run copies of
  the four bundled ledgers kept in `original_ledgers\` so the regenerated ones
  could be byte-compared.
- Command, run with that directory as the working directory:
  `"C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe" .\study.py > rerun_stdout.txt 2>&1`
- **Exit code: 0. Wall time: 9.0 s.**

### Files produced by `study.py`

| File | Size (bytes) | Byte-identical to bundled original |
|---|---:|:--:|
| `ETF.csv` | 285,168 | yes |
| `matched.csv` | 87,286 | yes |
| `past.csv` | 62,096 | yes |
| `paths.csv` | 4,063,429 | yes |

(`rerun_stdout.txt` is this run's captured stdout, not written by `study.py`.)

### Diff of `rerun_stdout.txt` vs bundled `log.txt`

**Status: IDENTICAL.** 60 lines on each side, 0 differing lines, 0 diff hunks.
No extra commentary in either file. Only difference is the container encoding:
`log.txt` is stored UTF-16-LE (10,466 bytes), `rerun_stdout.txt` is UTF-8
(5,232 bytes); decoded content matches line for line.

Headline lines (identical in both):

```
signal 261 (np.float64(0.66), np.float64(0.47)) (np.float64(2.238), np.float64(1.751))
signal 296 (np.float64(-0.702), np.float64(-0.57)) (np.float64(1.032), np.float64(0.953))
signal 557 (np.float64(-0.064), np.float64(-0.069)) (np.float64(1.592), np.float64(1.913))
base 9215 (np.float64(0.0), None) 152.47
base 14009 (np.float64(0.0), None) 166.37
signal 244 (np.float64(138.45), np.float64(11.02)) 290.92
signal 378 (np.float64(98.595), np.float64(9.071)) 264.97
past 202 275.7820997124458 273.8477777243596 267.18197317514563 245.89052025396396 (np.float64(21.291), np.float64(2.234))
past 335 266.67031654144756 264.592378530309 252.59579945146683 231.25479235355812 (np.float64(21.341), np.float64(3.203))
past 537 270.0978401923631 268.073925340734 258.082591057022 236.76022445017264 (np.float64(21.322), np.float64(3.885))
```

## 2. Strategy #7 - long QQQ / short SPY (independent recomputation)

Definitions used: signal from prior close (SPY close-to-close down and <=2 of
the Ten up); next session 09:35 ET bar open long QQQ / short SPY, flatten at the
15:55 ET bar open; $5,000 per leg, $2 round-trip cost (2 bp of $10,000);
H1 = executions 2017-2021, H2 = 2022 - 16 Dec 2026 (signal and execution must
sit on the same side of the split); US early-close sessions excluded as
executions; 5-lag Bartlett Newey-West on the session grid clustered by date.

| Metric | My recomputation | Codex / RESEARCH_UPDATE | Verdict |
|---|---:|---:|:--:|
| #7 H1 signal trades | mine 261 | Codex 261 | **MATCH** |
| #7 H1 signal net bp | mine 0.66 | Codex 0.66 | **MATCH** |
| #7 H1 net t | mine 0.47 | Codex 0.47 | **MATCH** |
| #7 H1 lift bp | mine 2.24 | Codex 2.24 | **MATCH** |
| #7 H1 lift t | mine 1.75 | Codex 1.75 | **MATCH** |
| #7 H1 mean beta | mine 0.125 | Codex 0.125 | **MATCH** |
| #7 H1 max drawdown USD | mine 332 | Codex 332 | **MATCH** |
| #7 H2 signal trades | mine 296 | Codex 296 | **MATCH** |
| #7 H2 signal net bp | mine -0.70 | Codex -0.70 | **MATCH** |
| #7 H2 net t | mine -0.57 | Codex -0.57 | **MATCH** |
| #7 H2 lift bp | mine 1.03 | Codex 1.03 | **MATCH** |
| #7 H2 lift t | mine 0.95 | Codex 0.95 | **MATCH** |
| #7 H2 mean beta | mine 0.154 | Codex 0.154 | **MATCH** |
| #7 H2 max drawdown USD | mine 479 | Codex 479 | **MATCH** |
| #7 pooled signal trades | mine 557 | Codex 557 | **MATCH** |
| #7 pooled signal net bp | mine -0.064 | Codex -0.064 | **MATCH** |
| #7 pooled net t | mine -0.07 | Codex -0.07 | **MATCH** |
| #7 pooled lift bp | mine 1.59 | Codex 1.59 | **MATCH** |
| #7 pooled lift t | mine 1.91 | Codex 1.91 | **MATCH** |
| #7 pooled mean beta | mine 0.141 | Codex 0.141 | **MATCH** |
| #7 pooled max drawdown USD | mine 510 | Codex 510 | **MATCH** |
| #7 pooled win rate % | mine 50.6 | Codex 50.6 | **MATCH** |
| #7 eligible rows (ETF missing / total) | mine 2480 | Codex 2480 | **MATCH** |
| #7 rows missing both-leg pair | mine 2 | Codex 2 | **MATCH** |

- #7 missing pair dates: 2020-03-09, 2020-03-16 (Codex: 9 and 16 March 2020)

## 3. Strategy #6 - next-day stock volatility (independent recomputation)

Definitions used: signal from prior close, `|r_stock - r_SPY| >= 4%` (low tail
`<= 1%`) on close-to-close daily returns from `underlying_daily_long`, with
signal-session volume `>= 1.5x` the median of the 20 sessions before it (no
price floor, per the frozen no-floor rule); execution = next session 09:40-15:40
ET, realized vol in bp `= 10000 * sqrt(sum of squared 5-minute log returns)`
over the 73-open five-minute grid, all 73 opens required; earnings excluded
(see ambiguity 4.1); H1 = executions 2017-2020, H2 = 2021 - 16 Dec 2026;
matched and strict controls as frozen (same stock / year / prior-VIX bin,
closest preceding-20-session return SD; strict = preceding 252 sessions,
within 10% of the signal-day RV).

### 3.1 Headline table under the earnings window that Codex used

| Metric | My recomputation | Codex / RESEARCH_UPDATE | Verdict |
|---|---:|---:|:--:|
| #6 [study window] H1 all usable non-earnings n | mine 9215 | Codex 9215 | **MATCH** |
| #6 [study window] H1 all usable non-earnings mean bp | mine 152.47 | Codex 152.47 | **MATCH** |
| #6 [study window] H2 all usable non-earnings n | mine 14009 | Codex 14009 | **MATCH** |
| #6 [study window] H2 all usable non-earnings mean bp | mine 166.37 | Codex 166.37 | **MATCH** |
| #6 [study window] pooled all usable non-earnings n | mine 23224 | Codex 23224 | **MATCH** |
| #6 [study window] pooled all usable non-earnings mean bp | mine 160.86 | Codex 160.86 | **MATCH** |
| #6 [study window] H1 same activity, any shock n | mine 1209 | Codex 1209 | **MATCH** |
| #6 [study window] H1 same activity, any shock mean bp | mine 202.03 | Codex 202.03 | **MATCH** |
| #6 [study window] H2 same activity, any shock n | mine 1466 | Codex 1466 | **MATCH** |
| #6 [study window] H2 same activity, any shock mean bp | mine 206.68 | Codex 206.68 | **MATCH** |
| #6 [study window] pooled same activity, any shock n | mine 2675 | Codex 2675 | **MATCH** |
| #6 [study window] pooled same activity, any shock mean bp | mine 204.58 | Codex 204.58 | **MATCH** |
| #6 [study window] H1 <=1% shock n | mine 316 | Codex 316 | **MATCH** |
| #6 [study window] H1 <=1% shock mean bp | mine 165.12 | Codex 165.12 | **MATCH** |
| #6 [study window] H2 <=1% shock n | mine 325 | Codex 325 | **MATCH** |
| #6 [study window] H2 <=1% shock mean bp | mine 181.82 | Codex 181.82 | **MATCH** |
| #6 [study window] pooled <=1% shock n | mine 641 | Codex 641 | **MATCH** |
| #6 [study window] pooled <=1% shock mean bp | mine 173.59 | Codex 173.59 | **MATCH** |
| #6 [study window] H1 >=4% shock n | mine 244 | Codex 244 | **MATCH** |
| #6 [study window] H1 >=4% shock mean bp | mine 290.92 | Codex 290.92 | **MATCH** |
| #6 [study window] H2 >=4% shock n | mine 378 | Codex 378 | **MATCH** |
| #6 [study window] H2 >=4% shock mean bp | mine 264.97 | Codex 264.97 | **MATCH** |
| #6 [study window] pooled >=4% shock n | mine 622 | Codex 622 | **MATCH** |
| #6 [study window] pooled >=4% shock mean bp | mine 275.15 | Codex 275.15 | **MATCH** |
| #6 [study window] matched H1 n | mine 244 | Codex 244 | **MATCH** |
| #6 matched H1 control mean bp | mine 212.17 | Codex 212.17 | **MATCH** |
| #6 matched H1 lift bp | mine 78.76 | Codex 78.76 | **MATCH** |
| #6 matched H1 lift t | mine 7.47 | Codex 7.47 | **MATCH** |
| #6 [study window] matched H2 n | mine 378 | Codex 378 | **MATCH** |
| #6 matched H2 control mean bp | mine 225.21 | Codex 225.21 | **MATCH** |
| #6 matched H2 lift bp | mine 39.75 | Codex 39.75 | **MATCH** |
| #6 matched H2 lift t | mine 6.12 | Codex 6.12 | **MATCH** |
| #6 [study window] matched pooled n | mine 622 | Codex 622 | **MATCH** |
| #6 matched pooled control mean bp | mine 220.09 | Codex 220.09 | **MATCH** |
| #6 matched pooled lift bp | mine 55.05 | Codex 55.05 | **MATCH** |
| #6 matched pooled lift t | mine 9.26 | Codex 9.26 | **MATCH** |
| #6 [study window] strict H1 n | mine 202 | Codex 202 | **MATCH** |
| #6 strict H1 lift bp | mine 21.29 | Codex 21.29 | **MATCH** |
| #6 strict H1 lift t | mine 2.23 | Codex 2.23 | **MATCH** |
| #6 [study window] strict H2 n | mine 335 | Codex 335 | **MATCH** |
| #6 strict H2 lift bp | mine 21.34 | Codex 21.34 | **MATCH** |
| #6 strict H2 lift t | mine 3.20 | Codex 3.20 | **MATCH** |
| #6 [study window] strict pooled n | mine 537 | Codex 537 | **MATCH** |
| #6 strict pooled lift bp | mine 21.32 | Codex 21.32 | **MATCH** |
| #6 strict pooled lift t | mine 3.88 | Codex 3.88 | **MATCH** |
| #6 strict pooled prior mean bp | mine 270.10 | Codex 270.10 | **MATCH** |
| #6 strict pooled prior0 mean bp | mine 268.07 | Codex 268.07 | **MATCH** |
| #6 strict pooled rv mean bp | mine 258.08 | Codex 258.08 | **MATCH** |
| #6 strict pooled rv0 mean bp | mine 236.76 | Codex 236.76 | **MATCH** |
| #6 all-inclusive rows | mine 24015 | Codex 24015 | **MATCH** |
| #6 all-inclusive H1 rows/high | mine 9530 | Codex 9530 | **MATCH** |
| #6 all-inclusive H1 high count | mine 327 | Codex 327 | **MATCH** |
| #6 all-inclusive H2 high count | mine 510 | Codex 510 | **MATCH** |
| #6 eligible split-safe signal rows | mine 840 | Codex 839 | **DIFFER** |
| #6 incomplete-path signal rows | mine 3 | Codex 2 | **DIFFER** |
| #6 signal rows after earnings (study window) | mine 622 | Codex 622 | **MATCH** |
| #6 signal dates after earnings (study window) | mine 510 | Codex 510 | **MATCH** |
| #6 signal rows after earnings (literal window) | mine 827 | Codex 622 | **DIFFER** |
| #6 earnings flags: earnings_sp500 vs earnings_dates (literal window) | mine 0 | Codex 0 | **MATCH** |

### 3.2 Headline table under the literal frozen wording (see ambiguity 4.1)

| Metric | My recomputation | Codex / RESEARCH_UPDATE | Verdict |
|---|---:|---:|:--:|
| #6 [literal frozen window] H1 all usable non-earnings n | mine 9371 | Codex 9215 | **DIFFER** |
| #6 [literal frozen window] H1 all usable non-earnings mean bp | mine 153.01 | Codex 152.47 | **DIFFER** |
| #6 [literal frozen window] H2 all usable non-earnings n | mine 14245 | Codex 14009 | **DIFFER** |
| #6 [literal frozen window] H2 all usable non-earnings mean bp | mine 166.95 | Codex 166.37 | **DIFFER** |
| #6 [literal frozen window] pooled all usable non-earnings n | mine 23616 | Codex 23224 | **DIFFER** |
| #6 [literal frozen window] pooled all usable non-earnings mean bp | mine 161.42 | Codex 160.86 | **DIFFER** |
| #6 [literal frozen window] H1 same activity, any shock n | mine 1357 | Codex 1209 | **DIFFER** |
| #6 [literal frozen window] H1 same activity, any shock mean bp | mine 199.66 | Codex 202.03 | **DIFFER** |
| #6 [literal frozen window] H2 same activity, any shock n | mine 1678 | Codex 1466 | **DIFFER** |
| #6 [literal frozen window] H2 same activity, any shock mean bp | mine 205.69 | Codex 206.68 | **DIFFER** |
| #6 [literal frozen window] pooled same activity, any shock n | mine 3035 | Codex 2675 | **DIFFER** |
| #6 [literal frozen window] pooled same activity, any shock mean bp | mine 203.00 | Codex 204.58 | **DIFFER** |
| #6 [literal frozen window] H1 <=1% shock n | mine 333 | Codex 316 | **DIFFER** |
| #6 [literal frozen window] H1 <=1% shock mean bp | mine 164.09 | Codex 165.12 | **DIFFER** |
| #6 [literal frozen window] H2 <=1% shock n | mine 348 | Codex 325 | **DIFFER** |
| #6 [literal frozen window] H2 <=1% shock mean bp | mine 182.47 | Codex 181.82 | **DIFFER** |
| #6 [literal frozen window] pooled <=1% shock n | mine 681 | Codex 641 | **DIFFER** |
| #6 [literal frozen window] pooled <=1% shock mean bp | mine 173.48 | Codex 173.59 | **DIFFER** |
| #6 [literal frozen window] H1 >=4% shock n | mine 323 | Codex 244 | **DIFFER** |
| #6 [literal frozen window] H1 >=4% shock mean bp | mine 271.77 | Codex 290.92 | **DIFFER** |
| #6 [literal frozen window] H2 >=4% shock n | mine 504 | Codex 378 | **DIFFER** |
| #6 [literal frozen window] H2 >=4% shock mean bp | mine 250.02 | Codex 264.97 | **DIFFER** |
| #6 [literal frozen window] pooled >=4% shock n | mine 827 | Codex 622 | **DIFFER** |
| #6 [literal frozen window] pooled >=4% shock mean bp | mine 258.52 | Codex 275.15 | **DIFFER** |

### 3.3 Notes

- INFO | #6 earnings flags differing between literal and study window: 392 rows

## 4. Definition ambiguities I had to resolve (stated, not guessed)

1. **Earnings-exclusion window - the one choice that explains every #6 gap.**
   `freeze.md` says "Exclude reported earnings from **prior session close**
   through execution 15:40 inclusive". Read literally that is
   `[signal-session 16:00 ET, execution 15:40 ET]`. `study.py` opens the window
   one session earlier, at the close of the session *before* the signal session
   (`begin = prev.shift() + 16h`, with `prev` already shifted once). The wider
   window additionally drops every signal row whose >=4% shock was *caused by*
   an earnings release printed during the signal session (pre-market /
   intraday releases) - the earnings-reaction signals. The two windows disagree
   on **392 of 24,015** panel rows and on **205 of the 837** signal rows
   (study window removes 215 signal rows, literal window removes only 10).
   - Literal frozen wording: base 9,371 / 14,245; signal rows 827; >=4% rows
     323 / 504.
   - `study.py`'s window: base 9,215 / 14,009; signal rows 622; >=4% rows
     244 / 378 - i.e. exactly Codex's published table (every row of 3.1).
   I report both. I did **not** change any frozen parameter to make numbers
   match; Codex's #6 headline reproduces only under the earlier window start,
   which is the definition choice that explains the gap. The proposal text
   ("exclude announcements since previous close") supports the literal reading.
2. **Earnings data source.** The proposal names `data/earnings_sp500.parquet`;
   the task brief named `data/earnings_dates.parquet`. I checked both: their
   flags differ on **0** of 24,015 rows for the Ten under the literal window, so
   the choice is immaterial here.
3. **Half-day list.** `freeze.md` says "skip shortened sessions for timed
   trades" but does not enumerate them, and the 1-minute tape cannot be used to
   detect them (it carries post-market prints, and even phantom 15:55 prints, on
   early-close days). I derived the NYSE early-close calendar independently
   (day after Thanksgiving; Christmas Eve when it is a weekday; 3 July when
   4 July falls Tue-Fri, otherwise 3 July is the observed holiday and the
   exchange is shut): 21 dates, 2017-07-03 ... 2026-11-27. It coincides with
   `study.py`'s list. Without it, `#7` gains 21 rows and 3 signal trades and
   `#6`'s all-inclusive panel changes.
4. **#6 shock definition.** The task brief questioned whether the shock is an
   open-to-open return. It is not: the proposal's `|r_stock - r_SPY| >= 4%` sits
   under "Signal ... prior close", and freeze.md says all daily signals come
   from `underlying_daily_long`, so I used close-to-close daily returns on the
   signal session. Open-to-open does not reproduce any published number.
5. **#7 beta leg.** freeze.md: "beta vs SPY using 60 prior available intraday
   paired returns". I read that as beta of the paired spread on SPY's
   *intraday* 09:35->15:55 return, lagged one session over the last 60 valid
   paired sessions. Using the daily SPY return instead gives 0.069 / 0.098 /
   0.084 and does not reproduce 0.125 / 0.154 / 0.141, so the intraday leg is
   required.
6. **#7 maximum drawdown.** Peak-to-trough of the cumulative net USD series for
   that half, with the running peak seeded at 0 (so an all-negative book
   measures from 0). Gives 331.77 / 478.82 / 509.68 -> 332 / 479 / 510.
7. **Count reconciliation components.** I get **840** eligible split-safe signal
   rows (not 839) and **3** incomplete paths (AVGO 1, GOOGL 1, MSFT 1), not 2.
   `study.py`'s per-symbol column only counts `~earnings & ~complete`, so it
   prints 2 - the GOOGL row is *both* earnings-flagged and incomplete. Dropping
   that one row first gives 839, then 215 earnings and 2 incomplete, which is
   how RESEARCH_UPDATE reaches its arithmetic. Both routes land on the same
   verified endpoint: **622 observations on 510 dates**.
8. **VIX bin.** Prior-session VIX, `<=15 -> low, 15-25 -> mid, >25 -> high`
   (the proposal's "<15 / 15-25 / >25"). freeze.md defines V as
   `spx_vix_daily` joined to `vix3m_daily`, but only the VIX level is used for
   the bins; `vix3m` plays no part.
9. **Matched-control tie-breaks.** Nearest `hv` (or nearest prior RV for the
   strict check) in date order, with replacement, controls restricted to
   non-signals of the same stock, same VIX bin (first match) or within the
   preceding 252 sessions (strict match). Strict controls are drawn from
   non-earnings sessions only; the prior-RV series is built from all usable
   sessions including earnings sessions, as frozen ("reconstruct from all days,
   including earnings, before matching").
10. **Diagnostic cross-check (labelled).** After all my own numbers were
    computed, I compared my panel row-by-row with the archived `paths.csv`:
    identical index (24,015 rows) and **0 differing values** in `high`, `low`,
    `earn`, activity ratio, `shock`, `hv`, `band` and `rv` under `study.py`'s
    earnings window. That is corroboration only; every number in sections 2-3
    comes from my own scripts (`verify7.py`, `verify6.py`).

## 5. Scope

Nothing outside `C:\USA Trading\backtests\local_ai_phase2_20261220\` was
written: `jobs/`, `docs/`, `backtests/local_ai_20261220/` and `data/` were read
only, no network calls, no orders, no strategy parameters changed.

## 6. Artifacts in this directory

- `study.py`, `freeze.md`, `log.txt`, `RESEARCH_UPDATE.md`, `ETF.csv`,
  `matched.csv`, `past.csv`, `paths.csv` - preserved bundle copy.
- `original_ledgers/` - pre-run copies of the four bundled ledgers.
- `rerun_stdout.txt` - this run's stdout (identical to `log.txt`).
- `verify7.py` / `verify7_out.json` - independent #7 recomputation.
- `verify6.py` / `verify6_out.json` / `verify6_stdout.txt` - independent #6
  recomputation (both earnings-window variants).
- `compare.py` / `compare_out.txt` - MATCH/DIFFER tables above.
- `my_panel.csv` - my #6 panel (diagnostic input for `diagnose.py`).
- `diagnose.py`, `inspect_data*.py`, `probe_tape.py` - inspection/diagnostic
  helpers.
