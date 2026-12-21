# SPX VRP put-spread spec (FROZEN 2026-12-17)

Question: is the index volatility risk premium capturable by selling a defined-risk
put spread on monthly SPX options, and does a VIX-percentile gate improve it?

## Data
- LSE `us_options`, SPX monthly expiries (3rd Friday — 119 expiries 2017-01-20 → 2026-11-20),
  daily candles in the window [E−47, E−14] calendar days.
- SPX spot & VIX daily closes from `data/spx_vix_daily.parquet` (yfinance ^GSPC/^VIX).
- Spot S = SPX close on the entry session.

## Cycle
- Entry session = first session where DTE=(E − date).days ≤ 45 (so DTE 32–45).
- Exit session = first session where DTE ≤ 21.
- Structure (per expiry): SHORT put at k1 = highest listed strike ≤ 0.95×S;
  LONG put at k2 = highest listed strike ≤ 0.90×S (5% wide). Both legs must have a
  daily-close candle on the entry date (if either is missing, try the nearest lower
  strike; if no pair exists, skip the cycle and record SKIP).
- Entry credit = (put_k1 − put_k2) at the entry day's decision close.
- Management (daily, at the decision close):
  - TAKE_PROFIT if cost-to-close ≤ 0.50 × credit.
  - STOP if cost-to-close ≥ 2.00 × credit (loss = 1× credit).
  - else hold to exit session (DTE ≤ 21) and close at that close (TIME).
- If a leg's price is missing on a management day, use the last available price for it
  (stale) — recorded; cycle skipped only if entry legs are unavailable.
- Costs: $0.15/share per leg per side → 4 × 0.15 = 0.60 points + $4 commission per spread
  round trip (≈ 0.64 points). Deducted once per spread.

## Arms (all: 1 spread, 100 multiplier)
| arm | rule |
|---|---|
| ALL | every expiry (no gate) |
| RANK_HIGH | enter only if VIX percentile rank in trailing 252 sessions (prior close) ≥ 0.50 |
| RANK_LOW | enter only if rank < 0.50 |

- Also report ALL by VIX-rank quintile, by year, and by half of the cycle sample.
- P&L per spread in $; R = pnl / (width − credit) × 100 (max-loss dollars). Report mean $,
  mean R, win%, total $, t-stat on per-cycle $.

## Promotion bar (not met)
Both halves positive after costs, t ≥ 2 on the cycle $ mean, RANK_HIGH > ALL > RANK_LOW by mean $,
n cycles ≥ 100 (we have ~119 — exploratory; needs the full window).
