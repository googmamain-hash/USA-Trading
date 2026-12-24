# US-R16–18 — Independent Offline Review Report

Completed: 2026-12-22. Owner: Hermes.
Workdir: `C:/USA Trading/backtests/US_R18_review` (new folder; all new files here).
Rules read: `C:/USA Trading/AGENTS.md` (read-only research, no fabricated data/fills, paper-only,
no capital assumptions, no broker mutating calls).
Guardrails honoured: no network, orders, credential use, installs, production changes, schedules,
NSE work, monitor changes; existing files (including all of `US_R15_20261222/`) left untouched.

## Deliverables

| File | Purpose |
|---|---|
| `pead_r18_runner.py` | Reusable forward runner around `US_R15_20261222/pead_shadow.py`; auto-prepares fresh local input; complete SPY benchmark gate; immutable forward boundary ≥ 2026-12-22; fail-closed stale/gap handling |
| `test_r18_runner.py` | 17 synthetic offline tests: data gaps, reruns, no lookahead, forward boundary, historical-replay separation |
| `audit_saved_quotes_vix.py` | Independent saved-file audit for SPY option quotes and VIX/VIX3M fallback |
| `saved_quotes_vix_audit.json` | Full structured audit result (schema, coverage, gaps per file) |
| `STATUS.md` | Status (saved initially, updated final) |
| `REPORT.md` | This report |
| `tests_r18_runner_run.out`, `audit_run.out` | Raw command outputs |
| `prepared/2026-12-18/`, `shadow_state/`, `reports/` | Real local runner input, zero-position boundary state, run JSON/stdout |

## 1. Runner around R15 `pead_shadow.py`

Design:
- Loads `C:/USA Trading/backtests/US_R15_20261222/pead_shadow.py` read-only via importlib with
  `sys.dont_write_bytecode = True`; only the runtime module `WORKDIR` guard is pointed at the
  R18 root. R15 files and state are never written (verified by hash/listing test).
- `prepare_input()` rebuilds fresh inputs from local parquet for `--asof YYYY-MM-DD`:
  - stocks: `data/sp500_daily.parquet` (symbol/date/open/close/volume), rows `as_of-90d..as_of`,
    excluding `SPY` from stock rows;
  - SPY benchmark: `data/underlying_daily_long.parquet` SPY rows, same window;
  - events: `data/earnings_sp500.parquet` timezone-aware release timestamps with ET date
    `as_of-30d..as_of`; naive/invalid dropped and counted; rows after `as_of` excluded.
  - Writes `bars.csv`, `events.csv`, `manifest.json` only after all validation passes.
- **Complete SPY benchmark gate:** requires exactly one valid (finite, positive open/close)
  SPY row on every NYSE session from `bar_start` through `as_of`; missing, duplicate, or invalid
  sessions fail closed with `SPY_BENCHMARK_INCOMPLETE`. Validation happens before any prepared
  input or state write.
- **Stale input gate:** no stock bars dated `as_of` → `STALE_INPUT`; missing source file →
  `DATA_MISSING`; non-session `as_of` → `NOT_A_SESSION`; all fail closed with no state/prepared
  directory created.
- **Separate immutable forward boundary:** minimum `2026-12-22` (strictly after 2026-12-21).
  Defaults to `2026-12-22`; requested boundary earlier is refused (`FORWARD_BOUNDARY_INVALID`);
  persisted `forward_start` cannot change on later runs (`FORWARD_START_IMMUTABLE`); moving
  `as_of` backward is refused (`ASOF_BEFORE_STATE`). Existing state is checked before any write.
- **No lookahead:** prepared bars/events never include rows after `as_of`; `pead_shadow` only
  prices entries/exits on exact scheduled dates and rejects future bars; a signal on D is created
  only when a run's `as_of == D`.
