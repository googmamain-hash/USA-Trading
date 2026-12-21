# SMC mechanical rules on 1-minute bars — frozen spec (2026-12-18)

Same rules and parameters as the frozen 5m spec (strategies/smc_ob_spec.md), computed on
1-minute RTH bars (09:30-15:59 ET): LSE 1m data, 5 symbols (SPY, QQQ, AAPL, MSFT, NVDA), 2017-2026.

- LOOKBACK=20 bars (prior 20-bar high/low = structure). BOS: close > prior-20-bar high (long)
  or close < prior-20-bar low (short); sweep: wick beyond and close back.
- OB = last opposite-colour candle in the 10 bars before the BOS bar; OB edge = its high (long)
  or low (short), stop = the other edge.
- OB_RETEST: first bar within 30 bars after BOS touching the OB edge -> entry at the OB edge.
- CHASE: entry at the BOS bar close.  SWEEP_RECLAIM: entry at sweep-bar close, stop at sweep bar low/high.
- Target 2R; TIME exit at the last bar close; 1 trade per arm per symbol per day; 2bp round-trip cost.
Report: backtests/smc1m_report.md
