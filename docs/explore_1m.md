# 1-minute exploration — US 5 symbols, 2017-2026 (exploration only)

## A. Gap (open vs prev close) → intraday (open→close)

| bucket | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| gap quintile 1 | 2,515 | +0.03bp | t +0.93 | +0.04 / +0.03 | AAPL:+0.1 MSFT:-0.0 NVDA:+0.1 QQQ:-0.0 SPY:+0.0 |
| gap quintile 2 | 2,510 | -0.01bp | t -0.21 | -0.00 / -0.01 | AAPL:-0.0 MSFT:+0.0 NVDA:-0.0 QQQ:-0.0 SPY:+0.0 |
| gap quintile 3 | 2,510 | +0.02bp | t +0.89 | -0.01 / +0.05 | AAPL:+0.0 MSFT:+0.0 NVDA:-0.0 QQQ:+0.1 SPY:-0.0 |
| gap quintile 4 | 2,510 | -0.01bp | t -0.23 | -0.07 / +0.07 | AAPL:-0.0 MSFT:+0.0 NVDA:-0.0 QQQ:-0.0 SPY:-0.0 |
| gap quintile 5 | 2,510 | +0.11bp | t +3.04 | +0.25 / -0.02 | AAPL:+0.2 MSFT:+0.1 NVDA:+0.2 QQQ:+0.0 SPY:+0.0 |

## B. First-30m sign → rest of day (10:00→close)

| test | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| first30 up → rest | 6,467 | +0.03bp | t +1.72 | +0.02 / +0.03 | AAPL:+0.0 MSFT:+0.0 NVDA:+0.1 QQQ:+0.0 SPY:+0.0 |
| first30 down → rest | 6,057 | -0.01bp | t -0.54 | -0.01 / -0.01 | AAPL:+0.0 MSFT:-0.0 NVDA:-0.0 QQQ:-0.0 SPY:-0.0 |

## C. Last-30m → NEXT session gap

| test | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| last30 up → next gap | 6,419 | +0.02bp | t +1.07 | +0.05 / -0.02 | AAPL:+0.0 MSFT:-0.0 NVDA:+0.1 QQQ:-0.0 SPY:+0.0 |
| last30 down → next gap | 6,060 | +0.14bp | t +8.66 | +0.16 / +0.12 | AAPL:+0.1 MSFT:+0.1 NVDA:+0.3 QQQ:+0.1 SPY:+0.1 |
| last30 quintile 1 → gap | 2,511 | +0.22bp | t +6.76 | +0.24 / +0.19 | AAPL:+0.1 MSFT:+0.3 NVDA:+0.4 QQQ:+0.2 SPY:+0.1 |
| last30 quintile 2 → gap | 2,510 | +0.10bp | t +4.76 | +0.10 / +0.09 | AAPL:+0.1 MSFT:+0.0 NVDA:+0.1 QQQ:+0.1 SPY:+0.1 |
| last30 quintile 3 → gap | 2,509 | +0.07bp | t +3.29 | +0.12 / -0.00 | AAPL:+0.0 MSFT:-0.0 NVDA:+0.2 QQQ:+0.0 SPY:+0.0 |
| last30 quintile 4 → gap | 2,510 | +0.04bp | t +2.11 | +0.09 / -0.01 | AAPL:+0.1 MSFT:-0.0 NVDA:+0.0 QQQ:+0.1 SPY:+0.1 |
| last30 quintile 5 → gap | 2,515 | -0.03bp | t -1.01 | -0.04 / -0.03 | AAPL:-0.1 MSFT:+0.0 NVDA:-0.0 QQQ:-0.1 SPY:-0.1 |

## D. VWAP deviation at 10:00 → rest of day

| test | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| vwap_dev10 > +0.1% → rest | 4,460 | +0.04bp | t +1.72 | +0.03 / +0.04 | AAPL:+0.0 MSFT:+0.0 NVDA:+0.0 QQQ:+0.1 SPY:+0.0 |
| vwap_dev10 < -0.1% → rest | 4,048 | -0.00bp | t -0.13 | +0.02 / -0.02 | AAPL:+0.0 MSFT:+0.0 NVDA:-0.0 QQQ:-0.0 SPY:+0.0 |

