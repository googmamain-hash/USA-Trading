# Phase 3 | 20 December 2026

**Decision: keep #6 exploratory. Do not pay for a broad download or start new schedules on this evidence.** The five-minute signal weakened when sampled at the actual 30-minute hedge cadence. Both tests use the same 537 strict pairs. A delta-hedged option also depends on gamma, theta, repricing, skew, hedge cost and execution. Neither path statistic is option P&L.

## Primary matched test

H1 executions 2017–20, H2 2021–Dec 16 2026. Underlying opens 09:40 ET through 15:40 every 30 minutes. RV = square root of summed squared log returns in bp. Compare all non-earnings days first, then low-shock days with the same activity threshold. High means absolute daily return difference vs SPY ≥4% and volume ≥1.5× prior 20-day median. Matched subset requires same stock, same VIX band and prior five-minute RV within 10% using the closest earlier non-signal in 252 sessions. Controls can precede the H2 boundary. Matched comparisons hold the prior study's controls fixed.

| Measure | H1 | H2 | All |
|---|---:|---:|---:|
| Unconditional RV |144.42|161.10|154.49|
| Low shock RV |156.19|176.36|166.42|
| High shock RV before matching |272.77|248.28|257.89|
| Matched pairs |202|335|537|
| Matched events |249.15|238.23|242.34|
| Matched controls |233.88|226.54|229.30|
| Mean paired RV lift bp |15.28|11.69|13.04|
| RV lift t |1.37|1.30|1.86|
| Variance lift bp² |7,125|4,260|5,338|
| Variance lift t |0.84|0.57|0.95|
| Fraction beating control |55.4%|56.7%|56.2%|

Five biggest positive paired variance differences account for 90.8% of the pooled net difference. 495 unique controls. The date-clustered five-lag Newey–West t statistics do not fully capture reuse. Earlier five-minute lift was 21.32 bp (t 3.89). No alternative hedge interval selected. The raw high-vs-all gap substantially overstates incremental movement.

## Earnings clarification and correction

E means execution day. My prior report understated initial signal count by one. 840 eligible, 3 incomplete (one also an earnings event), 837 complete. Original code excludes announcements from E−2 close through E 15:40, removing 215 complete events and leaving 622. Starting at E−1 close instead leaves 827. These are separate definitions. The earlier start filters announcements that could have caused the shock. Keep both labeled until the prospective specification is clarified.

| Later-start sensitivity | H1 | H2 | Pooled |
|---|---:|---:|---:|
| All / low / high RV |145.15 / 155.67 / 260.40|161.74 / 177.53 / 236.90|155.16 / 166.84 / 246.08|
| Pairs |271|446|717|
| RV lift / t |18.95 / 2.05|7.74 / 1.05|11.98 / 2.08|
| Variance lift t |1.51|0.49|1.26|

Do not select the window on the basis of its t. Neither result meets a net option profitability gate. No trade or promotion.

## Coverage

The local expiry lists provide both dates in 512 pairs (189/323). All 25 gaps involve META. Check historical ticker mapping and contract identity before use. The earnings directory has only eight matching stock-date-expiry combinations with any bars, none with a common strike at both endpoints. Expiry lists establish candidate dates only. This session could not resolve the export hostname. No remote prices were obtained. The 38 pilot inputs are still missing.

## Hermes handoff — offline QA first

1. Copy this folder to a new research directory under C:\USA Trading\backtests. Leave running jobs unchanged. Run phase3.py and coverage.py with Hermes Python. The scripts read the Phase 2 run and local data. Reconcile any changed expiry inventories. Never change pilot rows based on outcomes.
2. Use only existing authorized free read-only downloads within available quota for pilot.csv. For each of 19 pairs fetch event and control days separately. Confirm supported format and that minute timestamps label starts. Get unadjusted stock minute bars and historically listed standard 100-share contracts at entry for the specified expiry. For historical META verify issuer and ticker. If the as-of listing is unavailable log it as missing. Do not infer strikes from contracts that happened to print.
3. Under raw/TICKER_YYYY-MM-DD_YYYY-MM-DD (execution then expiry, exact stem in pilot_status.csv) save spot.parquet with timezone-aware time and open, contracts.csv with symbol,expiry,strike,side (C/P),multiplier,standard,listed_at_entry (last two 1/0), bars.parquet with time,symbol,open,volume. Preserve provenance separately. Use the listed strike nearest 09:40 unadjusted spot open, ties lower, both legs same strike. Download those contracts only. Never invent dates, flags, prices or quotes.
4. Run pilot_check.py after inputs arrive. It checks shared bar minutes at all 13 checkpoints. It does not verify provider provenance, synchronized trades or spreads. No fill assumptions. Report all 38 statuses and complete pairs by half, partial bars, timestamp semantics, and any quota issues to docs/LOCAL_AI_PHASE3_QA.md. No expansion until coverage is reviewed. If a required input is unavailable document the exact missing field and continue independent checks. No subscriptions, schedules, orders, alerts or credentials in logs.
5. Only after feasibility is established, freeze a separately labeled candle proxy with explicit spread sensitivity, matched costs and missing-leg handling. Preserve the original executable-quote gates. Pilot is pipeline testing only.
