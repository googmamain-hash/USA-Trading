# SPY event-crush test — MCX EIA_PRE port (2026-12-16)

Spec: `strategies/spy_event_spec.md` (frozen before the run). Harness:
`backtests/spy_event_backtest.py`. Trades: `backtests/spy_event_trades.csv`.
CPI 10-14/11-10/12-10 (8:30 ET) + FOMC decision 10-28/12-09 (14:00 ET).
Entry prior close, exits k=1/k=2 closes; placebo T-5→T-4. Close-mark proxy,
$0.10/leg slip, $4.88/straddle fees. Winged = 10-pt wings, $500 risk.

## Result (naked $/straddle)

| Variant | n | P&L $ | Win% |
|---|---:|---:|---:|
| K1 (replica: exit event close) | 9 | −2,896 | 44 |
| K2 (exit +1 session) | 9 | −4,570 | 44 |
| Placebo (non-event days) | 7 | +152 | 71 |

K1 by event: Oct CPI −223, Nov CPI +128, Dec CPI −3,050, Oct FOMC +100, Dec FOMC +148.
K2 by event: Oct CPI +192, Nov CPI +231, Dec CPI −2,690, Oct FOMC +508, Dec FOMC −2,812 (exit lands on CPI day — flagged overlap).
WINGED: 1 sized (FOMC Oct-28, structural blocker again), −$160 (−0.32R).

## What this means (one verdict per line)
1. **The event crush fails on SPY here: K1 −$2,896, K2 −$4,570.** Selling into
   scheduled events bled — December storm days (−$3,050/−$2,690/−$2,812) dominate,
   calm events were a coin flip (±$100–500). Realized vol ate the premium.
2. **K2 is worse than K1 — replicating MCX's own k=2 finding in sign.**
   Holding the extra day added −$1,674. The one MCX sub-result that ports is
   the one that says "don't do the extended hold".
3. **Placebo is noise (+$152, n=7).** No evidence pre-event premium is special
   in either direction; the event days were not systematically better.
4. **Scope the kill:** 5 events, one Sep–Dec window, two of them in a −10% SPY
   tape. This falsifies "scheduled-event short premium" as a standing rule on
   SPY — not the proposition that some single event misprices. Earning a
   re-test needs a new mechanism (e.g. IV-rank gate: only sell top-decile
   pre-event IV), never more of the same Fridays.
