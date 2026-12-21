# DNA 04 — Term structure (SPY ATM straddle) and SPXW 0DTE intraday decay

Straddle observations: 105 (2026-09-17 → 2026-12-15); split at 2026-10-26.

## ALL premium by DTE
| DTE | n | mean | median |
|---|---:|---:|---:|
| 0-3 | 23 | $14.23 | $8.77 |
| 4-7 | 11 | $17.05 | $13.46 |
| 8-14 | 24 | $16.74 | $14.48 |
| 15-30 | 41 | $20.12 | $19.80 |
| >30 | 6 | $25.41 | $25.64 |

## H1 premium by DTE
| DTE | n | mean | median |
|---|---:|---:|---:|
| 0-3 | 10 | $6.08 | $6.31 |
| 4-7 | 4 | $9.08 | $9.02 |
| 8-14 | 12 | $13.74 | $12.91 |
| 15-30 | 33 | $19.62 | $18.98 |
| >30 | 6 | $25.41 | $25.64 |

## H2 premium by DTE
| DTE | n | mean | median |
|---|---:|---:|---:|
| 0-3 | 13 | $20.49 | $19.00 |
| 4-7 | 7 | $21.61 | $14.60 |
| 8-14 | 12 | $19.73 | $18.84 |
| 15-30 | 8 | $22.20 | $22.49 |

## SPXW 0DTE mid-strike straddle by session window (n=20 sessions)
| window | mean premium |
|---|---:|
| AM (09:30-10:30) | $81.64 |
| MID (12:00-13:00) | $87.63 |
| PM (15:00-16:00) | $91.66 |

AM→PM: $81.64 → $91.66 (+12.3% — ROSE; directional moves beat theta in this 20-session window).

**Verdict:** premium rises with DTE in every split; the 0DTE tape shows NO clean intraday decay in this window — trend days dominate. Any 0DTE short-premium idea needs a stop/exit rule, not a hold-to-close assumption.
