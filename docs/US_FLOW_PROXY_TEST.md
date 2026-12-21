# US flow-proxy board + frozen test — RESULT: FAILED (21 December 2026)

Frozen spec: `strategies/us_flow_proxy_spec.md` (written before any returns were computed;
no tuning after). Script: `backtests/us_flow_proxy.py` → outputs `backtests/us_flow_proxy_out/`
(`summary.json`, `daily.csv`, `events_topn.csv`, `events_all_candidates.csv`, `board_latest.csv`).

## What it was

A US proxy for Monetry.in's NSE "Order Flow" board (price × OI build-up): with free data —
price × volume build-up (`ret_t ≥ |1%|`, `rvol_t ≥ 1.5` on 20-session avg volume) confirmed by the
FINRA off-exchange short-volume ratio (`svr < svr20` → BULLISH; `svr > svr20` with price down →
BEARISH). Top 5 per side, equal legs; enter next open, exit next close; 5 bp round-trip per leg.
Universe: the 100 non-ETF names of our FINRA store; 1187 FINRA dates (≈every 2nd session),
2019-02-22 → 2026-12-17. Frozen gate: positive both halves (2019–22 / 2023–26), pooled NW(5)
t ≥ 2, ≥300 active sessions.

## Result: FAILED (negative, significant)

| metric | value |
|---|---:|
| candidate rows / days | 3,685 / 922 (bull 1.80, bear 2.20 per day) |
| top-N legs | 2,872 |
| active sessions (series sessions) | 921 (of 1,967) |
| **combined mean (all sessions, net)** | **−4.04 bps/day, NW t = −2.45** |
| combined active-days mean | −8.62 bps/day, t = −2.50, win 46.0% |
| H1 (2019–22) combined mean | −4.34 bps, t −1.85 |
| H2 (2023–26) combined mean | −3.74 bps, t −1.61 |
| long leg (bullish basket) active | −11.20 bps, t −1.41 |
| short leg (short bearish basket) active | −12.62 bps, t −1.99 |
| opposite (short bullish / long bearish) | +2.26 bps all (t 1.37) / +4.83 active (t 1.40) |
| market baseline (active days, open→close) | +1.61 bps (t 0.58) |

**Both halves are negative and the pooled series is significantly negative (t −2.45).** The
flow-day direction did not continue; if anything the next session partially reverses the
volume-shock day. Per the frozen spec the test **fails**: no retuning, no threshold changes, no
"trade the opposite" flip from this same data (the opposite arm is only +1.4 t — not evidence; the
kill applies to the directional claim as specified). Record in the dead list; nothing goes near
the running books.

## Caveats (recorded, not adjusted for)

- FINRA store covers ~148–150 dates/yr (≈every 2nd session); `svr_base` = prior 20 FINRA obs.
- Raw share volume (splits inside the 20-session lookback can inflate rvol): not filtered —
  frozen as-is; could only matter more if it had passed.
- One-day horizon (t+1 open→close) only; no claim about other horizons beyond the frozen test.
- Universe = 100 FINRA-covered S&P names, no compounding, 50/50 sleeves.

## Board output (display only; NOT a trade signal)

`board_latest.csv` (sector-annotated: `board_latest_sector.csv` via SEC SIC `data/sec_sic/universe_sic.parquet`) = the latest FINRA date (2026-12-18) passing candidates with flow label:
15 BULLISH (e.g. TXN, WMT, GILD, MA, USB, AMT, WFC, AXP, ADBE, C, BMY, UNP, JPM, PANW, TSLA),
3 BEARISH (LRCX, MU, MRK), 40 UNCONFIRMED (volume shock but SVR not confirming: GM, ACN, VZ,
AAPL, PEP, CSCO, TMUS, ISRG, PG, BLK, IBM, GD …). Use as a readability monitor of "who traded
heavily with/against short flow today" — **not** as a direction to trade, given the failed test.
