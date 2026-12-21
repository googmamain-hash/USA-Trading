# Overnight drift — 12 years (2015-01 → 2026-12), 10 stocks equal-weight

n=3006 sessions. Buy close(t), sell open(t+1); cost 2bp round-trip of notional (CORRECTED 2026-12-17: old $0.03/share on split-adjusted prices was a bug). Spec: strategies/overnight_drift_spec.md (unchanged).

## Era split

| era | n | mean bps | t | ann % | win% |
|---|---:|---:|---:|---:|---:|
| 2015-2019 | 1258 | +8.02 | +3.06 | +20.2% | 56% |
| 2020-2022 | 756 | +4.46 | +0.85 | +11.2% | 55% |
| 2023-2026 | 992 | +11.14 | +2.83 | +28.1% | 56% |

## Beta check vs SPY overnight (full 12y)

beta 1.42 | alpha +6.72 bps/day | alpha t +6.27 | R² 0.75

## Yearly means (bps/day, t)

| year | mean bps | t |
|---|---:|---:|
| 2015 | +2.47 | +0.39 |
| 2016 | +11.75 | +2.18 |
| 2017 | +13.23 | +3.18 |
| 2018 | +2.86 | +0.41 |
| 2019 | +9.76 | +1.62 |
| 2020 | +16.66 | +1.43 |
| 2021 | +11.89 | +2.23 |
| 2022 | -15.29 | -1.69 |
| 2023 | +4.84 | +0.78 |
| 2024 | +18.10 | +2.54 |
| 2025 | +12.64 | +1.40 |
| 2026 | +8.83 | +0.99 |

## Verdict
1. 12y: +8.15 bps/day, t +3.78. Era means: 2015-2019 +8.0, 2020-2022 +4.5, 2023-2026 +11.1 bps.
2. Beta to SPY overnight 1.42, alpha +6.72 bps (t +6.27) — alpha survives; the drift is more than market beta.
3. Costs assumed 3c/share; no borrow/short side (this is a long-only overnight hold). Capture needs MOC/MOO orders at the US close (02:30 IST) — operational note for paper.
