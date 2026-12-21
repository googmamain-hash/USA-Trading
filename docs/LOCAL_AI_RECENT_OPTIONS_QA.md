# LOCAL AI RECENT-PERIOD OPTIONS COVERAGE QA — 20 December 2026

Bounded pilot: 27 matched pairs / 54 historical sessions (all 2024–2026) from `recent.csv`,
using the authorized free LSE provider. Run dir: **`backtests/local_ai_recent_options_20261220/`**
(234 files; `pilot.csv` = byte-identical copy of `recent.csv`; `pilot_check.py` = byte-identical
unmodified checker). Constraints honored: no substitutions, no P&L from missing prices, no
strategy/threshold change, no subscription, no orders, no schedules, no trading-system edits,
**no expansion beyond the 54 sessions**.

## 1. Quota (checked before downloading — sufficient, never deferred)

| | before | after | consumed |
|---|---:|---:|---:|
| rows today | 11,813,962 / 12,500,000 (686k left) | 11,981,034 / 12,500,000 (519k left) | **+167,072** (est. ≈50k — provider counts listings/rows higher) |
| weekly bytes | 920,798,816 | 926,000,865 / 13.42 GB | **+5.20 MB** |
| calls | — | ~242 total (build 209, probes 13+3+14, usage 3) | throttled ≥1.1 s, **0 rate-limits** |

## 2. Coverage — overall (54 sessions, 27 pairs)

`pilot_check.py` (unmodified) → **PARTIAL 46, NO_LISTINGS 8**;
0 COMPLETE, 0 INPUT_MISSING, 0 SPOT_INCOMPLETE, 0 BAD_PAIR, **0 IDENTITY_CONFLICT, 0 NO_BRACKET**
(every selected listing bracketed the 09:40 unadjusted spot open; identities matched the symbol).

| metric | value |
|---|---:|
| entry coverage (both legs print at 09:40, open>0 & vol>0) | **33 / 54 (61%)** |
| exit coverage (both legs at 15:40) | **13 / 54 (24%)** |
| both endpoints on one session | **11 / 54 (20%)** |
| full 13 checkpoints | **0 / 54** |
| matched event+control pairs complete | **0 / 27** (both dates with both endpoints: 2/27) |
| dual-leg checkpoint minutes covered (pilot_check) | **185 / 702 (26.4%)** |
| median traded minutes, both legs (C / P) | **74.5** (211.0 / 110.5) |

## 3. By year (entry-day year; pairs grouped by event year)

| year | sessions / pairs | entry | exit | both endpoints | full-13 | matched pairs | median traded min (both) | missing |
|---|---|---|---|---|---|---|---|---|
| 2024 | 21 / 8 | **19/21 (90%)** | 8/21 | 8/21 | 0 | 0/8 | 140.0 | 0 |
| 2025 | 13 / 9 | 7/13 (54%) | 5/13 | 3/13 | 0 | 0/9 | 89.0 | 0 |
| 2026 | 20 / 10 | 7/20 (35%) | **0/20** | 0/20 | 0 | 0/10 | **2.0** | **8 NO_LISTINGS** |

## 4. By stock (session counts; entry/exit/both endpoints; median both-leg traded minutes)

| symbol | sess | entry | exit | both | median (C / P) | missing |
|---|---:|---:|---:|---:|---:|---|
| AAPL | 6 | 5 | 3 | 3 | 247.0 (328 / 302.5) | — |
| AMD | 6 | 4 | 1 | 1 | 71.0 (192.5 / 102) | 1 NO_LISTINGS |
| AMZN | 4 | 3 | 2 | 1 | 101.5 (295 / 128) | — |
| AVGO | 6 | 3 | 2 | 2 | 44.0 (129 / 82.5) | 1 NO_LISTINGS |
| GOOGL | 6 | 3 | 0 | 0 | 71.5 (216 / 118.5) | 1 NO_LISTINGS |
| META | 6 | 3 | 1 | 1 | 56.5 (149.5 / 93.5) | 1 NO_LISTINGS |
| MSFT | 2 | 2 | 0 | 0 | 33.0 (129.5 / 57) | — |
| MU | 6 | 1 | 0 | 0 | 5.5 (55 / 25.5) | 2 NO_LISTINGS |
| NVDA | 6 | 5 | 3 | 3 | 202.5 (349 / 221.5) | 1 NO_LISTINGS |
| TSLA | 6 | 4 | 1 | 0 | 160.5 (323 / 181.5) | 1 NO_LISTINGS |

(GOOGL exit 0/6, both 0/6.)

## 5. Missing data and reasons

