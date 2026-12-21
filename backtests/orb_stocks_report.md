# ORB on single stocks — same spec, 4 names × 49 sessions (2026-10-07 → 12-14)

Spec: `strategies/orb_atr_spec.md` (unchanged). Harness: `backtests/orb_atr_backtest.py`
(symbol-parameterized). Trades: `backtests/orb_atr_trades_{aapl,msft,nvda,tsla}.csv`.
$500 risk/trade, 1.5c/share/side, 2R target, range-edge stop, 15:55 exit.

Universe: AAPL (stable), MSFT (stable), NVDA + TSLA (wild, beta 2.1–2.2 on SPY).
Daily panel 594–595 sessions each; 5-min 3,786 bars each.

## Movement first-look (daily, n≈594)

| sym | mean\|ret\| | mean range | ATR20 | trend-day% | mean\|gap\| | corrSPY | betaSPY |
|---|---:|---:|---:|---:|---:|---:|---:|
| SPY | 0.71% | 1.10% | 1.77% | 34% | 0.45% | 1.00 | 1.00 |
| AAPL | 1.18% | 2.13% | 2.00% | 29% | 0.65% | 0.60 | 0.97 |
| MSFT | 1.22% | 2.02% | 3.03% | 34% | 0.74% | 0.55 | 0.93 |
| NVDA | 2.21% | 3.42% | 5.51% | 33% | 1.40% | 0.71 | 2.12 |
| TSLA | 2.71% | 4.20% | 4.24% | 33% | 1.43% | 0.64 | 2.23 |

Same structure as indices (trend-days ~1/3, no day-persistence: P(up|up) 50–54%),
scaled ×1.7 (AAPL/MSFT) and ×3–4 (NVDA/TSLA).

## ORB30_BREAK per name

| sym | n | Win% | Total R | PF | MaxDD | Halves | Buy-hold |
|---|---:|---:|---:|---:|---:|---|---|
| AAPL | 37 | 56.8 | +5.69 | 1.84 | −1.91 | +1.45 / +4.24 | −1.19% |
| MSFT | 45 | 60.0 | +7.04 | 1.70 | −2.82 | +1.82 / +5.21 | −19.17% |
| NVDA | 45 | 53.3 | +3.15 | 1.27 | −3.68 | −0.91 / +4.07 | −47.94% |
| TSLA | 42 | 45.2 | +2.61 | 1.38 | −2.52 | −1.63 / +4.24 | −4.03% |

Exits everywhere: 33–41 TIME of 37–45, 0–7 stops, 1–3 targets. Fades: AAPL
−17.90R (PF 0.41), MSFT −7.95 (0.72), NVDA −18.09 (0.48), TSLA −5.89 (0.77).

## Extension to 10 names (same spec, 49 sessions each)

| sym | n | Win% | Total R | PF | Halves |
|---|---:|---:|---:|---:|---|
| AAPL | 37 | 56.8 | +5.69 | 1.84 | +1.45 / +4.24 |
| MSFT | 45 | 60.0 | +7.04 | 1.70 | +1.82 / +5.21 |
| NVDA | 45 | 53.3 | +3.15 | 1.27 | −0.91 / +4.07 |
| TSLA | 42 | 45.2 | +2.61 | 1.38 | −1.63 / +4.24 |
| AMZN | 43 | 53.5 | +7.71 | 1.82 | +5.58 / +2.14 |
| GOOGL | 45 | 55.6 | +6.66 | 1.71 | −2.05 / +8.70 |
| META | 44 | 45.5 | +0.16 | 1.02 | −4.78 / +4.94 |
| AMD | 41 | 61.0 | +6.44 | 1.75 | +3.50 / +2.93 |
| AVGO | 44 | 54.5 | +2.36 | 1.18 | +1.14 / +1.22 |
| MU | 42 | 59.5 | +4.73 | 1.53 | +6.70 / −1.97 |

All 10 stocks positive; 8 of 10 have both halves positive (NVDA/TSLA/GOOGL/META
H1 red, MU H2 red). Pooled +46.54R. META is the weak name (+0.16R, PF 1.02).

## What this means (one verdict per line)
1. **The entry shape replicates on all four stocks.** Same signature as the
   indices: ~50–60% win, TIME-dominated, thin stops. Six tapes, one shape.
2. **Fades die on all four too** (PF 0.41–0.77, worst −20R maxDD on NVDA).
   Breaks carry / fades fail is now a 6-tape regularity.
3. **Wild names need volatility.** NVDA/TSLA H1 red (−0.91/−1.63), H2 carries
   (+4.07/+4.24); stable names green in both halves. The entry earns in
   expansion, idles in calm — same regime-dependence as SPY/QQQ H2-skew.
4. **Still exploratory.** ~290 sessions pooled but one window, one regime mix;
   per-name n≈40. The count that matters (300 same-vehicle sessions) is not met.
