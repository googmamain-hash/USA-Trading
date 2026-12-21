# Last-30m reversal → overnight gap — test (frozen spec strategies/last30_overnight_spec.md)

## R30<0

n=6060  mean=+0.120%  t=+7.43  win=57%  H1 +0.138% / H2 +0.103%  excess-vs-SPY +0.061% (t +5.21)  worst -14.15%

| symbol | n | mean % |
|---|---:|---:|
| AAPL | 1237 | +0.098 |
| MSFT | 1151 | +0.122 |
| NVDA | 1178 | +0.232 |
| QQQ | 1223 | +0.095 |
| SPY | 1271 | +0.062 |

| year | n | mean % |
|---|---:|---:|
| 2016 | 16 | -0.215 |
| 2017 | 571 | +0.089 |
| 2018 | 610 | -0.006 |
| 2019 | 574 | +0.098 |
| 2020 | 608 | +0.360 |
| 2021 | 664 | +0.154 |
| 2022 | 655 | +0.029 |
| 2023 | 592 | +0.079 |
| 2024 | 596 | +0.162 |
| 2025 | 590 | +0.109 |
| 2026 | 584 | +0.140 |

| symbol | compounded 10y | CAGR |
|---|---:|---:|
| AAPL | x3.10 | +12.0%/yr |
| MSFT | x3.77 | +14.2%/yr |
| NVDA | x11.97 | +28.2%/yr |
| QQQ | x3.05 | +11.8%/yr |
| SPY | x2.14 | +7.9%/yr |
## R30<-0.1%

n=4040  mean=+0.148%  t=+6.56  win=57%  H1 +0.149% / H2 +0.147%  excess-vs-SPY +0.080% (t +4.94)  worst -14.15%

## R30<-0.2%

n=2710  mean=+0.191%  t=+6.17  win=59%  H1 +0.191% / H2 +0.192%  excess-vs-SPY +0.108% (t +4.84)  worst -14.15%

## R30<-0.3%

n=1876  mean=+0.238%  t=+5.77  win=60%  H1 +0.247% / H2 +0.227%  excess-vs-SPY +0.130% (t +4.37)  worst -14.15%

## R30<-0.5%

n=930  mean=+0.396%  t=+5.62  win=62%  H1 +0.438% / H2 +0.341%  excess-vs-SPY +0.229% (t +4.41)  worst -14.15%

## ALL_DAYS(ctrl)

n=12555  mean=+0.057%  t=+4.97  win=55%  H1 +0.085% / H2 +0.029%  excess-vs-SPY +0.035% (t +4.21)  worst -19.14%


## Robustness filters (2026-12-18)
- Earnings-eve nights are 2% of rule trades (58/6,060) and have a mean gap of +1.41% (vs +0.064% all others).
  Excluding them: n=6,002 mean +0.105% t 6.79 (H1 +0.097 / H2 +0.113); 2018 turns −0.033% (2016 −0.215% on 16 trades).
- SPX>200dma: n=4,891 mean +0.080% t 5.77.  VIX<25: n=5,016 +0.060% t 4.43.  VIX>=25: n=986 +0.333% t 5.26.
  VIX<18: n=3,262 +0.063% t 4.13.  VIX 18-25: n=1,754 +0.054% t 2.05.
  => edge exists in every VIX bucket, strongest in high-VIX; filters are NOT applied to the frozen rule.
- Forward paper log: jobs/last30_overnight_paper.py, cron `USA LAST30 overnight paper log`
  (id 061ee59e0125, 03:00 IST Tue-Sat). First signals 2026-12-17: AAPL -0.068%, MSFT -0.191%, NVDA -0.195%.
