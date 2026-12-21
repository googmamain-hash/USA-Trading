# PEAD — post-earnings reaction drift (frozen 2026-12-19)

Source: company earnings releases (earnings_dates.parquet: 50 quarters × 10 stocks,
EPS estimate/actual, 16:00 ET most) + daily OHLC (underlying_daily_long.parquet).

## Event definition
- Release after 16:00 ET → reaction session D = next session strictly after the release date.
  Release before 09:30 ET → D = the release date itself (first session ≥ date).
- Reaction R = close(D) / close(D−1) − 1.
- Surprise S = (EPS actual − EPS estimate) / |EPS estimate|.

## Arms (one position per event, 10 stocks, 2015-01 → 2026-11)
| arm | trigger | entry | exit |
|---|---|---|---|
| P5 | R > 0 | close(D) | close(D+5) |
| P10 | R > 0 | close(D) | close(D+10) |
| P20 | R > 0 | close(D) | close(D+20) |
| P10_STRONG | R ≥ +2% | close(D) | close(D+10) |
| P10_OPEN | R > 0 | open(D+1) (live-fill proxy) | close(D+10) |
| N10 | R < 0 | close(D) | close(D+10) (short, the other side) |

- Excess = event return − SPY return over the same sessions (market-adjusted).
- Cost: 2 bp round-trip.
- Report: n, mean excess %, t, H1/H2 (split by D), per year, per symbol.

## Promotion bar (same as everything else)
Halves both positive, t ≥ 2, ≥ 6/10 symbols positive, n ≥ 200 — else lead only.
