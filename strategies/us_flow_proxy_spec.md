# US flow-proxy board + frozen test — 21 December 2026

Monetry.in's "Order Flow" is an NSE F&O **open-interest build-up board** (price × OI → long
buildup / short buildup / unwinding + vega regime + sector ranks). The US lacks free per-stock
derivatives OI history, so this is a **proxy**: price × volume build-up, confirmed by the daily
FINRA off-exchange short-volume ratio (who is pressing shorts). This file freezes ONE rule set
before any next-day returns are computed. No parameter search; any change → new spec.

## Data (existing, local)

- Universe: the **100 non-ETF symbols** of `data/finra_shortvol.parquet` (whitelist fixed as-is).
- Prices/volumes: `data/sp500_daily.parquet` (date, symbol, open, high, low, close, volume).
- Short volume: `data/finra_shortvol.parquet` (Date, Symbol, ShortVolume, TotalVolume, svr;
  2019-01-02 → 2026-12-18; svr = ShortVolume/TotalVolume). **Our FINRA store holds ~148–150
  dates/yr (every ~2nd session)** — signal days are FINRA-covered dates only; `svr_base` is the
  mean of the previous **20 FINRA observations** for that symbol; `rvol` uses the prior **20
  exchange sessions** from sp500_daily.
- Sample: 2019-01-02 → 2026-12-18. H1 = 2019–2022, H2 = 2023–2026 (by entry date).
- Known limitation: volumes/prices are split-adjusted closes with raw share volume → a split in
  the 20-day lookback can create a false rvol spike; no split filter is added (frozen as-is).

## Signal at close of session t (all fields observable by t close)

For each symbol with a FINRA row on t and ≥20 prior valid sessions:

- `ret_t = close_t / close_{t-1} − 1`  (raw daily return)
- `rvol_t = volume_t / mean(volume over the prior 20 sessions)`  (excludes t)
- `svr_t = ShortVolume_t / TotalVolume_t`;  `svr_base_t = mean(svr over the prior 20 sessions)`
- direction: `d = +1 if ret_t ≥ +1.00%`, `−1 if ret_t ≤ −1.00%`, else no signal
- volume gate: `rvol_t ≥ 1.5`

**BULLISH flow** = d=+1 AND rvol≥1.5 AND `svr_t < svr_base_t` (short share falling — shorts not pressing)
**BEARISH flow** = d=−1 AND rvol≥1.5 AND `svr_t > svr_base_t` (short share rising — shorts pressing)

Rank each side by `rvol_t` descending, tie by symbol ascending → **top 5 per side**.

## Execution and costs (frozen)

- Enter at **t+1 open**, exit at **t+1 close** (same next session). If either price is missing for a
  name, that name drops from that day's basket; no substitution. Empty basket side = cash.
- Cost: **5 bp round-trip per leg** (each long and each short leg: subtract 0.0005 from its leg
  return). No borrow/financing added.
- Combined daily return: `0.5 × mean(long-leg net) + 0.5 × (−mean(short-leg gross) − 0.0005)`
  where an empty side contributes 0 (the other side is still expressed at its 50% sleeve).
  Series spans every session from the first to the last signal date; no-signal days = 0.

## Frozen tests (primary + diagnostics, no extras)

1. **Primary**: combined net daily series — mean (%/day), NW(5) t on the all-session series and on
   active days only, win rate (active days), H1/H2 means and t; count of active sessions.
2. Diagnostics: (a) long-leg mean (long the bullish basket), (b) short-leg mean (−bearish),
   (c) opposite: short the bullish and long the bearish basket next session, (d) all-universe
   equal-weight next open→close mean (market baseline), same days; active-day comparison.
3. Gate for further work: **both halves positive net AND pooled NW t ≥ 2 (all-session series)
   AND ≥ 300 active sessions**; else record as failed and stop (no retuning, no new thresholds).
   Passing means "promising, needs forward paper" — not tradable.
