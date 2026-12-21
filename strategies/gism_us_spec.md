# GISM on US indices/stocks — mechanical spec (FROZEN 2026-12-17)

Replica of the GISM DHAN Indicator logic (decoded, see C:/TradingAgent/dhan_indicator.py)
applied to the 10-year LSE 5-min data: SPY, QQQ, AAPL, MSFT, NVDA, 2017-01 → 2026-12.
The user reports "target hits" on US names; this is the falsification test of that.

## Signal (per symbol, continuous 5-min RTH series 09:30–15:55 ET)
- EMA5 / EMA13 on 5-min closes (standard exponential); state S5 = BULL if EMA5>EMA13, BEAR if <.
- Dual-TF proxy: 15-min bars built from the same 5-min bars (09:30/09:45/... blocks);
  S15 computed the same way; for a 5-min bar use the most recently COMPLETED 15-min bar only
  (no look-ahead).
- Confirmed = S5 if S5 == S15 != FLAT else FLAT.
- I-Flow: cumulative signed volume over last 100 bars (±volume by close vs prev close),
  EMA(8) smoothing, slope = last change, flat if |slope| < 0.05% of mean |smoothed flow| (last 20);
  direction = BULL if slope>0 else BEAR, FLAT if flat.
- **Actionable** = confirmed != FLAT AND iflow direction == confirmed (and not flat).

## Trade rule (the NSE paper-book mechanics)
- Entry: at the close of the first bar where actionable goes False→True, or where the
  confirmed direction flips while actionable. Direction = confirmed. One position per symbol.
- Risk: max(ATR14_5m, ATR14_15m) × 1.5 (Wilder ATR), stop = entry ∓ risk.
- Exits (first hit; stop wins if both touched in the same bar):
  - price touches stop → STOP (at stop)
  - price touches target → TARGET (at target)
  - confirmed (dual-TF) flips against the position → FLIP (at close)
  - last bar of the session → EOD (at close)
- No entry on the last bar of a session. No overnight holds.
- Costs: 2bp round-trip of notional per trade.

## Arms
| arm | target | gate |
|---|---|---|
| A GISM_1R | zone1 = 1× risk | dual-TF + I-Flow (actionable) |
| B GISM_3R | zone3 = 3× risk (default R:R 3) | dual-TF + I-Flow |
| C GISM_NOFLOW_1R | 1× risk | dual-TF only (no I-Flow) |
| D GISM_5M_1R | 1× risk | 5-min TF only + I-Flow |

Report: n, win%, total R, avg R, PF, H1/H2 (by date), per symbol, per year.
## Promotion bar
Both halves positive, t ≥ 2 on trade R, positive on ≥4/5 symbols, n ≥ 200 trades.
