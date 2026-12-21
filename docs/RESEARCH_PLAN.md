# Research plan — from data to DNA to strategies

Three phases, in order. No strategy gets promoted on a single window.

## Phase 1 — Data (two tranches landed)
- [x] Chain metadata: SPY, QQQ, IWM, SPX, NDX, VIX (`data/chains.json`)
- [x] Underlying daily 2024-08-01 → now: SPY/QQQ/IWM + SPX/VIX/NDX (`data/underlying_daily.parquet`)
- [x] SPY option tape: 7 expiries × 5 strikes × 2 sides, 45,602 real bars (`data/spy_option_tape.parquet`)
- [x] SPXW 0DTE tape: 20 sessions × 9 strikes × 2 sides, 17,928 real bars (`data/spxw_0dte_tape.parquet`)
- [x] Store `interpolated` counts and fill conventions with every dataset (`*_summary.json`)
- [ ] Widen: QQQ/IWM chains, VIX intraday, earnings dates
- [ ] Re-collect SPY with re-centered strike grids for trending months (Nov–Dec grid went off-ATM; see DATA_INVENTORY)

## Phase 2 — DNA (first pass DONE, `docs/dna/`, all with date splits)
1. **Volatility regime** — 01: |ret| rises monotonically with VIX in ALL/H1/H2. Scale, not direction.
2. **Overnight vs intraday** — 02: gap share peaks 47% at VIX 15–20, consistent across halves.
3. **Day-of-week / expiry-cycle** — 03: Monday positive in all splits; Thursday not a short rule; expiry-day noise.
4. **Term structure & decay** — 04: premium rises with DTE; 0DTE shows NO clean intraday decay in this window.
5. **Skew** — 05: no persistent skew in the small low-VIX sample; high-VIX regime untested (grid issue).
6. **Premium vs realized** — 06: near-expiry (≤7 DTE) premium covers close 82%, range 67%.
7. **Index anatomy** — 07: path costs ~1.5× drift; trend-days 31–41%; gaps ~coin flip; no free day-persistence; top-10 sessions ~10–20% of |move|; SPY/SPX corr 0.997, NDX beta 1.32.
8. **Catch spec** — 08: stops ≥1.3× ATR20; be present at OPEN (extremes set in FIRST hour ~50%); one gap rule, kept small; survive the 80% to catch the 20%; indices = one move, different betas.
9. **Falsification** — embedded as H1/H2 in every report.

## Phase 3 — Invent (micro DNA 09 unlocked 7 ideas; V3/V7 tested via FADE-V2)
- V1: size for the FIRST-hour move (extremes set ~50% by 10:30), not midday volume.
- V2 (conditional): FIRST-hour momentum (+0.06..+0.21) vs LAST-hour reversal (−0.07..−0.16) — test ORB30_BREAK + LAST-hour fade separately.
- V3 FALSIFIED: wide-stop fade loses on both tapes, both halves (SPY −11.34R, QQQ −9.00R). Fade line closed at this trigger.
- V4 REJECTED: break volume does not predict follow-through (loud 46% vs quiet 58%).
- V5 weak: gap×first-15 sign matches 67–69% but magnitudes diverge; low priority.
- V6 parked: pinning untestable at n=6 expiries.
- V7 UNDECIDED: range-scaled risk ≈ fixed risk (ORB30_RS +8.59/+7.82 vs +8.14/+6.80). Multiplier, not edge.

## Phase 4 — Stocks (DNA 10 landed, 10 names, methods pending)
- Universe: AAPL/MSFT/NVDA/TSLA/AMZN/GOOGL/META/AMD/AVGO/MU. Daily 594 sessions each; 5-min 3,786 bars each (10-07 → 12-15).
- Character: megacap ~1.7× SPY movement, wild semis ~2–4× (MU 3.42% |ret|, ATR 7.31%); trend-days ~1/3 everywhere; FIRST sets extremes on all names; FIRST lag-1 is NOT universal (TSLA +0.19, AMZN +0.10, META +0.08 vs AAPL −0.04, NVDA +0.01).
- Weekly/monthly jobs already cover the new symbols (symbol-generic collectors).
- Candidate methods: M1 ORB30 port — DONE (6 names, same shape, wild names need volatility; report `backtests/orb_stocks_report.md`). M2/M3 unbuilt.
- **DNA 11 — ORB30 across VIX regimes (773 pooled trades): LOW +13.60R (PF 1.80) / MID −5.71R (PF 0.80) / HIGH +23.03R (PF 2.62); same U on all 5 exit styles (report `docs/dna/11_orb_regime.md`, harness `backtests/orb_regime.py`). Trends pay, chop bills; chop answer is ABSENCE. MID-VIX stand-down proposed as next spec, NOT adopted.**

Output: one markdown file per question under `docs/dna/` with table, numbers, sample size, and a one-line verdict. A finding without a date split is not a finding.

## Phase 3 — Invent, then test
- Start from a *mechanism*, not a pattern: e.g. "0DTE gamma flips sign near close", "IV crush after earnings", "gap fills more often in low-VIX".
- Write the exact spec **before** running it (entry, exit, sizing, skip rules, cost line) in `strategies/`.
- Run on all sessions; compare against a placebo arm (no-management / sign flip / shifted entry).
- Paper-follow winners. Nothing goes live while the agentic account has $0.

## Discipline carried from NSE and forex projects
- Verify parameters on own data before adopting.
- One verdict per test; no "mixed" as a verdict.
- Costs from turnover, not from P&L.
- Record bugs with both wrong and corrected numbers.
- Event-log hit rate counts *sessions*, not legs.
