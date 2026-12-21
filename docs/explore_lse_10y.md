# LSE 10-year exploration — where the money/volume/vol is (2026-12-17)

Exploratory only (5 symbols, 2512 RTH sessions each, 2016-12-19 → 2026-12-16; 5-min bars). Multiple testing — anything here is a LEAD, not a result.

## 1. Intraday money-flow map — share of daily dollar volume by 30-min bucket

| bucket | SPY | QQQ | AAPL | MSFT | NVDA |
|---|---:|---:|---:|---:|---:|
| 09:30 | 11.4% | 14.2% | 17.6% | 17.5% | 18.4% |
| 10:00 | 8.8% | 10.2% | 10.1% | 9.8% | 11.2% |
| 10:30 | 7.5% | 8.4% | 8.1% | 7.9% | 8.9% |
| 11:00 | 6.7% | 7.2% | 7.1% | 6.9% | 7.5% |
| 11:30 | 5.9% | 6.4% | 6.2% | 6.0% | 6.5% |
| 12:00 | 5.3% | 5.7% | 5.6% | 5.5% | 5.8% |
| 12:30 | 5.0% | 5.3% | 5.1% | 5.0% | 5.3% |
| 13:00 | 5.0% | 5.2% | 5.0% | 4.9% | 5.1% |
| 13:30 | 5.0% | 5.1% | 4.9% | 4.7% | 4.8% |
| 14:00 | 6.1% | 5.7% | 5.3% | 5.1% | 5.1% |
| 14:30 | 6.2% | 5.9% | 5.4% | 5.3% | 5.2% |
| 15:00 | 7.6% | 6.7% | 6.3% | 6.3% | 5.9% |
| 15:30 | 19.4% | 14.1% | 13.2% | 15.0% | 10.2% |

## 2. 30-min return pattern (mean bps, t-stat, % up) — pooled 5 symbols

| bucket | mean bps | t | % up |
|---|---:|---:|---:|
| 09:30 | +2.91 | +4.1 | 52% |
| 10:00 | -0.21 | -0.5 | 51% |
| 10:30 | -0.94 | -2.4 | 50% |
| 11:00 | +0.92 | +2.5 | 52% |
| 11:30 | +0.72 | +2.3 | 52% |
| 12:00 | -0.22 | -0.7 | 51% |
| 12:30 | +0.03 | +0.1 | 52% |
| 13:00 | -0.23 | -0.9 | 51% |
| 13:30 | +0.52 | +1.9 | 51% |
| 14:00 | -0.40 | -1.4 | 51% |
| 14:30 | +1.19 | +4.2 | 53% |
| 15:00 | -0.84 | -3.0 | 50% |
| 15:30 | +0.38 | +0.9 | 51% |

## 3. Volatility by bucket — mean |5-min return| (bp), pooled

| bucket | abs 5m bp |
|---|---:|
| 09:30 | 18.90 |
| 10:00 | 14.41 |
| 10:30 | 12.22 |
| 11:00 | 10.81 |
| 11:30 | 9.56 |
| 12:00 | 8.79 |
| 12:30 | 8.17 |
| 13:00 | 8.16 |
| 13:30 | 7.76 |
| 14:00 | 8.36 |
| 14:30 | 8.21 |
| 15:00 | 8.48 |
| 15:30 | 10.72 |

## 4. Overnight gap — fill rate and continuation

| sym | n | mean gap bp | gap sd bp | % up | fill by 10:00 | fill by close | after gap>0: open→close bp | after gap<0: open→close bp |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| SPY | 2511 | +3.9 | 75 | 57% | 34% | 70% | +0.5 | +2.1 |
| QQQ | 2511 | +5.3 | 89 | 57% | 37% | 65% | +3.1 | +1.4 |
| AAPL | 2511 | +1.3 | 117 | 53% | 48% | 67% | +7.5 | +13.9 |
| MSFT | 2511 | +6.9 | 111 | 55% | 48% | 66% | +1.7 | +2.4 |
| NVDA | 2511 | +16.9 | 206 | 57% | 45% | 62% | +2.3 | +6.7 |

