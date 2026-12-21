# DNA 07 — Index anatomy: how the US indices move

Daily panel 594 sessions (2024-08-02 → 2026-12-14); split at 2025-10-09.
Intraday SPY/SPX 5-min below. Symbols: SPY, QQQ, IWM, SPX, NDX.

## A. Drift is small, path is the trade

| index | mean |ret| | mean range | range/|ret| | trend-day* % |
|---|---:|---:|---:|---:|
### ALL
| SPY | 0.71% | 1.09% | 1.5x | 34% |
| QQQ | 1.01% | 1.50% | 1.5x | 34% |
| IWM | 1.00% | 1.62% | 1.6x | 34% |
| SPX | 0.71% | 1.08% | 1.5x | 39% |
| NDX | 1.02% | 1.47% | 1.4x | 37% |

### H1
| SPY | 0.73% | 1.13% | 1.6x | 37% |
| QQQ | 0.94% | 1.48% | 1.6x | 36% |
| IWM | 1.02% | 1.68% | 1.6x | 34% |
| SPX | 0.72% | 1.12% | 1.5x | 41% |
| NDX | 0.95% | 1.44% | 1.5x | 38% |

### H2
| SPY | 0.69% | 1.05% | 1.5x | 31% |
| QQQ | 1.08% | 1.53% | 1.4x | 32% |
| IWM | 0.97% | 1.56% | 1.6x | 34% |
| SPX | 0.69% | 1.04% | 1.5x | 37% |
| NDX | 1.08% | 1.50% | 1.4x | 35% |

*trend-day = |close−open| covers >60% of high−low. Verdict in §08.
## B. Gaps: fade or follow?

### SPY
| sample | n | P(same sign gap→intraday) | gap-fill** % | corr |
|---|---:|---:|---:|---:|
| ALL | 594 | 48.8% | 31.0% | -0.09 |
| H1 | 298 | 48.0% | 32.6% | -0.12 |
| H2 | 296 | 49.7% | 29.1% | -0.05 |

### SPX
| sample | n | P(same sign gap→intraday) | gap-fill** % | corr |
|---|---:|---:|---:|---:|
| ALL | 594 | 52.5% | 30.3% | +0.02 |
| H1 | 298 | 52.7% | 31.9% | -0.00 |
| H2 | 296 | 52.4% | 28.4% | +0.05 |

**gap-fill = close crosses back through the prior close.
## C. Day-to-day persistence

| index | P(up\|prev up) | P(down\|prev down) | avg run | streak≥3 % of days |
|---|---:|---:|---:|---:|
### ALL
| SPY | 53.7% | 44.2% | 1.97 | 24.3% |
| QQQ | 54.4% | 42.4% | 1.96 | 23.4% |
| IWM | 50.6% | 44.4% | 1.91 | 23.2% |
| SPX | 54.5% | 44.8% | 2.00 | 25.6% |
| NDX | 53.7% | 39.9% | 1.91 | 21.9% |

### H1
| SPY | 54.7% | 37.6% | 1.90 | 20.4% |
| QQQ | 56.0% | 36.9% | 1.92 | 23.2% |
| IWM | 49.4% | 44.0% | 1.87 | 19.5% |
| SPX | 54.4% | 38.1% | 1.90 | 21.7% |
| NDX | 55.1% | 32.8% | 1.85 | 21.1% |

### H2
| SPY | 52.6% | 49.7% | 2.04 | 28.3% |
| QQQ | 52.6% | 46.8% | 1.99 | 23.5% |
| IWM | 51.9% | 44.5% | 1.93 | 26.8% |
| SPX | 54.5% | 50.4% | 2.10 | 29.8% |
| NDX | 52.2% | 45.7% | 1.96 | 22.5% |

## D. A few days carry the move

| index | total log-ret | top-10 sessions share | sessions for 50% of Σ\|ret\| |
|---|---:|---:|---:|
### ALL
| SPY | +25.0% | 11.3% | 109 (18%) |
| QQQ | +31.8% | 9.9% | 116 (20%) |
| IWM | +18.6% | 8.4% | 128 (22%) |
| SPX | +24.9% | 10.9% | 110 (19%) |
| NDX | +31.8% | 9.8% | 117 (20%) |

### H1
| SPY | +21.2% | 19.6% | 50 (17%) |
| QQQ | +28.4% | 17.3% | 53 (18%) |
| IWM | +12.4% | 15.7% | 61 (20%) |
| SPX | +21.2% | 18.9% | 51 (17%) |
| NDX | +28.4% | 17.0% | 54 (18%) |

### H2
| SPY | +3.8% | 15.2% | 60 (20%) |
| QQQ | +3.4% | 14.0% | 63 (21%) |
| IWM | +6.2% | 11.9% | 68 (23%) |
| SPX | +3.6% | 15.2% | 60 (20%) |
| NDX | +3.3% | 13.8% | 64 (22%) |

## E. Stop sizing in ATR units (SPX)

| sample | median range/ATR20 | 80th | 90th | median \|gap\|/ATR20 |
|---|---:|---:|---:|---:|
| ALL | 0.91 | 1.29 | 1.61 | 0.27 |
| H1 | 0.89 | 1.28 | 1.53 | 0.24 |
| H2 | 0.94 | 1.30 | 1.71 | 0.30 |

## F. Indices move together; NDX moves most

| pair | corr | beta (row on SPX) |
|---|---:|---:|
| SPY vs SPX | 0.997 | 1.02 |
| QQQ vs SPX | 0.952 | 1.32 |
| IWM vs SPX | 0.856 | 1.09 |
| NDX vs SPX | 0.953 | 1.32 |

On SPX-up days (n=325): mean NDX +0.927% vs SPX +0.688%. On SPX-down days (n=269): NDX -0.979% vs SPX -0.726%.

