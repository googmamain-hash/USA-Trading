# COMBINED PORTFOLIO RISK — LAST30 × PEAD reconstruction — 20 December 2026

Historical reconstruction of the **validated** LAST30 (11-name overnight) and PEAD (S&P 500
post-earnings drift) systems under their **frozen** rules, separately and combined, with
**explicit, non-optimized allocation assumptions**. Research only: no orders, no changes to
running strategies, no new schedules, no invented fills, no threshold edits.

Code: `backtests/combined_portfolio.py` · outputs `backtests/combined_portfolio_out/`
(`daily_pnl.csv` 2,513 rows, `monthly_returns_{LAST30,PEAD,COMBINED}.csv`, `summary.json`,
`summary.txt`, `risk_events.txt`).

## 1. Frozen rules used (from repo, unmodified)

- **LAST30** — `strategies/last30_overnight_spec.md` + `backtests/last30_overnight_12names.py`
  (`data/last30_12names.parquet` panel): 11 names (AAPL AMD AMZN AVGO GOOGL META MSFT MU NVDA
  TSLA + QQQ), signal on a ≥30% overnight gap down at prior close, enter at close, exit at next
  open, frozen 2 bp round-trip cost. Rebuilt panel matches the stored 27,621-row panel exactly
  (27,621/27,621 rows, max |ΔR30| = 0, max |Δgap| = 0).
- **PEAD** — `strategies/pead_us_spec.md` + `backtests/pead_sp500.py`: S&P 500 events, signal
  `reaction > 0` (close(D−1)→close(D)), enter close(D), hold 10 sessions, **excess-of-SPY**
  (market-adjusted) log return, frozen costs. Primary arm = **P10 close** (n = 11,856);
  PEAD full history window 2015-01-07 → 2026-12-16. (`P10_STRONG react≥2%` = the live forward
  log arm, n = 7,884.)
- **Reproduction vs reports** (exact unless noted): LAST30 n 13,393, mean +0.1388%/trade,
  t 9.94 vs report 13,393 / +0.139% / 9.94 ✓. PEAD P5 +0.074% t 1.93 ✓; P10 +0.123% t 2.42 ✓;
  P10 open +0.056% t 1.11 ✓; P10_STRONG +0.223% t 3.38 ✓; N10 −0.035% t −0.63 ✓;
  P20 +0.323% t 4.60 vs report +0.318% t 4.53 — **P20 differs** (5 events) because
  `data/underlying_daily_long.parquet` (SPY series) was updated past the report's end date;
  P20 is not used. (Correct repo values: S&P 500 P10 excess **+0.123%/10d, t 2.42**, raw
  +0.733% t 12.98; 10-name `pead_us` P10 +1.074% t 2.52 — not the figures quoted in the task
  brief, which were discarded after checking.)

## 2. Allocation assumptions (explicit, fixed, NOT optimized)

1. **Capital:** $1,000,000 total **split 50/50** → $500,000 LAST30 sleeve + $500,000 PEAD
   sleeve. No cross-sleeve rebalancing (sleeves compound independently; LAST30 ends at 71.3% of
   the book). Alternative 70/30 reported as sensitivity only.
2. **LAST30 sizing:** every signal on a night gets equal share **1/N of the sleeve** (all-in,
   no signal = cash; N=1 → 100% in one name; no cap). N mean 6.0, max 11 nights.
3. **PEAD sizing:** open positions **equal-weighted at 1/N of the sleeve and rebalanced to
   equal weight at each close** (fully invested while N>0; gross ≤100% of sleeve, no leverage,
   no cash shortfall; max concurrency 128 names). Turnover beyond the frozen 2 bp/trade is
   **not charged** (disclosed limitation — daily rebalancing has real costs).
4. **Marking:** LAST30 realised on the settlement morning (next open, close→open overnight);
   PEAD marked close-to-close daily. Both sleeves marked in USD on their own equity, then summed.
5. **Window:** combined = 2016-12-16 (LAST30 panel anchor) → 2026-12-16, 2,513 sessions;
   PEAD full history starts 2015-01-07 (separate row; combined uses only overlapping dates).
6. No fills invented; every missing day is carried by the frozen rule (LAST30 no signal = no
   position; PEAD exit on session count). SPY buy-and-hold same window = benchmark.

## 3. Core metrics (window 2016-12-16 → 2026-12-16)

