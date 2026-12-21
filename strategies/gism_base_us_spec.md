# GISM "Dhan Indicator" — base replica for US indices & stocks (FROZEN 2026-12-18)

Faithful mechanical rebuild of the GISM Dhan Indicator from its decoded rules
(`C:/TradingAgent/dhan_indicator.pine`, v1/v2) — NOT the EMA5/13 variant. Tested on
10 years of 1-minute data so the real 3-min + 5-min dual-timeframe confirmation can
be built exactly.

## Data
- LSE 1-min RTH bars (09:30–15:59 ET), SPY, QQQ, AAPL, MSFT, NVDA, 2016-12-19 → 2026-12-16.
- Bar building: 3-min blocks (09:30, 09:33, …) and 5-min blocks (09:30, 09:35, …) aligned
  to the session open. Only COMPLETED bars are visible at any moment.

## Signal core (same on each TF: 3m, 5m)
- ATR14 = Wilder ATR of the TF.
- min_body = ATR14 × 0.4 / 100  (0.4 % of ATR — the indicator's minimum body filter).
- bullish = close > open AND |close − open| ≥ min_body AND close > high[1]
- bearish = close < open AND |close − open| ≥ min_body AND close < low[1]
- tf_sig = +1 if bullish and not bearish; −1 if bearish and not bullish; else 0.
- Dual-TF confirmation on every 5m bar using the most recently COMPLETED 3m bar:
  confirmed = tf3_sig if (tf3_sig == tf5_sig and tf3_sig != 0) else 0.

## I-Flow (5m, from the pine)
- typ = (H + L + C) / 3; flow_delta = (typ − typ[1]) × volume
- cumulative = rolling 50-bar sum of flow_delta; slope = cumulative − cumulative[1]
- flat = |slope| < 0.5; flow_dir = 0 if flat else sign(slope)

## Trade rule (the panel's own geometry)
- Entry at the close of a 5m bar with confirmed != 0 (flat for a new trade).
  Direction = confirmed. Stop = close ∓ 1.5 × ATR14(5m).
- Reward zones = entry ± 1× / 2× / 3× the stop distance.
- Exit at first of: stop touched (bar low/high; stop wins if both touched), reward zone
  touched, opposite confirmed signal (at bar close), last 5m bar of the session (EOD).
  No overnight holds, no entry on the last bar.
- Cost: 2 bp round-trip of notional per trade.

## Arms (frozen)
| arm | TF confirmation | I-Flow gate | target |
|---|---|---|---|
| A GISM_BASE_1R | 3m + 5m | no | RZ1 (1× SL) |
| B GISM_BASE_3R | 3m + 5m | no | RZ3 (3× SL) |
| C GISM_IFLOW_1R | 3m + 5m | yes (flow_dir == confirmed) | RZ1 |
| D GISM_IFLOW_3R | 3m + 5m | yes | RZ3 |
| E GISM_5M_1R | 5m only | no | RZ1 |

## Report
n, win %, total R, avg R, t, PF, H1/H2 by date, per symbol, per year.
## Promotion bar
Both halves positive, t ≥ 2, ≥ 4/5 symbols positive, n ≥ 200.
