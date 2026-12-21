# US trading ideas — ranked menu (updated 2026-12-17, after 10-year LSE validation)

> **10-year verdict (LSE 5-min, 2016-12→2026-12, 5 symbols, 2,512 sessions): the two
> "survivors" were 49-session window luck.**
> - **ORB30_BREAK: DEAD.** n=10,808, win 47%, **−235.75R, PF 0.94**; H1 −242 / H2 +6.
>   HOLD −261R, TP1R −271R, TRAIL −435R. (Overlap check vs 49-session tape: same dirs, r corr 1.0.)
>   *Cost correction 2026-12-17: $/share costs on split-adjusted prices overstated early-year costs;
>   re-run with 2bp round-trip of notional. The kill stands.*
> - **SMC OB_RETEST: DEAD** — re-run with 2bp of notional: n=12,074, win 38%, **−648R, PF 0.93**,
>   H1 −544 / H2 −105. SWEEP −10,526R, CHASE −2,488R. 49-session suite: +61.9R (H1 −24/H2 +86, not both green).
> - **Overnight drift: cost bug fixed, then re-tested clean → NOT AN EDGE.** With 2bp RT: 10-name overnight
>   +8.15bp/day t 3.78, CAGR 20.7%, Sharpe 1.10, maxDD −38%; the SAME 10 names buy-hold: +14.49bp/day,
>   CAGR 37.8%, Sharpe 1.23, maxDD −47%; intraday +2.35bp t 0.77. SPY overnight ≈ +1.9bp t 1.25 (raw),
>   QQQ +3.3bp t 1.81. So the "overnight premium" = mostly winner-stock selection + return decomposition,
>   dominated by buy-hold on Sharpe. Report `backtests/overnight_clean_retest.md`. Not tradable as an edge.
> - **Paper book + scans PAUSED** (ORB30 falsified; also they never ran — cron LLM calls
>   failed with "insufficient credits"). No paper trades were opened.
> - Nothing is validated right now. Next data: 10y options candles (April 2013+) for
>   earnings-crush / VRP tests; 7 more stocks' 10y 5m to pull after the UTC reset.
> - **2026-12-17 evening — earnings vol crush also NEGATIVE** (180 AMC events, 10 names,
>   2021→2026, LSE option candles): NAKED short straddle −$22/straddle (t −0.23, 59% win,
>   total −$4,019); WINGED −$55 (t −1.82), mean R −0.168; T2 −$10. Implied move 6.83% vs
>   realized 6.29% — priced fair, costs and tails eat it. Report `backtests/earnings_crush_report.md`.

> - **2026-12-17 late — SPX VRP put-spread (118 monthly expiries 2017-02→2026-11) NOT MET.**
>   Short 5%-OTM put / long 10%-OTM put, 45 DTE → exit 21 DTE, TP 50% credit, stop 2× credit, cost 0.64 pts.
>   ALL mean +$49/spread (t 0.27), win 74%, total +$5,821; H1 +$277 / H2 −$187. VIX-rank gate reversed:
>   RANK_HIGH −$121 (t −0.38), RANK_LOW +$226 (t 1.31); Q5 (top VIX) −$501. 29/118 stops; mean R 0.005.
>   Report `backtests/spx_vrp_report.md`.

## What we can trade **today**: nothing (paper book paused). Candidates below need a passing test.

## Already alive (tested, positive)
| # | Idea | Evidence | Status |
|---|---|---|---|
| A1 | **ORB30_BREAK** — first 5-min close outside the 09:30–10:00 range, stop = opposite edge, flat 15:55 | 10/10 stocks + SPY/QQQ positive across 49 sessions each; 8 tape-halves green; exit-agnostic (TP1R/TRAIL/2R/HOLD); 1.3× ATR stops; no fade works | **Paper book live** (exploratory, ~90 sessions/ticker) |
| A2 | **MID-VIX stand-down** — skip ORB30 when prior VIX 18–22 | 773 trades: LOW +13.6R PF 1.80, MID −5.7R PF 0.80, HIGH +23.0R PF 2.62 | Proposed, NOT adopted; needs forward test |
| A3 | **TP1R exit** (1R target instead of hold) | Same total, ~half max DD | Fresh candidate for paper exit rule (paper currently uses 1R) |

