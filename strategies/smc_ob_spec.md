# SMC mechanical spec — Order Block retest + Liquidity Sweep (FROZEN 2026-12-16)

SMC is discretionary by nature, so this freezes ONE mechanical definition of each
concept before running anything. 5-min SPY/QQQ + 10 stocks, 49 sessions (10-07 → 12-15).
Common rules: one trade per symbol per day; $500 risk; costs 3c/share round trip;
long+short; 2R target; hard stop; flat at last bar <= 15:55 ET; stop wins if both
levels touched in the same bar (conservative). Structure = rolling 20-bar swing
(exclusive of the current bar): `hi20 = max(high[i-20:i])`, `lo20 = min(low[i-20:i])`.

## Arm A — OB_RETEST (order block after break of structure)
1. **BOS:** bar i closes above `hi20` (bullish) or below `lo20` (bearish).
2. **Order block:** scan the 10 bars before i; take the LAST opposite-colour candle
   (bullish OB = last down-close candle; bearish OB = last up-close candle).
   Zone = [low, high] of that candle. Skip if none.
3. **Entry (retest):** first bar j in (i, i+30) whose low <= OB_high (bullish) or
   high >= OB_low (bearish). Fill at OB_high (bullish) / OB_low (bearish).
4. **Stop:** opposite side of the OB (OB_low for longs, OB_high for shorts).
5. **Target:** 2R. **Time exit:** last bar of the session.
6. Report retest rate = BOS events that produced a retest within 30 bars.

## Arm B — SWEEP_RECLAIM (liquidity sweep + reclaim)
1. **Sweep:** bar i has low < `lo20` AND close > `lo20` (wick sweep of the low);
   mirror: high > `hi20` AND close < `hi20` for bearish sweep.
2. **Entry:** at close of bar i (the reclaim bar).
3. **Stop:** sweep bar low (longs) / high (shorts).
4. **Target:** 2R; time exit 15:55.

## Placebo (for Arm A)
CHASE: same BOS signal, enter at close of breakout bar i, stop = OB_low/OB_high,
target 2R — tests whether the retest entry adds anything over chasing the break.

## Verdict rule
Pooled and per-half. If pooled total R <= 0 or either half negative → concept does
not add an edge on this data as defined. n≈49 sessions — exploratory; no promotion.
