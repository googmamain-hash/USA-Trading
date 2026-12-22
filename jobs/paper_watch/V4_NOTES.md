# US Watch V4 | 21 December 2026

## Use

Start_Paper_Watch_V4.cmd starts the foreground price monitor, option collector and volatility worker. Start before 09:30 US Eastern each trading day, leave the console open and keep the laptop awake. Use only this version. Stop with Ctrl+C. No task scheduling, automatic restart, brokerage actions or messaging. board.html is a local refreshable view and does not launch collection. A saved file can be stale. The software uses the existing Hermes Python venv with yfinance, pandas, numpy and timezone data. V1–V3 and existing portfolio jobs were left unchanged. The V3 premarket snapshots were copied, not counted as a new set of observations.

## Volatility panel

The daily panel uses prior-session closes for [VIX](https://www.cboe.com/tradable_products/vix/faqs) and [VIX3M](https://www.cboe.com/tradable-products/vix/term-structure/) with 5- and 20-session annualized SPY realized volatility. The ratio compares two implied-volatility horizons. A reading at or above 1 is grouped as inverted including ties. RV uses unadjusted SPY closes. The difference between VIX and RV20 is descriptive and mixes instruments and horizons.

On December 21 an incomplete current-day VIX row was already present while VIX3M was still dated December 18. Only the December 18 daily pair was used. VIX 17.39, VIX3M 20.29, ratio 0.857, RV5 29.74 and RV20 29.83. Local Dolt closes independently gave RV20 29.82535 vs Yahoo 29.82533. The daily price differs from the last one-minute bar. Prior closed days are cached. Check provider revisions separately. The intraday ratio uses a common completed minute only, no older than 180 seconds from bar end at refresh. Failed or mismatched feeds leave it blank. A last trade is no guarantee of current executable quotes.

## Collection health

Per ETF, 78 nominal collection slots per full day and 42 per early close. Counts begin at 09:31 ET with three minutes of grace. Captured counts distinct due slots, not total requests. latest.json includes invalid records, duplicates, missing-slot times and latest usable quote counts. Premarket records are separate. A valid chain snapshot can still lack two-sided quotes. A stale spot, malformed contract, missing side or wrong timestamp can make a record unusable. Current regular spot must be the same session and at most 90 seconds past bar completion at receipt. Clocks are based on the published [NYSE calendar](https://www.nyse.com/trade/hours-calendars) through 2028. Check unscheduled closures and corporate actions. Quotes are best effort, not an exchange stream.

No changes to book A original, B skip and C half-exposure decisions. Matched controls now use only each evaluated window's weights and cost boundaries. A locked CSV reports an error without stopping price monitoring. Data problems can still prevent scoring. Keep a single monitor running. TESTS use both synthetic inputs and copied December 21 samples. Run Python -B -m unittest discover -v. check_workers.py is a premarket-only one-cycle integration check when no monitor is running. It tests that both workers remain alive before intentional shutdown and stop afterward. The first test incorrectly treated Windows forced termination code 1 as an unexplained failure. The revised check separates liveness from shutdown.

## Replay findings

See VOL_PROTOCOL.md for frozen conditions. Source US_Watch/replay.csv, 2 bp round trip, active baskets only. The 2024 development year is separate. Values below are average absolute overnight net moves in bp, not profits.

| Prior close state | H1 n | H1 bp | H2 n | H2 bp | Combined n | Combined bp | Difference t |
|---|---:|---:|---:|---:|---:|---:|---:|
| All complete nights |605|89.22|435|78.94|1040|84.92|—|
| Inverted, RV20 above VIX |20|98.28|6|163.22|26|113.26|1.38|
| Inverted, RV20 at or below VIX |23|178.80|12|192.41|35|183.46|3.33|
| Upward, RV20 above VIX |85|87.87|41|97.51|126|91.00|0.77|
| Upward, RV20 at or below VIX |477|84.76|376|71.95|853|79.11|−2.82|

H1 2020–22, H2 2023 and 2025. 35 matched H1 nights excluded for incomplete data. Paired daily HAC lag 5. Primary inverted, RV20 above VIX failed both the 300-night and t thresholds. Its signed return flipped from +48.39 to −67.30 bp and it had no 2024 observations. The secondary inverted state had 35 nights across five years. Even its large difference cannot justify a new trade or an automatic cut. Opposite state had smaller average moves, without evidence of larger moves. Exploratory comparisons, not independently replicated. Signed returns, win rates, PF, drawdowns, tails and 2024 results in vol_stats.csv. vol_ledger.csv allows inspection without reloading the repo. Rebuild using vol_replay.py in this workspace. No trading change.

See PROTOCOL.md and SCANNER_RULES.md for inherited rules. Use forward_stats.py for settled forward outcomes only. Training history must accumulate for each side and time bucket. No market-hours run or forward profitability has been established.
