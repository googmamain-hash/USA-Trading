# US trading research | 20 December 2026

**Start with #1 on existing bars and collect quotes for #2 and #3 together.** The strongest evidence concerns move size. The direction tests lost money. The next question is whether the market charges too little for that movement. No proposal has passed. Ranks weigh usable history, identifiable trading pressure and diversification, in that order within comparable groups. All mechanisms below are hypotheses.

Reviewed docs/IDEAS.md, 11 DNA notes, 20 specs and 33 backtest Markdown files (29 *_report.md plus four other studies). Current paper-book instructions supersede stale ORB status in IDEAS. Leave the 118 SPX VRP cycles untouched. No orders, no broker connection.

## Shared frozen conventions

- Paths relative to C:\USA Trading. **D** = data/underlying_daily_long.parquet, **V** = data/spx_vix_daily.parquet joined by date to data/vix3m_daily.parquet. **L** = data/lse/{ticker}_1m.parquet. Ten = AAPL AMD AMZN AVGO GOOGL META MSFT MU NVDA TSLA. All times New York except broker daily bars. Use only completed bars, prior close signals unless specified. Session offsets use exchange sessions. Skip shortened sessions for timed trades. Never forward-fill missing prices.
- **A** = 2015–20 / 2021–Dec 16 2026. **B** = 2021–23 / 2024–Dec 16 2026. **F** = prospective 2027–29 / 2030–32. Drop trades crossing splits. Estimates below are planning assumptions or signal counts, never inferred fills. New specs are frozen here before strategy P&L. Screens described at the end preceded design of the options arms, so their history is exploratory. Any change is a new arm.
- **Cash** = $10,000 gross per portfolio, equal dollars within each side, 2 bp round trip on gross plus 3% annualized ACT/365 on overnight shorts and actual dividends owed. Require point-in-time borrow availability and corporate action checks for confirmation. Daily price-only files support preliminary tests. **O** = one 100-multiplier package per signal, $0.64 round trip per contract plus half quoted spread each way (buy ask, sell bid) and $0.01/share extra each way per contract. Positive uncrossed quotes, size covering legs, age ≤2 seconds, first synchronous snapshot within 30 seconds of scheduled time. Nearest listed strike, ties lower, distinct strikes mandatory. ATM references contemporaneous underlying midpoint. Debit only, reject debit ≥ finite payoff cap. No early exits. Log failed entries, reserve full debit loss for unpriced exits pending audit. Require split-correct deliverables and flag any assignment. **Q** = MISSING synchronized historical NBBO, sizes and underlying snapshots, collect forward. No inferred OI, IV or fills from trades.
- **Gate for each arm** — first compute the same package every eligible date without the filter, same costs. Compare both signal tails and report fill rates. For event-only arms use the stated placebo as well. Report H1/H2 counts, net mean, baseline, lift, drawdown and pooled t. Aggregate simultaneous trades by date, use Newey–West with max(5, holding sessions) lags on daily net dollars and on paired lift (ratio-of-sums influence series for conditional means). Require ≥300 completed packages, positive net and lift in each half and pooled t ≥2 on both. Count one basket as one trade. Report concentration by year, Holm-adjusted significance across ten arms, and P&L on worst decile days of the combined long books before promotion. No credit for insurance value alone.

## 1. Reversal of stock-specific volume shocks (stocks)

- **Mechanism** — A large seller or buyer finishes a multi-session inventory transfer. Liquidity suppliers unwind once demand clears.
- **Instrument & data** — data/sp500_daily.parquet and D for SPY. MISSING historical membership, delistings and borrow for confirmation.
- **Signal** — Each close compute stock five-session return minus SPY five-session return. Require close ≥$10, previous 20-session median dollar volume ≥$50m and today’s volume ≥2× previous 20-day median. Long all residuals ≤−5%, short all ≥5%. Require both sides.
- **Entry / exit** — Next open to following open, one session.
- **Cost & size** — Cash, 50% per side.
- **Edge & risk** — Expect temporary concessions to reverse. Fundamental news, buyouts and survivor bias can dominate.
- **Novelty** — Fixed inventory shocks with an activity requirement, no winner ranking, last-half-hour trigger or overnight-only exposure.
- **Test** — A, roughly 300–1,200 paired days assuming 10–40% coverage. Baseline same residual rule without volume gate. Also report <1× volume and same-day equal-weight eligible stock return.

