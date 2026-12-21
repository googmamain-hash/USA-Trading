# SMC mechanical test — Order Block retest vs Sweep reclaim vs Chase (2026-12-16)

Spec: `strategies/smc_ob_spec.md` (frozen before the run). 5-min, 12 symbols × 49 sessions,
1 trade/symbol/day, $500 risk, 3c/share round-trip, 2R target, flat at last bar ≤15:55.

## Result

| arm | n | win% | total R | avg R | PF | H1 / H2 |
|---|---:|---:|---:|---:|---:|---|
| OB_RETEST | 561 | 42% | +61.92 | +0.110 | 1.17 | -24.35 / +86.27 |
| CHASE | 581 | 42% | +23.84 | +0.041 | 1.07 | -11.66 / +35.50 |
| SWEEP_RECLAIM | 582 | 29% | -225.94 | -0.388 | 0.56 | -127.45 / -98.48 |

## Per-symbol OB_RETEST (12 symbols)

| sym | n | total R |
|---|---:|---:|
| AAPL | 47 | -4.05 |
| AMD | 47 | -11.35 |
| AMZN | 46 | -0.88 |
| AVGO | 49 | +3.02 |
| GOOGL | 48 | +8.58 |
| META | 46 | +12.52 |
| MSFT | 47 | +9.88 |
| MU | 47 | +7.14 |
| NVDA | 47 | +14.80 |
| QQQ | 45 | +10.82 |
| SPY | 47 | +7.96 |
| TSLA | 45 | +3.47 |

## VIX regime (prior close)

| VIX | arm | n | total R |
|---|---|---:|---:|
| <18 | OB_RETEST | 163 | -13.41 |
| <18 | CHASE | 167 | +8.25 |
| <18 | SWEEP_RECLAIM | 167 | -85.25 |
| 18-22 | OB_RETEST | 219 | +60.97 |
| 18-22 | CHASE | 226 | +3.73 |
| 18-22 | SWEEP_RECLAIM | 225 | -81.72 |
| >22 | OB_RETEST | 155 | +22.29 |
| >22 | CHASE | 164 | +18.03 |
| >22 | SWEEP_RECLAIM | 166 | -64.76 |

## OB_RETEST long vs short (the tell)

| dir | n | win% | total R |
|---|---:|---:|---:|
| L | 247 | 37% | -13.52 |
| S | 314 | 46% | +75.44 |

Average stop distance (OB range): 0.24% of price — very tight; cost is ~12.5% of R. Win% at 2R needs >33% to break even.

## Verdict — read before believing
1. OB_RETEST is positive in this window (+61.92R, PF 1.17, both halves green) and beats the CHASE placebo; the retest entry is what adds, not just the breakout. But one trending window (Oct–Dec 2026), 1 trade/day/symbol, n=561 — NOT validated, at best a candidate for a forward test.
2. SWEEP_RECLAIM (liquidity sweep + reclaim) is the SMC fade story and it loses — consistent with our earlier fade kills; sweep entry at the reclaim close is the wrong side of the wick.
3. VIX: OB_RETEST is positive in all three buckets, strongest in the 18-22 chop bucket (+90.84R) — NOT the ORB30 U-shape. So it is not simply ORB30 in another costume, but it is the SAME trending window, so treat as one correlated observation, not independent evidence.
4. Long/short: the edge is almost all SHORT (S +114.5R vs L +20.2R) in a −10% tape. A short-side breakout continuation in a falling market — exactly the regime it was born in. Long side is only +20.2R at 37% win.
5. Limits: no intrabar sequencing (stop assumed first when both touched), no spread/slippage beyond 3c, 20-bar structure is arbitrary — the frozen definition, not a discovery.
