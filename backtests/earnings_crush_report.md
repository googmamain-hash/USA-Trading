# Earnings-day vol crush — 10 names, 2021→2026 (LSE option candles)

Spec: strategies/earnings_crush_spec.md (frozen 2026-12-17). Events: 180; skipped: {'NO_FILE': 0, 'NO_SPOT': 0, 'NO_ATM': 0, 'NO_WING': 0}. Costs naked $22.60 (slip $0.05/leg/side + $0.65/contract); winged $45.20.

## E1. Pooled (per 1-lot structure)

| arm | n | mean $ | t | win% | total $ |
|---|---:|---:|---:|---:|---:|
| NAKED (slip .05) | 180 | -22 | -0.23 | 59% | -4019 |
| NAKED (slip .10) | 180 | -42 | -0.43 | 58% | -7619 |
| T2 exit D+2 | 128 | -10 | -0.07 | 54% | -1295 |
| WINGED | 180 | -55 | -1.82 | 43% | -9947 |

WINGED in R: n=180 meanR=-0.168 t=-2.40 win%=43% totalR=-30.2

## E2. Implied vs realized move (diagnostic)

Mean implied move (straddle/spot) 6.83% vs mean |realized D→D+1| 6.29%; realized < implied in 59% of events.

## E3. Halves, symbols, years (NAKED $)

| split | n | mean $ | t | win% | total $ |
|---|---:|---:|---:|---:|---:|
| H1 | 89 | -14 | -0.15 | 55% | -1207 |
| H2 | 91 | -31 | -0.18 | 63% | -2812 |
| AAPL | 23 | +226 | +2.26 | 74% | +5207 |
| AMD | 23 | +48 | +0.19 | 65% | +1112 |
| AMZN | 17 | +215 | +1.01 | 65% | +3647 |
| AVGO | 10 | -479 | -0.93 | 50% | -4789 |
| GOOGL | 17 | -122 | -0.49 | 47% | -2077 |
| META | 18 | -442 | -0.79 | 50% | -7949 |
| MSFT | 23 | -48 | -0.19 | 52% | -1115 |
| MU | 22 | +86 | +0.29 | 59% | +1886 |
| NVDA | 10 | +442 | +3.00 | 90% | +4418 |
| TSLA | 17 | -256 | -0.75 | 41% | -4359 |
| 2021 | 12 | +76 | +0.85 | 58% | +909 |
| 2022 | 21 | +45 | +0.38 | 67% | +948 |
| 2023 | 32 | -68 | -0.57 | 47% | -2165 |
| 2024 | 36 | -126 | -0.52 | 50% | -4524 |
| 2025 | 40 | +168 | +0.84 | 70% | +6720 |
| 2026 | 39 | -151 | -0.48 | 62% | -5907 |

## Verdict
1. NAKED: mean -22 $/straddle (t -0.23), win 59%, total -4019 $ over 180 events; with $0.10 slip mean -42 $.
2. WINGED: mean -55 $ (t -1.82, win 43%), mean R -0.168 → negative after wings.
3. Halves NAKED: H1 -14 $, H2 -31 $ (both positive: False); names positive: 5/10.
4. Promotion bar: NOT MET → earnings crush is not a validated edge on this sample
5. Caveats: daily option candle 'close' = last trade of the day (stale-print risk); no bid/ask; AMC-only events; 1-3 DTE expiries; n=180 events; H1/H2 is time, not regime.
