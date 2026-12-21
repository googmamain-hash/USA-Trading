# DNA 08 — Catch spec: what a strategy must do to catch the moves

Intraday: 49 SPY sessions, 49 SPX sessions (2026-10-07 → 2026-12-15); daily panel findings feed the sizing.

## G. Where the day's range lives (SPY 5-min)

| window (ET) | mean \|move\|/day-range | holds day-high % | holds day-low % |
|---|---:|---:|---:|
| FIRST 09:30-10:30 | 26.5% | 51% | 47% |
| MID 10:30-15:00 | 35.9% | 39% | 31% |
| LAST 15:00-16:00 | 16.2% | 10% | 22% |

## H. Extension past the open (SPY, units of 20-day ATR)

| stat | median | 80th |
|---|---:|---:|
| (high−open)/ATR | +0.40 | +0.68 |
| (open−low)/ATR | +0.36 | +1.19 |
| (close−open)/ATR | +0.10 | +0.34 |

Days closing > open + 0.5 ATR: 10%. Days closing < open − 0.5 ATR: 27%. Inside ±0.5 ATR: 62%.

## I. Gap follow-through (SPY: gap sign vs FIRST-window sign)

n=48: FIRST hour continues gap direction 54.2% of sessions (corr +0.17).

## Verdict — the catch spec (what any US index strategy must satisfy)
1. Size targets in ATR units and stops ≥ ~1.3× ATR20: median day range is 0.91× ATR, 20% of days exceed 1.29×, 10% exceed 1.61× — stable in both halves (table E). Tighter stops are noise-trading.
2. Be present at the OPEN: FIRST hour holds the day-high 51% and the day-low 47% of sessions; MID takes another ~35%, LAST only 10–22% (table G). A LAST-hour-only book starts after the extreme is set on most days.
3. Pick ONE gap rule and keep it small: gap→intraday same-sign is 49–52% (coin flip, table B); FIRST hour continues the gap 54% with corr +0.17 (table I). Gaps are only 0.27× ATR median (table E) — fading/following gaps is a small-edge game either way.
4. Survive the 80% to catch the 20%: half of all absolute movement happens on ~20% of sessions; top-10 sessions carry ~10–20% (table D). The edge is attendance, not prediction.
5. Trade SPX/SPY/NDX as one move with different beta (QQQ/NDX beta 1.32 on SPX, corr 0.95; table F). A second index adds sizing, not diversification.
6. No free persistence: P(up|prev up) ~53–55% but P(down|prev down) only ~40–45%, and H1/H2 disagree on downside (table C). Day-to-day sign is not an entry signal.
