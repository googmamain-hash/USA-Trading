# 13 — Local-AI Phase 2: #6 next-day volatility, #7 QQQ/SPY pair (20 December 2026)

Source: `C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\study\`
(`RESEARCH_UPDATE.md`, `study.py`, `freeze.md`, `log.txt`, CSVs) — preserved under
`backtests/local_ai_phase2_20261220/`; reproduction + independent recomputation in
`backtests/local_ai_phase2_20261220/VERIFY.md`. Frozen definitions: `freeze.md` + proposals #6/#7
in `docs/LOCAL_AI_PROPOSALS.md`. Cap 2026-12-16. Neither strategy is approved; no parameter changed.

## #7 Long QQQ / short SPY — **FAILED (recorded as failed)**

Frozen: 09:35–15:55 ET open prints, $5,000 each leg, 2 bp on $10,000, signal from prior close,
H1 2017–21 vs H2 2022–Dec-16-2026, 5-lag Newey–West.

| metric | H1 | H2 | pooled |
|---|---:|---:|---:|
| signal trades | 261 | 296 | 557 |
| signal net bp | **+0.66** | **−0.70** | **−0.064 (t −0.07)** |
| lift vs unconditional bp | 2.24 | 1.03 | 1.59 (t **1.91**) |
| lift vs SPY-down bp | 0.77 | −0.15 | 0.28 (t ~0.45) |
| mean prior 60-session beta | 0.125 | 0.154 | 0.141 |
| max drawdown USD | 332 | 479 | 510 |

**Why it fails:** gross edge 1.94 bp does not cover the 2 bp cost; H2 is negative; incremental
lift vs down-days is weak (pooled t 0.45); the pair carries positive beta so the "hedge" hedges
little (mean beta 0.141); pooled win rate 50.6%. Lift t 1.91 < 2 in any case. **Stop here —
no retuning** (explicit in the source). Verdict: **killed**.

## #6 Next-day stock volatility — **PROMISING VOLATILITY PREDICTOR, OPTION PROFITABILITY UNVALIDATED**

Metric: next-session (ET 09:40–15:40) realized volatility in bp = √(Σ squared 5-min log returns),
all 73 grid opens required. H1 2017–20 / H2 2021–Dec-16-2026, Ten names, non-earnings.

| universe | H1 n | H1 bp | H2 n | H2 bp |
|---|---:|---:|---:|---:|
| all usable non-earnings | 9,215 | 152.47 | 14,009 | 166.37 |
| same activity, any shock | 1,209 | 202.03 | 1,466 | 206.68 |
| same activity, ≤1% shock | 316 | 165.12 | 325 | 181.82 |
| same activity, ≥4% shock | 244 | **290.92** | 378 | **264.97** |
| matched (stock/year/VIX bin, closest prior RV) | 244 | 212.17 | 378 | 225.21 |

Matched lifts (bp): full-year daily-RV match 78.76/39.75 (pooled 55.05, ~t 9.26);
earlier intraday match 38.68/24.18 (29.76, ~t 4.55); **strict (within 10%, prior non-signal in
preceding 252 sessions) 21.29/21.34 (pooled 21.32, ~t 3.89)**. Low tail also exceeds unconditional
(high-volume baseline matters). At the 30-min hedge frequency: high vs unconditional 272.77 vs
144.42 / 248.28 vs 161.10 bp. Including earnings: 327/510 high events at 272.25/251.02 bp.

**Count reconciliation:** 1,019 high events (no floor) / 894 with the $10 filter (neither excludes
earnings) → 839 on eligible split-safe execution dates → −215 earnings −2 incomplete paths =
**622 observations, 510 dates, up to seven names together**; four names supply 468/622
(AMD 142, TSLA 133, MU 102, NVDA 91). No ticker selection from these results.

**Limits (explicit):** exploratory — Newey–West by event date does not fully account for control
reuse or follow-up selection; **no options returns, nothing measured for promotion**; the
constant-IV diagnostic (bracketed annual IV crossings 223/244 and 377/378; median crossings
44.4%/68.2% vs 26.8%/59.5% matched; modeled hedge cost $0.23/$0.94 per package) is a **model
stress test only** — split-adjusted price scale, fixed per-contract costs, fractional strikes and
flat IV make the dollars unusable; unadjusted spot and actual deliverables must be reconstructed
first. Controls can repeat; earlier controls cannot see the trade-day outcome.

**Verdict: #6 = a real *volatility predictor* (conditioned lifts survive a strict prior-RV match).
It is EXPLICITLY UNVALIDATED FOR OPTION PROFITABILITY — no option repricing, hedge cash flow or
fee data has been measured. Until fresh price evidence exists it stays labeled a volatility
predictor only.** Scored dates 2027–29 / 2030–32 and the original gates are unchanged.

## Provider feasibility for #6 (measured today, read-only)

| required input | historical | live |
|---|---|---|
| 7–14 calendar DTE listed ATM stock straddles | **YES** — LSE `/v3/pairs?market=us_options&underlying=X&expiry=Y` enumerates **expired** contracts (verified AAPL 2025-01-17), OSI `symbol=` lookup also works | YES — Robinhood MCP chains/instruments (verified for SPY/SPXW; same tools work per underlying) |
| 1-minute option prices | **YES** — LSE `/v3/export` `data=candles` → parquet `time,open,high,low,close,volume,trades`, 120-month history (working call omits `format`; `format=json` was the 400) | n/a |
| timestamped underlying | **YES** — LSE stock candles (`time` column) | YES — `get_equity_quotes` bid/ask midpoint + `updated_at` |
| **synchronized option NBBO, sizes, spread** | **NO — MISSING.** `data=quotes/trades/tick/book/orders` all 400 for us_options; only candles exist | **PARTIAL** — Robinhood MCP gives bid/ask/sizes/`updated_at`, batch-synchronized per call, but **single-venue, current-only** |
| entry / 30-min hedge checkpoints / exit | YES via candle closes on the :40 grid | needs 13 captures/session → **new schedules, approval required** |
| announcement schedule archive | PARTIAL — `earnings_dates` is a proxy for what was known (already flagged by source) | same |
| unadjusted spot | **YES** — LSE `adjusted=false` returns raw prices (NVDA 2024-06-07 = 1207.80 raw vs 120.78 adjusted) | live prices are raw |

**Bottom line:** a historical #6 repricing study is buildable from free LSE candles **except**
historical NBBO/sizes/spread, which must be flagged missing (spread assumed, never measured).
Forward collection of NBBO-quality quotes is possible only through the authorized Robinhood MCP
(single venue), and the 30-minute checkpoint cadence needs your approval before any schedule exists.