Gap fill by magnitude (all symbols):

| |gap| bucket | n | fill by 10:00 | fill by close | gap-day open→close mean |
|---|---:|---:|---:|---:|
| <0.25% | 3914 | 75% | 90% | +3.3 |
| 0.25-0.75% | 4684 | 40% | 69% | +0.5 |
| >0.75% | 3912 | 13% | 38% | +9.0 |

## 5. First-30m return → rest of day (pooled quintiles)

| r30 quintile | n | mean r30 bp | mean rest bp | % rest up |
|---|---:|---:|---:|---:|
| Q1 | 2512 | -80.0 | +0.1 | 51% |
| Q2 | 2512 | -19.6 | -2.2 | 53% |
| Q3 | 2512 | +1.3 | -1.8 | 53% |
| Q4 | 2512 | +21.7 | +3.3 | 54% |
| Q5 | 2512 | +84.1 | +5.9 | 54% |

corr(r30, rest) = +0.015

## 6. Last-30m return → next day gap

| r_last30 quintile | n | mean last30 bp | mean next gap bp | % gap same sign |
|---|---:|---:|---:|---:|
| Q1 | 2508 | -54.9 | +20.2 | 41% |
| Q2 | 2507 | -12.3 | +8.1 | 43% |
| Q3 | 2507 | +0.8 | +4.5 | 49% |
| Q4 | 2507 | +14.3 | +2.6 | 54% |
| Q5 | 2508 | +54.2 | -1.3 | 52% |

corr(r_last30, next_gap) = -0.136

## 7. First-30m relative volume → rest of day (quintiles)

| relvol quintile | n | mean rest bp | % rest up |
|---|---:|---:|---:|
| Q1 | 2492 | -3.1 | 51% |
| Q2 | 2492 | +6.9 | 56% |
| Q3 | 2492 | -1.8 | 53% |
| Q4 | 2492 | +1.7 | 53% |
| Q5 | 2492 | +1.3 | 52% |

## 8. Day-of-week (pooled)

| DOW | n | mean day ret bp | t | mean volume (rel) |
|---|---:|---:|---:|---:|
| Mon | 2350 | +19.54 | +4.3 | 0.97 |
| Tue | 2590 | +11.51 | +3.2 | 0.97 |
| Wed | 2575 | +18.30 | +4.7 | 1.00 |
| Thu | 2525 | +3.54 | +0.8 | 1.04 |
| Fri | 2520 | +1.38 | +0.4 | 1.07 |

## 9. Day anatomy — efficiency ratio and close location

| sym | mean eff | eff>0.5 share | mean CLV (0=low,1=high) | % days close in top/bottom 10% of range |
|---|---:|---:|---:|---:|
| SPY | 0.45 | 44% | 0.56 | 25% |
| QQQ | 0.47 | 47% | 0.56 | 27% |
| AAPL | 0.46 | 45% | 0.53 | 25% |
| MSFT | 0.46 | 45% | 0.54 | 24% |
| NVDA | 0.47 | 46% | 0.53 | 28% |

## 10. Lead-lag at 5-min (corr of 5m returns at lag; positive lag = row symbol leads column)

| pair | lag0 | best lag | corr |
|---|---:|---:|---:|
| NVDA vs SPY | 0.665 | +0 | 0.665 |
| NVDA vs QQQ | 0.765 | +0 | 0.765 |
| AAPL vs SPY | 0.709 | +0 | 0.709 |
| AAPL vs QQQ | 0.756 | +0 | 0.756 |
| MSFT vs SPY | 0.737 | +0 | 0.737 |
| MSFT vs QQQ | 0.788 | +0 | 0.788 |
| QQQ vs SPY | 0.928 | +0 | 0.928 |

