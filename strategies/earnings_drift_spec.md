# Earnings-drift (PEAD) spec — FROZEN 2026-12-16

Question: after the earnings reaction day, does the stock keep drifting in the
direction of the surprise for the next week? (Post-Earnings-Announcement Drift.)

## Rule
- Events: yfinance earnings rows for the 10 names with a non-null surprise and
  a report date inside the daily-history window (2015-01 → 2026-12).
- Reaction day: if report timestamp hour >= 16:00 ET → first session strictly
  after report date; else first session on/after report date (BMO).
- Entry: reaction-day CLOSE (do not chase the reaction itself).
- Direction: LONG if surprise_pct > 0, SHORT if surprise_pct < 0.
- Hold: 5 sessions; exit at the close of reaction-day+5 (or last available).
- Costs: $0.03/share round trip (1.5c/side) = 0.03/entry in return terms.
- One trade per (symbol, event). No overlap rule — overlapping events across
  symbols are the intended portfolio.

## Benchmarks
- SPY over the same 5-session window, same direction (market adjustment).
- Same-event random-direction placebo is not needed; sign flip is the placebo
  (short the surprise = should lose if drift is real).

## Splits
- H1 / H2 by event date. Era table (2015-19 / 2020-22 / 2023-26). Per symbol.
- By surprise magnitude tercile (is the drift only in big surprises?).

## Promotion bar (not met: only ~400 events, one data source, no intraday)
Both halves positive after costs, t ≥ 2 on mean trade return, beats same-window
SPY in the trade direction, n ≥ 200.
