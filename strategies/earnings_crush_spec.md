# Earnings-day volatility crush — spec (FROZEN 2026-12-17)

Question: does selling the at-the-money straddle just before a scheduled
earnings report, and buying it back after the reaction day, earn money on
liquid US single-stock options across 5+ years? (Classic "earnings vol crush".)

## Data
- LSE `us_options` option candles (1d), 2021-04 → 2026-12; per-event export
  `underlying=SYM&expiry=E&timeframe=1d&from=D-5&to=D+3`.
- Events: yfinance earnings dates (`data/earnings_dates.parquet`), 10 names;
  all report at 16:00 ET (AMC) → entry at report-day close, exit next session close.
- Name-specific start = after the last split (so strikes, prices and our
  split-adjusted daily underlying are on the same scale):
  AAPL/MSFT/META/AMD all 2021+; TSLA ≥2022-09-01; AMZN/GOOGL ≥2022-09-01;
  NVDA ≥2024-08-01; AVGO ≥2024-09-01; MU all 2021+.
- Underlying price (spot S) = close on entry day D from `underlying_daily_long`.

## Event definition
- D = report date (ET), AMC. Entry session = D (at close). Exit session = next
  trading session after D (D+1).
- Expiry E = first listed option expiry strictly after D. Skip event if
  (E − D).days > 14 or < 1.
- ATM strike k = listed strike nearest S **that has a candle (a trade) for BOTH
  the call and the put on BOTH day D and day D+1**. If the nearest strike lacks
  a trade, try next-nearest; skip the event if none within 3 strikes.
- Prices: daily candle `close` of the call and put on D (entry) and D+1 (exit).

## Arms (all: 1 contract per leg, $ = per 1-lot)
| Arm | Structure | Exit |
|---|---|---|
| NAKED | short ATM call + short ATM put | D+1 close |
| WINGED | short ATM straddle + long call at nearest strike ≥ 1.05×S + long put at nearest strike ≤ 0.95×S (both must have candles D and D+1; else no winged trade) | D+1 close |
| T2 | NAKED, exit at D+2 close | D+2 close |

- Max loss (winged) = max(call wing width, put wing width) − net entry credit (in $/share × 100).
- Costs: slippage $0.05/share per leg per side (4 fills for a 2-leg structure,
  6 for winged) + $0.65/contract per fill.
  Naked 2-leg round trip = 4×$5 + 4×$0.65 = $22.60. Winged 4-leg ×2 sides = $45.20.
  Sensitivity: $0.10/share slippage.

## Splits / reporting
- H1 / H2 by event date; per symbol; per calendar year; pooled.
- Report $/structure mean, median, win%, total, t-stat; and R for winged
  (pnl / max loss $).

## Promotion bar (not met by construction)
Both halves positive after costs (t ≥ 2) for NAKED and WINGED; n ≥ 100 events;
positive across ≥ 6 of 10 names. Anything less = lead only.
