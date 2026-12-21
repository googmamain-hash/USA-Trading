# SPY weekend-decay test — MCX port (2026-12-16)

Spec: `strategies/spy_weekend_spec.md` (frozen before the run). Harness:
`backtests/spy_weekend_backtest.py`. Trades: `backtests/spy_weekend_trades.csv`.
Fri-last-bar → Mon-last-bar (weekend) and Wed→Thu (placebo), ATM straddle.
Close-mark proxy, $0.10/leg slip, $4.88/straddle or $9.76/condor fees.
10 Fridays, 10 Wednesdays (Sep–Dec 2026 tape).

## Result

| Arm | n | P&L $ | Mean $ | Win% | R |
|---|---:|---:|---:|---:|---|
| WKND_NAKED (replica) | 18 | −1,231 | −68 | 50 | n/a (risk undefined) |
| WKND_WINGED ($500 risk) | 4 | −636 | −159 | 0 | −1.27R, PF 0.00 |
| MIDWEEK_NAKED (placebo) | 19 | −7,875 | −414 | 47 | n/a |

DTE buckets (weekend naked): 4–7: −$1,293 (1/5); 8–14: +$944 (3/4); 15–30: −$882 (4/7); >30: $0 (1/2).
Midweek 0–3 DTE: −$4,480 over 5 (overnight gamma near expiry kills).
WINGED sized only 4 of 18 (same $500-vs-width structural blocker as the condor).

## What this means (one verdict per line)
1. **The MCX weekend edge does NOT replicate on SPY here.** Naked replica
   −$1,231 over 18 pairs, 50% win — zero with costs. No DTE bucket passes
   anything (best cell is +$944 on n=4). Kill the SPY weekend replica.
2. **The midweek placebo is emphatically worse** (−$7,875), so this isn't
   "overnight premium works, weekend doesn't" — short premium into the close
   bled on both, and near-expiry overnights are the worst of it.
3. **This kills the WEEKEND mechanism, not the EVENT mechanism.** NG EIA_PRE
   (PF 1.91) is about scheduled volatility events, not calendar weekends.
   Its US analogs (CPI/FOMC crush on SPY; EIA on USO/UNG) are untested and
   unaffected by this result. Do not collect USO/UNG for a weekend replica —
   do it only if testing the event crush.
