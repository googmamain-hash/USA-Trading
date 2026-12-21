# Robinhood agentic MCP — capability notes (verified 2026-12-16)

Connection: `https://agent.robinhood.com/mcp/trading`, OAuth bearer via Hermes connector `robinhood-trading`.
Unauthenticated initialize → 401 with `www-authenticate: Bearer resource_metadata=...`. After auth: **89 tools**.

## Accounts (mask in chat)
- Default margin account ••••543 — not agentic-accessible to this agent.
- Limited-margin account ••••6328 (nickname "MCP") — agentic-accessible; option level 3; portfolio value **$0**, buying power **$0**. Paper-only.

## Data tools that matter for research

| Tool | Notes |
|---|---|
| `get_accounts` | Finds the agentic-allowed account. Never surface the field name/raw boolean. |
| `get_portfolio` | Authoritative buying power and value. Route buying-power questions here, not to `get_accounts`. |
| `search` | Resolves names to instrument ids; `asset_type="market_index"` for SPX/NDX/VIX. |
| `get_index_quotes` / `get_equity_quotes` | Live values + official prior close. Verify quote timestamps before calling a price "current". |
| `get_option_chains` | SPY: daily expiries through year-end then monthlies. SPX: `SPXW` (daily, PM-settled) and `SPX` (AM-settled monthly) — two chains, never assume one. |
| `get_option_instruments` | chain_id + expiration + strike → contract UUID. `state="expired"` still resolves old contracts. |
| `get_option_historicals` | **Per-contract intraday OHLC**, ≤10 ids/call. Bars left-edge labelled UTC. **No volume, bid/ask, OI or Greeks.** |
| `get_equity_historicals` | 5,000-bar cap with explicit interval; 15-second → minute → 5minute → … → day. `interpolated: true` bars are gap-fill. |
| `get_index_historicals` | Index UUIDs only, 1,500-bar cap; no 15-minute bar (combine 3×5minute). |

## Critical trap: interpolated option bars
Probe results:
- SPY 690C exp 2026-12-16 → real 5-min OHLC on 2026-12-14/15.
- SPY 680C exp 2026-10-16 → real hourly OHLC on expiry day.
- SPY 660C exp 2026-09-18 → real hourly OHLC on expiry day.
- SPY 585C exp **2024-11-14** → every bar `interpolated: true`, constant 12.91 — **a flat placeholder, not data**.

**Rule:** before using any option history, count `interpolated` bars. If >0 over the window, discard those bars; if all are interpolated, the contract has no real history there. Do not build a backtest on placeholder prices.

## Fill modelling (because bid/ask is absent)
- Never claim bid/ask fills from OHLC. Use a conservative convention and print it in the report:
  - short entry at bar low (worst), long entry at bar high (worst);
  - exit at bar high for short cover, bar low for long exit; OR use close ± explicit slippage.
- Label any P&L built this way as **proxy, not verified fills**.

## Trading tools (do not call without explicit per-action instruction)
`place_equity_order`, `place_option_order`, `place_crypto_order`, `place_advanced_order`, `cancel_*`, `exercise_option`, all `*_alert` and `*_scan` mutations. Read-only work only until the user funds the account and asks for a specific order.