## New leads from today's exploration (quick, not yet tested properly)
| # | Idea | First look | Mechanism | Data we have | Test cost |
|---|---|---|---|---|---|
| B1 | **Overnight drift** — buy at close, sell at open, high-beta names | Overnight mean +20–31 bps in AMD/AVGO/MU (t 1.6–2.7), +8–14 bps in MSFT/NVDA/META; intraday mean flat/negative. Halves agree in AVGO/MU/GOOGL/AMD. | US close-to-open drift is a known risk-premium; crowd sells at close, buys at open | 594 daily sessions × 10 names already on disk | Low (one frozen spec + split + costs) |
| B2 | **Gap continuation filter for ORB30** | Gap sign matched first-15m direction 67–69% in 3/4 cells (SPY, n=48) — but magnitudes diverge | Gap-aligned breaks may carry further; misaligned ones chop | SPY 5-min + daily; stock tapes too | Low |
| B3 | **Time-of-day ORB30 variant** — entry only in first 60 min; exit 15:55 | DNA-08/09: FIRST hour sets extremes on all 10 names; lag-1 positive in TSLA/AMZN/META | Most break follow-through is in the opening hour | Existing tapes | Low |
| B4 | **Relative-volume gate on break bar** | M5: loud vs quiet quartiles 46% vs 58% — filter looked slightly *negative* | Crowded breakout = fade risk? | Existing tapes | Low (but prior evidence says likely dead) |
| B5 | **Earnings-day / post-earnings drift** | Not tested. Robinhood `get_earnings_calendar` returns results; historical dates need a check | Earnings surprise + IV crush are the classic US event edge | Need historical earnings calendar (Robinhood look-back / yfinance) + SPY/stock option bars around dates | Medium |
| B6 | **Cross-sectional momentum** (long top-3, short bottom-3 by 5/10/20-day return) | Quick scan: −8 to −10% ann, t ≈ −0.3; no edge | 10 names too few; US mega-cap momentum is weak | Daily panel | Already failed — kill (record in falsified list) |
| B7 | **SPX 0DTE put spread or condor with bigger risk budget** | PUT16 was +5.13R n=3 one outlier; condor 0/90 tradable at $500 | Structural: 5-pt condor can't pay $500 risk; needs ≥$3–5k risk/contract | SPXW tape already on disk | Medium (re-run at $2–5k risk per contract, n=45) |
| B8 | **Gap fade on stocks** (daily) | SPY gap→intraday 49–52% sign match, gap-fill 30% | Fade only if large gap vs ATR; test per stock | Daily panel | Low (likely dead; SPY fade kills are strong prior) |

## What I would build next (in order)
1. **A1 paper book forward record** — running. Needs 2–4 weeks of live ticks before any promotion talk. Check the Discord/ledger weekly.
2. **A2 MID-VIX gate** — freeze spec now, evaluate on the *new* forward sessions only (not the in-sample window). This is the single highest-leverage change: it removes the one losing bucket and is already visible in every exit style.
3. **B1 Overnight drift** — highest genuinely-new lead: a clean daily spec (buy close of each name, sell open, equal-weight; costs 1.5c/share; split halves; compare to buying SPY overnight as benchmark) tells us in one run whether it is a real risk premium or just beta to a rising market.
4. **B3 Time-of-day ORB30** — cheap spec on existing 5-min tapes; may improve the paper book's entry timing.
5. **B5 Earnings drift** — the only major US edge family we have not touched; requires data collection (historical earnings dates) before any test.

