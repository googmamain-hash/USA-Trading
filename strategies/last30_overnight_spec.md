# Last-30-minute reversal → overnight gap (FROZEN 2026-12-18)

Exploration lead from `docs/explore_1m.md` (sections C, G): the 15:30–15:59 return is
negatively correlated with the next session's opening gap (corr −0.146 pooled).

## Rule
- Universe: SPY, QQQ, AAPL, MSFT, NVDA (RTH 09:30–15:59 ET 1-min bars, 2017-01 → 2026-12).
- Signal at 15:59 ET: R30 = close(15:59) / close(15:29) − 1.
- If R30 < 0 → buy at the 15:59 close, sell at the next session's 09:30 open. No overnight
  hold beyond one session; no trade if R30 ≥ 0.
- Cost: 2 bp round-trip of notional. One unit of notional per signal.

## Control arms
- CTRL all-days overnight (same trade, no signal).
- Threshold variants: R30 < −0.1%, −0.2%, −0.3%, −0.5%.
- Q1 (bottom quintile of R30 per symbol) = same idea, data-chosen threshold.
- Excess-vs-SPY: subtract the SPY overnight return of the same night (market-neutral check).

## Report
n, mean net %, t, H1/H2 (by date), per symbol, per year, worst trade, compounding curve.

## Promotion bar
Both halves positive, t ≥ 2, ≥ 4/5 symbols positive, n ≥ 200, and the edge survives the
excess-vs-SPY check (not just long beta).
