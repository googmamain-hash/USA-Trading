# FUNDAMENTAL DATA AUDIT — 20 December 2026

Scope: the three newly downloaded DoltHub databases (`data/dolt/earnings/` 533 MB,
`data/dolt/stocks/` 754 MB, `data/dolt/rates/` 616 KB; all local Dolt clones, `--depth 1`,
queried with `dolt sql` 2026-12-20). Publisher post-no-preference; facts public domain,
arrangement CC BY-SA 4.0. This audit answers, precisely, what historical fundamental information
exists, how it is keyed in time, and where look-ahead / restatement / missing-data /
survivorship risks sit. No backtest, no order, no strategy change.

## 1. Field-by-field availability

| Requested item | Where it lives | What is actually available |
|---|---|---|
| **Revenue** | `income_statement.sales` (Quarter/Year rows) + `sales_estimate.consensus` | quarterly + annual actuals, 281,216 rows, 7,223 null (2.6%); estimates for 4 horizons, 7,283,220 rows |
| **Operating income** | `income_statement.income_after_depreciation_and_amortization` (operating-income line after D&A; `gross_profit` and `income_before_depreciation_and_amortization` also present) | 281,216 rows, 7,000 null (2.5%); no literal column named "operating_income" |
| **Operating margin** | **not stored** — derive `income_after_depreciation_and_amortization / sales`; both non-null on **273,973 / 281,216 (97.4%)** | computed field only |
| **Net income** | `income_statement.net_income` (2,374 null = 0.8%) — prefer this; `cash_flow_statement.net_income` has 6,690 null (3.6%) and **177 symbols entirely null (e.g. AAPL)** | quarterly + annual |
| **Free cash flow** | **not stored** — derive `net_cash_from_operating_activities + property_and_equipment` (capex is negative, e.g. AAPL −2.242B); both non-null on **169,527 / 184,862 (91.7%)**; CFO null 5,329 (2.9%), capex null 15,194 (8.2%) | derived field only |
| **Total debt** | **no single column** — sum components of `balance_sheet_liabilities`: `notes_payable`, `current_portion_long_term_debt`, `current_portion_capital_leases`, `mortgages`, `convertible_debt`, `long_term_debt`, `non_current_capital_leases`; `total_liabilities` exists (2,191 null = 0.7%); `long_term_debt` null 4.0%, `convertible_debt` null 6.6% | definition choices (leases? converts?) change the number |
| **Earnings estimates** | `eps_estimate`: `date` = **weekly snapshot date (453 of 483 dates are Sundays)**, `period` ∈ {Current Quarter, Next Quarter, Current Year, Next Year}, `period_end_date`, `consensus`, `recent`, `count`, `high`, `low`, `year_ago` | 7,283,220 rows; 7,138 symbols; **2017-10-26 → 2026-12-07**; 4 periods × ~1,820,805 rows; latest snapshot (2026-12-07): 14,972 rows / 3,743 symbols |
| **Actual earnings** | `eps_history`: `reported` vs `estimate`, keyed by `period_end_date` | 172,651 rows; 7,138 symbols; **2016-07-31 → 2026-10-31** (~4,000–5,000 symbols/yr) |
| **Historical estimate revisions** | **YES — weekly**, by differencing `eps_estimate` snapshots (`consensus`/`recent`/`count`/`high`/`low` per Sunday date; ~50–65 snapshot dates/yr) | no daily or intraday revisions; definition of `recent` is undocumented — verify before use |
| **Announcement dates and times** | `earnings_calendar`: `date`, `when` | 122,741 rows; 7,475 symbols; **2020-01-22 → 2027-01-29** (includes scheduled future announcements); `when` = "Before market open" 39,990 / "After market close" 51,513 / **NULL 31,238 (25.4%)**; date only, no clock time |
| **Filing dates** | **NOT PRESENT** — no filed/form/acceptance column in any earnings or stocks table (checked `information_schema.columns`: only `eps_history.reported` matched "report") | — |
| **Historical reporting availability** | only approximable: statement `date` is the **fiscal period end**, NOT the availability date | proof: AAPL `income_statement.date` 2026-09-30 vs `earnings_calendar` announcement 2026-11-02 (**33 days later**) |

## 2. Statement table structure, depth and missingness

- `income_statement` 281,216 rows / 9,589 symbols — `date` = fiscal period end,
  `period` ∈ {Quarter: 206,201; Year: 75,015}. Coverage by year (rows / symbols):
  2012 3,033/3,033 (annual only) · 2013 4,117 · 2014 4,398 · 2015 4,698 · 2016 13,682/4,940 ·
  2017 22,662/5,393 · 2018 22,963 · 2019 22,822 · 2020 22,312 · 2021 28,387/7,233 ·
  2022 30,063/7,316 · 2023 29,512/6,965 · 2024 28,248/6,523 · 2025 27,193/6,455 ·
  2026 17,126/5,824.
- `cash_flow_statement` 184,862 rows / 9,815 symbols · `balance_sheet_assets` 294,748 ·
  `balance_sheet_equity` 295,093 · `balance_sheet_liabilities` 295,091 (all from 2012-10-31,
  balance sheets 10,276 symbols) · `rank_score` 1,820,805 rows / 7,138 symbols
  (2017-10-26 → 2026-12-07: rank/value/growth/momentum/vgm text fields).