## 2. Correlation shock convexity (options)

- **Mechanism** — Common portfolio deleveraging can persist through another session as risk limits reset. Index gamma may lag common selling.
- **Instrument & data** — D, L for SPY, data/spxw_0dte_tape.parquet and data/spxw_condor_tape.parquet for coverage only. Q for SPX and SPXW.
- **Signal** — Mean of 45 Pearson correlations across Ten daily simple close returns over trailing 20 sessions ≥0.60. Opposite ≤0.20.
- **Entry / exit** — Next session 09:40 buy same-day SPXW ATM call and put, sell both 15:50.
- **Cost & size** — O, two contracts. Maximum premium at risk plus costs.
- **Edge & risk** — Need movement beyond priced decay. High correlation may simply identify expensive volatility.
- **Novelty** — Long intraday index convexity conditioned on joint movement, no credit wings or scheduled event.
- **Test** — A proxy 625 dates. F about 315 before quote failures at historical incidence. Compare also within prior VIX bands <15, 15–25, >25. Do not pool overlapping tapes.

## 3. Inverted-curve downside acceleration (options)

- **Mechanism** — A front-end stress premium can precede further forced deleveraging. Target the left tail specifically.
- **Instrument & data** — V, D, data/spy_option_tape.parquet for schema only. Q for SPY options.
- **Signal** — Prior VIX/VIX3M ≥1.00, opposite ≤0.85.
- **Entry / exit** — 09:40 next session buy same-day SPY put at 99.5% of spot, sell put at 98%, close 15:50.
- **Cost & size** — O, one debit vertical.
- **Edge & risk** — Capped loss on rebounds, capped gain in crashes. Larger absolute returns supply no proof of cheap downside.
- **Novelty** — Purchases same-day downside during stress. No short-premium cycle, volatility rank or VRP grid.
- **Test** — A 230 proxy days, F ~115 at observed incidence. Underpowered. Compare against buying the same protection daily and equal-distance call vertical as direction placebo.

## 4. Pre-announcement insurance demand (options)

- **Mechanism** — Stock hedgers may concentrate purchases immediately before results when less non-event time remains in the premium.
- **Instrument & data** — data/lse/earn/manifest.json and data/lse/earn/{symbol}_{date}_{expiry}.parquet, L, data/earnings_sp500.parquet. MISSING Q and as-known announcement schedules.
- **Signal** — Ten, confirmed after-close release E, manifest expiry 1–3 calendar days after E. Forward choose earliest such expiry. Require schedule known by E−1 at 15:30.
- **Entry / exit** — Buy ATM call and put E−1 at 15:40, sell unchanged strikes E 15:40 before results.
- **Cost & size** — O per name, two contracts.
- **Edge & risk** — Insurance demand must outweigh decay and four crossings. Rescheduling introduces unexpected gap risk.
- **Novelty** — Exit before any release. Neither crush nor post-release drift.
- **Test** — B 65/115 candidate files, actual synchronized coverage unknown. F ≤240 quarterly opportunities for Ten. Compare matched weekday and DTE 28 calendar days earlier without a release, skip unavailable matches.

## 5. Gold versus equity risk rotation (macro)

