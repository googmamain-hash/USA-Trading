# DNA 05 — Skew (put vs call at/around ATM, SPY)

Observations: 55; split at 2026-10-14. Ratios >1 = puts richer.
Coverage: 2026-09-17 → 2026-12-15, all VIX ≤20 — the Nov–Dec high-VIX regime is NOT in this sample (spot moved off the fixed strike grid; see docs/DATA_INVENTORY.md).

## ALL
| VIX | n | ATM P/C | OTM P/C |
|---|---:|---:|---:|
| <15 | 5 | 0.87 | 0.96 |
| 15-20 | 47 | 0.81 | 0.89 |

## H1
| VIX | n | ATM P/C | OTM P/C |
|---|---:|---:|---:|
| <15 | 5 | 0.87 | 0.96 |
| 15-20 | 25 | 0.79 | 0.87 |

## H2
| VIX | n | ATM P/C | OTM P/C |
|---|---:|---:|---:|
| 15-20 | 22 | 0.95 | 1.04 |

**Verdict:** snapshot-matched OTM put/call notional ratio ALL/H1/H2 (1.06/0.91/1.22×) on n=55 — no persistent skew in this small tranche; do not trade skew yet.
