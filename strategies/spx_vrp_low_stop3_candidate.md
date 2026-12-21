# SPX VRP RANK_LOW + stop3 — candidate shape (NOT VALIDATED, paper only)

Derived from the improvement grid (`backtests/spx_vrp_improve.md`, 2026-12-17; 16 arms on the
same 118 monthly cycles 2017-02 → 2026-11). Best cell: LOW + stop3 — but t 1.87 (<2), in-sample
grid → **not promoted**. This file is the shape a forward paper log would track.

## Rule
- Universe: SPX monthly options (3rd Friday). One spread per expiry at most.
- Gate: VIX percentile rank over trailing 252 sessions (prior/current close) **< 0.50** at entry.
- Entry: first session where DTE = (E − date).days ≤ 45 (DTE 32–45), at the close.
- Structure: SHORT put at highest listed strike ≤ 0.95×S; LONG put at highest listed strike ≤ 0.90×S (5% wide).
- Management (daily at close): take profit when cost-to-close ≤ 0.50 × entry credit;
  STOP when cost ≥ 3.00 × credit; otherwise exit at first session with DTE ≤ 21.
- Cost model (for the record): 0.64 points per spread round-trip.
- Sizing for a small account: use SPY 5%-wide put spread (1 contract ≈ $3k buying power at SPY ~$600)
  with the same 45-DTE / rank<0.5 / TP50 / stop3 / exit-21 rules; SPX 1 spread ≈ $19k buying power.

## What the grid showed (in-sample)
| variant | n | mean $ | t | win% | H1 t | H2 t |
|---|---:|---:|---:|---:|---:|---:|
| LOW base (stop 2×) | 58 | +226 | 1.31 | 79% | 0.92 | 0.92 |
| **LOW + stop 3×** | 58 | **+350** | **1.87** | **88%** | 1.33 | 1.32 |
| LOW + no stop | 58 | +325 | 1.51 | 88% | 0.19 | 2.93 |
| ALL + trend50 + stop3 | 85 | +315 | 1.62 | 85% | 1.02 | 1.26 |
| ALL base | 118 | +49 | 0.27 | 74% | 1.59 | −0.57 |

Mean risk per spread ≈ $19.2k → +$350 ≈ 1.8% of max risk per cycle; ~6 cycles/yr → ~10–11%/yr
on buying power before financing; worst single stop in the grid ≈ −$5k (3× credit).

## Bar to trade live
Forward paper record over ≥ 12–24 new monthly cycles with the rule frozen; if mean ≥ $200/cycle
and no half negative — then consider. Until then: paper only.
