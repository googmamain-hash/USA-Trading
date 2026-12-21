# ORB-ATR backtest — SPY + QQQ 5-min, 49 sessions each (2026-10-07 → 12-14)

Spec: `strategies/orb_atr_spec.md` (frozen before the SPY run; QQQ is the
identical spec on a different tape). Harness: `backtests/orb_atr_backtest.py`
(symbol-parameterized; SPY rerun writes `orb_atr_trades_spy.csv`).
Trades: `backtests/orb_atr_trades_{spy,qqq}.csv`.
$500 risk/trade, 1.5c/share/side, 2R target, range-edge stop, 15:55 time exit.
Buy-and-hold over the window: SPY **−10.27%**, QQQ **−16.62%**.

## Result — SPY

| Arm | n | Win% | Avg R | Total R | PF | MaxDD | P&L $ | Exits |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| ORB30_BREAK | 42 | 50.0 | +0.194 | +8.14 | 1.64 | −4.37 | +4,067 | 30 TIME, 8 STOP, 4 TARGET |
| ORB15_BREAK | 32 | 46.9 | +0.221 | +7.08 | 1.57 | −2.55 | +3,540 | 15 TIME, 10 STOP, 7 TARGET |
| ORB30_HOLD | 42 | 50.0 | +0.180 | +7.57 | 1.47 | −8.23 | +3,785 | 42 TIME |
| ORB30_FADE | 42 | 28.6 | −0.154 | −6.45 | 0.79 | −8.43 | −3,224 | 30 STOP, 12 TARGET |
| ORB15_HOLD | 32 | 46.9 | +0.056 | +1.80 | 1.11 | −6.93 | +900 | 32 TIME |

Halves (SPY): BREAK +0.61R/+7.53R; ORB15 +2.14R/+4.94R; HOLD −2.35R/+9.92R;
FADE −1.30R/−5.15R. Median stop 0.49× ATR (break), 0.17× (fade).

## Result — QQQ (identical spec, different tape, 219 trades)

| Arm | n | Win% | Avg R | Total R | PF | MaxDD | P&L $ | Exits |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| ORB30_BREAK | 45 | 51.1 | +0.151 | +6.80 | 1.53 | −3.08 | +3,399 | 33 TIME, 8 STOP, 4 TARGET |
| ORB15_BREAK | 42 | 38.1 | −0.071 | −2.96 | 0.85 | −7.82 | −1,482 | 23 TIME, 16 STOP, 3 TARGET |
| ORB30_HOLD | 45 | 53.3 | +0.124 | +5.58 | 1.35 | −7.77 | +2,788 | 45 TIME |
| ORB30_FADE | 45 | 33.3 | −0.066 | −2.99 | 0.90 | −7.06 | −1,495 | 29 STOP, 12 TARGET, 4 TIME |

Halves (QQQ): BREAK +2.66R/+4.14R; ORB15 −1.00R/−1.96R; HOLD −3.18R/+8.76R;
FADE −0.22R/−2.77R. Median stop 0.54× ATR.

## What this means (one verdict per line)
1. **ORB30_BREAK is the only arm positive in all four cells** (SPY +0.61/+7.53,
   QQQ +2.66/+4.14). Same shape on both tapes: ~50% win, TIME exits dominate
   (30–33 of 42–45), 8 stops, 4 targets. Candidate entry, not a system.
2. **ORB15 does not survive the tape switch** (+7.08R SPY, −2.96R QQQ, negative
   in both QQQ halves). Per the spec's own noise rule it is discarded.
3. **The entry is the strategy; the 2R exits add almost nothing.** HOLD ≈ BREAK
   on both tapes (SPY +7.57 vs +8.14; QQQ +5.58 vs +6.80). This is "trade the
   first 30-min break, hold to close".
4. **Fades lose on both tapes** (PF 0.79 / 0.90, negative halves except one
   near-flat). Breaks carry more than they fail.
5. **Tension with the catch spec stands as logged:** range-edge stops are
   ~0.5× ATR median and survived (8 stops/42–45) — risking the opening range,
   not the day range.
6. **Still exploratory:** ~90 sessions in one regime-skewed window, H2 does the
   work on both tapes (volatile selloff), TIME-exit dominance means this is a
   drift-capture, not a tested target/stop system.

## Next
- Tape grows itself now: `jobs/weekly_collect.py` (Mondays 06:00 IST) + full
  re-run `jobs/monthly_rerun.py` (1st of month 07:00 IST); both scheduled as
  Hermes cron jobs, reports land in inbox, logs in `logs/`.
- Promotion needs ~300 sessions + both-halves green — the monthly job watches
  for exactly that. No manual re-runs needed.
