# SPX VRP put-spread — 118 monthly expiries, 2017-02 → 2026-11

Spec `strategies/spx_vrp_spec.md` (frozen 2026-12-17). Short put = highest strike ≤ 0.95×S, long put ≤ 0.90×S, exit ≤21 DTE / TP 50% / stop 2× credit, cost 0.64 pts per spread.

## Arm results ($ per 1-lot spread)

| arm | n | mean $ | t | win% | total $ | mean R |
|---|---:|---:|---:|---:|---:|---:|
| ALL | 118 | +49 | +0.27 | 74% | +5821 | +0.005 |
| RANK_HIGH (vrank≥0.5) | 60 | -121 | -0.38 | 68% | -7275 | -0.002 |
| RANK_LOW (vrank<0.5) | 58 | +226 | +1.31 | 79% | +13096 | +0.013 |

## ALL by VIX-rank quintile

| quintile | n | mean $ | t | win% | total $ |
|---|---:|---:|---:|---:|---:|
| Q1 (vrank 0.07) | 25 | +110 | +0.49 | 76% | +2751 |
| Q2 (vrank 0.24) | 22 | +102 | +0.31 | 77% | +2253 |
| Q3 (vrank 0.49) | 24 | +368 | +1.01 | 83% | +8823 |
| Q4 (vrank 0.71) | 23 | +174 | +0.40 | 74% | +4013 |
| Q5 (vrank 0.91) | 24 | -501 | -0.82 | 58% | -12019 |

## ALL by year

| year | n | mean $ | total $ | win% |
|---|---:|---:|---:|---:|
| 2017 | 12 | +80 | +959 | 83% |
| 2018 | 12 | -134 | -1612 | 75% |
| 2019 | 12 | +574 | +6888 | 92% |
| 2020 | 12 | -76 | -914 | 67% |
| 2021 | 12 | +944 | +11324 | 92% |
| 2022 | 12 | -684 | -8214 | 50% |
| 2023 | 12 | +232 | +2787 | 75% |
| 2024 | 12 | +322 | +3864 | 75% |
| 2025 | 12 | -710 | -8514 | 67% |
| 2026 | 10 | -75 | -747 | 60% |

## Halves (by entry date)

| half | n | mean $ | t | win% | total $ |
|---|---:|---:|---:|---:|---:|
| H1 | 60 | +277 | +1.59 | 82% | +16645 |
| H2 | 58 | -187 | -0.57 | 66% | -10824 |

## Exit reasons / DTE

- reasons: {'TAKE_PROFIT': 87, 'STOP': 29, 'TIME': 2}; mean DTE entry 45.0, exit 35.8
- mean credit 20.0 pts, mean width 212 pts, mean risk $19,170

## Verdict
1. ALL: mean +49 $/spread (t +0.27), win 74%, total +5821 $; H1 +277 / H2 -187 $.
2. Gate: RANK_HIGH -121 $ (t -0.38, n=60) vs RANK_LOW +226 $ (t +1.31, n=58).
3. Promotion bar: NOT MET.
4. Caveats: entry/exit/mgmt at daily trade-close prices (stale-print risk, no bid/ask), cost 0.64 pts per spread, 5% wide spread at 5% OTM (moneyness rule, no delta), n=118 cycles.

## RANK_LOW robustness (the 79% WR arm) — 2026-12-17 follow-up
- n=58 cycles; 46 wins / 12 losses (79%). Avg win **+$813**, avg loss **−$2,027** (payoff 0.40).
  Breakeven win rate with that payoff = 71%. So 79% clears it only by 8 points; mean +$226, t 1.31 (p≈0.19).
- Costless t 1.68; cost 0.32 pts t 1.49; cost 1.00 pts t 1.10. Halves: H1 +$197 (t 0.92) / H2 +$256 (t 0.92).
- Fragility: excluding 2021 alone → +$112 (t 0.57); excluding 2021+2025 → **+$31 (t 0.16)**;
  excluding 2021+2025+2019 → **−$12 (t −0.05)**. Two years carry the result.
- Worst cycles: 2022-01-04 STOP −$3,704; 2026-06-02 STOP −$3,594; 2018-10-02 STOP −$2,783 (11 stops of 58).
- Out-of-sample pre-2017 attempted: LSE free plan history is a rolling 120 months (starts 2016-12-17) —
  every 2013-2016 SPX expiry export returned HTTP 403. No pre-period OOS possible on this plan.
- Conclusion: not a validated edge; the 79% WR is the structure of an OTM put spread (small wins, fat losses),
  and the gate was found post-hoc on the same 118 cycles. Needs forward data before any capital.
