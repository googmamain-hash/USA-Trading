# Stage 1 — actual US SPY TTM / BCCS rules vs R14's "NSE-only" claim

Sources read (read-only): `jobs/paper_watch/lab.py` (arms, routes, contracts, advance, guard),
`jobs/paper_watch/regime.py` (decision window, inputs, routes), `jobs/paper_watch/simulator.py`
(quotes, fees, payoff, state machine), `jobs/paper_watch/books.py` (calendar, lock, `close`),
`jobs/paper_watch/scanner.py` (`_load`, `_reading`, `fresh_spot`), `jobs/paper_watch/README.md`
(section "V10 through V13").

## Correction to US-R14

R14's REPORT says `TTM / BCCS: BLOCKED — NSE strategies`. That is wrong for the US desk.
`jobs/paper_watch/lab.py` defines **five US SPY-only paper experiments** — `Trend`, `Theta`,
`Momentum`, `BCCS`, `TTM` — and `README.md` documents their exact US rules. What is NSE-only is
the *other* TTM/BCCS implementation (NIFTY/SENSEX option strategies in `C:\TradingAgent`), which
remains out of scope here. The US SPY `TTM` and `BCCS` arms exist, were not run by R14, and were
not exercised on 2026-12-21 only because the regime lock was `UNKNOWN` (missing intraday VIX/VIX3M
pair), which maps every arm to `GAP`. No US TTM/BCCS paper position was opened, and none is opened
by this audit either.

## Decision (regime.py + README)

- SPY only. Full scheduled US session only (`close(day) == 960`; early close → `NO FULL SESSION`;
  before 10:31 ET → `WAITING`).
- First monitor observation from **10:31:00 to 10:33:59.999 ET** locks one decision in
  `regime_YYYY-MM-DD.json`. A later first run records `MISSED` (cash); the decision is never
  revisited or filled retroactively.
- Inputs: `returns_bp` for exactly the 11 names `SPY QQQ AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO`
  (last completed 1-min bar edge vs close 30 min earlier), finite; `asof` HH:MM must be same day
  and 60–150 s before the decision time; an aligned same-day **VIX and VIX3M** intraday bar aged
  60–240 s, both finite and > 0. OI ratio is context only. Missing/stale/invalid inputs lock
  `regime=UNKNOWN, route=CASH` (an input gap, not a signal).
- `VIX >= VIX3M` (flat/inverted curve) → `INVERTED`, every arm `CASH`.
- `up >= 8` and `min(SPY, QQQ) >= +20 bp` → `UP`, Trend route `CALL`.
- `down >= 8` and `max(SPY, QQQ) <= -20 bp` → `DOWN`, Trend route `PUT`.
- Otherwise `MIXED` → Trend route `CASH`.

## Arm routes (lab.routes; if decision not LOCKED or regime UNKNOWN → all GAP)

| Arm | US SPY rule |
|---|---|
| Trend | regime route: `CALL` on UP, `PUT` on DOWN, else `CASH` |
| Momentum | `CALL` if `min(SPY,QQQ) >= +35 bp`; `PUT` if `max(SPY,QQQ) <= -35 bp`; else `CASH` |
| Theta | `FLY` if `max(|SPY|,|QQQ|) <= 10 bp` and `max(up,down) <= 7`; else `CASH` |
| **BCCS** | `CREDIT` if `max(SPY,QQQ) <= -20 bp`; else `CASH` |
| **TTM** | first non-CASH of `(Momentum, Trend, Theta)`, else `CASH`. BCCS stays separate |

`TTM` therefore selects at most **one** of three spread structures; it never selects BCCS.

## Structures and fills (lab.contracts + simulator)

- `CALL`: debit call spread. Buy the call strike nearest spot, sell the call strike nearest
  101 % of spot; strikes must differ. Buy at ask, sell at bid. Entry debit
  `100*(ask_buy - bid_sell)`; require `0 < debit` and `debit + FEE < width`; `max_loss = debit + FEE`.
