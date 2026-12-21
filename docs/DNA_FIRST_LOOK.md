# DNA first look — SPY + SPY options (exploratory)

Underlying: 595 sessions 2024-08-01 → 2026-12-14. Option tape: 20006 real bars, 2026-09-17 → 2026-12-15, 30 contracts, intervals ['10minute', 'hour'].

## 1. Daily move and gap by VIX bucket
| VIX | n | mean abs ret | mean abs gap | gap share of path |
|---|---:|---:|---:|---:|
| <15 | 68 | 0.44% | 0.21% | 38.1% |
| 15-20 | 381 | 0.56% | 0.38% | 47.0% |
| 20-25 | 97 | 0.87% | 0.52% | 42.8% |
| >25 | 47 | 1.93% | 1.19% | 41.9% |

## 2. Weekday effect (SPY daily returns)
| day | n | mean ret | mean abs ret |
|---|---:|---:|---:|
| Monday | 115 | +0.211% | 0.730% |
| Tuesday | 123 | +0.037% | 0.597% |
| Wednesday | 121 | +0.189% | 0.667% |
| Thursday | 116 | -0.134% | 0.764% |
| Friday | 119 | -0.063% | 0.791% |

## 3. Option tape composition
| expiry | interval | bars | sessions | first | last |
|---|---|---:|---:|---|---|
| 2026-10-16 | 10minute | 8580 | 22 | 2026-09-17 | 2026-10-16 |
| 2026-11-20 | 10minute | 10136 | 26 | 2026-10-16 | 2026-11-20 |
| 2026-12-18 | hour | 1290 | 22 | 2026-11-13 | 2026-12-15 |

## 4. ATM straddle premium by DTE bucket
| DTE | n | mean ATM straddle | median |
|---|---:|---:|---:|
| 0-3 | 9 | $21.68 | $19.00 |
| 4-7 | 6 | $20.77 | $14.34 |
| 8-14 | 15 | $19.30 | $17.35 |
| 15-30 | 34 | $24.46 | $21.95 |
| >30 | 6 | $28.65 | $28.27 |

Straddle observations: 70; mean premium $23.04.

## Verdict
Exploratory only. Tranche is 3 expiries × 5 strikes, mixed granularity (10-minute / hourly), no bid/ask, no OI, no Greeks. Do not promote any strategy from these numbers; use them to choose which DNA questions to test next.
