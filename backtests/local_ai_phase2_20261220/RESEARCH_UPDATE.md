# Options research decision | 20 December 2026

**Prioritize quote feasibility for #6. Retire #7 as specified. Neither is approved.** The stock shock predicts more movement, but most of the raw gap disappears when conditioning on yesterday's intraday volatility. An option seller can observe that volatility too. A 21 bp difference in realized volatility is not 21 bp of P&L.

## #6 | Next-day stock volatility

H1 2017–20 and H2 2021–Dec 16 2026. No minute coverage for the earlier requested years. ET 09:40–15:40. Each number below is mean realized volatility in bp, square root of the sum of squared five-minute log returns per stock-session. This measures the path, not the endpoint.

| Universe | H1 n | H1 bp | H2 n | H2 bp |
|---|---:|---:|---:|---:|
| All usable non-earnings |9,215|152.47|14,009|166.37|
| Same activity, any shock |1,209|202.03|1,466|206.68|
| Same activity, ≤1% shock |316|165.12|325|181.82|
| Same activity, ≥4% shock |244|290.92|378|264.97|
| Same stock/year/VIX bin, closest 20-day volatility |244|212.17|378|225.21|

The low tail also exceeds unconditional volatility. High volume alone selects active days. High shocks exceed the high-volume baseline by 88.90 and 58.29 bp. The first matched comparison is descriptive because matches can come later in the year. At the actual 30-minute hedge frequency, high vs unconditional is 272.77 vs 144.42 and 248.28 vs 161.10 bp. Including earnings gives 327/510 high events averaging 272.25/251.02 bp.

### Tougher check added after the main analysis

For each high shock seek a prior non-signal in the preceding 252 sessions, same stock and VIX band, closest RV on the day preceding the hypothetical trade. Only use matches within 10% of the signal-day RV for the strict comparison. Matches can repeat. Earlier controls cannot incorporate the trade day's outcome.

| Check | H1 n | H1 lift bp | H2 n | H2 lift bp | Pooled lift bp | Approx t |
|---|---:|---:|---:|---:|---:|---:|
| Full-year daily volatility match |244|78.76|378|39.75|55.05|9.26|
| Earlier intraday volatility match |236|38.68|377|24.18|29.76|4.55|
| Earlier, within 10% |202|21.29|335|21.34|21.32|3.89|

Strict match mean prior RV 270.10 vs 268.07 bp. Next RV 258.08 vs 236.76 bp. Both groups cool down. The signal group cools less. Five-lag Newey–West statistics cluster by event date but do not fully account for reuse of controls or selection of the follow-up check. Treat as exploratory. No options returns or significance for promotion.

### Count reconciliation and limits

Daily 2015 onward gives 1,019 high events without a price floor and 894 with Hermes's extra $10 filter. Neither number excluded earnings. For the frozen no-floor rule, 839 fall on eligible split-safe execution dates in the minute period. Earnings remove 215 and incomplete paths remove two more (AVGO, MSFT). Remaining 622 observations span 510 dates, up to seven names together. Historical release timestamps are a proxy for what was known, not an archived schedule. Price and volume are from underlying_daily_long. Current Ten is a selected universe.

| Stock | H1 n | H2 n | Pooled lift vs own unconditional bp |
|---|---:|---:|---:|
|AMD|61|81|58.0|
|TSLA|74|59|108.0|
|MU|31|71|70.6|
|NVDA|43|48|78.3|
|AVGO|9|39|110.5|
|META|14|33|67.9|
|AMZN|5|15|122.6|
|GOOGL|1|17|33.2|
|AAPL|4|10|112.3|
|MSFT|2|5|62.0|

Four names supply 468/622 observations. No ticker selection based on these results.

### Model stress test only

The constant-IV diagnostic in freeze.md yielded bracketed annual IV crossings for 223/244 and 377/378 events. Median crossings 44.4% and 68.2%, vs 26.8% and 59.5% on full-year matched controls. Median modeled stock hedge costs $0.23/$0.94 per package evaluated at the estimated crossing or terminal search point. These figures depend heavily on split-adjusted price scale, fixed per-contract costs, fractional theoretical strikes and flat IV. Rounded hedge steps can cause discontinuities. Missing crossings are excluded from IV medians. They are not historical IV estimates, entry thresholds or executable returns. Reconstruct unadjusted spot and actual deliverables before using dollars.

## #7 | Long QQQ, short SPY

09:35–15:55 ET open prints, $5,000 each, 2 bp round trip on $10,000. H1 2017–21 and H2 2022–Dec 16 2026. Signal uses prior close. Two unavailable paired sessions (9 and 16 March 2020) excluded, no fill substitution.

| Metric | H1 | H2 | Pooled |
|---|---:|---:|---:|
| Signal trades |261|296|557|
| Unconditional bp |−1.58|−1.73|−1.66|
| SPY down bp |−0.11|−0.56|−0.34|
| Opposite participation bp |−2.54|−0.22|−1.39|
| Signal net bp |+0.66|−0.70|−0.064|
| Net t |0.47|−0.57|−0.07|
| Lift vs unconditional bp |2.24|1.03|1.59|
| Lift t |1.75|0.95|1.91|
| Lift vs down bp |0.77|−0.15|0.28|
| Mean prior 60-session beta |0.125|0.154|0.141|
| Max drawdown USD |332|479|510|

Pooled win rate 50.6%. Gross edge 1.94 bp fails to cover 2 bp. H2 loses and incremental lift vs SPY-down days is weak (pooled t 0.45). Positive beta limits hedge value. Stop here without retuning. Annual breakdown in log.txt. Neither study reached the stage requiring portfolio overlap and multiple-testing promotion checks.

## Hermes implementation brief

1. Preserve this run. Reproduce study.py with the Hermes interpreter from a separate writable directory. It reads C:\USA Trading\data and writes ledgers alongside the script. Capture stdout separately. Dates in ledgers are execution dates. Use freeze.md and original proposal for definitions.
2. Before relying on existing #2/#3 jobs, verify same-day expiry, live reference, clock window and exit IDs per prior collector audit. Do not treat these index jobs as #6 coverage.
3. For #6 validate provider feasibility for Ten, including non-signal controls. Require eligible 7–14 calendar DTE listed ATM stock straddles, timestamped underlying and synchronized option NBBO, sizes, spread, entry, each 30-minute hedge checkpoint and exit. Archive announcement schedule as known and unadjusted spot. Flag missing inputs. Preserve separate fixture and real storage. No substitutions, purchases, new schedules, orders or strategy changes.
4. Measure option repricing, hedge cash flow and fees separately against identical control trades. Keep 2027–29 / 2030–32 scored dates and original gates. Until fresh price evidence exists, label #6 a volatility predictor only.