- Depth: symbols with ≥8 quarterly income rows 7,394; ≥40 quarters **2,169**.
- Null rates (whole table): IS sales 2.6%, op-income 2.5%, net_income 0.8%, diluted_net_eps 7.0%;
  CF CFO 2.9%, capex 8.2%; BS liabilities long_term_debt 4.0%, convertible_debt 6.6%,
  total_liabilities 0.7%. `eps_estimate` has no nulls reported in the sampled columns;
  `earnings_calendar.when` NULL 25.4%.

## 3. Look-ahead bias, restatement, missing and survivorship risks

1. **Period-end dating = look-ahead trap.** `income_statement.date` (and all statement tables)
   is the fiscal period end. Using a quarter at its `date` anticipates the publication by weeks
   (AAPL example: 33 days). Statements become "known" only on the `earnings_calendar` announcement
   date; use that date (and `when`, BMO/AMC → treat BMO as known before the open of that day,
   AMC after close) — never the period-end date.
2. **No filing timestamp / form type.** Announcement `date` + a coarse `when` bucket is the only
   availability evidence; 25.4% of `when` values are NULL (conservative default: assume after the
   close → first usable session is the next trading day). No 8-K/10-Q acceptance timestamps exist
   in these databases, and there is no distinction between the announcement and the call.
3. **Restatements are invisible.** Each period stores **one value** (the publisher's latest
   snapshot); there is no as-reported vs restated flag and — with depth-1 clones — no local Dolt
   commit history to reconstruct earlier versions. A statement figure may already include later
   restatements. Treat statement history as "current best estimate of each period", not "as known
   at the time". Pulling Dolt history (full clone or `dolt history` on a server) would be needed
   for versioned restatement checks.
4. **Missing values are structural in places.** 177 symbols have cash-flow `net_income` entirely
   null (AAPL example) → use `income_statement.net_income`; capex null 8.2% → FCF derivable on
   91.7% of rows; convertible debt null 6.6% → total-debt construction is incomplete for those
   issuers; `diluted_net_eps` null 7.0%.
5. **Row/date anomalies.** Example: AAPL has an `income_statement` "Year" row dated **2026-09-25**
   alongside the normal **2026-09-30** Year/Quarter rows with identical values → dedupe by
   (act_symbol, period, ≈period-end date) keeping the quarter-end; expect similar stray dates.
   `period` is only Quarter/Year labels — no fiscal-quarter numbering.
6. **Symbol identity / ticker reuse.** `stocks.symbol` is a current-symbol master: 24,705 rows
   include delisted names via `last_seen`, but some tickers were **reused** — e.g. `ANSS` now
   resolves to "Leverage Shares 1X Short Anthropic Daily ETF", `ACOR` to "Allspring Large Cap
   Core Fund" — so a delisted operating company's history may sit under a symbol whose current
   master entry is a different instrument (`is_etf=1` on 20 of the 2,253 core names is a reuse
   artefact, not an ETF universe). Always date-match the symbol metadata; do not treat the
   current `symbol` row as valid for all history.
7. **Survivorship is partial, not absent.** `earnings_calendar` covers 7,474 symbols, all found
   in `stocks.symbol`; **2,092 have `last_seen` < 2026** (delisted) — the estimates/statements
   therefore include failed firms (good), but their coverage stops at delisting, and
   statement history for firms that vanished early in the window is thin (2012–2015 annual-only
   years, ~3–4.7k symbols). The options side's own selection (2,348 symbols that traded 2019–26)
   adds availability-selection bias to any cross-sectional study.
8. **Estimate vs reported basis.** `eps_estimate.consensus` vs `eps_history.reported` (estimate)
   may mix street/GAAP conventions — compute surprise (`reported − estimate`) but validate the
   definition on a few known quarters (e.g. AAPL 2026-06-30: reported 1.91 vs estimate 1.88)
   before using it as a signal.
9. **No classification fields.** No sector/industry/SIC columns exist in earnings, stocks or
   rates (checked `information_schema`); `stocks.symbol` carries only `market_category`,
   `listing_exchange`, `is_etf` (see RESEARCH_UNIVERSE.md for options).
10. **Rates** (`us_treasury` 9,233 rows, 1990-01-02 → 2026-12-18, 13 tenors): interpolated yields;
    nulls concentrated in short/long ends early (1_month 31.4%, 30_year 10.8%, 10_year 0%).
    Fine as a risk-free discount curve for the covered history; no intraday.

## 4. Reproduce

- Scripts: `backtests/local_ai_dolt_20261220/fundamentals_checks.py` (residual checks) and the
  ad-hoc `dolt sql` queries quoted inline above; raw per-year coverage CSVs in
  `backtests/local_ai_dolt_20261220/universe_*.csv`.
- Example: `cd "C:/USA Trading/data/dolt/earnings" && "C:/USA Trading/.tools/dolt/dolt-windows-amd64/bin/dolt.exe" sql -q "select * from earnings_calendar where act_symbol='AAPL' order by date desc limit 5"`.

## 5. Bottom line

- **Usable now:** weekly EPS/sales consensus snapshots + revisions (2017→), actual vs estimate EPS
  (2016→), announcement dates with BMO/AMC buckets (2020→, incl. 2027 schedule), quarterly/annual
  revenue, operating income, net income, CFO, capex, balance-sheet debt components and rates —
  with the derived margins/FCF built by explicit formula and the ~2–8% null holes handled.
- **Not available:** filing timestamps, form/acceptance identity, intraday announcement time,
  restatement history (as-reported versions), sector/industry classification, full XBRL detail.
- **Rule for use:** timing always via `earnings_calendar` (never statement `date`), symbols
  date-matched (ticker reuse), dedupe stray statement dates, and flag any statement-derived
  feature as "availability approximated".