| metric | LAST30 ($500k) | PEAD (window, $500k) | **COMBINED 50/50** | SPY B&H ($1m) |
|---|---:|---:|---:|---:|
| ending equity | $4,902,712 | $1,973,464 | **$6,876,176** | $3,093,450 |
| total return | +880.54% | +294.69% | **+587.62%** | +209.34% |
| CAGR | +25.65% | +14.72% | **+21.3%** | +11.96% |
| annual vol | 19.66% | 22.27% | **16.54%** | 18.26% |
| Sharpe | 1.26 | 0.73 | **1.25** | 0.71 |
| max drawdown | **−23.51%** (−$424,653) | −41.22% (−$403,925) | **−26.08%** (−$451,237) | −34.10% |
| DD peak → trough | 2022-01-04 → 2023-04-25 | 2019-12-12 → 2020-03-18 | **2019-11-27 → 2020-03-12** | 2020-02-19 → 2020-03-23 |
| worst day ($) | −$469,880 (2026-02-04, −11.30%) | −$217,472 (2026-07-01, −10.58%) | **−$465,197 (2026-02-04, −7.16%)** | −$150,240 |
| worst day (%) | −19.60% (2018-07-26) | −10.58% (2026-07-01) | **−9.89% (2018-07-26)** | −4.41% |
| % positive days | 51.2% | 53.7% | **56.6%** | 54.8% |
| % positive months | 69.4% | 60.3% | **67.8%** | 66.1% |
| DD episodes (recovered) | 126 (125) | 129 (128) | **150 (149; 1 open −4.49% at 2026-12-03)** | — |
| median trough→recovery | 2 td | 2 td | **2 td** | — |
| max trough→recovery | 288 td | 186 td | **291 td** | — |
| longest underwater | 615 td | 300 td | **487 td** | — |

**PEAD full history** (2015-01-07 → 2026-12-16, $500k): ending $3,040,528; +508.11%;
CAGR 16.32%; vol 21.31%; Sharpe 0.82; max DD −41.22% ($622,330, 2019-12-12 → 2020-03-18,
COVID); worst day −$335,061 (−10.58%, 2026-07-01); worst max underwater 300 td.

Notes: the combined max DD (−26.08%) sits **between** sleeves and the worst % day
(2018-07-26, single-name META −19.58% on a LAST30 night) is smaller than LAST30 alone because
the PEAD sleeve dominated the book early; the worst **$** day (2026-02-04, AMD gap −11.28% in
the LAST30 sleeve now ~71% of the book) is later. The `combined_ret` column equals daily P&L /
prior total equity.

## 4. Simultaneous exposure, capital requirements, correlation

- **Concurrency:** max concurrent names **137** (2026-11-09), mean 32.0; PEAD max 128
  (2023-11-06), mean 27.2 when active (median 12, p95 93.9); LAST30 max 11.
- **Overlap:** both sleeves at work (overnight) **2,188 / 2,513 sessions**; LAST30 only 44;
  PEAD only 275; neither 6. Days both sleeves lost 548; both gained 824.
- **Gross exposure:** peak gross $6,980,526 (2026-12-03) = **100.0% of equity** — the book is
  always fully invested, never levered; peak LAST30 notional $4,912,961; peak PEAD notional
  $2,404,190. Mean notional while active: LAST30 $1.605M, PEAD $1.218M.
- **Single-name concentration:** peak single-name $4,743,597 = **69.6% of the combined book**
  (a LAST30 N=1 night); LAST30 had N=1 on **249** of 2,232 active nights (N≤2 on 473); PEAD
  N=1 on 107 days.
- **Capital requirement:** **$1,000,000 cash at inception** covers everything by construction
  (gross ≤ equity every day; no margin, no borrow, no cash buffer assumed; actual broker
  settlement of stock/overnight entries assumed same-day cash — not modelled beyond frozen
  2 bp cost). Peak nightly capital at work grows to $6.98M only because equity grew there.
- **Correlation (daily):** LAST30 vs PEAD **P&L Pearson 0.182 / Spearman 0.255**; returns 0.249
  / 0.279; on both-active days (2,188): 0.200 / 0.274. vs SPY close-to-close: LAST30 0.363
  (beta 0.391), PEAD **0.790 (beta 0.963)**, combined 0.723 (beta 0.655); vs SPY overnight:
  LAST30 0.563, PEAD 0.547, combined 0.713.
