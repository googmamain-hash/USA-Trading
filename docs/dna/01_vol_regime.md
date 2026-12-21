# DNA 01 — Volatility regime (SPY daily moves vs VIX)

Sessions: 593 (2024-08-02 → 2026-12-14); split at 2025-10-08.
No trades. Close-to-close returns, gaps from open vs prior close.

## ALL (n=593)
| VIX | n | mean |ret| | mean |gap| |
|---|---:|---:|---:|
| <15 | 68 | 0.44% | 0.21% |
| 15-20 | 381 | 0.56% | 0.38% |
| 20-25 | 97 | 0.87% | 0.52% |
| >25 | 47 | 1.93% | 1.19% |

## H1 (n=297)
| VIX | n | mean |ret| | mean |gap| |
|---|---:|---:|---:|
| <15 | 40 | 0.42% | 0.19% |
| 15-20 | 182 | 0.55% | 0.38% |
| 20-25 | 53 | 0.88% | 0.51% |
| >25 | 22 | 2.38% | 1.47% |

## H2 (n=296)
| VIX | n | mean |ret| | mean |gap| |
|---|---:|---:|---:|
| <15 | 28 | 0.46% | 0.25% |
| 15-20 | 199 | 0.57% | 0.38% |
| 20-25 | 44 | 0.86% | 0.54% |
| >25 | 25 | 1.52% | 0.94% |

**Verdict:** |ret| rises monotonically with VIX in ALL, H1 and H2: YES — volatility regime scales the daily move, direction of the day is not predicted.
