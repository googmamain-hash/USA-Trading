# US research | Batch 5 | 20 Dec 2026

## Decision

Retire the earnings disagreement basket. It failed after costs and the favorable first-half effect reversed. Do not flip the signs or change the existing PEAD book. The separate options data pilot is pending a network-enabled download. The shadow calculator is offline and has no forward results.

## Earnings disagreement

Compare same-day reporters. At the next open buy companies that beat EPS expectations but fell, and short those that missed but rose. Split gross equally between sides and exit at that close. This tests whether positioning pressure reverses once investors digest earnings. Guidance and information outside EPS could account for the observed moves. See FREEZE.md for original rules.

| Period | Days | Net bp | Net t | Reaction-only reversal bp | Lift t | Beat vs miss bp | Lift t |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2015–20 | 316 | 5.21 | 0.78 | 3.01 | 0.53 | −4.04 | 1.85 |
| 2021–16 Dec 2026 | 327 | −10.45 | −1.58 | −4.81 | −1.25 | −10.69 | 0.05 |
| All | 643 | −2.76 | −0.58 | −0.97 | −0.58 | −7.42 | 1.30 |

Controls use the same dates. Across all their own eligible dates the two controls averaged −3.32 and −6.67 bp. On 515 dates with the opposite alignment, the proposed basket averaged −0.64 bp vs +3.08 for the aligned reversal control (lift t −0.65). H1 comparison +8.58 vs +5.17, H2 −9.61 vs +1.05. See baseline.csv. Signal costs are 2 bp on gross plus 0.417 bp modeled short borrow. Pooled gross before those costs was about −0.34 bp. Net returns were positive on 48.2% of baskets.

Equal-dollar allocation left SPY beta of 0.233 in H1 and approximately zero in H2, 0.088 pooled. One side contained just one issuer on 340 of 643 days. Worst basket −8.95%, average worst 5% −2.75%, maximum compounded closing drawdown −43.23% assuming full capital per active day. Correlation with the existing reconstructed book was −0.087 on 538 overlapping active dates. Low correlation did not offset the losses. No inference of guaranteed fills or short availability.

Sources: C:/USA Trading/data/earnings_sp500.parquet, sp500_daily.parquet and underlying_daily_long.parquet. Removed exact duplicate releases and 12 remaining ambiguous symbol/date rows. No qualifying dates lost to missing next-session marks. Prior-day availability, revisions, announcement times, membership bias and actual opening auction prices need independent records. Run python events.py on saved event inputs and python verify.py to check timestamps and basket returns. Add --build to events.py to rebuild from the local parquet files. The synthetic pilot unit tests do not write quotes to the dataset.

## SPY continuity and shadow risk

Read HERMES_SPY_PILOT.md for the single-year data check. Local DNS blocked retrieval of the mirror. No quotes from the mirror were scored. No intraday conclusions drawn. prepare.py rebuilds the target files from the neighboring US_Calendar and dolt_work folders. pilot.py is independent of those folders after preparation.

Run python shadow.py --test to reproduce the earlier three weight paths on 2,491 historical returns, including final liquidation. For a separate prospective comparison, paper_input.csv accepts consecutive completed US sessions after the freeze, one date per row, decimal return of the unscaled LAST30 plus PEAD paper portfolio net of underlying costs, source equal to paper and a non-secret local record reference. Verify the exchange calendar and reconcile equity before importing. The calculator does not authenticate records or detect omitted exchange sessions. Never mix a different allocation or backtest marks into this series. Run python shadow.py manually. First scoring row is session 22. Dynamic sizing uses the original two-session delay, 20-session volatility, 12% target and 100% cap, alongside 75% and 100% controls. One bp per one-way change including opening, no terminal charge while ongoing. No live connection, paper orders or schedules. Current input is header-only.
