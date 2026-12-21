# QQQ / IWM EOD option chains + ETF underlying prices (21 Dec 2026)

Source: **https://github.com/anahatsingh-ui/options-dataset-hist** (preservation mirror of the
Philipp D. Dubach options EOD dataset; MIT, © 2025 Philipp D. Dubach). Same family as the SPY
files (`docs/SPY_2024_OPTIONS_PILOT.md`, `docs/SPY_HISTORY_2020_2025_COVERAGE.md`). Free, no
auth. Downloaded one yearly file at a time, PAR1-validated, raw write-once.

## Files (exact locations, sizes)

`C:\USA Trading\data\dubach\` — collector `data/collect_dubach_etfs.py`:

| file | bytes | | file | bytes |
|---|---:|---|---|---:|
| `qqq/options_2020.parquet` | 59,412,637 | | `iwm/options_2020.parquet` | 38,278,654 |
| `qqq/options_2021.parquet` | 74,224,966 | | `iwm/options_2021.parquet` | 47,748,887 |
| `qqq/options_2022.parquet` | 69,941,736 | | `iwm/options_2022.parquet` | 47,465,438 |
| `qqq/options_2023.parquet` | 71,647,343 | | `iwm/options_2023.parquet` | 42,289,198 |
| `qqq/options_2024.parquet` | 82,434,832 | | `iwm/options_2024.parquet` | 46,366,769 |
| `qqq/options_2025.parquet` | 85,765,453 | | `iwm/options_2025.parquet` | 43,819,833 |
| `qqq/underlying_prices.parquet` | 332,454 | | `iwm/underlying_prices.parquet` | 257,707 |
| `spy/underlying_prices.parquet` | 252,066 | | | |

Total **~709 MB** (CHAIN files) — disk fine (75 GB free). SPY option files stay where they were:
`backtests/spy_lab_history_20261221/options_{2020..2023,2025}.parquet` (21-column schema) and
`backtests/spy_2024_pilot_20261220/options_2024.parquet`.

## Schema note (differs from the SPY files)

QQQ/IWM files have **23 columns**: the 21 SPY columns (`contract_id, symbol, expiration, strike,
type, last, mark, bid, bid_size, ask, ask_size, volume, open_interest, date, implied_volatility,
delta, gamma, theta, vega, rho, in_the_money`) **plus `id` and `created_at`** (row-extraction
metadata from the mirror build; treat as non-market metadata, not a quote timestamp — same
caveat as SPY: no intraday quote timestamp). Underlying parquet: 12 cols (`id, symbol, date,
open, high, low, close, adjusted_close, volume, dividend_amount, split_coefficient, created_at`),
daily 1999-11-01 (QQQ) / 2000-05-26 (IWM) → 2025-12-15; SPY underlying 1999-11-01 → 2025-12-12.

## Coverage & quote quality (ok = bid>0 & ask≥bid & spread≤20% of mid; OI/vol share on ok)

| etf | year | rows | dates | first → last | ok% | bid≤0% | ask<bid | OI>0% | vol>0% | dups |
|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| QQQ | 2020 | 1,490,246 | 252 | 01-02 → 12-31 | 84.5 | 3.9 | 1 | 75.8 | 35.9 | 0 |
| QQQ | 2021 | 1,815,366 | 251 | 01-04 → 12-31 | 85.7 | 5.3 | 0 | 76.1 | 37.8 | 0 |
| QQQ | 2022 | 1,696,646 | 251 | 01-03 → 12-30 | 84.1 | 7.2 | 0 | 78.2 | 52.0 | 0 |
| QQQ | 2023 | 1,712,828 | 250 | 01-03 → 12-29 | 83.5 | 8.4 | 0 | 74.6 | 47.5 | 0 |
| QQQ | 2024 | 1,958,960 | 252 | 01-02 → 12-31 | 81.0 | 7.0 | 0 | 73.4 | 43.2 | 0 |
| QQQ | 2025 | 2,000,800 | 239 | 01-02 → 12-15 | 83.6 | 4.9 | 54 | 76.1 | 46.5 | 0 |
| IWM | 2020 | 1,013,070 | 252 | 01-02 → 12-31 | 82.9 | 6.6 | 0 | 72.5 | 31.1 | 0 |
| IWM | 2021 | 1,232,962 | 250 | 01-04 → 12-31 | 84.9 | 4.8 | 0 | 73.8 | 30.9 | 0 |
| IWM | 2022 | 1,232,592 | 251 | 01-03 → 12-30 | 80.8 | 7.7 | 1 | 72.6 | 39.6 | 0 |
| IWM | 2023 | 1,094,718 | 250 | 01-03 → 12-29 | 82.7 | 8.3 | 0 | 70.5 | 34.3 | 0 |
| IWM | 2024 | 1,188,822 | 251 | 01-02 → 12-31 | 84.5 | 6.5 | 0 | 75.0 | 40.1 | 0 |
| IWM | 2025 | 1,146,274 | 239 | 01-02 → 12-15 | 78.4 | 8.6 | 93 | 70.9 | 41.8 | 0 |

- **Date coverage:** session counts match the exchange calendar except:
  - **2020 (all three ETFs incl. SPY): the dataset omits 2020-06-23** (real session) — not SPY-specific.
  - **IWM 2024 omits 2024-10-09** (real session): 251 dates vs 252 calendar; QQQ 2024 is complete at 252 (and, unlike the SPY 2024 file, carries no 2024-01-15 MLK rows).
  - **2025 ends 2025-12-15** for QQQ/IWM (vs 2025-12-12 for SPY); files correctly exclude 2025-01-09 (Carter day of mourning).
- **No expirations before their date**, zero dup `(date, expiration, strike, type)`, LEAPS reach
  +2–3 years; crossed quotes are tiny (QQQ 2025: 54 rows; IWM 2025: 93; 2022/2020: 0–1).
- OI present on 70–78 % of usable quotes (median sizes same drill as SPY; sizes not
  independently attested). **No quote timestamp column** — same unverified "4 pm ET snapshot"
  provenance as SPY.

## What this unlocks (not yet run)

- EOD net-settlement / buy-write / put-spread families across **three ETFs** with true EOD
  volume + OI (the DoltHub stock option chains have neither).
- Cross-check of SPY-family results: the 2024 SPY double-calendar pilot can be repeated on QQQ
  and IWM (2020–2024 dev, 2025 holdout).
- The OI-based "flow" build-up classification (Monetry-style) now has volume+OI for
  SPY/QQQ/IWM only — single-stock OI history remains unavailable free.
- No strategy parameters changed; no new schedules; no purchases.
