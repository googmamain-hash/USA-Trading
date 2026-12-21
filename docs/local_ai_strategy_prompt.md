# Prompt for a local AI (file access) — find trading strategies we haven't seen

> Copy everything below the line into the other AI.

---

You have file access on this Windows laptop. Your job: **read our trading data and research repo, then propose NEW trading strategies — especially in options (stock options and index options) — that we have not already tested or killed.** You may read files and run Python to mine the data. You may not place orders; everything is research/paper only.

## 1. Repo and data (all real, read them first)

Root: `C:\USA Trading`

Read these first to know what already exists: `docs/IDEAS.md`, `docs/dna/`, `strategies/*.md` (20 frozen specs), `backtests/*_report.md` (33 reports).

Market data (parquet, pandas-readable):

| file | contents |
|---|---|
| `data/lse/*_1m.parquet` | 10 years of 1-minute bars: SPY QQQ AAPL MSFT NVDA TSLA AMZN GOOGL META AMD AVGO MU (RTH-filterable; `time` column, tz-aware) |
| `data/lse/*_1m_3y.parquet` | 3 years of 1-minute bars for S&P 100 names (growing, ~26 done, +14/day) |
| `data/lse/*_5m.parquet` | 10y 5-minute bars for 5 names + SPX |
| `data/sp500_daily.parquet` | 4.4M rows, 503 symbols, 1962→2026 daily OHLCV |
| `data/sp100_daily.parquet` | 101 symbols daily |
| `data/underlying_daily_long.parquet` | 11 names daily 2015→2026 (+ SPY benchmark) |
| `data/spx_vix_daily.parquet`, `data/vix3m_daily.parquet` | SPX/VIX/VIX3M daily |
| `data/earnings_sp500.parquet` | 43,540 earnings rows (503 symbols: date/time, EPS est/actual, surprise%) |
| `data/earnings_dates.parquet`, `data/pead_events.parquet` | earnings for 10 names |
| `data/edgar/form4_transactions.parquet` | 63k insider transactions (10 names) |
| `data/edgar/sp100/form4_transactions.parquet` | 324,743 insider transactions (101 names, code P/M/C/S/F…) |
| `data/finra_shortvol.parquet` | 118k rows daily short-sale volume/ratio, 100 symbols, 2019→2026 |
| `data/spy_option_tape.parquet`, `data/spxw_0dte_tape.parquet`, `data/spxw_condor_tape.parquet` | small options tapes we collected (SPY/SPXW quotes — inspect columns before relying on them) |
| `data/lse/expiries_*.json`, `data/lse/vrp/`, `data/lse/earn/` | option expiry lists + collected option chains for 10 names |
| `data/mt5/` | XM MT5 broker feed: 8.8y 1-minute for US500/US100/US30/GER40/EURUSD/GOLD, D1 back to 2007 |
| `data/day_features_1m.parquet` | precomputed intraday features (gap, first30, VWAP dev, PDH/PDL, session returns) |

Python with pandas/yfinance: `C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe`

## 2. What already exists (do NOT rediscover these)

**Validated (paper-traded, do not re-propose):**
- LAST30 overnight dip-buy: if close(15:59)/close(15:29)−1 < 0 → buy the close, sell next open. n 13,393, +0.139%/trade, t 9.9, win 57%; deep arm (≤−0.5%) +0.333%. Replicates on 26 fresh S&P names (+0.076%, t 5.1).
- PEAD: earnings reaction > 0 → long at close(D), exit +10/+20 sessions, excess vs SPY. 10-name +1.10%/10d; S&P500-validated +0.123%/10d (t 2.4), +0.318%/20d (t 4.5); strong arm (reaction ≥2%) +0.223%.

**Quiet book (running):** SPX VRP short put-spread family (vrank<0.50, DTE≤45 entry, TP50%/stop3×/21DTE exit) — 3 arms measuring drawdown.

**Killed (with evidence — do not propose variants of these):** opening-range breakout (10y PF 0.88), ORB exit variants (TP1R/TRAIL, exploratory), fade-v2, SMC order-block retest (cost-corrected PF 0.93), GISM/Dhan replica (both variants, t −19/−64), Supertrend (PF 0.90), TTM squeeze, SPY weekend decay, SPY event-crush (placebo-failed), overnight drift (it's beta), cross-sectional momentum (t −0.3), insider Form-4 purchases (S&P100, 1,339 events, halves contradict), FINRA short-volume ratio (no edge over baseline), earnings-crush straddles (negative expectancy), SPXW condor (no fills), CLV, day-of-week, gap→intraday, first-30-min, VWAP deviation, PDH/PDL break, 1m autocorr, minute seasonality, plus MCX→US ports.

**Lesson from our false positives:** always compute the UNCONDITIONAL BASELINE before believing a t-stat (equal-weight-vs-SPY drift made a t=25 "signal" vanish). And a signal whose two extremes both look good has no signal.

## 3. Rules for anything you propose

1. **Freeze the spec first** (exact signal, entry, exit, size, cost) — no parameter tuning after seeing results; any change = a new arm.
2. **Date split is mandatory:** report H1 and H2 separately. A finding without a split is not a finding.
3. Promotion bar: **≥300 trades, green in both halves, |t| ≥ 2** after costs.
4. Cost model: stocks/ETFs 2bp round-trip; options ~$0.64/contract round-trip + slippage; state your assumption.
5. **No re-fitting** old grids (we already mined the VRP grid over 118 cycles — forward only from here).
6. Be explicit when data is missing. Free data limits: **no historical per-strike option OI/IV** (paid only), no tick/L2 order book, option tapes we hold are small. Do not invent columns that aren't in the files — inspect schemas first.
7. Prefer mechanisms with a story: *who is forced to trade here, and why does the mispricing persist?*

## 4. Deliverable

Write `docs/LOCAL_AI_PROPOSALS.md` containing **10–15 ranked strategy proposals**, each as:

```
### N. NAME (options | stocks | ETF | macro)
- Mechanism / why it should exist:
- Instrument & data required: <exact file(s), or "MISSING — need X">
- Signal (frozen): exact formula/threshold
- Entry / exit / holding period:
- Cost & sizing assumption:
- Expected edge & where the risk is:
- Novelty vs our killed list: why this is NOT one of the above
- Test plan: dataset, H1/H2 split, sample size you expect
```

Rank by (a) data we already have, (b) plausibility of a real mechanism, (c) complementarity to our two validated edges (both are long-equity — we especially want hedges, short-side, volatility, and time-series structures).

Then add a section **"Data mining findings"**: any anomalies you actually computed from the files (with baseline control and H1/H2), even if they don't yet form a strategy.

Do not propose anything you did not check against the repo. Do not pad the list — 10 strong ideas beat 30 generic ones.
