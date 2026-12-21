# Earnings drift (PEAD) — 10 stocks, 2015→2026

Events: 488. Entry reaction-day close, hold 5 sessions, cost 3c/share. Spec: strategies/earnings_drift_spec.md.

## E1. All events

| book | n | mean bps/trade | t | win% |
|---|---:|---:|---:|---:|
| Long positive surprise | 488 | +57.8 | +2.11 | 57% |
| Market-adjusted excess | 488 | +25.1 | +1.08 | 53% |
| positive surprise (long) | 411 | +56.6 | +1.95 | 57% |
| negative surprise (short) | 77 | +64.1 | +0.82 | 56% |

## E2. Halves and eras (long+short combined)

| split | n | mean bps | t | win% |
|---|---:|---:|---:|---:|
| H1 | 247 | +42.8 | +1.23 | 57% |
| H2 | 241 | +73.3 | +1.73 | 56% |
| 2015-2019 | 210 | +1.1 | +0.03 | 56% |
| 2020-2022 | 120 | +156.5 | +2.65 | 58% |
| 2023-2026 | 158 | +58.3 | +1.11 | 56% |

## E3. By surprise magnitude tercile and by name

| bucket | n | mean bps | t |
|---|---:|---:|---:|
| surp small | 163 | +71.3 | +1.54 |
| surp mid | 162 | +61.7 | +1.38 |
| surp big | 163 | +40.5 | +0.79 |

| sym | n | mean bps | t |
|---|---:|---:|---:|
| AAPL | 49 | +130.9 | +2.20 |
| AMD | 49 | +134.7 | +1.02 |
| AMZN | 49 | +85.5 | +1.23 |
| AVGO | 48 | +130.9 | +1.49 |
| GOOGL | 49 | +51.7 | +0.88 |
| META | 49 | +26.8 | +0.43 |
| MSFT | 49 | +33.3 | +0.56 |
| MU | 49 | -52.2 | -0.49 |
| NVDA | 48 | -9.7 | -0.11 |
| TSLA | 49 | +46.5 | +0.44 |

## Verdict
1. Full sample +57.8 bps/trade, t +2.11, win 57%, n=488. Excess vs SPY +25.1 bps (t +1.08).
2. Halves: H1 +42.8 bps (t +1.23), H2 +73.3 bps (t +1.73).
3. Letter of bar: MET; substance: WEAK — excess t<2 and/or halves insignificant.
4. The book is 84% LONG — raw return is mostly market drift. Market-adjusted excess is the real number: +25.1 bps/trade (t +1.08). Era 2015-2019: +1.1 bps (nothing).
5. Limits: daily closes only (entry at close, no intraday reaction capture), yfinance surprise field, no borrow cost for shorts. Candidate only — no paper book until intraday capture is tested.
