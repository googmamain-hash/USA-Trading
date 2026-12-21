# 14 — Dolt EOD option-chain studies (preserved 20 December 2026)

Source bundle (preserved verbatim, 105 MB): `backtests/local_ai_dolt_20261220/{dolt_study,holdout}`
— `DOLT_FINDINGS.md`, `FREEZE.md`, `EXPIRY_FREEZE.md`, `test.py`, `expiry.py`, `verify.py`,
`export_data.py`, extract CSVs and logs. Data: local Dolt clones `data/dolt/options` (EOD bid/ask/IV/
greeks, 2019→2026) and `data/dolt/stocks`. Frozen date split: H1 2020–22 / H2 2023–Dec-18-2026.
All figures are retrospective paper estimates, net USD per package, equal weight per observation,
daily-clustered Newey–West t. **No promotion; existing books unchanged.**

## Verdicts (dolt_study)

| # | hypothesis | H1 net | H2 net | pooled n / net / t | lift t | verdict |
|---|---|---|---|---:|---:|---|
| 1 | Low IV / recent RV straddle | 2 obs, −107.78 | 26, +42.61 | 28 / +31.86 / 0.28 | 1.96 | **not promotable — 28 exits only; unknown exits missing; spread arm 0 exits** |
| 2 | Call shoulder credit spread | 0 obs | 0 obs | 0 exits | — | **untestable (no exits)** |
| 3 | Rich put skew, short stock vs SPY | 784, +1.77 | 621, −53.04 | 1,405 / −22.45 / −1.46 | 0.32 | **FAILED** |
| 4 | Breadth ETF protective put | 305, −97.57 | 331, −129.80 | 636 / −114.34 / −1.59 | −0.85 | **FAILED** (win 16.7%) |
| 5 | Stock straddle after a lull (expiry pilot) | 359, −168.16 | 1,205, +156.42 | 1,564 / +81.91 / 0.41 | 1.06 | **FAILED gates** (H2-only, AMD ≈ $139.7k concentration; DD $398,531) |

Data audit: 2,922,552 rows, 1,304 weekday snapshot dates, 2020-01-06→2026-12-18, 10–45 DTE;
519 crossed quotes, 315,124 non-positive bids; coverage = Ten + SPY + DIA + 11 sector ETFs
(QQQ/IWM/GLD/TLT/EEM/HYG/SLV absent). Expiry tests use intrinsic proxies; no NBBO/depth/timestamps.

## Holdout replication (fresh issuers) — FAILED

`holdout/extract.py`: sorted sp100_daily symbols minus the original Ten + GOOG, every third
(29 names: ABBV…WFC). Same lull test: H1 5,875 packages net **−17.87** (t −0.22); H2 14,174
**+52.30** (t 0.75); pooled 20,049 **+33.83 (t 0.61)**, lift 67.23 (t 1.65); win 40.2%; median
−91.8; ex-top-5 mean +6.74; concentration DELL +1,107/84, LRCX +683/101, UNH +412/191.
**Fails sign+both-halves+t≥2 → not promoted.**

Recorded: dead/untestable — #2 untestable, #3 #4 #5 failed, holdout failed; #1 unobservable
(28 exits). Do not re-run threshold grids; next data need = persistent contract-level history with
timestamps/sizes (see NEW_DATA_SOURCES.md for what the Dolt lanes do and don't have).