## E. Previous day high/low breaks at the open

| test | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| open above PDH → day | 2,855 | +1.11bp | t +28.81 | +1.01 / +1.22 | AAPL:+1.2 MSFT:+1.1 NVDA:+1.9 QQQ:+0.8 SPY:+0.6 |
| open below PDL → day | 1,748 | -1.34bp | t -25.16 | -1.28 / -1.38 | AAPL:-1.4 MSFT:-1.2 NVDA:-2.1 QQQ:-1.1 SPY:-0.8 |
| gap>0 → day | 7,015 | +0.78bp | t +35.12 | +0.76 / +0.81 | AAPL:+0.8 MSFT:+0.8 NVDA:+1.3 QQQ:+0.6 SPY:+0.4 |
| gap<0 → day | 5,505 | -0.75bp | t -29.85 | -0.72 / -0.78 | AAPL:-0.7 MSFT:-0.7 NVDA:-1.3 QQQ:-0.6 SPY:-0.5 |

## F. Day of week (day return, close→close)

| dow | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| Mon | 2,345 | +0.20bp | t +4.32 | +0.19 / +0.21 | AAPL:+0.2 MSFT:+0.1 NVDA:+0.4 QQQ:+0.2 SPY:+0.1 |
| Tue | 2,590 | +0.12bp | t +3.22 | +0.18 / +0.05 | AAPL:+0.2 MSFT:+0.0 NVDA:+0.2 QQQ:+0.1 SPY:+0.1 |
| Wed | 2,575 | +0.18bp | t +4.75 | +0.19 / +0.18 | AAPL:+0.2 MSFT:+0.1 NVDA:+0.3 QQQ:+0.1 SPY:+0.1 |
| Thu | 2,525 | +0.04bp | t +0.83 | +0.10 / -0.03 | AAPL:-0.1 MSFT:+0.1 NVDA:+0.2 QQQ:-0.0 SPY:-0.0 |
| Fri | 2,520 | +0.01bp | t +0.36 | +0.07 / -0.04 | AAPL:+0.0 MSFT:+0.1 NVDA:-0.1 QQQ:+0.0 SPY:+0.0 |

## G. Afternoon momentum (14:00→close) → next gap

| test | n | mean | t | H1 / H2 | per-symbol bp |
|---|---:|---:|---:|---|---|
| 14:00→close up → next gap | 6,635 | +0.01bp | t +0.91 | +0.05 / -0.03 | AAPL:+0.0 MSFT:-0.0 NVDA:+0.1 QQQ:-0.0 SPY:-0.0 |
| 14:00→close down → next gap | 5,878 | +0.15bp | t +8.46 | +0.16 / +0.13 | AAPL:+0.1 MSFT:+0.1 NVDA:+0.3 QQQ:+0.1 SPY:+0.1 |

## H. 1-minute autocorrelation (mean-reversion check)

| symbol | AR(1) | AR(5) | AR(15) |
|---|---:|---:|---:|
| SPY | -0.0151 | -0.0026 | +0.0057 |
| QQQ | -0.0122 | -0.0037 | +0.0053 |
| AAPL | -0.0231 | -0.0031 | +0.0020 |
| MSFT | -0.0182 | -0.0024 | +0.0049 |
| NVDA | -0.0150 | -0.0047 | +0.0028 |

## I. Minute-of-day seasonality (mean 1m log return by minute, pooled)

| minute (ET) | mean | t |
|---|---:|---:|
| 13:12 | +0.56 bp | +10.40 |
| 09:59 | +0.62 bp | +6.96 |
| 15:18 | +0.37 bp | +6.95 |
| 14:55 | +0.37 bp | +6.67 |
| 09:30 | +6.86 bp | +6.01 |
| 10:11 | -0.56 bp | -6.02 |
| 15:29 | -0.31 bp | -6.03 |
| 09:40 | -0.84 bp | -6.21 |
| 09:49 | -0.94 bp | -9.12 |
| 15:51 | -0.77 bp | -11.53 |
