# Exploratory probe — Supertrend(10,3) stop-and-reverse on 5-min (2026-12-16)

NOT a frozen spec. Questions: does a standard Supertrend flip system survive costs, and
how often do 3-bar FVGs fill? Costs 3c/share round trip; R = |entry − supertrend line|.

## Supertrend flip trades (49 sessions, 12 symbols)

| symbol | n | win% | total R | PF |
|---|---:|---:|---:|---:|
| SPY | 100 | 49% | +8.51 | 1.28 |
| QQQ | 102 | 40% | +0.54 | 1.01 |
| AAPL | 97 | 46% | -1.73 | 0.95 |
| MSFT | 84 | 44% | -0.60 | 0.98 |
| NVDA | 104 | 34% | -19.87 | 0.60 |
| TSLA | 96 | 45% | -9.35 | 0.71 |
| AMZN | 102 | 37% | -7.02 | 0.82 |
| GOOGL | 98 | 43% | +0.96 | 1.03 |
| META | 101 | 40% | -12.92 | 0.69 |
| AMD | 104 | 48% | +2.80 | 1.07 |
| AVGO | 109 | 37% | -11.44 | 0.76 |
| MU | 109 | 46% | +2.63 | 1.06 |

**Pooled: n=1206 trades, win%=42, totalR=-47.51, PF=0.90, avgR=-0.039; halves -27.8 / -19.7. Trades/day/symbol=2.1.**

## FVG fill rate (3-bar fair-value gaps, 5-min, 49 sessions)

| symbol | FVGs | filled ≤10 bars | filled ≤20 bars | mean bars to fill |
|---|---:|---:|---:|---:|
| SPY | 927 | 61% | 71% | 5.0 |
| QQQ | 964 | 61% | 70% | 4.8 |
| AAPL | 789 | 64% | 74% | 4.7 |
| MSFT | 871 | 61% | 69% | 4.4 |
| NVDA | 884 | 63% | 72% | 4.6 |
| TSLA | 825 | 61% | 70% | 4.4 |
| AMZN | 877 | 63% | 71% | 4.4 |
| GOOGL | 902 | 61% | 69% | 4.3 |
| META | 798 | 60% | 68% | 4.5 |
| AMD | 895 | 61% | 68% | 4.5 |
| AVGO | 911 | 61% | 70% | 4.6 |
| MU | 892 | 62% | 69% | 4.6 |

**Pooled FVG: 10535 gaps, filled ≤10 bars 61%, ≤20 bars 70%.**

## Read
Supertrend flips are frequent and cost-burdened; it is a trailing-stop/timing device (same family as the ORB30
TRAIL exit we tested), not a stand-alone edge on 5-min. FVG fill rates say gaps are usually revisited; that is
a magnet/stat, not a P&L edge on its own — the entry/exit still has to beat costs.
