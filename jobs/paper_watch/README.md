# US Watch V13 | 21 December 2026

Install once using Install_and_Start.cmd from the extracted V13 directory. The destination is C:\USA Trading\jobs\paper_watch. The installer checks the project and dependencies, runs the tests in a temporary subfolder, requests a graceful stop of the original V7 if active, and copies its paper events and market history. It leaves the original installation in place. If a transfer fails after shutdown, restart V7 from the original directory. Do not run both versions. No other jobs, broker tools or OS schedules are changed.

After installation use Start.cmd and Stop.cmd in the destination folder. The console must stay open and Windows must stay awake. The monitor uses standard Python 3.12. Its parent checks dashboard publication every five seconds and restarts its own monitor after six minutes without a successful refresh. Restart manually after closing the console. For automatic startup at sign-in use Install_and_Enable_SignIn.cmd instead of the default installer. A stale dashboard can mean unavailable data, a disk error, or a stalled process.

The USA Trading panel reads the existing LAST30, PEAD and PEAD500 files, checks the LAST30 pending symbols, dates and entry prices against ledger events, and flags shared symbols. Missing inputs are reported separately. It does not reconcile broker positions or infer dollar exposure from counts. Scheduler errors are historical observations. The existing external jobs, including quote capture, remain independent and can still fail. No AI account is used by this monitor. A current heartbeat does not confirm current prices.

## V10 through V13 | SPY paper experiments

The following are new research rules, independent of the Indian implementations. All decisions use the V9 choice time, return panel and volatility checks below. A missing decision or missing required inputs cannot create a position. An inverted or flat volatility curve sends every experiment to cash. Full scheduled US sessions only.

| Experiment | Rule |
|---|---|
| Trend | V9 direction using 8-of-11 breadth and both ETFs at least 20 basis points in the same direction |
| Momentum | Both SPY and QQQ at least 35 basis points in the same direction, independent of breadth |
| Theta | Both ETFs within 10 basis points of flat, at most 7 rising and 7 falling. Sell a common ATM call and put, buy the nearest strikes to 101% and 99% of signal spot |
| BCCS | Both ETFs down at least 20 basis points. Sell an OTM call near 101% of spot and buy a higher call near 102%. This is an intraday US variant with a mandatory hedge |
| TTM | First eligible of Momentum, Trend, Theta, otherwise cash. BCCS stays separate. One simulated structure at most |

The first receipt fixes real IDs and expiry using the V6 windows. Same-day, expired, stale, crossed and undated trades fail quote checks. Buy at ask, sell at bid and reverse those sides on exit. Additional round-trip cost is $5.28 for two contracts or $10.56 for four. Expiration payoff is evaluated at zero and all strike breakpoints including cost. These are theoretical bounds under the model. Early assignment, borrow, actual fill size and pin risk are not modeled. A missed window is never filled retrospectively. Missing exits stay unpriced.

The combined TTM book checks LAST30, PEAD and PEAD500 for shared symbols, direct SPY exposure, unavailable books, reconciliation errors and concentration of six or more of the 11 panel names. This is a symbol-count proxy, not dollar exposure or estimated correlation. Risk checks run at selection and again before entry. Unresolved prior TTM exposure blocks new TTM risk. The last 20 recorded plans also block entry at a drawdown of three initial-risk units from the local peak. Each trade contributes closed net divided by its own original modeled maximum loss. TTM controls never prevent exit pricing. Existing project jobs and other experiments remain independent. Scheduler errors are reported separately. File state alone cannot prove freshness.

Every refresh rebuilds lab_review.json locally. It includes state counts, closed-only net, profit factor, win percentage, dollar drawdown, period splits before and from 2028 and paired differences on common closed dates. An empty sample or undefined denominator stays blank. Comparisons involve unequal risk and conditional samples. No arm qualifies automatically. This is local rule-based research and audit automation. The optional Hermes brief has not been dispatched. No AI credits are needed for these checks.

Operational notes. The calendar ends in 2028. Startup at sign-in is optional. Startup_disable.cmd removes only a matching V13 launcher. The watchdog covers the monitor and data workers. It cannot restore the computer, its network, or its own parent process after an operating system shutdown.

Test correction. The first synthetic four-leg case used a spot-based switch that selected the wrong entry quote. It reported $80.56 versus an incorrectly expected $50.56 maximum loss. With the intended time-based quotes the four fills give an $80 credit, $60 close debit, $10.56 costs, $30.56 modeled maximum loss and $9.44 net. These numbers are test fixtures only.

## SPY strategy selection protocol

Exploratory paper comparison only. On a full US session the first monitor observation from 10:31 inclusive to 10:34 exclusive Eastern fixes one choice for the day. A later launch records MISSED. The decision uses the last completed minute and its close 30 minutes earlier for the 11 names in core.py. Allow 60 to 150 seconds from the most recent bar start. Require a same-day aligned completed VIX and VIX3M bar aged 60 to 240 seconds. Missing required inputs lock an input gap for the day. A flat or inverted volatility curve selects cash. The premarket open interest ratio is context only.

With an upward volatility curve, require at least 8 of 11 rising and both SPY and QQQ up at least 20 bp for the SPY bull call debit spread. The mirror case selects the bear put spread. All other valid cases hold cash. Thresholds are research choices. Entry and exit use the unchanged V6/V7 first receipts in the 10:36 and 11:36 three-minute windows. The combined trade remains a separate diagnostic. No overrides to PEAD, LAST30, VRP or broker state.

