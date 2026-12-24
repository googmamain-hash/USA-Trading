# Stage 3 — forward-only PEAD paper shadow evaluator (spec)

Files: `pead_shadow.py` (forward-only shadow), `pead_historical_replay.py` (separate retrospective
replay), `stage3_prepare_input.py` (read-only snapshot builder), `test_stage3_shadow.py`
(13 offline synthetic tests). No scheduling, no deployment, no network, no broker, no notifications,
no LLM. State and ledger are written only under `shadow_state/` in this R15 folder.

## Frozen rule (same as R14, unchanged)

- Release ET hour ≥ 16 → reaction session `D` = first session strictly after release date;
  hour < 16 → first session on/after release date. Sessions use the frozen 2026–2028 NYSE table
  (weekends + holidays; early closes are sessions).
- `reaction = close(D)/close(D-1) - 1`; **strong = reaction ≥ +2%**.
- Entry = `open(D+1)` exactly; exit = `close(D+10)` exactly (`HOLD = 10` sessions).
- Excess benchmark = SPY `open(D+1)` → `close(D+10)`; costs 2/5/10 bp round trip reported as
  net stock return and net excess.
- Reaction-day volume filter is **only a tag** (`vclass` PASS / FAIL_VALID / UNKNOWN, plus
  `volume_ratio`); it is **not a gate** (R14 Rule A gate: NOT SUPPORTED).
- No threshold tuning; one shadow position per (symbol, D); no sizing/capital assumptions.

## Inputs ("newly dated local inputs")

A dated snapshot directory with `manifest.json`:
```json
{"as_of": "2026-12-18", "forward_start": "2026-12-18",
 "bars": "bars.csv", "events": "events.csv"}
```
- `bars.csv`: `symbol,date,open,close[,volume]`; must contain bar rows dated exactly `as_of`
  (otherwise `DATA_STALE`, fail closed, no writes).
- `events.csv`: `symbol,datetime`; `datetime` must be timezone-aware (naive rows rejected and
  counted). Events with ET date after `as_of` are counted as future and ignored.
- Missing/unreadable bars, events or manifest → `DATA_MISSING`; nothing is written, no state dir
  is created.
- `stage3_prepare_input.py` built `shadow_input_2026-12-18/` from local data only:
  503 stocks from `data/sp500_daily.parquet` (2026-09-01..2026-12-21) + SPY from
  `data/underlying_daily_long.parquet` (through 2026-12-18) + 33 earnings releases dated
  2026-11-25..2026-12-21. It deliberately keeps 503 stock rows dated 2026-12-21 while
  `as_of=2026-12-18`, so future-row rejection is exercised on real data.

## Forward-only rules / lookahead rejection

1. **Signals only on D == as_of.** An event whose reaction session is today is evaluated after
   today's close. Events whose D is earlier and were not signalled that day are counted as
   missed/historical and never back-filled. State stores an immutable `forward_start`
   (defaults to the first `as_of`; changing it in a later run is refused with
   `FORWARD_START_IMMUTABLE`). Events with D < `forward_start` are rejected as historical.
2. **Bars dated after as_of are never read** for pricing (counted in `future_bar_rows_ignored`).
   `as_of` earlier than the saved state is refused (`ASOF_BEFORE_STATE`).
3. **Exact session prices only.** Entry uses `open` on the exact next session after D; exit uses
   `close` on the exact D+10 session. If that bar is missing, non-finite or ≤ 0, the position is
   `ENTRY_UNAVAILABLE` / `EXIT_UNAVAILABLE` — no later bar, no forward fill, no synthetic price.
   If `close(D)` or `close(D-1)` is unavailable the event is `REACTION_UNAVAILABLE`.
4. **Pending entry pricing is restart-safe paper shadow, not a live fill claim.** When a later
   run's `as_of` reaches the scheduled entry date, the exact next-session open is recorded; the
   same applies to the scheduled D+10 close. This is a paper replay of the fixed rule, with no
   look-ahead: prices dated after `as_of` are never used.
5. **Duplicate rows fail closed.** Duplicate `(symbol,date)` bars are all excluded (never pick
   one price); duplicate events for the same (symbol, release date) are deduped.

## State, ledger, idempotence

- `state.json`: schema, `forward_start`, `asof`, sorted `positions` keyed `SYMBOL|D`, each with
  status, signal data, exact dates, entry/exit prices, volume tag, transitions.
- States: `PENDING_ENTRY → OPEN → CLOSED`; terminal gaps `REACTION_UNAVAILABLE`,
  `ENTRY_UNAVAILABLE`, `EXIT_UNAVAILABLE`.
- `ledger.jsonl` is derived deterministically from state (one line per transition, sorted);
  state and ledger are written atomically (`os.replace`). Re-running the same `as_of` with the
  same inputs produces byte-identical files and `changes: []` (verified in tests and in the
  real run: sha256 state `03f860dd…`, ledger `b4835846…` both unchanged).
- Outputs per position: `gross_return_pct`, `net_return_pct_{2,5,10}bp`, `spy_return_pct`,
  `gross_excess_bp`, `net_excess_bp_{2,5,10}` (benchmark fields null with
  `benchmark_status=SPY_BAR_UNAVAILABLE` if SPY is missing on the exact dates).

## Real local shadow initialisation (`shadow_state/`, run on 2026-12-21 IST, data as_of 2026-12-18)

- Snapshot as_of 2026-12-18; forward_start 2026-12-18; 39,290 bar rows, 503 rows after as_of
  ignored; 33 events (29 historical D<2026-12-18 rejected, 2 weak ignored at D=2026-12-18).
- **2 strong signals**: `CCL` reaction +6.510% (volume tag PASS, ratio 4.741) and `DRI`
  reaction +5.987% (tag PASS, ratio 3.195). Both `PENDING_ENTRY`, entry date 2026-12-21,
  scheduled exit 2027-01-05; no entry price recorded at as_of 2026-12-18 (2026-12-21 rows exist
  in the file but are future). Not a performance claim — no forward evidence exists yet.

## Historical replay kept separate

`pead_historical_replay.py` is retrospective-only, has no state, never touches `shadow_state`,
and labels its output `HISTORICAL_REPLAY_NOT_FORWARD`. On the same snapshot window
(2026-11-25..2026-12-18) it finds 4 completed D+10 events on 2 dates (0 cost mean −188.46 bp at
5 bp; tiny, in-sample, no inference) — see `stage3_historical_replay.json`.
