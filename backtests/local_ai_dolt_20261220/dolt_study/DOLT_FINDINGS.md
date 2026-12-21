# US options research | 20 December 2026

**No promotion.** Two ideas lack exit observations. Two lost money overall. The remaining one is positive only in the later period and highly concentrated. Keep the existing books unchanged. All figures below are retrospective paper estimates.

## Data and execution audit

Local sources: post-no-preference/options (Dolt revision cnm42qtp1mf6thfgbt5nedgb2upa2iad) and post-no-preference/stocks (pc3p58tjr677k7dt49p27i00dnkuot9i), via DoltHub. Attribution and source terms in repository docs/NEW_DATA_SOURCES.md. Derived research ledgers only, no full database included.

Extracted 2,922,552 rows from 1,304 weekday snapshot dates, Jan 6 2020 to Dec 18 2026, 10–45 calendar DTE. Found 519 crossed quotes and 315,124 nonpositive bids. The export returned Ten, SPY, DIA and 11 sector ETFs. QQQ, IWM, GLD, TLT, EEM, HYG and SLV were absent from this slice. An explicit latest-date lookup also missed those names. SPX and SPXW were not part of the test. No claim about the entire publisher inventory.

Use the original SPY calendar in underlying_daily_long. The raw stock database includes Feb 17 2020 and omits Aug 1 and Sep 19 2022 for SPY. Never compress the holding window to compensate. Reject split flags and suspicious jumps, use raw strikes and prices. Some option snapshots are missing or holiday dated. No depth, timestamp, synchronized NBBO or actual fills. Signal t precedes entry t+1. Screening on end-of-day available contracts introduces availability selection. The model assumes displayed prices plus specified friction. Separate indicative estimates from live tradability.

## Five hypotheses, two chronological periods

Figures are mean net USD per completed package, with equal weight per observation. H1 = 2020–22, H2 = 2023–Dec 18 2026. Each cell shows count / net USD. Baseline takes the same package unconditionally on eligible dates. Opposite uses the same direction at the other signal extreme. T values use daily clustered Newey–West estimates (10 sessions for fixed exits, 25 for expiry).

| Test | H1 baseline | H1 signal | H2 baseline | H2 signal | Pooled signal | Net t | Lift t |
|---|---:|---:|---:|---:|---:|---:|---:|
| Low IV / recent realized vol straddle |12 / −69.45|2 / −107.78|99 / −136.10|26 / +42.61|28 / +31.86|0.28|1.96|
| Call shoulder credit spread |0 / —|0 / —|36 / −29.22|0 / —|0 / —|—|—|
| Rich put skew, short stock vs SPY |2,544 / −8.75|784 / +1.77|6,775 / −33.44|621 / −53.04|1,405 / −22.45|−1.46|0.32|
| Breadth ETF protective put |1,282 / −61.60|305 / −97.57|1,772 / −81.81|331 / −129.80|636 / −114.34|−1.59|−0.85|
| Stock straddle after a lull |2,572 / −207.41|359 / −168.16|6,612 / +4.32|1,205 / +156.42|1,564 / +81.91|0.41|1.06|

| Opposite-tail net USD | H1 | H2 |
|---|---:|---:|
| Low IV arm, high ratio |−59.03|−180.65|
| Call spread, cheap shoulder |—|−86.61|
| Skew, small put premium |−23.33|−21.78|
| Breadth, ≤3 below average |−22.38|−87.01|
| Lull, high relative volatility |−1,112.80|−258.86|

### Where the results break

- Cheap volatility had 2,550 candidate signals, 943 qualifying entries and just 28 observable exits on 15 signal dates. Midpoint diagnostic +$96.04 versus +$31.86 after crossing. The spread arm yielded 270 candidates, 45 entries and zero exits. Rechecked by joining on date, ticker, expiry, strike and side. Only 28 and zero had both exit legs present. Unknown exits remain missing, so no inference on the entered population. Fixed-exit extraction covers DTE ≥10; a long holiday gap could push a contract out of that slice.
- Put skew produced 1,405 outcomes on 408 dates, 47.0% winners. Peak-to-trough realized loss $33,950 in cumulative overlapping dollar P&L. Eighteen candidates lacked an outcome. H2 was worse than both baseline and opposite. The stock leg uses $10k gross per pair, cash dividends and assumed borrow. This is a failure, not an instruction to reverse it.
- Breadth had 2,872 candidates with a target put, 650 passing quote filters and 636 usable expirations on 232 signal dates. Win 16.7%. It lost more than unconditional protection in both halves. Portfolio insurance utility remains untested.
- Lull had 1,783 candidates with both legs, 1,568 passing quotes and 1,564 usable expirations on 796 signal dates. Win 42.1%, median −$224.56. Excluding only the five largest gains as a concentration diagnostic changes the mean to −$20.42. AMD alone contributed about $139,650, more than the pooled net. Annual mean swings are heavily affected by pre-split prices. Dividing by 100× signal spot still gives −69.14 bp H1 vs +76.14 bp H2. Do not restrict to AMD after seeing outcomes.
- Realized cumulative drawdowns for breadth and lull are $117,387 and $398,531. These sum one package per signal across simultaneous vintages. They are neither single-contract risks nor funded-account drawdowns. No capital cap or pathwise collateral model. Expiry tests use intrinsic proxies, not broker exercise records. Missing expiries or abnormal price changes are excluded. No early exercise, delayed assignment, borrow locate or after-hours exercise modeling.
- No primary test passed both half signs and both pooled t thresholds. Further multiple-testing and portfolio gates cannot rescue these results. Do not retune threshold grids. The most useful next data check is a persistent contract-level history that includes delisted strikes, quote timestamps and sizes. No additional paid data or live actions are indicated by this run.

## Reproduction

Use the frozen specs FREEZE.md and EXPIRY_FREEZE.md in that order. export_data.py consolidates the two extraction paths used here. Put writable database copies in sibling dolt_work/options and dolt_work/stocks and start with no export CSVs. Only use copies, as Dolt may write a lock. Use the Hermes Python and run export_data.py, test.py, verify.py, expiry.py. The workspace already has the extracted inputs, so skip export_data.py when reusing those files. Raw quotes stay outside the ZIP. Results logs include counts, opposite arms and lifts. Blank net means unusable, never zero. In fixed-exit ledgers mid is a midpoint diagnostic after non-spread costs. In expiry ledgers ask is combined premium on the straddle and settle is the underlying expiration close. The exported expiry ledgers omit nonqualifying dates without listed legs before the quote filter.
