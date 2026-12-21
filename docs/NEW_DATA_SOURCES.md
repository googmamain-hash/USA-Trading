# NEW DATA SOURCES — inventory (US historical market-data lanes)

Maintained as new free/authorized sources are downloaded. Each entry lists: source + URL, local
storage, status/size, format + tables, columns + types, date range, symbol/record counts,
frequency/timezone, which fields exist (bid/ask/IV/greeks/volume/OI), limitations + corporate
actions, licensing, and query commands. **No strategy optimization or backtests from these yet.**

---

## 1. DoltHub `post-no-preference/options` (historical EOD option chains + volatility history) — COMPLETE

- **Source / URL:** https://www.dolthub.com/repositories/post-no-preference/options (Dolt database;
  SQL API: `https://www.dolthub.com/api/v1alpha1/post-no-preference/options/master?q=<sql>` — times out on aggregates)
- **Local storage:** `C:\USA Trading\data\dolt\options\` — **3.7 GB** on disk (`dolt clone --depth 1`, exit 0, queryable; CLI at `C:\USA Trading\.tools\dolt\dolt-windows-amd64\bin\dolt.exe`)
- **Download status:** **COMPLETE** (first attempt was killed at 478 s with 1.2 GB partial removed; restarted `--depth 1` + persist, finished full)
- **Format / tables:** Dolt (MySQL-compatible, query locally with `dolt sql`) → `option_chain`, `volatility_history`
- **Columns + types (verified locally):**
  - `option_chain` (13): date date (PK), act_symbol varchar(64) (PK), expiration date (PK), strike decimal(7,2) (PK), call_put varchar(64) (PK), bid decimal(7,2), ask decimal(7,2), vol decimal(5,4) **= implied volatility**, delta decimal(5,4), gamma decimal(5,4), theta decimal(5,4), vega decimal(5,4), rho decimal(5,4)
  - `volatility_history` (16): date date (PK), act_symbol varchar(64) (PK), hv_current, hv_week_ago, hv_month_ago, hv_year_high decimal(5,4), hv_year_high_date date, hv_year_low decimal(5,4), hv_year_low_date date, iv_current, iv_week_ago, iv_month_ago, iv_year_high decimal(5,4), iv_year_high_date date, iv_year_low decimal(5,4), iv_year_low_date date
- **Earliest / latest dates:**
  - `option_chain`: **2019-02-09 → 2026-12-18** (latest trading day; repo updated daily)
  - `volatility_history`: 2019-02-09 → 2026-12-18
- **Symbols / records (local SQL):**
  - `option_chain`: **125,623,316 rows**, **2,348 distinct symbols**
  - per year rows / distinct dates: 2019 1.70M / 48 · 2020 12.82M / 155 · 2021 14.66M / 156 · 2022 14.08M / 151 · 2023 14.35M / 155 · 2024 16.17M / 183 · 2025 23.67M / 259 · 2026 28.17M / 248
  - `volatility_history`: 2,037,837 rows, 2,356 symbols
- **Frequency / timestamps:** **EOD snapshot**; DATE only (no intraday time, no timezone).
  Coverage phases (verified): 2019 = weekly (~48 dates/yr; e.g. Saturday 2019-02-09 has 26,514 rows while weekday 2019-03-01 has 0 → **`date` is a snapshot date, not a trading session**) → 2020–2023 = ~Mon/Wed/Fri (150–156 dates/yr; June ≈ 12–14 dates) → 2024 mixed (183) → 2025–2026 ≈ daily (259 / 248).
- **Field availability:** bid **YES**, ask **YES**, IV **YES** (`vol`), greeks **YES** (delta/gamma/theta/vega/rho); volume **NO**, open interest **NO**, underlying price **NO** (no such columns). Quality sample 2024-06-14: 104,156 rows, **0 null bid, 0 null ask, 9 crossed (bid>ask, 0.009%), 2 zero/zero**.
- **Coverage shape:** **trimmed chains** — verified AAPL 2026-12-18: 4 expirations (2026-12-31, 2027-01-15, 2027-01-29, 2027-02-19), strikes 235–440, ~198 rows/day. Universe per README: SPDR market/sector/industry ETFs + SPY/MDY/SPSM components; our Ten + SPY + QQQ present on the latest date.
- **Limitations / corporate actions:** EOD only (not NBBO, not synchronized); trimmed expirations + near-money strikes → not for full-skew/OI work; **no corporate-action fields** — adjust with `post-no-preference/stocks` split table by ex_date; symbol identity by current ticker; no underlying price (join `stocks.ohlcv`); web SQL API times out on aggregate queries → use the local clone.
- **Licensing:** facts public domain; selection/arrangement CC BY-SA 4.0 (LICENSE.md in repo)
- **Query commands (verified):**
  - `cd "C:/USA Trading/data/dolt/options" && "C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe" sql -q "select * from option_chain where date='2026-12-18' and act_symbol='SPY' limit 10"`
  - `dolt sql -q "select count(*) n, count(distinct act_symbol) syms from option_chain where date='2024-06-14'"`
  - `dolt sql -q "select * from volatility_history where act_symbol='AAPL' order by date desc limit 5"`

---

## 2. DoltHub `post-no-preference/rates` (US Treasury interpolated yield curve) — COMPLETE

- **Source / URL:** https://www.dolthub.com/repositories/post-no-preference/rates (Dolt database)
- **Local storage:** `C:\USA Trading\data\dolt\rates\` (dolt clone `--depth 1`, 616 KB)
- **Download status:** **COMPLETE** (clone exit 0, queryable)
- **Format / tables:** Dolt (MySQL-compatible) → `us_treasury` (1 table)
- **Columns + types:** date (date), 1_month, 2_month, 3_month, 6_month, 1_year, 2_year, 3_year,
  5_year, 7_year, 10_year, 20_year, 30_year (yields, numeric; NULLs in early years for missing
  tenors) — EOD.
- **Date range:** 1990-01-02 → 2026-12-18 (latest trading day)
- **Counts:** 9,233 rows; single curve (no symbol dimension)
- **Frequency / timezone:** daily business-day closes; date only
- **Field availability:** not an options source (no bid/ask/IV/greeks/volume/OI) — risk-free rate
  curve for option pricing / discounting
- **Limitations / corporate actions:** interpolated yields (per README: "interpolated interest
  rates for US Treasury bills, notes, and bonds"); early-year tenors NULL; no intraday
- **Licensing:** facts public domain; selection/arrangement CC BY-SA 4.0 (LICENSE.md in repo)
- **Query commands (verified):**
  - `cd "C:/USA Trading/data/dolt/rates" && "C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe" sql -q "select count(*) n, min(date) mn, max(date) mx from us_treasury"`
  - `dolt sql -q "select * from us_treasury where date='2026-12-18'"`

---

## 3. DoltHub `post-no-preference/earnings` (earnings calendar, EPS, estimates, statements) — COMPLETE

- **Source / URL:** https://www.dolthub.com/repositories/post-no-preference/earnings (Dolt database)
- **Local storage:** `C:\USA Trading\data\dolt\earnings\` — **533 MB** (`dolt clone --depth 1`, exit 0, queryable)
- **Download status:** **COMPLETE**
- **Format / tables:** Dolt (MySQL-compatible) → 10 tables: `earnings_calendar`, `eps_history`,
  `eps_estimate`, `sales_estimate`, `income_statement`, `cash_flow_statement`,
  `balance_sheet_assets`, `balance_sheet_equity`, `balance_sheet_liabilities`, `rank_score`
- **Columns + types:**
  - `earnings_calendar`: act_symbol varchar(64), date date, when text  [values: "Before market open" 39,990 / "After market close" 51,513 / NULL 31,238]
  - `eps_history`: act_symbol varchar(64), period_end_date date, reported decimal(16,2), estimate decimal(16,2)
  - `eps_estimate`: date date, act_symbol varchar(64), period varchar(64), period_end_date date, consensus decimal(7,2), recent decimal(7,2), count smallint, high decimal(7,2), low decimal(7,2), year_ago decimal(7,2)
  - `sales_estimate`: date date, act_symbol varchar(64), period varchar(64), period_end_date date, consensus bigint, count smallint, high bigint, low bigint, year_ago bigint
  - `income_statement` (22 cols): act_symbol varchar(64), date date, period varchar(64), sales, cost_of_goods, gross_profit, selling_administrative_depreciation_amortization_expenses, income_after_depreciation_and_amortization, non_operating_income, interest_expense, pretax_income, income_taxes, minority_interest, investment_gains, other_income, income_from_continuing_operations, extras_and_discontinued_operations, net_income, income_before_depreciation_and_amortization, depreciation_and_amortization, average_shares (decimal(24,0)), diluted_eps_before_non_recurring_items, diluted_net_eps (decimal(16,2))
  - `cash_flow_statement` (24 cols): act_symbol, date, period + net_income, depreciation_amortization_and_depletion, net_change_from_assets, net_cash_from_discontinued_operations, other_operating_activities, net_cash_from_operating_activities, property_and_equipment, acquisition_of_subsidiaries, investments, other_investing_activities, net_cash_from_investing_activities, issuance_of_capital_stock, issuance_of_debt, increase_short_term_debt, payment_of_dividends_and_other_distributions, other_financing_activities, net_cash_from_financing_activities, effect_of_exchange_rate_changes, net_change_in_cash_and_equivalents, cash_at_beginning_of_period, cash_at_end_of_period (decimal(24,0)), diluted_net_eps (decimal(16,2))
  - `balance_sheet_assets` (15 cols): date, act_symbol, period + cash_and_equivalents, receivables, notes_receivable, inventories, other_current_assets, total_current_assets, net_property_and_equipment, investments_and_advances, other_non_current_assets, deferred_charges, intangibles, deposits_and_other_assets, total_assets (decimal(24,0))
  - `balance_sheet_equity` (12 cols): act_symbol, date, period + preferred_stock, common_stock, capital_surplus, retained_earnings, other_equity, treasury_stock, total_equity, total_liabilities_and_equity, shares_outstanding (decimal(24,0)), book_value_per_share (decimal(16,2))
  - `balance_sheet_liabilities` (17 cols): act_symbol, date, period + notes_payable, accounts_payable, current_portion_long_term_debt, current_portion_capital_leases, accrued_expenses, income_taxes_payable, other_current_liabilities, total_current_liabilities, mortgages, deferred_taxes_or_income, convertible_debt, long_term_debt, non_current_capital_leases, other_non_current_liabilities, minority_interest, total_liabilities (decimal(24,0))
  - `rank_score` (6 text cols): date date, act_symbol varchar(64), rank, value, growth, momentum, vgm (text)
- **Date ranges / counts (local SQL):**
  - `earnings_calendar`: **2020-01-22 → 2027-01-29** (includes scheduled future announcements), 122,741 rows, **7,475 symbols** (2024: 19,724; 2025: 18,033; 2026: 17,893; 2027: 529)
  - `eps_history`: 2016-07-31 → 2026-10-31, 172,651 rows, 7,138 symbols
  - `eps_estimate`: 2017-10-26 → 2026-12-07, 7,283,220 rows; `sales_estimate`: same span, 7,283,220 rows
  - `income_statement`: 2012-10-31 → 2026-11-30, 281,216 rows, 9,589 symbols; `cash_flow_statement`: 184,862 rows, 9,815 symbols; `balance_sheet_*`: ~295k rows each, 10,276 symbols; `rank_score`: 1,820,805 rows, 7,138 symbols, 2017-10-26 → 2026-12-07
- **Frequency / timezone:** event dates / period-end dates; date granularity only (no intraday time; `when` gives BMO/AMC bucket, NULL 25%)
- **Field availability:** no bid/ask/IV/greeks/volume/OI (not an options source) — supplies the **announcement schedule archive** (actual + upcoming dates, BMO/AMC), reported vs estimated EPS, consensus estimates, and full statements
- **Limitations / corporate actions:** calendar NULL `when` on ~31k rows; symbol identity is by current ticker (renames such as FB→META need mapping); no corporate-action adjustment flags; eps_history = reported vs estimate EPS may differ from adjusted-EPS definitions used elsewhere
- **Licensing:** facts public domain; selection/arrangement CC BY-SA 4.0 (LICENSE.md in repo; AGENT.md also present)
- **Query commands (verified):**
  - `cd "C:/USA Trading/data/dolt/earnings" && "C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe" sql -q "select * from earnings_calendar where act_symbol='AAPL' and date between '2024-01-01' and '2024-12-31'"`
  - `dolt sql -q "select * from eps_history where act_symbol='NVDA' order by period_end_date desc limit 8"`

---

## 4. DoltHub `post-no-preference/stocks` (daily OHLCV + dividends + splits + symbol master) — COMPLETE

- **Source / URL:** https://www.dolthub.com/repositories/post-no-preference/stocks (Dolt database)
- **Local storage:** `C:\USA Trading\data\dolt\stocks\` — **754 MB** (`dolt clone --depth 1`, exit 0, queryable)
- **Download status:** **COMPLETE**
- **Format / tables:** Dolt (MySQL-compatible) → 4 tables: `ohlcv`, `dividend`, `split`, `symbol`
- **Columns + types:**
  - `ohlcv`: date date, act_symbol varchar(64), open decimal(14,4), high decimal(14,4), low decimal(14,4), close decimal(14,4), volume bigint
  - `dividend`: act_symbol varchar(64), ex_date date, amount decimal(10,5)
  - `split`: act_symbol varchar(64), ex_date date, to_factor decimal(10,5), for_factor decimal(10,5)
  - `symbol`: act_symbol varchar(64), security_name text, listing_exchange text, market_category text, is_etf tinyint, round_lot_size int, is_test_issue tinyint, financial_status text, cqs_symbol text, nasdaq_symbol text, is_next_shares tinyint, last_seen date
- **Date ranges / counts (local SQL):**
  - `ohlcv`: **2011-01-03 → 2026-12-18**, **29,910,403 rows**, **22,115 symbols**
  - `dividend`: 1970-01-19 → 2026-12-18, 510,273 rows, 10,946 symbols
  - `split`: 2014-03-28 → 2026-12-18, 4,445 rows, 2,834 symbols (NVDA verified: 2024-06-10 10→1, 2021-07-20 4→1)
  - `symbol`: 24,705 rows, 7,683 ETFs, last_seen 2017-10-26 → 2026-12-19 (current + delisted master)
- **Frequency / timestamps:** daily OHLCV (one row per symbol/session, NO intraday, no time-of-day, no timezone field — date only); dividends/splits are ex-date events
- **Field availability:** only OHLCV + corp actions + symbol metadata — **no bid/ask, IV, greeks, OI** (not an options source; equity spot/reference lane)
- **Corporate-action handling:** **`ohlcv` is RAW / unadjusted** — verified NVDA 2024-06-06 close 1209.98 vs 2024-06-10 close 121.79 across the 10:1 split; splits and cash dividends available separately (adjust via `split.to_factor/for_factor` by ex_date; dividends per share ex_date). No adjustment factor table — must join externally.
- **Limitations:** split table begins 2014-03-28 (pre-2014 splits not present → adjust pre-2014 history carefully); dividends reach back to 1970; symbol master includes delisted firms via `last_seen`; ADR/ETF flags via `is_etf`/`market_category`; no corporate parent-age info; volume in shares (bigint)
- **Licensing:** facts public domain; selection/arrangement CC BY-SA 4.0 (LICENSE.md in repo; AGENT.md = dolt operations guide)
- **Query commands (verified):**
  - `cd "C:/USA Trading/data/dolt/stocks" && "C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe" sql -q "select * from ohlcv where act_symbol='AAPL' order by date desc limit 5"`
  - `dolt sql -q "select * from split where act_symbol='NVDA' order by ex_date desc"`
  - `dolt sql -q "select count(*) n, count(distinct act_symbol) syms from ohlcv where date='2026-12-18'"`

---

_Sources queued (pending; each will be added as its own section when downloaded):_
- Cboe historical volume archives (1995+ .xls) — pending
- (Kaggle SPY/TSLA/AAPL/NVDA/QQQ EOD 2020-2022 — needs Kaggle login; not downloaded)
- (optionsDX free EOD — needs account checkout; not downloaded)