- **Alpha context:** PEAD daily mean 0.0646% vs SPY 0.0516% → +0.013%/day = **+3.27%/yr**
  geometric excess at 22% vol (arithmetic would suggest ~5.6%/yr — volatility drag); PEAD is
  a long-stock beta-0.96 book whose −41.22% max DD is the COVID market drawdown, not a
  market-neutral sleeve. LAST30 naive excess vs SPY ≈ +11.9%/yr.

## 5. Worst 20 combined trading days ($)

| date | P&L $ | % equity | LAST30 % | PEAD % |
|---|---:|---:|---:|---:|
| 2026-02-04 | −465,197 | −7.16 | −11.30 | +0.20 |
| 2026-07-01 | −243,624 | −4.30 | −0.72 | −10.58 |
| 2024-08-05 | −204,684 | −5.24 | −8.24 | −2.21 |
| 2025-04-10 | −200,466 | −4.92 | 0.00 | −11.09 |
| 2022-02-03 | −173,501 | −5.79 | −9.08 | −0.89 |
| 2025-04-03 | −168,192 | −3.82 | −1.95 | −6.26 |
| 2025-04-04 | −155,235 | −3.67 | −3.12 | −4.42 |
| 2026-06-26 | −146,881 | −2.56 | −0.06 | −6.69 |
| 2018-07-26 | −133,469 | **−9.89** | −19.60 | +0.11 |
| 2022-06-13 | −118,601 | −4.21 | −3.58 | −5.07 |
| 2025-04-02 | −116,760 | −2.59 | −5.21 | +1.06 |
| 2026-06-05 | −116,412 | −2.01 | −1.49 | −2.78 |
| 2026-07-23 | −115,016 | −2.12 | −3.00 | −0.40 |
| 2025-03-10 | −110,982 | −2.51 | −2.34 | −2.76 |
| 2024-08-02 | −109,644 | −2.73 | −3.70 | −1.73 |
| 2026-01-20 | −109,131 | −1.68 | −1.87 | −1.35 |
| 2026-09-01 | −104,684 | −1.85 | −2.24 | −1.06 |
| 2025-11-14 | −103,661 | −1.76 | −2.52 | −0.26 |
| 2026-10-30 | −102,417 | −1.72 | −2.42 | −0.42 |
| 2020-03-09 | −102,165 | −7.15 | 0.00 | −13.09 |

## 6. Worst overnight gaps (close→open marks of open positions, combined book)

By **$** (largest-loss gap nights): 2026-02-04 −$461,234 (L30 gap −1.08% of its notional; single
name AMD −11.28% at 1/11 weight) · 2024-08-05 −$206,609 · 2022-02-03 −$168,607 ·
2026-07-01 −$154,099 · 2025-04-02 −$153,600 · 2025-04-03 −$138,496 · 2018-07-26 −$134,792 ·
2026-06-26 −$134,149. By **% of equity**: 2018-07-26 −9.99% · 2026-02-04 −7.10% ·
2020-03-09 −6.20% · 2020-02-24 −5.83% · 2022-02-03 −5.63%.
(Full series: `daily_pnl.csv` columns `overnight_gap_usd`, `overnight_gap_pct`.)

## 7. Monthly returns — COMBINED 50/50 (%; sleeves in the monthly CSVs)

| | Jan | Feb | Mar | Apr | May | Jun | Jul | Aug | Sep | Oct | Nov | Dec | Year |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 2017 | 2.34 | 1.73 | 2.12 | 2.51 | 4.34 | 5.98 | −2.85 | −0.21 | 0.62 | 2.20 | 1.93 | −0.22 | 22.21 |
| 2018 | 6.90 | −1.31 | −0.69 | 0.15 | 0.97 | 2.17 | −7.86 | 2.45 | 1.52 | −0.25 | 0.49 | −2.72 | 1.16 |
| 2019 | 2.27 | 2.16 | 2.50 | 1.46 | −4.08 | 11.91 | 4.28 | 1.88 | 6.58 | 1.23 | 4.29 | −0.86 | 38.25 |
| 2020 | −6.14 | −10.37 | 1.32 | 8.62 | 5.53 | 2.66 | 3.84 | 7.01 | −3.12 | 2.29 | 14.67 | 5.13 | 33.16 |
| 2021 | 1.66 | 3.14 | 3.80 | 6.00 | −0.10 | 4.42 | 4.17 | 1.83 | −2.56 | 3.15 | 0.13 | 3.35 | 32.78 |
| 2022 | −1.30 | −7.82 | 4.55 | −1.33 | 0.80 | −7.34 | 4.42 | −5.30 | −6.80 | 1.52 | 6.06 | −4.56 | −16.99 |
| 2023 | 5.93 | −3.34 | 4.19 | −0.95 | 0.22 | 5.23 | 2.92 | 0.42 | −1.07 | −0.55 | 7.38 | 2.29 | 24.45 |
| 2024 | −0.26 | 4.91 | 3.84 | 1.43 | 4.61 | 4.34 | 7.52 | −1.50 | −2.20 | 2.83 | 8.79 | −0.36 | 38.87 |
| 2025 | 5.81 | −2.41 | 0.73 | −11.96 | 5.05 | 6.12 | 1.77 | 1.67 | 13.68 | 12.44 | 2.11 | 2.50 | 41.32 |
| 2026 | 5.57 | −6.79 | −4.41 | 0.00 | 1.12 | −2.60 | −2.36 | 2.26 | −1.76 | 5.00 | 18.88 | −0.95 | 12.36 |

