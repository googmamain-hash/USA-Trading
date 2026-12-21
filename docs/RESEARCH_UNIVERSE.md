# RESEARCH UNIVERSE — cross-sectional coverage inventory — 20 December 2026

Purpose: inventory of all stocks that have **overlapping** historical (a) option chains,
(b) underlying prices, (c) earnings data and (d) financial statements, built from the four
local Dolt clones (`data/dolt/{options,stocks,earnings,rates}`, clone 2026-12-20).
Coverage reported separately by year. No strategy work; no orders; no subscriptions; no schedules.

## 1. Sources feeding the cross-section

| lane | source (local path) | span | symbols | rows |
|---|---|---|---:|---:|
| Options EOD chains | `data/dolt/options` → `option_chain` | 2019-02-09 → 2026-12-18 | **2,348** | 125,623,316 |
| Underlying daily prices | `data/dolt/stocks` → `ohlcv` | 2011-01-03 → 2026-12-18 | 22,115 | 29,910,403 |
| Earnings calendar (announcements) | `data/dolt/earnings` → `earnings_calendar` | 2020-01-22 → 2027-01-29 | 7,475 | 122,741 |
| EPS history (actual vs estimate) | `earnings` → `eps_history` | 2016-07-31 → 2026-10-31 | 7,138 | 172,651 |
| Financial statements (income) | `earnings` → `income_statement` | 2012-10-31 → 2026-11-30 | 9,589 | 281,216 |

## 2. Overlap tiers (whole span, any year)

All option symbols (2,348) and their overlap with each lane:

| tier | symbols | share of options universe |
|---|---:|---:|
| has options | 2,348 | 100% |
| + underlying ohlcv | **2,348** | 100.0% |
| + income statement | 2,312 | 98.5% |
| + EPS history | 2,288 | 97.4% |
| + earnings calendar | 2,253 | 95.9% |
| **ALL FOUR (core universe)** | **2,253** | **95.9%** |

Core universe = options ∩ ohlcv ∩ earnings_calendar ∩ income_statement.
Depth of core symbols (quarterly income-statement rows): ≥4q 2,228 · ≥8q **2,212** ·
≥12q 2,189 · ≥20q **2,008** (89.1%) · ≥40q **1,346** (59.8%).
Median core symbol: 5.7 option-years, 13.2 ohlcv-years, 6.2 calendar-years, 12.7 statement-years,
35.2 quarters.

## 3. Coverage by year (distinct symbols)

| year | option syms | + ohlcv | + calendar | + income stmt | + EPS hist | all-4 same year | core (any-year) present |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2019 | 1,683 | 1,683 | **0**¹ | 1,629 | 1,624 | **0**¹ | 1,599 |
| 2020 | 1,723 | 1,723 | 1,607 | 1,638 | 1,625 | 1,571 | 1,672 |
| 2021 | 1,597 | 1,597 | 1,499 | 1,498 | 1,495 | 1,448 | 1,561 |
| 2022 | 1,605 | 1,605 | 1,551 | 1,545 | 1,504 | 1,536 | 1,570 |
| 2023 | 1,635 | 1,635 | 1,593 | 1,583 | 1,542 | 1,581 | 1,598 |
| 2024 | 1,612 | 1,611 | 1,567 | 1,561 | 1,525 | 1,557 | 1,578 |
| 2025 | 1,599 | 1,596 | 1,554 | 1,546 | 1,518 | 1,543 | 1,565 |
| 2026 | 1,643 | 1,642 | 1,597 | 1,579 | 1,539 | 1,576 | 1,607 |

¹ `earnings_calendar` starts 2020-01-22, so no calendar rows exist in 2019 — 2019 shows 0 in the
same-year all-4 column; use the last column (core symbols trading options that year) instead.
Sources: `universe_by_year.csv` / `universe_coverage.py` in `backtests/local_ai_dolt_20261220/`.

## 4. Universe churn and bias

- **First option year:** 2019: 1,599 · 2020: 93 · 2021: 77 · 2022: 87 · 2023: 112 · 2024: 92 ·
  2025: 74 · 2026: 119. **Last option year:** 2019: 18 · 2020: 181 · 2021: 76 · 2022: 87 ·
  2023: 110 · 2024: 91 · 2025: 83 · 2026: 1,607.
- Options coverage is the publisher's selection (per README: SPDR ETFs + SPY/MDY/SPSM components
  — ~1.6–1.7k names per year), NOT the full listed-options market. Snapshot dates are
  weekly in 2019, mostly M/W/F 2020–23, near-daily 2025–26 (see NEW_DATA_SOURCES.md §1).
  Any cross-sectional statistic carries this availability-selection + snapshot-cadence bias.
- The 20 `is_etf=1` flags inside the core are **ticker-reuse artefacts** (e.g. `ACOR` now maps to
  "Allspring Large Cap Core Fund"); the core contains no true ETFs because funds have no
  earnings/statements. Delisted-company symbols may be reused → symbol metadata must be
  date-matched (`stocks.symbol.last_seen`).

## 5. Sector / industry classification availability

- **Not present in any downloaded database.** `information_schema` scan of `earnings` and
  `stocks`: zero columns matching sector / industry / SIC. `stocks.symbol` carries only
  `security_name`, `listing_exchange` (core: NYSE 1,346 · NASDAQ 878 · BATS 8 · NYSE MKT 8 ·
  NYSE ARCA 7 · TXSE 6), `market_category`, `is_etf`, `is_test_issue`, `financial_status`,
  `round_lot_size`, `cqs_symbol`, `nasdaq_symbol`, `is_next_shares`, `last_seen`.
- ETF membership is not available either (the SPDR sector ETFs XLE/XLF/XLV… appear in the
  options universe, but no constituents table exists here).
- Free options to add classification (not done, read-only note): SEC EDGAR SIC codes via the
  company submissions API (already a free lane we use for EDGAR), or membership mapping from a
  public ETF holdings file; both need a new fetch and were not performed.

## 6. Deliverable files

- `backtests/local_ai_dolt_20261220/universe_core_inventory.csv` — per-symbol inventory of the
  2,253 core names: option years first/last/rows, ohlcv first/last/rows, calendar years/rows,
  income-statement years/rows/quarters, EPS-history years/rows, `is_etf`, `listing_exchange`.
- `universe_by_year.csv`, `universe_opt.csv`, `universe_ohl.csv`, `universe_cal.csv`,
  `universe_inc.csv`, `universe_ehist.csv`, `universe_inc_qtr_counts.csv`, `universe_symbol.csv`
  (the raw aggregation tables) — all under `backtests/local_ai_dolt_20261220/`.
- Code: `universe_coverage.py` and `universe_core_inventory.py` (rerunnable).
