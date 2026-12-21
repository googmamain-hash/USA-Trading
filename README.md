# USA Trading

US stocks / ETFs / index options research and paper trading. Connected to Robinhood's **agentic MCP** (`https://agent.robinhood.com/mcp/trading`) — 89 tools discovered, OAuth authorized on 2026-12-16.

## What is working (verified 2026-12-16, extended same day)

| Capability | Tool | Verified result |
|---|---|---|
| Accounts | `get_accounts` | 2 accounts, one agentic-allowed (masked ••••6328); options level 3 |
| Portfolio / buying power | `get_portfolio` | Agentic account value **$0**, buying power **$0** → paper-only |
| Live data | `search`, `get_index_quotes`, `get_equity_quotes` | SPX 6893.46, VIX 25.4; SPY/QQQ live + official closes |
| Chains | `get_option_chains` | SPY daily expiries; SPX two chains — `SPXW` daily PM-settled, `SPX` AM-settled monthly |
| **Historical option bars** | `get_option_historicals` | Real 5-min (recent) / 10-min (~2 mo) / hourly (~3 mo); nothing real before ~2024-08-26; no volume/bid-ask |
| Historical stock/index bars | `get_equity_historicals`, `get_index_historicals` | 5,000 / 1,500-bar caps; `interpolated` flags; index bars use `*_value` fields |

## On disk (`data/`)
- `spxw_condor_tape.parquet` — 23,652 bars, 45 0DTE sessions (10-12 → 12-14), 540 contracts
- `spy_option_tape.parquet` — 45,602 bars, 7 expiries, 70 contracts (09-17 → 12-15)
- `underlying_daily.parquet` — 3,569 rows, 2024-08-01 → 2026-12-14
- Condor backtest (45 sessions): report `backtests/spxw_condor_report.md`, trades `backtests/spxw_condor_trades.csv`
  — full condors untradeable at $500 risk (0/90); PUT16 +5.13R = one outlier (n=3); flip −23.15R
- DNA first pass: `docs/dna/01..06` (all with H1/H2 splits); harness `backtests/dna_suite.py`

## Live monitor (read-only, paper) — PAUSED 2026-12-17
**ORB30_BREAK falsified on 10 years of LSE 5-min data: −486R over 10,808 trades, PF 0.88
(report `backtests/orb10y_report.md`). The 49-session +8R was window luck.**
The 3 cron jobs (evening scan fc4942f233ce, late scan d0dd5ae6b730, paper EOD f15e1ec56ff1)
are paused. They had never actually run either: every fire errored with
`HTTP 400: You have insufficient credits` (cron LLM provider billing) — no `paper_state.json`,
no `logs/paper_trades.jsonl`, zero paper trades. Do not resume until a new rule passes a
multi-year test; scripts remain for a future re-arm.

Original design: `jobs/scan_universe.py` + `jobs/scan_and_alert.py` + `jobs/paper_book.py` + 3 cron jobs:
evening 20:40–23:40 IST Mon–Fri, late 00:40/01:40 IST Tue–Sat, paper EOD 02:40 IST Tue–Sat.
Discord alerts via choke-point sender (`jobs/discord_send.py`); webhook in `.env` (gitignored).
- **Alerts:** ENTRY once per day/symbol/dir (fresh breaks only), TARGET-zone at +1R, STOPPED at −1R. WATCH/SKIP/STALE never post.
- **Paper book (one rule only): ORB30_BREAK, 1R target, flat 15:55, $500 risk, $100,000 virtual equity.** Opens on the ENTRY tick, closes on TARGET/STOPPED/EOD. Ledger `logs/paper_trades.jsonl`, state `jobs/paper_state.json`. EOD job posts daily summary with hold-shadow (what holding to close would have done). Nothing here places broker orders — the agentic account holds $0.

## LSE data (10-year history, free key)
- Key `LSE_KEY` in `.env`; client `data/lse_client.py`; bulk pull `data/collect_lse_bulk.py`.
- On disk: `data/lse/{SPY,QQQ,AAPL,MSFT,NVDA}_5m.parquet` (2016-12→2026-12, 2512 sessions each,
  ~2.2M charged rows per symbol of the 12.5M/day free budget, resets 00:00 UTC).
- 10y validations: `backtests/orb10y_backtest.py` → −486R PF 0.88;
  `backtests/smc10y_backtest.py` → OB_RETEST −3,689R PF 0.67 (cost fixed to /risk);
  reports `orb10y_report.md`, `smc10y_report.md`.
- Free plan has options candles from 2013, greeks from 2024-07; markets: us_stocks, us_options,
  indices, futures, commodities, forex, crypto (Nasdaq TotalView/CME need paid plans).

## Next jobs
1. Widen the tape (more SPXW sessions; SPY with re-centered strike grids).
2. Re-test only when n is larger; current condor arms need no re-run (blockers are structural).
3. QQQ/IWM tape + earnings calendar.
4. Keep all of it **paper-only**; broker account has zero value.

## Rules
See `AGENTS.md`. No mutating broker tools without explicit per-action instruction.

## VRP forward paper log (candidate, paper only)
- `jobs/vrp_forward_log.py` (copy at HERMES scripts dir for cron) — SPX VRP RANK_LOW + stop3 candidate
  (`strategies/spx_vrp_low_stop3_candidate.md`). Cron `USA VRP forward paper log` job `ae90243b11ab`
  runs 03:00 IST Tue–Sat (after US close), no_agent script-only, deliver local; posts OPEN/CLOSE to Discord.
- State `jobs/vrp_forward_state.json`; ledger `logs/vrp_forward_trades.jsonl`.
- Currently watching 2027-02-19 monthly expiry (DTE 65 on 2026-12-16); first possible entry when DTE ≤45
  (≈2027-01-05) if VIX rank <0.5. Management: TP 50% credit, STOP 3× credit, exit 21 DTE.