- `PUT`: debit put spread. Buy the put near spot, sell the put near 99 % of spot.
- `FLY`: short iron fly. Sell the near-spot call and the near-spot put (common centre required),
  buy the call near 101 % and the put near 99 %; call net qty must be 0 at entry (bounded).
- `BCCS` (`CREDIT`): OTM call credit spread. Sell the call near 101 % of spot, buy a higher call
  near 102 % of spot; needs at least two OTM calls and distinct strikes. Sell at bid, buy at ask;
  entry credit is negative cost (`fill`), payoff bounds evaluated at 0 and every strike; require
  `low < fill` and `fill + FEE < high`.
- `FEE = 2*(2+0.64) = $5.28` per two-leg round trip, `$10.56` for the four-leg fly.
- Exit reverses sides (buy at ask / sell at bid at entry, reverse at exit). Exit credit must lie
  in `[low, high]`; otherwise rejected.
- Expiry: `1 <= (expiry - t.date()).days <= 7` and `close(expiry)` is a full session; the expiry is
  fixed on the first signal receipt and cannot change.

## Timing, receipts, gates

- Stages: signal window starts **10:31**, entry **10:36**, exit **11:36** ET; each is a 3-minute
  window `[start, start+3min)`. The earliest SPY receipt in the window is the only one used.
  A missed window is never filled later. `lab` requires the receipt inside the window and
  (`entry`) receipt time strictly after the signal receipt time.
- `scanner._load` rejects: duplicate JSON keys, filename/received/expiry mismatch, non-finite or
  non-positive spot, missing/stale spot reference (`spot_time` must be a completed minute label,
  60–150 s old and same-day regular session), invalid series code. `quote` rejects: contract not
  `REGULAR`/`USD`; missing/non-positive/crossed bid-ask; undated or stale last trade (same-day
  regular, age > 300 s); spread wider than 10 % of mid (signal/entry only; exit is exempt from the
  width gate). Missing data → `SKIPPED` (entry) or `UNPRICED` (exit); no synthetic fill.
- State machine: `WAITING → SELECTED → OPEN → CLOSED`; entry/exit rejection on the exit side →
  `UNPRICED`; signal/entry rejection → `SKIPPED`; route `CASH`/`GAP` never trades.
- TTM-only risk guard at selection and before entry: books must be exactly `last30`, `pead`,
  `pead500` lists; no non-`USA ` audit issues; no SPY or duplicate names across books; fewer than
  6 of the 11 panel names in the books; any prior TTM row in `UNPRICED/OPEN/ERROR/UNRESOLVED/
  SELECTED` blocks; drawdown of 3 initial-risk units over the last 20 TTM rows blocks. Blocked →
  `BLOCKED` (does not touch exit pricing).
- Plan file `plan_YYYY-MM-DD.json` locks the arm routes; if absent at/after 10:34 → all `GAP`
  (`Late start`). `GAP` is not a trade.

## What R15 audits (read-only)

`stage1_replay_audit.py` reads the saved session records and classifies, without changing any
gate threshold and without computing or writing a fill:

1. **Missing VIX/VIX3M** (no aligned same-day intraday pair; separate from stale pair or
   missing/non-positive value).
2. **Stale underlying** (`spot_time` / price bar outside the 60–150 s / 60–240 s freshness rules,
   wrong day, not minute-aligned) and **stale leg timestamps** (`lastTradeDate` > 300 s, undated,
   wrong day).
3. **Future or duplicate records** (received/spot/trade timestamps in the future; duplicate JSON
   keys) and **missing legs/snapshots**.
4. **No signal** — a valid locked decision with all arms `CASH` (or `INVERTED`), or a pre-lock
   `MISSED`/`WAITING` state; distinct from an input gap.
5. **Unpriced positions** — an arm reached `OPEN`/`SELECTED`/`UNPRICED` and has no valid exit
   (missing exit window, stale exit leg, missing snapshot) after the exit window.

The audit never fills a missing quote, never re-prices an exit, never downgrades a gate, and
never writes into `jobs/paper_watch` or any existing file.
