# ORB-EXITS backtest — binding exits on the ORB30 entry (2026-12-16)

Spec: `strategies/orb_exits_spec.md` (frozen before the run). Harness:
`backtests/orb_exits_backtest.py`. Trades: `backtests/orb_exits_trades_{spy,qqq}.csv`.
Same trigger/stop/sizing/costs as ORB30_BREAK; stop fills first on ambiguity.

## Result — SPY (42 signals)

| Arm | n | Win% | Avg R | Total R | PF | MaxDD | Exits |
|---|---:|---:|---:|---:|---:|---:|---|
| ORB30_TP1R | 42 | 54.8 | +0.189 | +7.94 | 1.71 | −2.81 | 18 TARGET, 17 TIME, 7 STOP |
| ORB30_TRAIL | 42 | 52.4 | +0.242 | +10.16 | 1.91 | −4.57 | 28 TIME, 14 STOP |

Halves: TP1R +1.66/+6.28; TRAIL +2.29/+7.87.

## Result — QQQ (45 signals)

| Arm | n | Win% | Avg R | Total R | PF | MaxDD | Exits |
|---|---:|---:|---:|---:|---:|---:|---|
| ORB30_TP1R | 45 | 53.3 | +0.157 | +7.05 | 1.59 | −2.50 | 24 TIME, 14 TARGET, 7 STOP |
| ORB30_TRAIL | 45 | 53.3 | +0.150 | +6.75 | 1.57 | −2.90 | 31 TIME, 14 STOP |

Halves: TP1R +1.72/+5.33; TRAIL +1.91/+4.84.

## Baselines (prior reports, same entries)
SPY: BREAK(2R) +8.14, HOLD +7.57. QQQ: BREAK +6.80, HOLD +5.58.

## What this means (one verdict per line)
1. **Exits are tested now, and the entry survives all of them.** TP1R, TRAIL,
   HOLD and 2R are each green in all four halves (SPY H1/H2 × QQQ H1/H2).
   Eight exit-cells, zero red — the robustness sits in the ORB30 trigger.
2. **No exit dominates.** TRAIL is best on SPY (+10.16R, PF 1.91) but tied on
   QQQ (+6.75 vs TP1R +7.05 vs BREAK +6.80). Exit choice doesn't separate;
   the entry carries. Do not crown TRAIL.
3. **TP1R buys smoothness, not return.** TP1R maxDD (−2.81/−2.50R) is ~half of
   HOLD's (−8.23/−7.77R) for ~same total. If this ever trades real size, the
   calmer curve is the argument for TP1R — not extra profit.
4. **Still exploratory.** ~90 sessions per arm in one regime-skewed window, H2
   does the work everywhere, TIME exits still dominate TRAIL (28–31 of 42–45).
   Widen with time toward the 300-session bar before any promotion talk.