- **8 NO_LISTINGS (the only missing class):** provider returns `listed_date = null` on **100% of
  contracts** for expiries in **2026-11-18 → 2026-12-21** (e.g. NVDA 2026-11-18: 0/180; TSLA
  2026-12-16: 0/218; META 2026-12-21: 0/334; MU 2026-11-25: 0/422; `delisted_date` present).
  Under the brief's formula (`listed_at_entry = 1 iff listed_date <= entry day`) no contract is
  eligible → NO_LISTINGS. **No proxy was substituted** (no `tick_first`/trade-date inference);
  a provider metadata gap, not a true absence of listings.
- **46 PARTIAL:** files present, strike selected, but fewer than 13 grid minutes had BOTH legs
  print (open>0 & volume>0). Best session `AAPL_2025-08-07` = 12/13. OTM legs print at only a few
  checkpoints — the trade-minute sparsity established in the historical pilot persists in 2024–26.
- No rejections (0 identity conflicts, 0 no-bracket), no SPOT_INCOMPLETE, no bad legs.

## 6. Is recent coverage significantly better than the original (2017–2023) pilot?

| metric | original pilot (38 sessions) | recent pilot (54 sessions) |
|---|---:|---:|
| entry (09:40) | n/a (endpoints only) | 61% |
| both endpoints | 5/38 (13%) | 11/54 (20%) |
| dual-leg checkpoints | 88/494 (17.8%) | 185/702 (26.4%) |
| full-13 sessions | 0/38 | 0/54 |
| complete pairs | 0/19 | 0/27 |
| empty/blocked stems | 1 (META identity) | 8 (listed_date metadata gap) |

**Verdict: modestly better where it works (entry 61%, checkpoint share 26%, 2024 best year with
90% entry and 38% both-endpoints), but NOT sufficient:** the frozen 13-checkpoint dual-leg
structure still yields **zero complete sessions**, exits remain the weakest link (24% overall,
0% in 2026), and the provider's 2026 metadata gap now blocks the most recent expiries outright.
The same trade-minute-sparsity root cause applies. Full 512-pair study on this data remains
**not feasible as specified**.

## 7. Provider inventory for expiration-based options research (objective 6)

| item | verdict | evidence |
|---|---|---|
| historical **daily option OHLC** | **YES** | `data=candles, timeframe=1d` → columns time, open, high, low, close, volume, trades; old OSI `AAPL  240405C00170000` returned 22/22 rows for the full 2024-03-06→04-05 window; recent 2026-06-22 OSI only 9 rows (series starts 2026-06-09) |
| historical **option volume** | **YES** | volume + trades nonzero 22/22 old, 9/9 recent (e.g. 2024-03-06: vol 3132, trades 720) |
| **expiration-day underlying settlement** | **YES (close)** | stock 1d `adjusted=false` gives expiry-day OHLC; AAPL 2026-06-22 close 295.65. Note: stock options settle to the close; AM-settled index options settle to the open (different series) |
| historical **strike listings** | **YES with metadata gap** | pairs(underlying, expiry) → listed_date/delisted_date on 164/164 (2017-01-20) and 98/98 (2026-06-22); null on 100% for 2026-11-18→12-21 |
| **corporate-action adjustments** | **PARTIAL** | per-contract `splits` flag exists (all empty in probed listings); adjusted=true/false price difference proven across NVDA 2024-06-10 10:1 (1207.80 raw vs 120.78 adjusted pre-split; identical post-split); no dedicated endpoint (/v3/corporate_actions, /splits, /dividends → 404) |
| **index option settlement type** | **NO** | no settle/AM/PM field in pairs or /v3/options/chain (SPX 9,620 contracts, keys listed — none); Robinhood live chains expose `settle_on_open` (SPX AM, SPXW PM) live-only; OCC is the historical authority and is not free |

## 8. Compliance

No option profits computed from missing/substituted prices; no fills or backfills; pilot rows and
checker untouched (sha256 recorded in run notes); no strategy/threshold edits; no subscription; no
orders; no new schedules; no running-system changes; provider throttled; no API key in any output;
exactly the 54 recent stems built. Deviations documented: (i) NO_LISTINGS stems got
contracts.csv+empty bars.parquet so `pilot_check` reports NO_LISTINGS (not INPUT_MISSING);
(ii) inventory probes used a few more read-only calls than "one or two"; (iii) us_options exports
carry the provider's `x-lse3-adjusted=1` header (no adjusted param exists for options), same as
Phase 3. Files: `per_stem.csv`, `per_pair.csv`, `aggregates.json`, `inventory.json`, provenance
per stem with every request path+params (no key), `pilot_check_stdout.txt`, `run_qa_notes.txt`.
