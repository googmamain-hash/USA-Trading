# LOCAL AI PHASE 3 QA — 20 December 2026

Objective: determine whether the existing **free LSE historical options data** can support
historical repricing and delta-hedged options research, using the 19-pair (38-session) pilot
defined in `pilot.csv`. Run directory: **`backtests/local_ai_phase3_20261220/`**.
Constraints honored: no substitution of strikes/expiries/timestamps/prices, no strategy
optimization, no subscription, no new schedule, no orders, no trading-system modification,
**no expansion beyond the pilot** (verified: exactly the 38 pilot stems exist under `raw/`,
plus two build-log JSON files — zero extra folders).

---

## 1. Preserve and reproduce (tasks 1–2) — DONE

- Full `phase3` bundle copied from `C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\phase3\`
  into `backtests/local_ai_phase3_20261220/` (originals untouched; running jobs unchanged).
- `python phase3.py` (Hermes interpreter) → **exit 0**; output vs bundled `results.txt`:
  **IDENTICAL except a UTF-8 BOM** on the first line (0 content differences).
- `python coverage.py` → exit 0; values **identical** to bundled `coverage.csv`
  (bars 166/138/133/147/241/61/65/143, checkpoints 0, strikes 0) — only printed formatting differs.
- `pilot.csv`, `pilot_check.py`, `FREEZE.md`, `phase3.py`, `coverage.py` were **not modified**.

## 2. Pilot downloads (tasks 3–6) — DONE, 155 files

For each of the 19 pilot rows × 2 roles (38 stems, exact `pilot_status.csv` stems) the build
fetched from the authorized free LSE provider (`data/lse_client.py`, throttled ≥1.1 s/call,
zero 429s):

| artifact | contents |
|---|---|
| `raw/<stem>/spot.parquet` | unadjusted stock 1-minute bars (`adjusted=false`), tz-aware `time` + `open` (plus OHLCV) |
| `raw/<stem>/contracts.csv` | **full historical listing** for (underlying, expiry): `symbol, expiry, strike, side, multiplier, standard, listed_at_entry` — **9,430 listing rows total**; OSI-parsed strike/side; `standard` from the provider `splits` field; `listed_at_entry` from `listed_date ≤ entry` |
| `raw/<stem>/bars.parquet` | 1-minute candles for **only the two selected ATM legs** (`time, symbol, open, volume`) |
| `raw/<stem>/provenance.json` | every request path+params (no key), row counts, ticker decisions, selected strike + 09:40 spot open, missing items with reasons |

**Timestamp semantics confirmed (handoff step 2): minute timestamps label bar STARTS.**
- `pilot_check`'s own asserts (second==0, microsecond==0 after ET conversion) passed on all
  76 spot/bars files.
- Option bars: first bar 09:30 ET when the contract traded at the open (an end-labelled series
  would start 09:31); last regular bars 15:54–15:59 ET, never 16:00. One provider outlier logged:
  `AAPL_2020-12-22_2020-12-31` final bar 16:19 ET (single post-close print, outside the grid).
- Spot bars span ~04:00–19:59 ET (extended hours), first/last at boundaries — also start-labelled.
- **All 13 checkpoint minutes (580…940 step 30 = 09:40–15:40) present with open>0 in spot.parquet
  for all 38 stems** (else the check would report `SPOT_INCOMPLETE`).

## 3. META / former-FB investigation (task 7) — EVIDENCE RECORDED, NO SUBSTITUTION

Full HTTP evidence in both META stems' `provenance.json`:

| probe | result |
|---|---|
| stock 1m `META` (2022-03-07..09, 2022-06-21..23) | HTTP 200, rows covering both entry days |
| stock 1m `FB` (same windows) | **HTTP 404** — provider has no stock candles under FB |
| option listing `underlying=META`, expiry 2022-03-18 | 200 — but **only strikes 4.0–24.0**, listed 2022-01-20; provider names this root *'Meta Platforms, Inc. - Class A Common Stock'* (company_id 1711) — **contract economics do not fit Meta Platforms** (spot 187.55) |
| option listing `underlying=FB`, expiry 2022-03-18 | 200 — 234 contracts, strikes **100–700** (brackets Facebook's price), 206 listed by entry — but provider's FB underlying object is named *'ProShares S&P 500 Dynamic Buffer ETF'* (company_id 1522, 0 active contracts) |
| control row selection under strict rules | META root → nearest eligible strike **24.0** → both selected legs (`META 220318C/P00024000`) **HTTP 404, no candle data** → `bars.parquet` empty |
| investigation-only probe (NOT used in any input) | FB-rooted chain at its own ATM 187.5 for 2022-03-08 → **HTTP 200, real minute-aligned bars** (C 75 rows 09:32–15:50 ET, P 144 rows 09:30–15:59 ET) |

**Finding:** the provider's root metadata is internally contradictory for the pre-June-2022
Facebook contracts (META root claims Meta Platforms but prices like a ~$4–24 instrument; FB root
prices like Facebook but carries an unrelated ETF name). Per the handoff — *"verify issuer and
ticker… if the as-of listing is unavailable log it as missing… do not infer strikes from contracts
that happened to print"* — the control row stays **unresolved/missing**, the pilot row was **not**
re-mapped, and the FB probe is recorded as evidence only. The rename context (Facebook → Meta
Platforms, June 2022) is confirmed; the pilot control (2022-03-08) predates it.

## 4. `pilot_check.py` execution (task 8) — RUN UNMODIFIED

```
status
PARTIAL    38
```

| metric | value |
|---|---|
| stems complete (`COMPLETE_CANDLES`, 13/13) | **0 / 38** |
| dual-leg checkpoints covered | **88 / 494 (17.8%)** — H1 25/234, H2 63/260 |
| best stem | `AAPL_2020-12-22_2020-12-31` = **12/13** |
| stems with 0 checkpoints | 16 |
| entry+exit endpoints both present | **5 / 38** |
| complete pairs | **H1 0/9, H2 0/10** |
| `strike` selected on every row | **38 / 38** |

**Root cause of PARTIAL (not a timestamp bug):** the provider's option 1-minute candles contain
**only minutes that actually traded** (e.g. `AMD_2017-01-18`: 88 C-leg + 43 P-leg rows out of 390
session minutes), trade times aggregated into the minute of the trade. `pilot_check` requires
**both legs** to have a bar with `open>0` and `volume>0` at the *exact* checkpoint minute — with
sparse two-sided prints, dual-leg overlap at the :10/:40 grid is rare. The spec forbids fills
(*"no fill assumptions"*), so last-price-at-or-before substitution is not available without a
freeze change.

## 5. Reporting (task 9)

| item | result |
|---|---|
| **Successful downloads** | **38/38** stems: spot (unadjusted 1m) + full listings + provenance; **37/38** have both selected ATM legs printing somewhere (positive open+volume) — corrected from "36" after Codex's independent audit and parent recount; the only empty folder is the META control below |
| **Failed downloads** | **1**: `META_2022-03-08_2022-03-18` selected legs → HTTP 404 (reason: root/issuer identity conflict, §3). No other request failures; 0 rate-limit events |
| **Missing option bars** | 1 stem empty; elsewhere bars exist but are **trade-minute sparse** (median coverage well under half the session) — this, not missing data, drives the checkpoint shortfall |
| **Entry/exit coverage** | endpoints (09:40 **and** 15:40 both legs) on **5/38** stems; entry-only or exit-only elsewhere |
| **13-hedge-checkpoint coverage** | **88/494 dual-leg (17.8%)**; 0 stems at 13/13; 16 stems at 0 |
| **Historical strike selection reliability** | mechanically reliable: 38/38 selections derived from **unadjusted** 09:40 spot open, ties lower, against the full historical listing with `standard`/`listed_at_entry` flags; check re-derives the same strike independently. Caveat: selection is only as good as the listing's issuer identity — META control selected "correctly" inside a listing whose issuer could not be verified (§3) |
| **Data quota consumed** | session **+2.82 MB** (917,978,799 → 920,798,816 bytes) over **206 throttled calls**, ~**79k rows** of today's 12.5M (11,813,962/12,500,000 used, reset ≈11.1 h), weekly **0.921 / 13.42 GB**; 60 calls/min and 50 Mbit/s limits respected, zero 429s |
| **Full 512-pair study feasible?** | **Pipeline-wise: yes** — extrapolation ≈ **5–8k calls / 80–130 MB / 1.5–2.5 h throttled**, comfortably inside the free plan (120-month history covers 2017–2026). **Data-wise as specified: NO** — at the required exact-minute dual-leg standard the pilot achieved **0 complete sessions (17.8% checkpoint coverage)**; a 512-pair run would reproduce the same sparsity. The blocker is the input structure, not quota |

## 6. Compliance (tasks 10–12)

- No strike/expiry/timestamp/price substituted or invented; pilot rows never changed;
  `pilot_check.py` run unmodified; missing input logged with exact reason (§3).
- No strategy parameter touched (no optimization); no subscription; **no new schedule**;
  no orders; no trading-system modification; no credentials in any output (API key never printed);
  provider throttled within plan.
- **No expansion beyond the pilot**: 38 stems built, exactly matching `pilot.csv`.

## 7. Verdict and what would be needed (decisions, not actions)

1. **The free LSE option candles cannot deliver the frozen 13-checkpoint dual-leg input
   structure** — trade-minute sparsity gives 17.8% coverage and zero complete pairs. A historical
   delta-hedged repricing study as specified needs either (a) a provider with **continuous**
   option bars (paid: Cboe DataShop / Polygon / ORATS — not purchased), or (b) a **new frozen
   proxy** that defines checkpoints as *last trade at or before* the grid time (a fill assumption
   that the current freeze explicitly forbids) with spread sensitivity, matched costs and
   missing-leg handling — handoff step 5 permits this **only after feasibility is established and
   separately labeled**.
2. **META/FB root identity must be resolved with a second source** before that stem can count;
   until then it stays missing (evidence in provenance).
3. Nothing was promoted; #6 remains a volatility predictor with no option P&L evidence;
   scored dates 2027–29 / 2030–32 and executable-quote gates unchanged.
