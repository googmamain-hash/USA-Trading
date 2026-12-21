# Overnight-drift spec (FROZEN 2026-12-16)

Question: is the close→open drift in US mega-cap stocks a real, tradable
premium after costs, or just beta to a rising market / a few days?

## Rule (the only arm being tested)
- Universe: 10 stocks (AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO MU), equal weight.
- Signal: none. Every session t: buy at close(t), sell at open(t+1).
- Costs: $0.03/share round trip (1.5c/side). Return costs = 0.03 / close(t).
- P&L: daily equal-weight mean of (open(t+1)/close(t) − 1) − cost.
- No stop, no target, no filter. Portfolio return is the mean across names.

## Benchmarks (same window, same costs)
- SPY overnight (buy close, sell open) — is the 10-name edge just market beta?
- SPY intraday (open→close) — is overnight better than the session?
- 10-name intraday (open→close) — the mirror image of the trade.

## Splits
- H1/H2 by date (594 sessions, 2024-08 → 2026-12).
- Prior-VIX bucket (<18 / 18–22 / >22) as a secondary read.
- Per-name table (is it one name or the basket?).

## Promotion bar (not met: 594 sessions ≈ 2.3 years, one regime-heavy window)
Positive in BOTH halves after costs, t ≥ 2 on daily mean, survives removing
SPY overnight beta (regression alpha ≥ 0), drawdown survivable.
Anything less = lead only, no paper book.
