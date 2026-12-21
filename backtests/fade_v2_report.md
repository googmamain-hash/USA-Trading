# FADE-V2 backtest — rewritten fade + range-scaled risk (2026-12-16)

Spec: `strategies/fade_v2_spec.md` (frozen before the run). Harness:
`backtests/fade_v2_backtest.py` (symbol-parameterized). Trades:
`backtests/fade_v2_trades_{spy,qqq}.csv`. $500 base risk, 1.5c/share/side,
1.0×-range stops, 2R target, 15:55 exit. RS risk = $500 × clamp(prev_range/ATR, 0.5, 1.5).

## Result — SPY (42 signals)

| Arm | n | Win% | Total R | PF | MaxDD | Exits |
|---|---:|---:|---:|---:|---:|---|
| FADE2 | 42 | 38.1 | −11.34 | 0.51 | −13.33 | 22 STOP, 17 TIME, 3 TARGET |
| FADE2_HOLD | 42 | 50.0 | −8.81 | 0.68 | −13.56 | 42 TIME |
| FADE2_RS | 42 | 38.1 | −12.96 | 0.45 | −14.24 | 22 STOP, 17 TIME, 3 TARGET |
| ORB30_RS | 42 | 50.0 | +8.59 | 1.66 | −5.62 | 30 TIME, 8 STOP, 4 TARGET |

Halves (SPY): FADE2 −2.63/−8.71; HOLD +3.14/−11.95; RS −4.08/−8.88; ORB_RS +0.66/+7.92.

## Result — QQQ (45 signals)

| Arm | n | Win% | Total R | PF | MaxDD | Exits |
|---|---:|---:|---:|---:|---:|---|
| FADE2 | 45 | 44.4 | −9.00 | 0.59 | −10.08 | 24 TIME, 18 STOP, 3 TARGET |
| FADE2_HOLD | 45 | 46.7 | −7.11 | 0.71 | −11.15 | 45 TIME |
| FADE2_RS | 45 | 44.4 | −9.23 | 0.59 | −10.41 | 24 TIME, 18 STOP, 3 TARGET |
| ORB30_RS | 45 | 51.1 | +7.82 | 1.58 | −4.11 | 33 TIME, 8 STOP, 4 TARGET |

Halves (QQQ): FADE2 −2.35/−6.65; HOLD +3.44/−10.55; RS −2.04/−7.18; ORB_RS +1.95/+5.87.

## What this means (one verdict per line)
1. **V3 is falsified: the wide-stop fade loses on both tapes, both halves.**
   1.0×-range stops (surviving ~80% of false-break overruns by construction)
   did not save it — 22/18 stops, PF 0.51/0.59. The trigger has no edge, not
   just the stop size. First breaks carry; fading them is wrong at any stop
   this wide. The fade line of inquiry is closed at this trigger.
2. **V7 is undecided.** ORB30_RS ≈ fixed-risk ORB30 (SPY +8.59 vs +8.14; QQQ
   +7.82 vs +6.80) — scaling a winner adds a little; scaling the loser
   (FADE2_RS −12.96/−9.23 vs FADE2 −11.34/−9.00) loses more. No independent
   evidence; the gaps are within noise. Risk scaling is a multiplier on edge,
   not edge itself.
3. **ORB30_RS is the best arm on both tapes** (+8.59R SPY, +7.82R QQQ, positive
   in all four halves: +0.66/+7.92, +1.95/+5.87). Still exploratory (~90
   sessions, TIME-exit drift-capture) — scaling did not change its character.
4. FADE2_HOLD's H1 green (+3.14/+3.44) then H2 collapse (−11.95/−10.55) is the
   standard small-sample mirage pattern. Halves disagree → no signal.
