# US ETF options OI build-up ("Monetry-style" price × OI) — FROZEN 2026-12-21

First test of the actual open-interest build-up logic (Monetry's board is NSE F&O price × OI:
long buildup = price↑ & OI↑, short buildup = price↓ & OI↑). Free US single-stock derivatives OI
history does not exist, but we now hold **EOD chains with real volume + OI** for **SPY, QQQ,
IWM** (2020–2025). One frozen rule; no tuning; single run; failures are recorded and dropped.

## Data (local)

- Options: SPY 2020–2023, 2025 `backtests/spy_lab_history_20261221/options_{yr}.parquet`,
  SPY 2024 `backtests/spy_2024_pilot_20261220/options_2024.parquet`; QQQ/IWM 2020–2025
  `data/dubach/{qqq,iwm}/options_{yr}.parquet`. Fields used: date, expiration, strike, type,
  open_interest (EOD snapshots, no quote timestamp; same provenance caveats as prior docs).
- Underlying daily OHLC: `data/dubach/{spy,qqq,iwm}/underlying_prices.parquet` (open, close; the
  same dataset's ETF daily bars).
- Sample: 2020-01 → 2025-12 (SPY option file ends 2025-12-12, QQQ/IWM 2025-12-15; known gaps
  2020-06-23 all, IWM 2024-10-09 and SPY 2024-01-15 artefact are taken as-is, no fill).
- H1 = entry dates ≤ 2022-12-31; H2 = ≥ 2023-01-01.

## Signal at EOD of session t (known at t close)

Contract identity = (expiration, strike, type). For each ETF, with **t−1 = the ETF's previous
available EOD file date**:

- `M_t` = contracts present on **both** t−1 and t (matched by identity; finite OI on both).
- `OI_prev = Σ_{M_t} OI_{t−1}`;  `ΔOI = Σ_{M_t} (OI_t − OI_{t−1})`
- `g_t = ΔOI / OI_prev` (total matched-contract OI growth, fraction)
- `g_call_t`, `g_put_t` = same formula restricted to Call / Put contracts
- `ret_t = close_t / close_{t−1} − 1` (underlying close-to-close, previous underlying session)

**BULLISH long-build-up** = `ret_t ≥ +0.25%` AND `g_t ≥ +1.0%` AND `g_call_t > g_put_t`
**BEARISH short-build-up** = `ret_t ≤ −0.25%` AND `g_t ≥ +1.0%` AND `g_put_t > g_call_t`

(the OI direction must be confirmed by the call/put split: call-side build-up for bullish,
put-side for bearish.)

## Execution and costs (frozen)

- Enter **next session's open**, exit **next session's close** (same next session) in the
  **underlying ETF**. Missing open/close → no trade for that ETF, no substitution.
- Cost: **2 bp round-trip per leg** (subtract 0.0002 from each leg's gross).
- Per entry date: long-leg = equal-weight mean net across ETFs signalling BULLISH (cash if
  none); short-leg = equal-weight mean net across ETFs signalling BEARISH (cash if none);
  **combined = 0.5 × long-leg + 0.5 × short-leg**. Daily series indexed by entry date over the
  union ETF session calendar (2020-01-06 → 2025-12-15); no-signal days = 0.

## Frozen tests

1. **Primary**: combined net daily series — mean (bps), NW(5) t on the full all-session series,
   active-day mean & t, win rate on active days, H1/H2 means and t, active-day count.
2. Diagnostics only: long leg alone; short leg alone; opposite arm (short bullish / long bearish);
   per-ETF breakdown; unconditional equal-weight ETF next open→close baseline; candidate counts.
3. **Gate for further work**: net > 0 in **both halves**, pooled NW(5) t ≥ 2 (all-session
   series), ≥ 300 active sessions. Otherwise FAILED — record, no retune, no new thresholds, no
   sign flip. Passing = "promising, needs forward paper", never "validated".