- **Historical replay separation:** this runner never imports/invokes `pead_historical_replay.py`;
  events with reaction session `D < forward_start` are rejected as historical, never backfilled.
  Retrospective replay remains a separate R15 file/output with its own `HISTORICAL_REPLAY_NOT_FORWARD`
  labeling; no historical replay results are mixed into this forward state.

CLI:
```text
python pead_r18_runner.py --asof YYYY-MM-DD [--forward-start 2026-12-22]
    [--data-dir C:/USA Trading/data] [--root <R18 folder>]
    [--state-dir ...] [--prepared-dir ...] [--out ...]
```
Exit 0 only on `status == "OK"`; failure JSON includes status/error/details and
`state_written: false`.

## 2. Synthetic tests — command and results

Command (from `C:/USA Trading/backtests/US_R18_review`):
```text
"C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe" -m unittest -v test_r18_runner
```
Result: **Ran 17 tests in 2.350s — OK** (0 failures, 0 errors; full log in `tests_r18_runner_run.out`).

Coverage (all fixture rows/events are synthetic test data, not market observations):
- **Data gaps / fail closed:** SPY missing on `as_of`; SPY missing mid-window
  (`2026-11-10`); SPY duplicate date; SPY NaN price; stale stocks (no bar on `as_of`); missing
  events file; non-session `as_of` (2026-12-25); output path escaping root. All returned
  failure statuses with no state or prepared input written.
- **Reruns/idempotence:** same `as_of` rerun produced byte-identical `state.json`, `ledger.jsonl`,
  `bars.csv`, `events.csv`, `manifest.json` and `changes: []`; failed later rerun left prior
  state/ledger hashes unchanged and wrote no prepared directory; frozen `forward_start` change
  refused; backward `as_of` refused.
- **No lookahead:** synthetic source includes future bars (2026-12-23 open 105, 2026-12-24 999)
  and a 2026-12-23 event. Prepared files stopped at `as_of=2026-12-22`; the 2026-12-22 signal
  remained `PENDING_ENTRY` with `entry: null` at 2026-12-22. A later 2026-12-23 run recorded the
  entry at exactly the 2026-12-23 open `105.0`, not any later bar.
- **Forward boundary / separation:** `forward_start` 2026-12-21 and 2026-12-18 refused; strong
  historical event on D=2026-12-17 rejected (`historical_rejected=1`) and never present in
  positions even when state started at 2026-12-18 and later advanced to 2026-12-22; runner source
  has no `historical_replay` reference; hashes/listing of R15 `pead_shadow.py`,
  `pead_historical_replay.py`, `stage3_historical_replay.json`, and R15 shadow state/ledger were
  unchanged before/after a run.

## 3. Real local runner checks (no simulated entries presented as observations)

Commands (same folder; venv python):
```text
python pead_r18_runner.py --asof 2026-12-21 --forward-start 2026-12-22 --out reports/real_2026-12-21_fail.json
python pead_r18_runner.py --asof 2026-12-18 --forward-start 2026-12-22 --out reports/real_2026-12-18.json
python pead_r18_runner.py --asof 2026-12-18 --forward-start 2026-12-22 --out reports/real_2026-12-18_rerun.json
python pead_r18_runner.py --asof 2026-12-22 --forward-start 2026-12-22 --out reports/real_2026-12-22_stale.json
python pead_r18_runner.py --asof 2026-12-23 --forward-start 2026-12-22 --out reports/real_2026-12-23_stale.json
python pead_r18_runner.py --asof 2026-12-21 --forward-start 2026-12-22 --out reports/real_2026-12-21_after_state.json
```

Results:
- **2026-12-21:** exit 1, `status: SPY_BENCHMARK_INCOMPLETE`, `state_written: false`, missing
  SPY session `["2026-12-21"]` (expected 64 sessions 2026-09-22..2026-12-21, 63 SPY rows;
  duplicates/invalid empty). Local SPY daily ends 2026-12-18 while stocks extend to 2026-12-21;
  runner correctly refused. Same failure after state initialization, with state/ledger hashes
  unchanged.
