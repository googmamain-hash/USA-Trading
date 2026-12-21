# Last-30m reversal — 5 symbols, 2017→2026 (frozen spec strategies/last30_reversal_spec.md)

n days: 2491; cost 2.0bp round trip; entry close, exit next open (arm C: next close).

## Arm results (EW across 5 symbols)

| arm | days | mean bp | t | H1 bp | H2 bp | positive symbols |
|---|---:|---:|---:|---:|---:|---|
| A_FADE_ALL | 2491 | +3.35 | +1.82 | +2.22 | +4.49 | 5/5 |
| B_FADE_EXTREME | 1367 | +7.69 | +2.09 | +7.40 | +7.97 | 5/5 |
| C_FADE_ALL_CLOSE | 2491 | +7.04 | +2.44 | +9.35 | +4.73 | 5/5 |
| D_BASELINE_LONG | 2491 | +4.97 | +2.43 | +8.09 | +1.85 | 4/5 |

## Arm A legs (long days = weak last30; short days = strong last30)

| leg | days | mean bp | t | win% |
|---|---:|---:|---:|---:|
| LONG (last30<0) | 1790 | +10.00 | +4.07 | 57% |
| SHORT (last30>0) | 1865 | -6.20 | -2.11 | 45% |

## Arm A by year

| year | days | mean bp | t |
|---|---:|---:|---:|
| 2017 | 240 | -1.24 | -0.44 |
| 2018 | 251 | -6.31 | -1.20 |
| 2019 | 252 | -3.21 | -0.75 |
| 2020 | 253 | +18.55 | +1.77 |
| 2021 | 252 | +3.13 | +0.83 |
| 2022 | 251 | +7.15 | +1.00 |
| 2023 | 250 | -0.59 | -0.13 |
| 2024 | 252 | +1.97 | +0.46 |
| 2025 | 250 | +5.59 | +0.95 |
| 2026 | 240 | +8.41 | +1.44 |

## Arm A by symbol

| sym | days | mean bp | t |
|---|---:|---:|---:|
| AAPL | 2449 | +2.84 | +1.19 |
| MSFT | 2327 | +4.64 | +1.99 |
| NVDA | 2449 | +4.58 | +1.09 |
| QQQ | 2407 | +3.12 | +1.70 |
| SPY | 2449 | +2.04 | +1.35 |

## Verdict
1. FADE_ALL: mean +3.35bp/day (t +1.82), H1 +2.22 / H2 +4.49, symbols positive 5/5.
2. FADE_EXTREME (|z|≥1): mean +7.69bp (t +2.09), H1 +7.40 / H2 +7.97, n days 1367.
3. BASELINE_LONG (overnight drift): mean +4.97bp (t +2.43) — fade does NOT beat the drift benchmark.
4. Promotion bar: NOT MET.
