# TTM / BCCS — blocked items and next data requirements (US-R14, 22 Dec 2026)

Status: **BLOCKED — no valid inputs in this US-only offline batch** (no NSE work permitted;
existing NSE desks untouched). Nothing in US-R14 runs, proxies or substitutes these systems.

## Why blocked
- TTM (adaptive index-option selection) and BCCS arms are NSE (NIFTY / SENSEX) option
  strategies. Their inputs are Indian index option-chain snapshots (quotes/OI/volume/IV),
  index option expiries and India volatility bars — none of which exist in the US dataset
  used by this batch, and none may be fabricated or proxied from US chains.
- The earlier NSE evidence (uneven snapshot coverage, PUT bid/ask = 0 in older snapshots,
  thin 1-minute chain history) also stands: without valid underlying data the strategies stay
  blocked rather than being re-optimized on bad inputs.

## Minimum data required before an adaptive TTM test can be run
1. **Timestamped option-chain history (decision-times):** per-minute (or ≤5-min) snapshots
   for NIFTY and SENSEX options — whole chain near the money (both call and put sides,
   ≥ ±5 % strike band), all expiries traded — with **bid, ask, bid_size, ask_size, volume,
   open_interest, IV** and a provider timestamp + retrieval timestamp (to prove
   availability, reject stale/future rows; no forward fill).
2. **Underlying:** NIFTY / SENSEX spot + futures 1-minute bars (with exact 09:15/15:30 IST
   bars) and India VIX (same timestamps) for regimes/skew.
3. **Contracts & calendar:** expiry list per date (weekly/monthly), strike step, lot size,
   settlement type, holidays/early closes; mapping through index rebalances.
4. **Availability provenance:** archive of what was actually knowable at each snapshot time
   (no post-hoc restatement); keep raw data immutable.
5. **Outcome data:** option prices at exit decision time (same fields), plus paper ledger
   with entry/exit times, sizes assumed, spreads, fees/slippage model and cost line.
6. **Frozen adaptive rule:** write the adaptive TTM rule (state → action mapping) before
   any evaluation; H1/H2 splits; ≥300 sessions; placebo and buy-hold; costs 2/5/10 bp.
7. **Validation harness:** offline tests for missing/stale sessions, duplicate runs,
   interrupted writes and calendar edge cases (pattern: `test_offline_regressions.py` here).

Without (1)–(4) no TTM/BCCS result from this batch can be considered valid; do not run
them on cached or synthetic data. Next step for these remains data acquisition (NSE chain
history with bids/asks/OI), then a separately frozen evaluation.