- **2026-12-18:** exit 0, `status: OK`, `state_written: true`, `forward_start: 2026-12-22`.
  Prepared: 32,248 bars (32,184 stock + 64 SPY), 56 events from 43,540 raw (42,983 before
  30-day window, 501 after as_of excluded, 0 invalid/naive), complete SPY benchmark 64/64
  sessions 2026-09-21..2026-12-18. Shadow counts: `new_signals=0`, `historical_rejected=56`,
  `weak_ignored=0`, `entries_recorded=0`, `exits_recorded=0`, all positions-status counts 0,
  positions `{}`. State: `schema=pead_shadow_v1`, `asof=2026-12-18`, `forward_start=2026-12-22`,
  0 positions; state sha256 `6b634d998b1162315d867cd5bf91792d8a221c7379cbe2eb13ceb6d081238dc7`;
  ledger empty sha256 `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
  **No forward entry, fill, or observation exists in this state.**
- **Rerun 2026-12-18:** exit 0, `changes: []`; `real_before_rerun.sha` vs `real_after_rerun.sha`
  diff empty for state, ledger, prepared bars/events/manifest (byte-identical).
- **2026-12-22 / 2026-12-23:** exit 1, `STALE_INPUT`, `state_written: false`; local stock parquet
  max date 2026-12-21 (SPY max 2026-12-18). No state change.
- No orders, notifications, schedules, broker reads/writes, or network calls occurred.

## 4. Independent saved-file audit — SPY option quotes and VIX/VIX3M

Command (read-only on existing files; writes only `saved_quotes_vix_audit.json`):
```text
python audit_saved_quotes_vix.py
```
Exit 0. Full per-file schema/counts/per-contract values are in `saved_quotes_vix_audit.json`.
Snapshot timestamp is local; audit finds no live/network data.

### 4.1 SPY option quotes — available saved files

**(a) `data/spy_option_tape.parquet` — intraday OHLC tape, partial**
- Schema (12 cols): `ts_utc:str, date:str, symbol:str, expiry:str, strike:float64,
  type:str, instrument_id:str, interval:str, open:float64, high:float64, low:float64, close:float64`.
- 45,602 rows; symbol `SPY` only; dates 2026-09-17..2026-12-15 (54 unique dates);
  intervals `10minute` 36,266 / `5minute` 9,336; types put 22,815 / call 22,787;
  strikes 725..785 (13 values); 0 nulls; 0 duplicate `(ts_utc, expiry, strike, type)` rows.
- Expiries: `2026-09-18` (2 dates/780 rows), `2026-10-09` (17/6,630), `2026-10-16` (22/8,580),
  `2026-11-06` (26/10,140), `2026-11-20` (26/10,136), `2026-12-11` (5/3,897),
  `2026-12-18` (7/5,439, data only through 2026-12-15).
- Fields absent: bid, ask, bid/ask size, volume, open interest, implied volatility, Greeks.
- **Gaps:** missing exchange sessions within 2026-09-17..2026-12-21:
  `2026-11-23, 11-24, 11-25, 11-27, 11-30, 12-01, 12-02, 12-03, 12-04, 12-16, 12-17, 12-18, 12-21`.
  Last stored timestamp 2026-12-15T20:55:00Z. No rows after 2026-12-15.

**(b) `data/local_ai_quotes/captures/2026-12-21/quotes.json` — one MCP quote snapshot**
- Single date/window: 2026-12-21 15:50 ET / 20:50 UTC (`window_key=155000`); raw receipt
  2026-12-21T20:50:34.443Z; capture status `window_missed`, `within_30s=false`, delay
  16.760332 s; raw file `2026-12-21/raw/r420a852c307c_155000.json` has 4 records.
- Quote schema: `instrument_id, ask_price, ask_size, bid_price, bid_size, break_even_price,
  adjusted_mark_price, mark_price, high_fill_rate_buy_price, low_fill_rate_buy_price,
  high_fill_rate_sell_price, low_fill_rate_sell_price, previous_close_price,
  previous_close_date, implied_volatility, delta, gamma, rho, theta, vega, open_interest,
  volume, chance_of_profit_long, chance_of_profit_short, updated_at`.
  Close schema: `instrument_id, symbol, date, price, interpolated, source`.
- 4 results total: 2 SPXW (7340 call/put, expiry 2026-12-21) + **2 SPY puts**:
  - `SPY   261221P00716000` (strike 716, put, expiry 2026-12-21): bid 0.00 / ask 0.01
    (sizes 0/2001), mark 0.005, IV 1.195446, delta −0.005274, OI 5,431, volume 21,877,
    updated 2026-12-21T20:50:23.161Z, prior close 2026-12-18 0.27.
  - `SPY   261221P00727000` (strike 727, put, expiry 2026-12-21): bid 0.01 / ask 0.02
    (sizes 882/1992), mark 0.015, IV 0.417605, delta −0.025356, OI 6,531, volume 305,261,
    updated 2026-12-21T20:50:17.683Z, prior close 2026-12-18 2.19.
- `spot.json`: SPY 731.07 at 2026-12-21T20:50:28.689Z; SPX 7342.36 at 2026-12-21 15:50:29 ET.
- `derived/decisions.json`: both packages `status: skipped`, `reject_reason: NO_ENTRY`
  (not entries).
- **Gaps:** only 2 SPY puts at one timestamp, deep OTM (spot 731.07); no SPY calls, no ATM
  SPY strike, no other expiries/strikes; no capture dates other than 2026-12-21; no saved SPY
  option quotes for 2026-12-16..2026-12-18 or 2026-12-22.

**(c) `data/chains.json` — expiry metadata only**
- `as_of=2026-12-21`; 16 root keys (`SPY, QQQ, IWM, SPX, NDX, VIX, AAPL, MSFT, NVDA, TSLA,
  AMZN, GOOGL, META, AMD, AVGO, MU`).
- SPY entry fields: `id, symbol, settle_on_open, multiplier, expiration_dates,
  extended_hours`; 32 expiration dates 2026-12-21..2029-06-15. No strikes, quotes, OI, IV or
  Greeks.

**(d) Historical SPY EOD chain snapshots (in `backtests/`, not `data/`)**
- 21-column EOD schema: `contract_id, symbol, expiration, strike, type, last, mark, bid,
  bid_size, ask, ask_size, volume, open_interest, date, implied_volatility, delta, gamma,
  theta, vega, rho, in_the_money`. Daily 4pm ET snapshots per source docs.
- Files/counts: `backtests/spy_lab_history_20261221/options_2020.parquet` (2,346,116 rows;
  2020-01-02..2020-12-31; 252 dates), `options_2021.parquet` (2,555,800; 2021-01-04..12-31; 252),
  `options_2022.parquet` (2,252,820; 2022-01-03..12-30; 251), `options_2023.parquet`
  (1,943,946; 2023-01-03..12-29; 250), `options_2025.parquet` (2,320,196; 2025-01-02..2025-12-12; 238);
  `backtests/spy_2024_pilot_20261220/options_2024.parquet` (2,292,800; 2024-01-02..12-31; 253).
  All symbol SPY only.
- **Gaps:** no 2026 EOD SPY option file; 2025 stops 2025-12-12. `data/dubach/spy/` contains
  only `underlying_prices.parquet` (1999-11-01..2025-12-12); `data/dubach/iwm` and
  `data/dubach/qqq` have options_2020..2025, SPY does not.

**SPY option quote verdict:** **PARTIAL / insufficient for a fully quoted recent chain.** No
saved SPY option quotes for 2026-12-16..2026-12-18 or 2026-12-22; 2026-12-21 has only a single
4-contract snapshot (2 OTM SPY puts) with 16.76s delay; 2026 intraday tape ends 2026-12-15 and
has OHLC only; historical EOD bid/ask data exists only 2020-2025 in backtest folders.

### 4.2 VIX / VIX3M fallback — available saved files

**(a) `data/spx_vix_daily.parquet`**
- Schema: `date:str (YYYY-MM-DD), spx:float64, vix:float64`.
- 3,763 rows; 2012-01-03..2026-12-18; 0 nulls; 0 duplicate dates; 2026 rows 243 =
  every NYSE session 2026-01-02..2026-12-18 (no gaps through 12-18).
- Last 5: 12-14 VIX 24.61; 12-15 25.40; 12-16 23.77; 12-17 20.38; 12-18 17.39
  (SPX 7301.33).

**(b) `data/vix3m_daily.parquet`**
- Schema: `date:str, vix3m:float64`; 3,763 rows; 2012-01-03..2026-12-18; 0 nulls; 0 duplicates.
- Exact same date set as `spx_vix_daily.parquet`; 2026 rows 243/243 sessions complete through
  2026-12-18; last 12-18 value 20.29 (12-17 22.01, 12-16 24.51).

**(c) Backups and duplicate copy**
- `data/spx_vix_daily.backup_20261220.parquet`: 3,761 rows, 2012-01-03..2026-12-16; values
  identical to main on overlap; 2 sessions behind.
- `data/vix3m_daily.backup_20261220.parquet`: 3,761 rows, 2012-01-03..2026-12-16; identical on
  overlap; 2 sessions behind.
- `data/underlying_daily.parquet` VIX symbol: 598 daily rows 2024-08-01..2026-12-18; columns
  date/symbol/open/high/low/close/volume; no VIX3M symbol.

**(d) Intraday / other saved-file scan**
- No intraday VIX or VIX3M file exists under `data/`; scan of all data parquet schemas/names
  found no other VIX/VIX3M column or file. `spx_5min.parquet` is SPX price OHLC only (no VIX
  column). R15 Stage-1 gap (empty intraday VIX/VIX3M) is consistent with saved files.

**VIX/VIX3M verdict:** **Daily fallback available through 2026-12-18 only; no intraday.**
Missing 2026-12-21 and 2026-12-22 (and anything later); backups end 2026-12-16. Daily fallback
cannot fill a 2026-12-21/22 intraday requirement.

## 5. Reproduce

```text
cd "C:/USA Trading/backtests/US_R18_review"
set PY=C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe

