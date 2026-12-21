# Data inventory (Phase 1, two tranches — 2026-12-16)

All files in `data/`, collected through `mcp_client.py` (direct MCP HTTP using Hermes' OAuth token, read-only tools only).

| File | Content |
|---|---|
| `chains.json` | Chain metadata for SPY, QQQ, IWM (1 chain each), SPX/NDX/VIX (2 chains each), all expiry dates, settlement flags, multipliers |
| `underlying_daily.parquet` | 3,569 rows, 2024-08-01 → 2026-12-14: SPY/QQQ/IWM (596 sessions each), SPX/VIX/NDX (867 each), OHLC; index bars use `open_value` etc., not `open_price` |
| `spy_option_tape.parquet` | 45,602 real option bars, 2026-09-17 → 2026-12-15, 70 contracts (7 expiries × 5 strikes × 2 sides: 2026-09-18, 10-09, 10-16, 11-06, 11-20, 12-11, 12-18); columns: ts_utc, date, symbol, expiry, strike, type, instrument_id, interval, OHLC |
| `spxw_condor_tape.parquet` | 23,652 real bars, 45 0DTE sessions (10-12 → 12-14), 540 contracts, leg-targeted (shorts at open ±0.7/1.0/1.3σ on 5-pt grid + 5-wide wings); `spxw_condor_legs.json` holds per-session legs |
| `spxw_0dte_tape.parquet` | 17,928 bars, 20 sessions (legacy ±40 wide-grid tape, superseded for condor work — grid too narrow for ±1σ) |
| `collection_summary.json` + `spxw_0dte_summary.json` | Per-expiry ATM, strikes, window, chosen interval; real vs interpolated counts; errors |
| `index_ids.json` | Resolved index UUIDs for SPX/VIX/NDX |

## Data-resolution rule discovered
Robinhood's `get_option_historicals` resolution depends on contract age:
- current/active contracts: **5-minute** real bars;
- ~2-month-old expired contracts: finest real is **10-minute** (5-minute and finer are all `interpolated: true` placeholders);
- ~3-month-old: 30-minute or hourly;
- 2024-08-23 and earlier: **all intervals interpolated** — real option history starts ~2024-08-26/30.

`data/collect.py` probes fine→coarse and records the chosen interval per expiry. Every `interpolated: true` bar is discarded. Do not mix resolutions in one backtest without labelling them. SPXW 0DTE: 5-minute for the last ~6 sessions, 10-minute before that.

## Known limitations (do not hide these)
- **Fixed strike grid goes off-ATM in trends.** Each SPY expiry's 5 strikes were anchored at window-start ATM. SPY fell 759 → 689 across Nov–Dec, so Nov–Dec sessions sit at the grid edge and the skew study (which needs ±1 strike around ATM) has no high-VIX observations. Next collection must re-center strikes periodically (e.g. weekly) or use wider wings.
- No bid/ask, volume, OI or Greeks on option bars → fills must be modelled conservatively and labelled proxy.
- One collection window errored (empty HTTP body on a future-dated window); retry logic in place. Skip windows starting after today.
- 2026-11-27 SPXW tape has 378 bars vs 702 normal — half-day session (Thanksgiving Friday early close). Handle short sessions explicitly in any intraday backtest.
- Only SPY + SPXW collected so far; no QQQ/IWM option tape, no earnings calendar.