regime_YYYY-MM-DD.json preserves the decision and regime_result_YYYY-MM-DD.json preserves the outcome. Run python -B audit_selector.py for the offline summary. The forward history counts recorded dates, not a full calendar. It excludes reconstructed tickets, input gaps, open and unpriced attempts from closed net. Mean advantage uses only completed matched opposite spreads. Missing observations can bias comparisons. No strategy has been promoted. Buy-and-hold, placebo and independent session evidence are still required before promotion.


## Local risk research

Run python -B risk_research.py in this directory to reproduce the historical forecast test. Input is the SPY subset of data/last30_12names.parquet. Predict the absolute close-to-next-open move in basis points. The four inputs average the previous 1, 5, 20 and 60 completed absolute gaps. Each day fits ridge regression on the last 504 available targets with training-only standardization and penalty 10. Benchmark is the same 504-observation mean. Predictions never alter positions. This is retrospective exploratory research without independent replication.

| Evaluation dates | Sessions | Model RMSE in bp | Mean benchmark RMSE in bp |
|---|---:|---:|---:|
| 2019-03-20 through 2023-01-27 | 973 | 70.840 | 80.233 |
| 2023-01-30 through 2026-12-15 | 974 | 43.913 | 45.928 |
| Combined | 1,947 | 58.928 | 65.363 |

Lower error measures prediction of magnitude only. The experiment predicts neither direction nor option profitability. No trade P&L, capital assumptions or risk limits come from this model.

## Integration audit

The 21 December scheduler snapshot contained 13 direct script jobs and two other USA jobs. The most recent recorded LAST30 failure was a 3,600-second timeout. The 09:40 capture showed a credit error dated 20 December. The current capture wrapper is deterministic. Neither failure is proven resolved. A partial tail inspection found three LAST30 entries. The complete ledger matched all four pending records, including MSFT. No reconciliation repair was needed. The original LAST30 script uses forward-filled minute bars and the first available later open. Treat its timing as unverified when exact bars are absent.

Uses local Python 3.12. If moving machines, install dependencies with python -m pip install -r requirements.txt. Existing stock context reads C:/USA Trading/data. The original replay and reference audit utilities also need their historical sibling datasets. The dashboard and live collection do not require those sibling directories. Free market feeds need Internet access. Check timestamps and data quality. Calendar through 2028 only.

The daily loop starts workers at 08:00 Eastern on exchange sessions and stops them at scheduled close. A dead or stalled worker retries after 30, 120 and 300 seconds, then every 30 minutes, subject to polling cadence. EXHAUSTED indicates this extended cooldown. The launcher retries abnormal monitor exits with 15 to 300 seconds of delay. A duplicate folder lock stops that launcher. Laptop sleep, closing the console, reboot or network failure can interrupt coverage. Restart manually after reboot.

## Matched comparison

See comparison_YYYY-MM-DD.csv and the board. The call baseline below is unchanged. The bear put buys the strike closest to spot and sells the strike closest to 99% of spot, lower tie first. Both use the same expiry, contract checks, fees and time windows. Put events are stored in paper_put. Both spreads means holding one of each, paying both sets of costs ($10.56 plus bid/ask crossing). It is a hypothetical sum without a simultaneous execution guarantee. Compare dollars against zero cash. Risks differ. No position sizing or directional signal is implied.

Match only closed pairs with identical symbol, expiry and recorded signal, entry and exit times. Separate reconstructed pairs from forward totals. Missing quotes remain unknown. Read the event files for single-side results. The comparison can be subject to selection bias. No performance claim. The A/B/C books remain separate.

## Execution rehearsal

One hypothetical one-lot call debit spread per eligible ticker, independent of all trading signals. See EXECUTION_PROTOCOL.md. The first stored snapshot received in the three-minute window beginning 10:31 ET fixes the strikes. The first 10:36 window prices entry. The first 11:36 window prices exit. Times are window starts, not guaranteed fills. Store exact leg IDs. Avoid any later substitution. Quotes are from a free polling source without size or exchange quote timestamps. A recent trade does not establish that a spread could have been filled. Commission and additional slippage total $5.28 per two-contract round trip in addition to crossing the quotes. Modeled Greeks use zero rates and dividends and ignore American exercise. Estimates are per simulated spread. They do not represent a brokerage account.

WAITING and SELECTED are pre-entry states. OPEN awaits an exit. SKIPPED means entry was never modeled. CLOSED records a paired quote calculation. UNPRICED means an opened ticket lacks a valid exit. The net field covers CLOSED only. Stress treats unpriced exits as maximum loss and omits still-open positions. It is a scenario. There is no daily profit guarantee or strategy recommendation. A delayed same-day start may reconstruct from archived observations. Reconstructed tickets are labelled. If the monitor is down through the rest of a session, unresolved events remain unresolved. No following session is used to invent an exit.

## Auditing

* paper/YYYY-MM-DD records call events including the first committed event per symbol and stage, source filename, quote times, prices, costs and rejection reasons. No synthetic examples enter these folders.
* execution_journal.csv is a flat view of the latest state per attempt. execution_summary.csv shows separate per-symbol periods including reconstructed counts, missing exits and closed-only dollar statistics. Empty outputs are intentional before first observations. Run journal.py to regenerate both views locally. If Excel locks a CSV, close it and retry. The JSON events are authoritative.
* V5 paper comparison A/B/C and forward_stats.py remain independent. Use fresh live-session evidence before drawing conclusions. Rehearsal results include the same bullish exposure on every eligible symbol and cannot establish a directional forecasting edge. Do not add these simulated outcomes to existing paper P&L.
* From the project folder use python -B -m unittest discover -v for offline checks. check_workers.py is an isolated premarket smoke check only, with no other monitor running. It deliberately stops its three workers. The release includes tests.txt. No actual regular-hours fills have been observed in this release.