- **Mechanism** — Slow allocation mandates may shift capital into gold while equity trend followers cut risk.
- **Instrument & data** — data/mt5/GOLD_i_d1.parquet and data/mt5/US500Cash_d1.parquet. MISSING historical executable spreads and financing.
- **Signal** — On common broker dates require gold above its trailing 100-close mean and US500 below its own. Opposite reverses both inequalities.
- **Entry / exit** — Next aligned broker open to that day’s close. Skip mismatched session boundaries after checking broker hours.
- **Cost & size** — Long $5,000 gold, short $5,000 US500 equivalent, 6 and 3 bp round trip respectively, simulated fractional notionals, no rollover.
- **Edge & risk** — Defensive flows may persist. Dollar liquidity shocks can sink both legs.
- **Novelty** — Two absolute slow trends across asset classes, independent of intraday stop-and-reverse systems.
- **Test** — 2012–18 / 2019–Dec 16 2026 after warm-up. ~360–720 days at 10–20% incidence. Compare unconditional spread and each leg separately.

## 6. Post-shock stock gamma with a stock hedge (options)

- **Mechanism** — Analysts and institutions adjust at different speeds after company-specific news. Repeated repricing can exceed the premium left after the first shock.
- **Instrument & data** — D, L, data/earnings_sp500.parquet, Q for Ten. MISSING timestamped event history for exclusion.
- **Signal** — Require |r_stock − r_SPY| ≥4%, volume ≥1.5× preceding 20-session median. Exclude announcements since previous close or scheduled before exit. Low tail ≤1% with identical activity filter.
- **Entry / exit** — Next day 09:40 buy ATM straddle earliest 7–14 calendar DTE. At entry and each 30 minutes through 15:10 set shares to round(−100 × sum of model deltas). Use Black–Scholes zero carry, calendar ACT/365 to 16:00 expiry and each leg’s midpoint-implied volatility. Skip failed initial inversion, retain last hedge on later failure. Flatten 15:40.
- **Cost & size** — O plus 1 bp each dollar of stock turnover. One straddle per qualifying stock.
- **Edge & risk** — Rebalancing gains must beat theta, volatility declines and hedge costs. Discrete hedging leaves jump exposure.
- **Novelty** — Non-earnings stock volatility with explicit hedge cash flows. No direction forecast.
- **Test** — A signal census then F ~150–450 if 1–3% of 15,000 stock days qualify. Compare unconditional hedged packages and unhedged attribution separately.

## 7. Broad liquidation versus single-name recovery (ETF)

- **Mechanism** — Portfolio redemptions sell constituents together. Once selling ends, the more heavily affected growth basket may recover relative to the market.
- **Instrument & data** — D and L for QQQ and SPY.
- **Signal** — SPY down close to close and ≤2 of Ten up that day. Opposite ≥5 up with SPY down.
- **Entry / exit** — Next 09:35 bar open long QQQ, short SPY, flatten 15:55 bar open.
- **Cost & size** — Cash equally split, intraday only.
- **Edge & risk** — Relative rebound, with residual technology beta. Ten is a selected growth cohort, not market breadth.
- **Novelty** — Cross-instrument response to participation, no closing-window or opening-range rule.
- **Test** — 2017–21 / 2022–Dec 16 2026 on common L sessions. ~550 before exclusions extrapolating 659/2,984. Use unconditional pair, SPY-down pair and high-participation opposite. Report rolling 60-day beta exposure.

## 8. Stock wing demand after a rally (options)

- **Mechanism** — Speculative call buyers may pay more for remote upside than for moderate upside. A butterfly sells the crowded strikes with bounded exposure.
- **Instrument & data** — D and Q for Ten. MISSING full synchronized call ladders.
- **Signal** — Five-session stock return ≥8% and SPY return <2%. Opposite stock ≤−8% with same SPY filter.
- **Entry / exit** — Next 10:00 earliest 14–21 DTE. Center K nearest 105% of spot. Choose positive width nearest 2.5% of spot with both symmetric wings listed, ties smaller. Buy one call each wing, sell two K calls. Exit fifth session counting entry at 15:30.
- **Cost & size** — O, four contracts. One active package per ticker, skip intervening signals.
- **Edge & risk** — Needs price near center or curvature to normalize. A continued melt-up can lose the debit. Early assignment needs monitoring.
- **Novelty** — Tests strike curvature, no relative winner portfolio. Require a direct richness check.
- **Test** — F ~150–450 packages assuming 1–3% effective entry rate. Compare daily eligible flies with identical lockout and report center midpoint IV minus mean wing IV using #6 convention. Reject demand story if curvature is no higher than baseline.

