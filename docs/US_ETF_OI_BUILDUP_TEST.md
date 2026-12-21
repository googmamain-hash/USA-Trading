# US ETF options OI build-up ("Monetry-style") — RESULT: FAILED (21 Dec 2026)

Frozen spec: `strategies/us_etf_oi_buildup_spec.md` (written before any returns were computed;
no tuning, single test). Script: `backtests/us_etf_oi_buildup.py` → outputs
`backtests/us_etf_oi_buildup_out/{summary.json, daily.csv, events.csv, oi_daily_by_etf.csv, run.out}`.

## What was tested

First test of the actual **price × open-interest build-up** logic (Monetry's board): using EOD
chains with real OI for **SPY/QQQ/IWM** (2020→2025), matched-contract OI growth `g_t` (contracts
present both t−1 and t), call/put split, and underlying close-to-close return. Signal at close t:

- BULLISH: `ret_t ≥ +0.25%` & `g_t ≥ +1%` & `g_call > g_put` → long ETF next open → next close.
- BEARISH: `ret_t ≤ −0.25%` & `g_t ≥ +1%` & `g_put > g_call` → short ETF next open → next close.
- 2 bp round-trip per leg; 0.5/0.5 sleeves; series 2020-01-06 → 2025-12-15 (1,494 sessions).

## Result: FAILED (negative both halves; gate not met)

| metric | value |
|---|---:|
| events / active days | 1,802 (bull 1,184, bear 618) / 1,065 of 1,494 sessions |
| per year | 2020 309 · 2021 289 · 2022 334 · 2023 268 · 2024 295 · 2025 307 |
| **combined all sessions** | **−1.95 bps/day, NW(5) t = −1.63** |
| combined active days | −2.73 bps/day, t = −1.64, win 47.7% |
| H1 2020–22 | **−3.67 bps** (t −1.86) — active −4.98 (t −1.89) |
| H2 2023–25 | **−0.19 bps** (t −0.14) — active −0.28 (t −0.15) |
| long leg (bullish buildup) active | −5.17 bps, t −1.30 |
| short leg (short the bearish buildup) active | −5.33 bps, t −1.12 |
| opposite arm (short bullish / long bearish) | +1.36 bps all (t 1.14) / +1.90 active (t 1.15) |
| baseline (equal-wt ETF next open→close) | +0.07 bps active; +1.43 bps all (t 0.60) |
| per-ETF legs (net active) | SPY bull −6.68 / bear −7.26; QQQ −7.92 / −8.54; IWM −8.57 / −7.60 bps |

Both halves negative, pooled t −1.63 → **gate failed**. Both the long and the short direction lose
after costs; the opposite arm is only t≈1.1 (not evidence, and no flip per protocol). Per
frozen spec: record as dead, no retune, no new thresholds.

## Notes / caveats

- OI changes are matched-contract changes; expiries (open-interest roll-off) excluded by
  design; `t−1` = previous available EOD file date for that ETF (known gaps: 2020-06-23 all,
  IWM 2024-10-09, SPY ends 2025-12-12 vs QQQ/IWM 2025-12-15).
- OI is EOD, no intraday timestamp; OI definition per source; EOD snapshot conventions
  unverified (same provenance caveats as other Dubach files).
- 3-underlying cross-section only (SPY/QQQ/IWM), one-day horizon, open→close fills.
- Still true: free OI+volume history exists only for these 3 ETFs — single-stock OI
  build-ups are not testable with free data.
