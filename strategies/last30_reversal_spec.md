# Last-30m reversal — spec (FROZEN 2026-12-17)

Question: after a weak last-30-minutes, does the very next open tend to be higher
(and vice versa)? The exploration (docs/explore_lse_10y.md §13) showed a −0.163
correlation between last-30m return and next opening gap: fade the close-hour move.

## Data & rule
- Universe: SPY, QQQ, AAPL, MSFT, NVDA. 10y LSE 5-min RTH, 2017-01-02 → 2026-12-16.
- Signal at session t: `last30 = close_t / close_{15:25 bar}_t − 1` (i.e. return
  from 15:30 ET to the close).
- Entry: at the close of t (the 15:55 bar close, assumes MOC-style fill).
- Exit: at the open of t+1 (09:30 bar open), arm A/B/C/D below.
- Costs: 2 bp round-trip of notional (0.0002). Sizing: $10,000 notional per trade per symbol.
- One trade per symbol per day. EW portfolio = mean of the 5 symbol returns each day.

## Arms (all: direction = fade, i.e. −sign(last30))
| Arm | Filter | Exit |
|---|---|---|
| A FADE_ALL | none (every day |last30|>0) | next open |
| B FADE_EXTREME | |last30| ≥ 1.0 × rolling 20-day σ(last30), σ lagged 1 day | next open |
| C FADE_ALL_CLOSE | none | next close |
| D BASELINE_LONG | always +1 (no signal) — the overnight drift benchmark | next open |

- Also split A into LONG days (last30<0 → buy) vs SHORT days (last30>0 → short);
  and report by symbol / half / year.
- If |last30| is exactly 0 → skip.

## Promotion bar
EW (5 names per day) mean > 0 after 2bp cost, t ≥ 2, both halves of the sample positive,
≥4/5 symbols positive, AND fade must beat the always-long benchmark (if the overnight
drift alone earns more, the signal adds nothing).
