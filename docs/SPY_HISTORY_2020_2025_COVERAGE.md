# SPY historical options 2020–2025 — continuity & coverage audit (21 Dec 2026)

Handoff: `C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\SPY_Lab\HERMES_HISTORY.md`.
Work dir: **`C:\USA Trading\backtests\spy_lab_history_20261221\`** (clean copy of SPY_Lab; originals
untouched). No broker, orders, schedules, accounts, subscriptions, P&L, external code, or rule
changes. Source reviewed before fetching: `anahatsingh-ui/options-dataset-hist` (MIT, © 2025
Philipp D. Dubach, preservation mirror; EOD 4 pm ET snapshots — timestamps/sizes unverified).

## 1. What ran

- `verify.py` (corrected bundle) → passed: all identities/dates/eligibility/fees/cash flows;
  priced 135 mean +4.36 vs unpriced 87 −25.46; net −1,626.32; prev-counts 220/63/219/64.
- `history.py 2024` → **exactly** Codex's `coverage_2024_summary.csv` row:
  `247,227,135,247,2024,2292800,247,0,63` (reads the existing 2024 file from the pilot dir;
  data kept untouched). 2024 is NOT included in the new fetch.
- **One-line compatibility fix (documented):** the "corrected" `pilot.py` still hard-asserted
  `q.date.dt.year.eq(2024).all()` in `normalize()` → every non-2024 year crashed with
  AssertionError before any audit. Changed to `.between(2008,2025).all()`; `history.py` still
  asserts `q.date.dt.year == yr`. No other logic changed; 2024 re-ran identically after the fix.
- `history.py 2020 2021 2022 2023 2025 --fetch` → **exit 0, 118 s**; 2020 was fetched/run
  separately (file already present at batch run). One yearly file downloaded at a time; URLs
  `https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/main/spy/options_{yr}.parquet`;
  all Parquet valid (PAR1), preserved in the work dir (see §6).

## 2. Annual coverage (history.py statistics, unchanged definitions)

`windows` = windows.csv SPY anchor windows that year; **both_sides** = dates with both Call+Put
selections; **entry** = both legs × both sides entry-usable; **priced** = all 8 displayed quotes
usable at entry+exit; **observed** = all 4 contract rows present at both marks; **missing_anchor**
= windows with no prior close (left missing, not filled); **entry_and_prior** = entry ok AND
prior-day quotes valid for both legs+sides.

| year | rows | dates in file | windows | both_sides | entry | priced | observed | missing_anchor | entry_and_prior |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2020 | 2,346,116 | 252 | 248 | 247 | 239 | **213** | 246 | 0 | **231** |
| 2021 | 2,555,800 | 252 | 247 | 247 | 245 | **174** | 247 | 0 | **228** |
| 2022 | 2,252,820 | 251 | 246 | 244 | 243 | **195** | 244 | **2** | **224** |
| 2023 | 1,943,946 | 250 | 245 | 245 | 242 | **169** | 245 | 0 | **68** |
| 2024 | 2,292,800 | 253* | 247 | 247 | 227 | **135** | 247 | 0 | **63** |
| 2025 | 2,320,196 | 238 | 245 | 235 | 223 | **139** | 230 | 0 | **58** |

*2024 = 252 sessions + the known 2-row MLK-day artifact (2024-01-15). `priced` counts date where
sum per-leg ok == 2 (both sides).

## 3. Missing dates / availability detail (per year, from coverage_{yr}.csv)

- **2020 — vendor file gap: 2020-06-23 (real session) has no rows.** 2020 file has 252 dates vs
  253 official NYSE sessions; the single missing session is 2020-06-23. Consequence: window
  2020-06-23 is unselected (**no-selection date**, 1) and window 2020-06-16 has exit marks missing
  (its 5th next session is 06-23) → `observed` 246/247. (Check: dolt SPY has 06-23; file's 06-19
  is a real session — Juneteenth became an NYSE holiday only in 2022; the project calendar's
  flags for 2020-06-19/2021-06-18/2021-12-31 are its own year-rule gaps, not file problems.
  dolt also has a spurious 2020-02-17 row; file correctly excludes it.)
- **2022 — missing anchor = 2 (left missing, as instructed):** spot anchors NaN for **2022-08-02**
  and **2022-09-20** because Dolt's SPY close is absent on their prior sessions 2022-08-01 and
  2022-09-19 (same two dates the dolt options study flagged). Those 2 windows get no selection
  (`no_selection_dates` 2 = 246 windows − 244 coverage dates); no quote substitution.
  File dates otherwise complete (251 = 2022 sessions).
- **2023 — clean:** 245/245 windows covered, all observed; no missing dates.
- **2024 — unchanged:** 247/247; identical to Codex.
- **2025 — dataset ends 2025-12-12** (the whole 2025 file: 238 dates; no rows after Dec 12).
  Consequences: **7 windows with no rows** — 2025-12-15, 16, 17, 18, 19, 22, 23; **5 dates with
  exit marks missing** — 12-08, 12-09, 12-10, 12-11, 12-12 (their 5th-next-session exits fall
  after file end) → observed 230; **3 single-side dates** — 2025-04-09, 2025-04-10, 2025-05-13
  (one side had no common OTM strike across the front/back windows; both_sides 235 < 238).
  (The file correctly omits 2025-01-09, the Carter day-of-mourning NYSE closure; the project
  calendar didn't know it.)
- **Expiration availability:** no expiration precedes its date (all years), duplicate
  (date,expiration,strike,cp) keys = 0 (normalize asserts), contract ids equal at entry and exit
  wherever both exist (`history.py` assert). Expirations in file reach LEAPS 2023-12-15 (2020
  file) … 2028-06-16 (2025 file).
- **Abnormal dates (data quality):** 2020-06-23 missing (above); 2024-01-15 MLK 2-row artifact
  (already reported, unchanged); **crossed quotes** in 2021 (1,540 rows `ask<bid`) and 2022 (45)
  — all counted `bad` by the normalized ok rule, not used; 0 crossed in 2020/23/24/25.

## 4. Quote quality per downloaded file (ok = bid>0 & ask≥bid & spread ≤20% of mid)

| year | rows | ok% | bid≤0% | ask<bid | wide% | sizes ok% (on ok) | size med | vol>0% | OI>0% | dups | rows/day med (min) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2020 | 2,346,116 | 88.7 | 4.3 | 0 | 11.3 | 100.0 | 100 | 47.6 | 80.6 | 0 | 9,249 (7,236) |
| 2021 | 2,555,800 | 87.9 | 4.8 | 1,540 | 12.1 | 100.0 | 58 | 43.8 | 77.2 | 0 | 10,237 (8,648) |
| 2022 | 2,252,820 | 84.1 | 6.8 | 45 | 15.9 | 100.0 | 50 | 52.1 | 76.8 | 0 | 9,062 (6,938) |
| 2023 | 1,943,946 | 80.3 | 8.8 | 0 | 19.7 | 100.0 | 100 | 50.4 | 73.3 | 0 | 7,840 (6,404) |
| 2024 | 2,292,800 | 88.2 | 4.7 | 0 | 11.8 | 100.0 | 100 | 47.6 | 78.4 | 0 | 9,080 (2 = MLK) |
| 2025 | 2,320,196 | 88.7 | 5.1 | 0 | 11.3 | 100.0 | 59 | 51.1 | 78.0 | 0 | 9,656 (8,302) |

All files: 21 columns as 2024 (bid_size/ask_size/volume/OI/greeks/IV/mark/last present; **no
timestamps**), sizes positive on 100% of usable quotes, zero `last`/`mark` NaN, zero
expiration-before-date.

## 5. Prior-day contract availability — structural regime change in 2023

`entry_and_prior` (entry quotes usable AND prior-session quotes valid for both legs × both sides):
**2020 231 → 2021 228 → 2022 224 → 2023 68 → 2024 63 → 2025 58** (dates with any leg's prior quote
valid: 239 / 230 / 225 / 69 / 64 / 60). Cause (verified in 2024: 361 of 363 front-prev misses):
the chosen front expiry (14–21 DTE earliest) is frequently a **newly listed expiry** that did not
exist in the previous session's file — e.g. 2024-01-03 picks Wed 2024-01-17; on 2024-01-02 the
file holds 01-16 / 01-19 / 01-26… but not 01-17. In 2020–2022 SPY's weekly/monthly expiries were
already listed weeks ahead, so prior quotes exist. Consequence: the frozen carry idea's prior-day
signal (FREEZE.md) is only available for ~23–27 % of windows from 2023 on — a real sample-size
limit for any prior-quote-conditioned strategy, not a bug; first window of each year also lacks a
same-year prior (prev set NaT by design, 1 window/year).

## 6. Files and exact locations

Work dir `C:\USA Trading\backtests\spy_lab_history_20261221\`:

- **Downloaded Parquet (preserved):** `options_2020.parquet` (59,100,008 B) ·
  `options_2021.parquet` (64,071,426 B) · `options_2022.parquet` (57,070,606 B) ·
  `options_2023.parquet` (47,343,699 B) · `options_2025.parquet` (58,216,546 B) — 285.8 MB.
  **2024 stays** at `C:\USA Trading\backtests\spy_2024_pilot_20261220\options_2024.parquet`
  (56,948,550 B, read by `history.py 2024` via its original-dir fallback).
- **Coverage outputs:** `coverage_{2020,2021,2022,2023,2024,2025}.csv` (per-window/per-side
  audit details; same 41-column schema, includes prev/entry/exit ids, bid/ask, sizes, ok flags),
  `coverage_2024_summary.csv`, `coverage_2020_summary.csv`,
  `coverage_2021_2022_2023_2025_summary.csv`, **combined** `coverage_annual_summary.csv`,
  `coverage_diagnostics.csv`, `quote_quality_annual.csv`, `diag_out.txt`.
- **Code:** unmodified bundle files + the one-line `pilot.py` fix (line 31) and
  `annual_diagnostics.py` (combines summaries & quality diagnostics).
- Report: this file (`C:\USA Trading\docs\SPY_HISTORY_2020_2025_COVERAGE.md`).

## 7. Discrepancies / caveats

1. `pilot.py` hard-coded 2024-year assertion — fixed (above); otherwise no Codex file edited.
2. 2020 file missing 2020-06-23 (vendor gap); 2025 file ends 2025-12-12 (dataset end) → missing
   windows/exits counted missing, never zero-filled; 2022's 2 missing anchors left missing.
3. Prior-day availability collapse from 2023 (newly-listed front expiries) — an availability
   limit for prior-quote signals, quantified above.
4. 2021/2022 files contain a small number of crossed quotes (already excluded by ok).
5. Coverage/observation only — no P&L, no strategy change, 2024 development results kept
   separate; availability for future separately frozen strategies only.
