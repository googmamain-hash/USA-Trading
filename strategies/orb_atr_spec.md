# ORB-ATR spec — first-hour opening-range breakout on SPY (FROZEN 2026-12-16)

**Status:** frozen before the run. Any change = new arm, never an edit.

## Primary arm — ORB30_BREAK
| Parameter | Value |
|---|---|
| Underlying / data | SPY 5-min (Robinhood `spy_5min.parquet`), regular session only |
| Range | 09:30–10:00 ET high/low (6 bars) |
| Range filter | Skip if range < 0.25× ATR$ (ATR20 daily range% × prior close). Too tight = noise |
| Entry | First 5-min bar **closing** outside the range (≥09:35... first bar after 10:00 with close > high → long; close < low → short). One entry per session max |
| Stop | Opposite range edge (long: range low; short: range high) |
| Target | 2R from entry |
| Time exit | Last bar ≤ 15:55 ET at close |
| Sizing | 0.5% of $100k = $500 risk; shares = floor(500 / |entry − stop|); skip if < 1 share... (always ≥1 on SPY) |
| Costs | $0.005 commission + $0.01 slippage per share per side |

## Arms (all run before interpreting the primary)
1. **ORB15_BREAK** — same with 09:30–09:45 range. Tests whether 30-min is special.
2. **ORB30_HOLD** — same entry, no TP/SL, flat at 15:55. Tests whether exits add anything.
3. **ORB30_FADE** — fade the first break: at the break bar, enter the OPPOSITE direction; stop = break extreme ± 0.15×ATR buffer (long fade: stop above break-bar high + buffer); target 2R; time exit 15:55. Tests whether breaks fail more than follow through.
4. Day-cluster: one trade per session by construction. Report raw + H1/H2.

## Promotion bar (not met: ~49 sessions available)
≥300 sessions, positive in BOTH halves, expectancy positive after costs, max DD
tolerable, beats SPY buy-and-hold over the same window. If only FADE wins, the
hypothesis flips to mean-reversion — it does not validate the breakout.
