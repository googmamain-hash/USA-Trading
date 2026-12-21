# DNA 09 — Micro-structure: volume, path, and false breaks

SPY/QQQ 5-min with volume + SPX 5-min, 49 sessions (2026-10-07 → 2026-12-15); daily panel 594 sessions.
No trades. H1 = first half of dates, H2 = second half.

## M1. Where the shares change hands (volume share by window)

| tape | FIRST | MID | LAST | vol-vs-range corr | trend-day vol × |
|---|---:|---:|---:|---:|---:|
| SPY | 22% | 52% | 26% | +0.89 | 1.53x |
| QQQ | 28% | 53% | 19% | +0.87 | 1.26x |

## M2. Five-minute memory: momentum or mean-reversion?

| tape/window | lag-1 corr ALL | H1 | H2 |
|---|---:|---:|---:|
| SPY FIRST | +0.089 | +0.209 | +0.041 |
| SPY MID 1 | -0.019 | +0.034 | -0.037 |
| SPY LAST  | -0.121 | -0.012 | -0.164 |
| QQQ FIRST | +0.058 | +0.142 | +0.013 |
| QQQ MID 1 | -0.015 | +0.053 | -0.042 |
| QQQ LAST  | -0.067 | +0.012 | -0.104 |
| SPX FIRST | +0.095 | +0.215 | +0.047 |
| SPX MID 1 | -0.035 | -0.031 | -0.037 |
| SPX LAST  | -0.100 | +0.004 | -0.145 |

## M3. When the extreme is set (SPY)

| stat | median | IQR |
|---|---:|---:|
| time of day-high | 10:25 | 09:40–13:05 |
| time of day-low | 10:50 | 09:45–14:50 |
| P(high set by 10:30) | 55% | |
| P(low set by 10:30) | 49% | |
| P(new extreme after 15:00) | 33% | |

## M4. False-break anatomy (ORB30 days, SPY+QQQ pooled)

Break = first 5-min close outside the 09:30–10:00 range. Heat = max adverse
excursion from ENTRY in R units; overrun = how far past the range a false
break travels, in range units.

| outcome | n | median heat | P(heat > 1R) |
|---|---:|---:|---:|
| winners (held to close) | 46 | 0.28R | 2% |
| losers | 46 | 0.89R | 39% |

False breaks overrun the range by median 0.56× range (80th 1.05×) before failing — that is the fade-entry/skull zone.

## M5. Does a loud break follow through? (break-bar volume ratio)

| break-vol quartile | n | P(close holds break dir) |
|---|---:|---:|
| Q1 quiet | 24 | 58% |
| Q2 | 23 | 43% |
| Q3 | 23 | 57% |
| Q4 loud | 24 | 46% |

## M6. Gap × first-15-minutes combos (SPY, day outcome = sign(close−open))

| gap | first 15m | n | P(day follows first-15m) | mean day Δ |
|---|---|---:|---:|---:|
| up | up | 13 | 69% | $-0.96 |
| up | dn | 10 | 50% | $-1.04 |
| dn | up | 13 | 69% | $+0.33 |
| dn | dn | 12 | 67% | $-5.68 |

## M7. Expiry-day pinning (do closes stick to strikes?)

| set | n | mean dist to nearest strike | uniform expectation |
|---|---:|---:|---:|
| SPY expiry Fridays (dist to $1) | 6 | $0.293 | $0.250 |
| other days | 589 | $0.242 | $0.250 |

## M8. Does a big day breed big days? (range autocorrelation, SPY)

| sample | lag-1 corr(range) | P(range>1.3×ATR \| prev>1.3×ATR) | base rate |
|---|---:|---:|---:|
| ALL (n=595) | +0.63 | 41/118 = 35% | 20% |
| H1 (n=298) | +0.73 | 22/57 = 39% | 19% |
| H2 (n=297) | +0.37 | 19/61 = 31% | 21% |

## Verdict + unlocked ideas (each idea = a future arm, none tested)
V1. Volume concentrates MIDday (52%), but extremes are set in FIRST (~50%). Trade the open for location, expect the shares midday — size for the FIRST-hour move, not the volume.
V2. CONDITIONAL two-systems: FIRST-hour lag-1 corr is +0.06..+0.21 (breakout-friendly) and LAST-hour is −0.07..−0.16 (fade-friendly) — but H1/H2 disagree on strength. Test ORB30_BREAK + LAST-hour fade as separate arms; promote neither without both halves.
V3. Size fade stops from M4's overrun distribution (median 0.56x range, 80th 1.05x): a fade needs ~1x-range stop, not the 0.17x-ATR edge ORB30_FADE used. Rewrite the fade arm around the overrun.
V4. REJECTED: break-bar volume does not predict follow-through (Q4 loud 46% vs Q1 quiet 58%). No second trial for the volume filter.
V5. M6 gap cells: first-15m direction matches the day sign 67-69% in three cells but mean magnitudes diverge (trend tape). No clean trade — at most, sit the conflicted cells. Weak idea, low priority.
V6. UNTESTABLE at n=6: pinning needs a full year of expiries. Park it.
V7. Range clusters (lag-1 +0.63, P(big|prev big) 35% vs 20% base, both halves). Scale tomorrow's risk by today's range — the only regime dial with H1/H2 agreement.