Sleeve yearly (window): LAST30 2017 +28.11 / 2018 −9.28 / 2019 +28.62 / 2020 +68.71 / 2021 +39.89
/ 2022 −19.11 / 2023 +9.07 / 2024 +51.28 / 2025 +70.87 / 2026 +20.71. PEAD (window): 2017 16.17 /
2018 12.91 / 2019 46.98 / 2020 4.99 / 2021 23.73 / 2022 −13.93 / 2023 45.26 / 2024 26.27 /
2025 5.36 / 2026 −4.11.

## 8. Sensitivities (NOT adopted — reporting only)

| variant | total | CAGR | vol | Sharpe | max DD | worst day |
|---|---:|---:|---:|---:|---:|---:|
| Combined 50/50 (primary) | +587.62% | 21.27% | 16.54% | 1.25 | −26.08% | −7.16% (2026-02-04) |
| Combined 70/30 (LAST30-heavy) | +704.79% | 23.19% | 16.98% | 1.32 | −22.19% (−$729,360) | −9.07% (−$655,023) |
| 50/50 with PEAD **P10_STRONG react≥2%** arm | +567.22% | 20.90% | 16.35% | 1.25 | −23.25% (−$395,744) | −7.55% |
| 50/50 with **LAST30 25% per-name cap** | +441.13% | 18.40% | 15.26% | 1.19 | −27.51% (−$461,033) | −6.32% (−$340,099) |

## 9. Limitations and discrepancies (honest notes)

1. **PEAD P20 discrepancy** (5 events): `underlying_daily_long.parquet` refreshed after the
   report (+30 SPY rows to 2026-12-18); P20 not used. All used arms reproduce exactly.
2. **LAST30 5-name vs 11-name panel:** `backtests/last30_overnight_trades.csv` is the old 5-name
   list (6,060 rows, mean +0.120%) rebuilt on a re-pulled adjusted 1m panel; the validated
   11-name panel
   is `data/last30_12names.parquet` (27,621 rows, reproduced exactly) and is what this
   reconstruction uses.
3. **Live-forward scope observation (no change made):** `jobs/last30_overnight_paper.py` SYMS
   is still the original 5 symbols; the 11-name validated extension is in
   `backtests/last30_overnight_12names.py`. The PEAD live log `jobs/pead500_paper.py` matches
   the primary arm (THRESH 0.02, HOLD 10); its max-10-names display limit is not a position cap.
   Flagged for your review; running systems untouched.
4. **Unit-sum stats in `last30_portfolio_risk.md`** rank nights differently from the 1/N rule:
   the all-in unit-sum worst night (−56.85 unit-%) is −5.2% of sleeve under 1/N, while the true
   1/N worst nights are single-name nights (2018-07-26 META −19.60%; 2026-02-04 AMD −11.30%).
5. **Costs:** frozen 2 bp round-trip per trade only; PEAD daily equal-weight rebalancing
   turnover, borrow/margin (none used), stock-borrow, and market impact are NOT charged.
6. **PEAD is a long-stock book** (beta 0.96): its excess return is market-adjusted by
   construction, but its drawdown is the market's; the combined book is long-beta 0.655.
7. **"Validated" = in-sample frozen specs** (overlapping studies); nothing here is a live track
   record. Forward paper logs are the only OOS evidence (LAST30 4 trades so far, PEAD just
   started). No promotion, no allocation change recommended by this document.
8. Paper estimates from EOD/settlement marks, equal-weight conventions; no slippage beyond the
   frozen 2 bp; no intraday execution modelling.
