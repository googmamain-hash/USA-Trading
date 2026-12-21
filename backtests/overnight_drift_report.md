# Overnight drift — 10 stocks, 594 sessions (2026-12-16)

Window 2024-08-01 → 2026-12-11 (n=594), split at 2025-10-08. Equal-weight 10 names; buy close(t), sell open(t+1); $0.03/share round-trip cost.

## R1. Portfolio vs benchmarks

| book | n | mean bps/day | t | ann % | win% | maxDD bps | H1 / H2 bps |
|---|---:|---:|---:|---:|---:|---:|---|
| 10-name OVERNIGHT (the trade) | 594 | +11.79 | +2.08 | +29.7% | 57% | -2926 | +11.09 / +12.49 |
| SPY overnight (beta benchmark) | 594 | +4.03 | +1.42 | +10.2% | 57% | -1756 | +2.93 / +5.15 |
| 10-name INTRADAY (mirror) | 594 | +0.52 | +0.08 | +1.3% | 54% | -2852 | +4.63 / -3.61 |
| SPY intraday | 594 | -0.16 | -0.04 | -0.4% | 53% | -1829 | +3.49 / -3.84 |

## R2. Is it just market beta? (regress 10-name overnight on SPY overnight)

beta = 1.84 | alpha = +4.37 bps/day | alpha t = +1.99 | R² = 0.85
FAIL: edge is market beta, not name selection.

## R3. Per-name overnight (bps/day, t)

| sym | mean bps | t | H1 / H2 |
|---|---:|---:|---|
| AAPL | -3.66 | -0.77 | -10.84 / +3.53 |
| MSFT | +4.07 | +0.78 | +4.81 / +3.15 |
| NVDA | +13.81 | +1.39 | +11.94 / +16.20 |
| TSLA | +9.42 | +1.06 | +24.83 / -6.60 |
| AMZN | +8.63 | +1.25 | +4.61 / +12.60 |
| GOOGL | +8.47 | +1.40 | +8.29 / +8.61 |
| META | +13.11 | +1.91 | +17.58 / +8.60 |
| AMD | +19.96 | +1.60 | +23.02 / +16.92 |
| AVGO | +25.62 | +2.65 | +26.83 / +24.35 |
| MU | +30.78 | +2.38 | +15.40 / +45.50 |

## R4. Prior-VIX buckets (10-name overnight)

| VIX | n | mean bps | t |
|---|---:|---:|---:|
| <18 | 343 | +10.61 | +1.86 |
| 18-22 | 161 | +2.94 | +0.26 |
| >22 | 88 | +36.42 | +1.57 |

## Verdict
1. Full sample +11.79 bps/day (t +2.08); H1 +11.09, H2 +12.49.
2. Beta-adjusted alpha +4.37 bps/day (t +1.99) — does NOT survive vs SPY overnight; this is market beta.
3. Promotion bar (both halves positive, t≥2, alpha≥0) NOT MET.
4. Scope: 594 sessions, one regime-heavy window; no short/borrow costs modelled; no extended-hours fill check. If rejected, delete — do not re-parameterise.
