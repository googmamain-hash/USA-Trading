# SPXW 0DTE iron condor — backtest on the real tape (2026-12-16, widened 45 sessions)

Harness: `backtests/spxw_condor_backtest.py`. Tape: `data/spxw_condor_tape.parquet`
(45 0DTE sessions, 2026-10-12 → 12-14: 25 calm VIX 15–21 + 20 volatile VIX 19–36).
Legs: `data/spxw_condor_legs.json`. Trades: `backtests/spxw_condor_trades.csv`.
Fills: entry at OPEN of first bar ≥ entry ET minus $0.40 slip; marks/exits on
CLOSEs plus $0.40 against us; arbitrage caps (condor [0,$1000], spread [0,$500]).
Fees $9.76/condor. Skip rules NOT applied (no calendar/intraday SPX).
Cost filter: net credit/debit must clear $0.75 or NO_TRADE_COST.

## Result (n=45 sessions, $500 risk)

| Arm | Trades | Win% | Total R | PF | MaxDD | P&L $ | Exits |
|---|---:|---:|---:|---:|---:|---:|---|
| C16 (1.0σ condor) | 0 | — | — | — | — | — | 35 COST, 10 SIZE |
| C10 (1.3σ condor) | 0 | — | — | — | — | — | 42 COST, 3 SIZE |
| C25 (0.7σ condor) | 1 | 100 | +0.89 | — | 0.00 | +445 | TARGET 11-16 |
| PUT16 (put spread) | 3 | 100 | +5.13 | inf | 0.00 | +2,567 | 3 TARGET |
| C16_HOLD | 0 | — | — | — | — | — | 35 COST, 10 SIZE |
| C16_0945 / C16_1030 | 0 | — | — | — | — | — | same as C16 |
| LONG16 (flip) | 33 | 9.1 | −23.15 | 0.08 | −22.13 | −11,573 | 30 STOP, 3 TARGET |

SPX buy-and-hold over the 45 sessions: **−10.54%**.
25 added calm sessions (10-12 → 11-13) contributed **zero** short-premium trades;
PUT16's 3 trades and C25's 1 trade all sit in the volatile 11-16 → 12-07 window.

## What this means (one verdict per line)
1. **The 5-wide 0DTE condor is untradeable at $500 risk — in both regimes.**
   Calm window: credits can't clear the $0.75 cost filter. Volatile window:
   credits clear costs but max loss ($1000−credit) exceeds $500. 0/90
   condor-sessions traded. Structural, not a signal problem.
2. **PUT16's +5.13R is one trade.** 11-23 whipsaw (n=6) made +4.44R; the other
   two total +0.69R. H1 +5.02R / H2 +0.11R. n=3 is not evidence.
3. **The flip loses in both halves** (−11.49R / −11.66R, PF 0.08, 33 trades).
   The harness prices direction correctly — long 0DTE premium bled in a
   −10.54% tape, exactly as theta predicts.
4. **Without the $0.75 cost filter, micro-credit trades bled −1.22R over 10
   trades** (TP fills below cost). Costs are the strategy at this size.

## Bugs caught (wrong numbers never reported as findings)
- v1 compared UTC stamps to ET clocks: entry fired on the first bar and
  sessions were cut at 10:55 ET. All v1 P&L discarded; v2+ use ET throughout.
- v1 exit marks were uncapped: stop fills exceeded the structure's defined max
  loss (e.g. −16.8R on a $500-risk trade). v2+ caps at arbitrage bounds.
- v1 LONG16 was a short with a debit label (17/20 negative debits). Rebuilt as
  buy-inner/sell-outer.
- v2 worst-mark fills (bar LOW/HIGH as bid/ask) rejected every short entry:
  bar extremes overstate the spread. v3 uses open/close proxies + $0.10/leg
  slip, stated as unverified.

## Next
- Widen the tape (more sessions; re-centered SPY grids) before any re-test.
- A cheaper vehicle for the $500 budget (2-wide? single spreads) only if the
  user asks — it changes the spec, so it becomes a new arm, not an edit.
