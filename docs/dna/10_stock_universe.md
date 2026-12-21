# DNA 10 — Stock universe observation (10 names)

Daily 2024-08-01 → 2026-12-14; 5-min from 2026-10-07 where present.
No trades. Halves split at the middle date.

## U1. Movement per name (daily, full sample)

| sym | n | mean\|ret\| | mean range | ATR20 | trend-day% | mean\|gap\| | P(up\|up) | corrSPY | betaSPY |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| SPY | 594 | 0.71% | 1.10% | 1.77% | 34% | 0.45% | 53.7% | 1.000 | 1.00 |
| AAPL | 594 | 1.18% | 2.13% | 2.00% | 29% | 0.65% | 52.5% | 0.596 | 0.97 |
| MSFT | 594 | 1.22% | 2.02% | 3.03% | 34% | 0.74% | 50.8% | 0.552 | 0.93 |
| NVDA | 594 | 2.21% | 3.42% | 5.51% | 33% | 1.40% | 49.7% | 0.709 | 2.12 |
| TSLA | 594 | 2.71% | 4.20% | 4.24% | 33% | 1.43% | 51.2% | 0.643 | 2.23 |
| AMZN | 594 | 1.55% | 2.43% | 3.13% | 32% | 0.97% | 51.3% | 0.663 | 1.33 |
| GOOGL | 594 | 1.48% | 2.47% | 3.49% | 32% | 0.91% | 52.1% | 0.585 | 1.12 |
| META | 594 | 1.69% | 2.76% | 3.66% | 33% | 0.98% | 51.8% | 0.597 | 1.36 |
| AMD | 594 | 2.92% | 4.31% | 7.18% | 34% | 1.86% | 54.5% | 0.628 | 2.42 |
| AVGO | 594 | 2.32% | 3.66% | 5.03% | 32% | 1.53% | 52.2% | 0.619 | 1.94 |
| MU | 594 | 3.42% | 4.81% | 7.31% | 33% | 2.21% | 53.8% | 0.597 | 2.59 |

## U2. Character by half (pooled: calm megacap vs wild)

| group | half | mean\|ret\| | mean range | trend-day% |
|---|---|---:|---:|---:|
| megacap AAPL/MSFT/AMZN/GOOGL/META | H1 | 1.34% | 2.25% | 31% |
| megacap AAPL/MSFT/AMZN/GOOGL/META | H2 | 1.52% | 2.47% | 33% |
| wild NVDA/TSLA/AMD/AVGO/MU | H1 | 2.56% | 3.94% | 33% |
| wild NVDA/TSLA/AMD/AVGO/MU | H2 | 2.88% | 4.22% | 33% |

## U3. Intraday anatomy per name (5-min, FIRST/MID/LAST extreme shares)

| sym | sess | FIRST hi/lo | MID hi/lo | LAST hi/lo | lag1 FIRST | lag1 LAST | vol FIRST/MID/LAST |
|---|---:|---|---|---|---|---|---|
| AAPL | 49 | 67/45% | 20/31% | 12/24% | -0.04 | -0.04 | 30/48/22% |
| MSFT | 49 | 53/43% | 29/33% | 18/24% | -0.02 | -0.09 | 29/51/21% |
| NVDA | 49 | 63/47% | 29/22% | 8/31% | +0.01 | +0.01 | 31/52/17% |
| TSLA | 49 | 53/61% | 27/24% | 20/14% | +0.19 | -0.09 | 35/48/16% |
| AMZN | 49 | 61/51% | 20/27% | 18/22% | +0.10 | -0.07 | 31/50/20% |
| GOOGL | 49 | 63/41% | 29/24% | 8/35% | +0.00 | -0.00 | 31/49/20% |
| META | 49 | 63/47% | 27/29% | 10/24% | +0.08 | -0.05 | 31/50/18% |
| AMD | 49 | 51/53% | 33/27% | 16/20% | +0.04 | +0.01 | 32/52/17% |
| AVGO | 49 | 47/53% | 39/16% | 14/31% | +0.06 | -0.06 | 30/49/21% |
| MU | 49 | 53/47% | 31/27% | 16/27% | +0.06 | +0.05 | 32/52/16% |

## Verdict — what the universe says (observation only, no methods yet)
O1. One market, one shape, different volume knobs: trend-days ~30%, no persistence, FIRST sets extremes — check U3 columns per name for deviations before assuming SPY rules transfer.
O2. Anything that assumes calm (tight stops, short premium, fades) must be re-priced per name: wild names move 2–4x SPY with 2x gaps.
O3. Method ideas this observation licenses (to be spec'd, not built yet): per-name ORB30 port; FIRST-momentum vs LAST-reversal split per name from U3 lag-1; range-scaled risk per name from U1 ATRs; gap-fade only where U1 gaps are small vs range.
O4. Names that break the SPY pattern in U3 (different extreme windows, different lag-1 sign) get their own spec — no forcing one rule on ten tapes.