%PY% -m unittest -v test_r18_runner
%PY% audit_saved_quotes_vix.py

%PY% pead_r18_runner.py --asof 2026-12-21 --forward-start 2026-12-22
%PY% pead_r18_runner.py --asof 2026-12-18 --forward-start 2026-12-22
```
Expected evidence: 17/17 tests OK; audit exit 0; 2026-12-21 `SPY_BENCHMARK_INCOMPLETE`;
2026-12-18 `OK` with 0 signals/0 positions and `forward_start=2026-12-22`; rerun identical.
No simulated entries are represented as actual observations; all synthetic fixtures are
labelled synthetic, and the real forward state contains no entries.

## 6. Limitations / next data dependencies

- The runner will accept 2026-12-21 only after a valid SPY daily bar for 2026-12-21 exists in
  the local SPY benchmark source (currently `sp500_daily.parquet` has no SPY; SPY comes from
  `underlying_daily_long.parquet`, max 2026-12-18). Until then 2026-12-21+ runs fail closed.
- 2026-12-22/23 stock data also not present locally (stock max 2026-12-21); runner gives
  `STALE_INPUT`.
- Saved SPY option quote data is partial; no full recent chain or intraday quotes; VIX/VIX3M
  fallback is daily only and ends 2026-12-18.
- No forward performance evidence exists; nothing here is a validated edge or live-order claim.
