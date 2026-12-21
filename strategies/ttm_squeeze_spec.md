# TTM Squeeze (John Carter / LazyBear formulation) — frozen spec 2026-12-18

Classic TTM Squeeze, tested on US data two ways:
(A) daily bars, 11 symbols (AAPL, AMD, AMZN, AVGO, GOOGL, META, MSFT, MU, NVDA, SPY, TSLA), 2015-01 → 2026-12
(B) 5-minute RTH bars, 5 symbols (SPY, QQQ, AAPL, MSFT, NVDA), 2017-01 → 2026-12

## Indicator (per timeframe)
- Bollinger: SMA20 ± 2 × σ20 (population sd).
- Keltner: SMA20 ± 1.5 × ATR20 (Wilder ATR).
- squeeze_on = BB upper < KC upper AND BB lower > KC lower.
- fire = squeeze_on[t-1] AND NOT squeeze_on[t].
- Momentum: m = close − ((max(high,20) + min(low,20))/2 + SMA(close,20))/2;
  value = linear-regression endpoint of m over the last 20 bars.
  Direction: long if value > 0, short if value < 0 (fire bar's value).

## Rule (published)
- Entry: next bar's open after the fire bar.
- Exit: two consecutive bars of weakening momentum against the position
  (long: val[t] < val[t-1] AND val[t-1] < val[t-2]) → exit at next bar's open.
- No hard stop (the published rules have none).
- Intraday (5m): flat at session close (EOD exit at last bar close); no entry if the next
  bar is a different session; no overnight.
- Cost: 2 bp round-trip.

## Arms
| arm | bars | extra |
|---|---|---|
| TTM_DAILY | daily | none (published) |
| TTM_5M | 5m | none (published) |
| TTM_5M_STOP | 5m | hard stop 1.5 × ATR20 from entry |
| TTM_5M_FLIP | 5m | exit also when momentum value flips sign |

## Report
n, win %, mean R (in ATR units), total, t, H1/H2, per symbol, per year.

## Promotion bar
Both halves positive, t ≥ 2, ≥ 4/5 symbols positive (for 5m arms), n ≥ 200.