## 11. Earnings option volume (put/call) → next-day return (180 events)

n=180. corr(put/call volume on D, next-day return) = +0.204; corr(log total option volume, |next-day return|) = -0.085

## 12. Raw leads from this map (untested; each needs a frozen spec)
1. **Intraday volume/money-flow map** — see section 1: the U-shape (open/close concentration). Lead: fade the 11:30–13:30 lunch lull / trade the close? Only if conditional stats beat costs.
2. **Gap fill by magnitude** — fill rates in section 4; gaps <0.25% fill intraday ~?%; test a gap-fill fade only on the small-gap bucket with the stop = gap extreme.
3. **First-30m → rest** (sec 5) — if the top/bottom quintile spread is monotone, it's an intraday momentum/reversal signal (we know ORB30 died, but this is the *first-30m return* not a range break).
4. **Last-30m → next gap** (sec 6) — close-hour flow predicting the open; check monotonicity.
5. **Relative volume first 30m → rest** (sec 7) — volume as flow proxy; prior on break-volume was negative.
6. **Day-of-week** (sec 8) — any day-of-week effect after 10y.
7. **Close location (CLV) extremes** (sec 9) — days closing at range extremes → next-day behaviour.
8. **Lead-lag** (sec 10) — any |lag| ≥ 1 correlation worth a tradable lead (5m is usually arbitraged).
9. **Options flow** (sec 11) — put/call ratio or option volume as a next-day predictor (tiny n).

## 13. Follow-up checks on the leads (equal-weight across 5 symbols, n≈2,512 days)

- **Day-of-week (EW daily return, bp):** Mon +19.5 (t 2.41, n 470), Tue +11.5 (t 1.75), Wed +18.3 (t 2.59), Thu +3.5 (t 0.46), Fri +1.4 (t 0.19). Mon+Wed vs rest: +18.9 vs +5.5 bp (t 3.53 vs 1.35). Same direction in both halves (H1 Mon/Wed 18.6/18.9, H2 20.5/17.7) but this is an equal-weight mega-cap drift decade — treat as a LEAD only.
- **Last-30-min → next open (EW):** Q1 (weakest last 30m) next gap +16.2 bp (t 2.88), Q2 +10.9, Q3 +5.4, Q4 +5.3, Q5 −3.7 (t −0.61); corr −0.163. Q1−Q5 by year: +21, −11, −15, +76, +8, +12, +18, +26, +7, +32 (8/10 positive, 2020 and 2024 dominate). All five symbols positive. **Lead: overnight reversal after a weak close-hour.**
- **Small-gap fade (<0.25%):** naive open-fade, measured open→close: −1.2 bp (t −0.64), EW +0.3 bp (t 0.13). Fill rate is high (90% by close) but the fade has NO edge — drop it.
- **First-30m → rest of day:** pooled quintile spread +5.8 bp but per-symbol not consistent (AAPL +4.7, SPY −2.6, MSFT −5.8) — drop.
- **Relative volume first 30m → rest:** non-monotone — drop.
- **Lead-lag 5m:** none (all pairs peak at lag 0, corr 0.66–0.93).
- **Options flow (n=180):** corr(put/call vol on D, next-day return) +0.204, corr(log option vol, |next-day|) −0.085 — noise at this n.

### Standing lead list (from this map)
1. Last-30m reversal into the next open — needs frozen spec: signal z of last-30m return, enter close, exit next open (and/or next day); costs 3c/share; H1/H2 + yearly; check whether it is just beta to the 2023–26 overnight drift.
2. Day-of-week Mon/Wed — needs a frozen spec and a regime check; confounded with drift.
3. 30-min bucket seasonality (open +2.9 bp t 4.1; 14:30 +1.2 t 4.2; 15:00 −0.8 t −3.0 in pooled non-EW data) — thin vs costs; needs EW check before anything.
4. Gap-fill: high fill rate but fade EV ≈ 0 — dead as a naive trade.
