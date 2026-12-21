# Hermes handoff | SPY 2024 continuity only

Work from the folder containing this note. No broker, orders, subscriptions, accounts, schedules, additional years or P&L. Use the local scripts here. Do not execute downloaded code. The current process could not resolve raw.githubusercontent.com. A network-enabled Hermes session can try this public file.

1. Review the dataset and usage terms at https://github.com/anahatsingh-ui/options-dataset-hist . Preservation mirror credits Philipp D. Dubach. The README describes end-of-day data. Treat timestamps, sizes, corporate actions and provenance as unverified.
2. In PowerShell run the following in a clean copy of this folder. If a legitimate copy of options_2024.parquet is present, the script will use it. The fetch option requests just one SPY year, with Git LFS fallback for a pointer.

    $py='C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe'
    & $py .\verify.py
    & $py .\pilot.py --fetch

3. Return pilot_result.json, original_audit.csv and fresh_audit.csv or the exact error. Record source URL, download time, attribution, schema and date range in a local note. Check five dates manually against exchange calendars, expiries, strike units, quote sizes and underlying closes. Verify that no quote timestamps are later than the purported observation. If the file lacks timestamps or sizes, report that explicitly. No adjustment to filters after inspection.
4. original_targets should equal 89 original SPY four-leg entry dates with five-session exits in 2024. For every package preserve option type, strike and expiration at both marks. observed counts complete row matches even if quotes are unusable. priced requires all eight displayed quotes to meet positive bid, uncrossed and <=20% width / midpoint. fresh repeats selection independently from the new file, using 247 potential windows and old prior-close spot anchors. No last prices, replacement contracts or roll substitutions. A positive count demonstrates coverage only. These reports cannot establish executable intraday TTM results.

Fallbacks for review only. OptionsDX describes full SPY chains at https://www.optionsdx.com/product/spy-option-chains/ . Cboe DataShop describes one-minute option NBBO and sizes at https://datashop.cboe.com/option-quote-intervals . No purchases or account setup.
