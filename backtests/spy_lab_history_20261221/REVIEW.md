# SPY options research | 21 December 2026

**No promotion.** Hermes recovered the contract history needed to study SPY EOD calendars. Full quote coverage did not translate to a profitable double calendar after estimated execution costs.

## Source audit

The local SPY 2024 Parquet supplied by Hermes contains 2,292,800 rows. Reproduced every pilot count. All four exact contracts were present at both marks for all 89 earlier Dolt targets and 247 fresh windows. With two-sided positive quotes and spreads no greater than 20% of midpoint, 84 and 227 respectively passed entry checks and 63 and 135 passed at both ends. We used the fresh set only for performance. Raw file has 253 dates. 2024-01-15 was outside the 252-session reference calendar and excluded. No per-quote timestamps or evidence of simultaneous fills. Sizes are unverified. Source credit: Philipp D. Dubach, 2025, MIT per Hermes, preservation mirror https://github.com/anahatsingh-ui/options-dataset-hist . See C:/USA Trading/docs/SPY_2024_OPTIONS_PILOT.md. No raw database included in archive.

## Double calendar

One put calendar near 97% of prior close and one call calendar near 103%. Sell nearer expiration, buy deferred, same strike within each side. Hold five sessions. Require valid entry and a positive debit. Use executable side of every displayed exit even if wide. For eight scored packages a short call had a zero exit bid but a positive ask and available ask size. A short is bought back at ask. No missing liquidation bid on the long contracts. No assumed zero fills. No unresolved exits. Five entries crossed the half-year split and were excluded. See FREEZE.md.

| 2024 | Entries | Midpoint gross | Spread cost | Extra costs | Net average | Net t | Wins |
|---|---:|---:|---:|---:|---:|---:|---:|
| Jan–Jun | 112 | $15.81 | $7.77 | $10.56 | −$2.52 | −0.39 | 51.8% |
| Jul–Dec | 110 | $13.69 | $15.35 | $10.56 | −$12.22 | −1.08 | 46.4% |
| Pooled | 222 | $14.76 | $11.52 | $10.56 | −$7.33 | −1.13 | 49.1% |

Means in USD per four-contract package. Extra costs = $8 modeled slippage ($0.01 × 100 × eight transactions) + $2.56 round-trip fees. Figures rounded independently. Sum −$1,626.32 across overlapping trades, not an account return. The worst entry was 8 August, −$318.56 at the 15 August exit. Call and put calendar returns had correlation −0.775. Call mean +$7.73, put mean −$15.05. Both lost on 25 dates. Each leg's separate performance is descriptive only.

**Look-ahead diagnostic.** Restricting to the 135 tight exits shows +$4.36 per package (H1 +$8.01, H2 −$0.34). The other 87 averaged −$25.46. The future spread is unknown at entry. Excluding those exits would turn an estimated loss into an apparent profit.

## Frozen prior-premium test

Prior front premiums divided by back premiums at least 0.50 triggered 3 times in H1 and 6 in H2. The test had 31 observable dates per half. Only nine signals qualify. Of 315 missing prior-session front contract rows with a known prior date, 314 had no row for that expiration anywhere in the prior snapshot. No assumption about when contracts were actually listed.

| Split | Signal average | All entries | Observable baseline | Lift vs observable | Opposite <=1/3 |
|---|---:|---:|---:|---:|---:|
| H1 | +$5.77 | −$2.52 | −$7.01 | +$12.78 | −$15.06 |
| H2 | −$44.23 | −$12.22 | −$12.21 | −$32.02 | −$22.36 |
| All | −$27.56 | −$7.33 | −$9.61 | −$17.95 | −$18.71 |

Pooled signal t −1.23, lift t −0.95 vs all, −0.90 vs observable. Opposite count 10 per half. Small sample, overlapping holds and no independent replication. No change to thresholds. Neither arm meets the research gate. Assignment around dividends, quote synchronization, actual package execution and broker margin remain unmodeled. No intraday inference.

## Reproduction
Run python study.py and python verify.py from this folder with pandas and NumPy. Rebuild with python study.py --build and verify the source with python verify.py --raw using pyarrow and the original local file in C:/USA Trading/backtests/spy_2024_pilot_20261220. All 988 entry and 988 exit quotes matched by contract ID and date. Look at results.csv, conditional.csv, ledger.csv and verified.txt. The priced column in ledger.csv is the strict two-sided pilot flag; in results.csv the priced count uses required liquidation sides. The selection and trade models remain distinct.
