# USA Trading — project rules

## Scope
US stocks, ETFs and index options research/backtesting. New, separate project from the NSE/Fyers desk in `C:\TradingAgent`. Nothing here touches the NSE system.

## Hard rules
- **Read-only by default.** Never call `place_*`, `cancel_*`, `exercise_option`, `create_alert`, or any other mutating Robinhood tool without an explicit, per-action instruction from the user. Research and backtests only.
- One agentic-allowed brokerage account exists; use it only for reads. Never mention raw account numbers in chat (mask to last 4).
- **No capital assumptions.** Check `get_portfolio` before any sizing discussion; empty account = paper-only.
- **Paper first, promote later.** A strategy is not "validated" by a single window. Exact spec, cost line, one entry per session, first/second-half split, buy-and-hold baseline, and a placebo arm before adoption. ≥300 sessions before calling anything an edge.
- **Never fabricate data or fills.** If a historical field is missing (bid/ask, OI, Greeks), say so and model the fill conservatively; label the result as a proxy.
- **Record bugs with both numbers.** A wrong intermediate output is never reported as a finding; log it in the report.
- Robinhood option historical bars are OHLC only — no volume, bid/ask, OI or Greeks. Fills must be marked conservatively (sell at bid proxy, buy at ask proxy or worst-of-bar) and stated in the report.
- US options expire on product-specific cycles (SPX/SPY/QQQ/IWM daily; most stocks Friday only). Check the chain's `expiration_dates` before assuming a 0DTE exists.

## Layout
- `data/` — downloaded bars and chain snapshots (parquet/csv/json)
- `backtests/` — runnable harnesses and their outputs
- `strategies/` — exact frozen specs, one file per strategy
- `docs/` — data-source notes, capability notes, verdicts
- `logs/` — run logs

## Verification habit
After any MCP connection change, re-run a cheap read (`get_accounts`, `get_equity_quotes`) and record the tool count/state. After any backtest, print trade count, win rate, PF, max DD, and the cost line — not just total return.