## 9. Index versus component variance (options)

- **Mechanism** — Diversified funds can bid index protection above the cost of holding individual stock volatility. Reversal of a correlation spike could reward owning component convexity.
- **Instrument & data** — D, V, Q for SPY and Ten. MISSING synchronized multi-name quotes. Ten is a proxy basket.
- **Signal** — #2 correlation crosses from ≥0.60 yesterday to <0.60 today while VIX ≥20. Opposite upward crossing under same VIX condition.
- **Entry / exit** — Next 10:00 common earliest 21–35 DTE. Buy one ATM straddle per stock. Sell SPY ATM straddles hedged with long 95% puts and 105% calls. Quantity nearest integer to total stock straddle entry vega divided by absolute net SPY package vega (#6 model), skip zero, failed inversion or nonpositive short-vega magnitude. Close all 15:30 same day.
- **Cost & size** — O per contract. Skip if stock debits plus index maximum loss exceed $25,000. Index package requires credit, exception to debit convention.
- **Edge & risk** — Relative repricing, vulnerable to synchronized crashes, directional leakage and 11 chains of friction.
- **Novelty** — Matched volatility exposures with stock legs. No standalone index credit or time-decay thesis.
- **Test** — A common-screen crossings 15/12 before execution filters, F planning 6–30 baskets at 1–5/year. Compare unconditional package and component-only leg. Mechanism study only, structurally below gate.

## 10. Forward volatility after a front-end scare (options)

- **Mechanism** — Buyers needing immediate disaster insurance can steepen near-term put pricing relative to deferred protection.
- **Instrument & data** — V, data/spy_option_tape.parquet for coverage, Q for SPY term pairs. MISSING ex-dividend and assignment records.
- **Signal** — VIX/VIX3M rises by ≥0.05 in one session and ends ≥0.95. Opposite change ≤−0.05 at same ending floor.
- **Entry / exit** — Next 10:00 sell earliest 7–10 DTE put, buy earliest 28–35 DTE put at same common strike nearest 97% spot. Exit both 15:30 that day.
- **Cost & size** — O, one debit calendar. Reserve cash for assignment equal to 100 × strike.
- **Edge & risk** — Front premium may normalize faster. Short front gamma can overwhelm relative decay during a selloff.
- **Novelty** — Same-strike maturity spread triggered by curve change, no weekend hold, event calendar or short vertical.
- **Test** — A common-screen signals 54/37 before execution filters, F ~46 at historical incidence. Compare unconditional calendar and report returns of both maturities. No promotion on small samples.

## Data mining findings

Daily screens were fixed before calculation. Use A, complete trailing 20 return observations for Ten, both V series, next SPY session in same half. Close signals use simple returns. Next move in bp = 10,000 × (SPY close / open − 1) next session. Absolute moves are gross magnitudes. Short net = minus signed move less 2 bp. Each cell shows **count / mean absolute bp / mean net short bp**. Final t is ordinary pooled trade t for the net short, descriptive only.

| Prior state | H1 | H2 | Pooled short t |
|---|---:|---:|---:|
| All eligible |1490 / 51.58 / −3.69|1494 / 60.65 / −3.95|−2.49|
| VIX/VIX3M ≥1 |154 / 123.65 / −7.96|76 / 133.39 / −18.74|−0.98|
| Ratio ≤0.85 |595 / 30.91 / −3.10|435 / 39.53 / −0.74|−1.40|
| SPY down |670 / 59.35 / −6.22|687 / 68.34 / −3.70|−1.82|
| Down and ≤2 up |308 / 70.02 / −4.72|351 / 74.15 / −4.54|−1.10|
| Down and ≥5 up |176 / 57.96 / −2.28|168 / 61.60 / −6.79|−0.92|
| Mean correlation ≥0.60 |259 / 80.71 / −4.60|366 / 88.03 / −5.33|−1.03|
| Mean correlation ≤0.20 |96 / 37.91 / −5.19|123 / 44.93 / +3.57|+0.61|

**Curve inversion** more than doubled mean absolute movement in each half. Follow-up check of |move| ≥100 bp gave 45.5% / 51.3% versus 13.0% / 17.4% unconditional and 2.9% / 6.2% steep. Median absolute move was 85.3 / 104.4 bp versus 32.7 / 43.9. Only 230 observations. Short losses worsened.

**Common movement** gave 625 high-correlation signals. Median absolute move 53.0 / 72.2 bp versus low-correlation 28.1 / 35.0. High-state ≥100 bp frequency was 27.8% / 33.1%. Test incremental information versus VIX before spending on #2. Overlapping lookbacks cluster stress dates.

**Participation** added only 10.67 / 5.81 bp absolute movement over the SPY-down baseline. The short lost money in both halves. The QQQ spread in #7 remains untested.

**Coverage audit** — SPY option tape 45,602 rows on 54 dates, SPXW 0DTE 17,928 on 20, wider tape 23,652 on 45. These are OHLC bars with strike, type, expiry and contract ID. No NBBO. The two SPXW date ranges overlap. Earnings manifest has 180 usable-status files of 185, including 52/76/52 at 1/2/3 DTE. Sample stock file carries symbol, pair_id, time, OHLC, volume, trades and date. Check OCC strike encoding against contemporaneous unadjusted spot before joins. Expiry lists alone cannot price a trade.

## Reproduction | daily table

Run from the repository root in the supplied Python environment. Output after count gives absolute mean, signed mean, net short mean and descriptive t.

```python
import pandas as p,numpy as n
def read(f):return p.read_parquet('data/'+f+'.parquet')
d=read('underlying_daily_long');c=d.pivot(index='date',columns='symbol',values='close').sort_index()
o=d.query("symbol=='SPY'").set_index('date').open
r=c.pct_change(fill_method=None);x=r.drop(columns='SPY')
a=x.rolling(20).corr().groupby(level=0).sum().sum(axis=1).sub(10)/90
v=read('spx_vix_daily').merge(read('vix3m_daily')).set_index('date');q=(v.vix/v.vix3m).reindex(c.index)
b=(x>0).sum(axis=1);u=r.SPY<0
y=((c.SPY/o-1)*10000).shift(-1)
ok=x.rolling(20).count().min(axis=1).eq(20)&q.notna()&y.notna()
h=c.index<'2021'
for z in [h,~h,n.ones(len(h),bool)]:
 for name,k in zip(['all','inverted','steep','down','narrow','broad','highCorr','lowCorr'],[ok,q>=1,q<=.85,u,u&(b<=2),u&(b>=5),a>=.60,a<=.20]):
  w=y[ok&z&k&(h==p.Series(h).shift(-1).to_numpy())]
  print(name,len(w),*(round(j,2) for j in [w.abs().mean(),w.mean(),-w.mean()-2,(-w.mean()-2)*len(w)**.5/w.std()]))
 print()
for z in [h,~h]:
 for k in [(a.shift()>=.60)&(a<.60)&(v.vix.reindex(c.index)>=20),(q.diff()>=.05)&(q>=.95)]:
  print(int((ok&z&k).sum()))
 for k in [ok,q>=1,q<=.85,a>=.6,a<=.2]:
  w=y[ok&z&k&(h==p.Series(h).shift(-1).to_numpy())]
  print(w.abs().median(),(w.abs()>=100).mean()*100)
```