## What's already dead (do not re-propose)
Fades (2 stop sizes), ORB15, 0DTE condors at $500, weekend premium, scheduled-event crush,
break-volume filter, gap first-15 rules, pinning (n=6), cross-sectional momentum (10-name panel),
day-to-day persistence, "sell premium into the close" (midweek −$7.9k).

## How we'll judge (same everywhere)
Frozen spec → exact costs (1.5c/share/side + fees) → split halves → placebo arm →
≥300 sessions / ≥30 events before any promotion. Paper book is the forward test.

## 2026-12-20 — Local-AI (Codex) batch: 2 killed, 4 blocked on quotes
Reproduced exactly (byte-identical CSVs + identical text) in `backtests/local_ai_20261220/`.
- **#1 volume-shock reversal — DEAD**: pooled −2.69 bp t −1.03, lift −2.18 t −0.98, sign flips by half.
- **#5 gold-vs-equity rotation — DEAD**: proxy −11.31 bp t −2.49, negative lift both halves (matched arm n=6).
- **#4 pre-earnings insurance — untestable**: 0/65 event + 0/115 control days have the required 15:40 C&P bars.
- **#2 correlation convexity / #3 VIX inversion / #6 delta-hedged** — move-size evidence reproduced, but the
  short leg loses and no authorized source has consolidated quotes; #2 adds only ~5–12 bp beyond VIX bands.
Full evidence: `docs/dna/12_local_ai_20261220.md`; run report: `docs/LOCAL_AI_EXECUTION_REPORT.md`.
Add to dead list: volume-shock reversal (5d ±5% + 2× volume), gold/US500 100-SMA rotation.

## 2026-12-20 (phase 2) — Local-AI #6 / #7
- **#7 long QQQ / short SPY — DEAD**: 557 trades, net −0.064 bp (t −0.07) after 2 bp; gross 1.94 bp
  < cost; H2 −0.70 bp; lift vs down-days t 0.45; beta 0.141 (hedge hedges little); lift t 1.91 < 2.
  No retuning.
- **#6 next-day stock volatility — VOLATILITY PREDICTOR ONLY (option profitability UNVALIDATED)**:
  ≥4% shock days show next-day RV 291/265 bp vs 152/166 unconditional; strict prior-RV match lift
  21.3 bp pooled (~t 3.9) survives H1/H2; 622 obs / 510 dates. No option returns measured —
  historical option NBBO does not exist in any free provider (LSE = candles only).
  Details: `docs/dna/13_local_ai_phase2.md`.

## 2026-12-21 — US flow-proxy board (Monetry-style) — DEAD
- Follow the volume/short-flow direction (price×RVOL build-up confirmed by FINRA short-volume
  ratio; top 5 each side, next-open→next-close): **FAILED** — combined **−4.04 bps/day, NW t −2.45**
  (active days −8.62 bps, t −2.50; win 46%); both halves negative (H1 −4.34, H2 −3.74).
  Long leg −11.2 bps, short leg −12.6 bps; opposite arm +2.3 bps (t 1.37, not evidence).
  Frozen spec: `strategies/us_flow_proxy_spec.md`; result: `docs/US_FLOW_PROXY_TEST.md`.
  No retune, no flip; board is display-only.

## 2026-12-21 — US ETF options OI build-up (price × OI, Monetry-style) — DEAD
- SPY/QQQ/IWM EOD chains with real OI, 2020–2025: bullish = close ret ≥ +0.25% & matched-OI
  growth ≥ +1% & call growth > put growth → long ETF next open→close; bearish mirror (short).
  **FAILED** — combined **−1.95 bps/day, NW t −1.63** (active −2.73 bps, t −1.64, win 47.7%);
  H1 −3.67 / H2 −0.19 bps (both halves negative); long leg −5.17, short leg −5.33 bps; opposite
  +1.36 bps (t 1.14, no flip). 1,802 events / 1,065 active days / 1,494 sessions.
  Spec `strategies/us_etf_oi_buildup_spec.md`; result `docs/US_ETF_OI_BUILDUP_TEST.md`.
