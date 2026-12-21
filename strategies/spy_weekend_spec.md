# SPY weekend-decay spec (FROZEN 2026-12-16)

Ports the MCX crude WEEKEND_PREMIUM mechanism (sell Fri, buy Mon) with the MCX
DTE lesson built in: bucket by DTE from the start, and run the winged book
alongside the naked replica.

## Shared
Tape: `data/spy_option_tape.parquet`. Entry: Friday last regular bar; exit:
Monday last regular bar. Marks: closes minus $0.10/contract slip each way
(same proxy convention as the condor harness). Fees $9.76/round-trip per
4-leg structure ($4.88 per straddle — same rate, stated). One position per
Friday (strike nearest Friday SPY close). No TP/SL (hold to Monday close,
backtest-faithful). Split H1/H2 by date. n≈10 — exploratory by construction.

## Arms
| Arm | Structure | Sizing | Tests |
|---|---|---|---|
| WKND_NAKED | Short ATM straddle (replica) | 1 straddle fixed; report $/straddle, NO R (risk undefined) | Does the raw mechanism exist here? |
| WKND_WINGED | Short ATM straddle + long wings 2 strikes out (10-pt) | $500 risk: n = floor(500/(width − credit)) | Our book: same decay, defined risk |
| MIDWEEK | Short Wed-close ATM straddle → Thu-close buyback (naked, $/straddle) | 1 straddle fixed | Placebo: weekend theta vs ordinary overnight premium |

## DTE buckets (both weekend arms): 0–3 / 4–7 / 8–14 / 15–30 / >30 DTE at entry.
The MCX blanket edge died on this split (only 11–20 passed). If profit
concentrates outside 11–20 here, that IS the finding.

## Promotion bar (not met)
≥300 weekends is years away on one tape. This test decides DIRECTION ONLY:
replicate (collect USO/UNG + CPI arms) or kill (weekend decay is priced here).
