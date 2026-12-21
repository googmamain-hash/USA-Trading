# SPY 2024 continuity-only options pilot — source note, results, QA — 20 December 2026

Handoff: `C:\Users\HOME\Documents\Codex\2026-12-20\new-chat-2\US_Events\HERMES_SPY_PILOT.md`.
Work copies + outputs: **`C:\USA Trading\backtests\spy_2024_pilot_20261220\`** (clean copy of
the whole US_Events folder; originals untouched). No broker, orders, subscriptions, accounts,
schedules, extra years or P&L. No downloaded code executed — only the brief's own
`verify.py` / `pilot.py` and my audit script.

## 1. Source, download, attribution, terms

- **Source URL:** `https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/main/spy/options_2024.parquet`
  (preservation mirror **anahatsingh-ui/options-dataset-hist**, GitHub API: MIT license, pushed
  2026-07-16). README: end-of-day SPY/QQQ/IWM chains 2008–2025, one row per contract per
  trading day, **4:00 PM ET snapshot**, 53.4M rows total; mirror recovered 2026-07-15 from the
  LFS storage of a surviving fork, "every file was verified byte-for-byte against its LFS
  pointer hash".
- **Attribution:** created/published by **Philipp D. Dubach** as `philippdubach/options-dataset-hist`,
  **MIT license** (© 2025 Philipp D. Dubach); "provided for research and educational use, as-is,
  no warranty"; underlying market data are factual information from US options exchanges.
- **Download:** 2026-12-20 **18:28:18 UTC**, HTTP 200, **56,948,550 bytes**, 18.3 s (curl,
  same URL as `pilot.py`); first 4 bytes `PAR1` (real Parquet, not an LFS pointer). The brief's
  `pilot.py --fetch` also downloaded it in 21 s but its `tmp.rename()` failed on Windows
  (`PermissionError`, file handle open inside `with`) — worked around by fetching the same URL
  directly and running the **unmodified** `pilot.py` (no `--fetch`) on the legitimate file.
- **Row count:** 2,292,800 (pilot; pyarrow metadata agrees) · **dates 2024-01-02 → 2024-12-31**
  (253 unique dates) · expirations 2024-01-02 → 2027-01-15 · `symbol` = SPY only ·
  calls 1,146,400 / puts 1,146,400 · 0 duplicate `(date,expiration,strike,cp)` keys.
- **Full schema (21 cols):** `contract_id str, symbol str, expiration str, strike float64,
  type str, last float64, mark float64, bid float64, bid_size int64, ask float64,
  ask_size int64, volume int64, open_interest int64, date str, implied_volatility float64,
  delta float64, gamma float64, theta float64, vega float64, rho float64,
  in_the_money int64` (pilot reads only the 7 needed columns).

## 2. Pilot result (verify.py + pilot.py, unmodified)

- `verify.py` exit 0: "Verified release times, dates and 643 basket returns"; "Synthetic
  contract-matching checks passed: full, missing, substituted, crossed" (`verify_out.txt`).
- `pilot.py` exit 0 (12 s). **`pilot_result.json`:**

| stat | value |
|---|---|
| rows | 2,292,800 |
| unique_dates | 253 |
| bad_quotes | 271,257 |
| planned_sessions | 247 |
| **original_targets** | **89** (as expected) |
| original: both_sides | 89 |
| original: entry (both entry-leg quotes usable) | **84 / 89** |
| original: priced (all 8 quotes usable) | **63 / 89 (70.8%)** |
| original: observed (all 4 contract rows present) | **89 / 89** |
| fresh: both_sides | 247 |
| fresh: entry | **227 / 247** |
| fresh: priced | **135 / 247 (54.7%)** |
| fresh: observed | **247 / 247** |

`original_audit.csv` (178 rows = 89 dates × Call+Put) · `fresh_audit.csv` (494 rows = 247 × 2).
Contract continuity (rows present at **both** marks for the exact same option type, strike and
expiration) = **100%** in both audits (observed 178/178 legs, 494/494 legs); failures are quote
quality only, never missing or substituted contracts. (Leg-level ok sums: original
date_front 171, date_back 178, exit_front 155, exit_back 175; fresh entry 465 + priced 371.)

## 3. Manual checks (five dates + whole-file)

- **Exchange calendar:** `dates.csv` 247 windows — all dates are NYSE sessions, all exits are
  exactly the 5th next session (0 failures; e.g. 2024-05-22 → 2024-05-30 skips 27 May Memorial
  Day). `original.csv` 89 dates (2024-01-03 → 2024-12-20), exits = 5th next session for all 178
  rows. Project calendar = 252 NYSE sessions in 2024; the file has 253 dates: **2024-01-15 (MLK
  Day, a market holiday) carries 2 rows** — `SPY240119C00400000` bid 75.0/ask 75.5 vol 1000
  OI 5000 and the matching 400 put 1.4/1.5 vol 500 OI 3000 — suspicious round placeholder
  values; a data-quality anomaly, **not used** by any 247-window or 89-target date.
- **Expirations:** no expiration before its date; no weekend expirations; weekday mix Fri
  1,431,566 / Mon 243,064 / Thu 239,232 / Tue 229,206 / Wed 149,732 (SPY daily-ish expiries).
  Five-date examples: 2024-01-03 → front 2024-01-17 Wed 14 d / back 2024-01-31 Wed 28 d;
  2024-06-28 → 2024-07-12 Fri 14 d / 2024-07-26 Fri 28 d; 2024-03-13 → 2024-03-27 Wed 14 d /
  2024-04-12 Fri 30 d; 2024-05-22 → 2024-06-05 Wed 14 d / 2024-06-21 Fri 30 d; 2024-12-20 →
  2025-01-03 Fri 14 d / 2025-01-17 Fri 28 d. All are real listed SPY expiries.
- **Strike units:** strikes 449.0–630.0, gcd step **$0.50** (mix of .0 and .5 strikes);
  `fresh` selects 3%-OTM targets (OTM check 494/494: call>spot, put<spot; front DTE 14–21,
  back 28–35 as frozen). `original` identities are 0.8–3.4% OTM, front 14–17 DTE, back 28–32
  DTE (existing Dolt identities, not re-selected).
- **Quote sizes:** **present** in the file — `bid_size`/`ask_size` int64, 100% > 0 on usable
  quotes, median 100 (volume>0 on 47.6%, open_interest>0 on 78.4% of usable quotes). The
  brief's warning stands: sizes are **unverified** provenance (no venue timestamps/source).
- **Timestamps:** **the file has NO timestamp columns** (only `date`, day granularity). So
  "no quote timestamp later than the purported observation" **cannot be verified** — it is
  structurally absent; README says 4:00 PM ET EOD snapshot (unverified claim). Reported
  explicitly as required.
- **Underlying closes:** all 247 `dates.csv` spot anchors equal the **prior-session raw SPY
  close from our own Dolt stocks `ohlcv` exactly (max |diff| $0.000, 247/247)**; the Yahoo
  series in `underlying_daily_long.parquet` differs by up to $3.01 (its 2024-02-14 is off).
  Anchors are therefore correct prior closes.
- **Quote usability:** ok = 2,021,543 rows (88.2%); bad 271,257 = 106,797 non-positive/NaN bid
  + 164,460 width > 20% of midpoint; `ask < bid` = 0; NaN ask = 0. Manual example of a
  correctly-flagged bad quote: 2024-05-22 exit front Call K=540 has bid 0.02 / ask 0.03
  (width 40% of mid → ok=False). No filter was changed after inspection.

## 4. What this does and does not show

- **Coverage only.** The new public SPY-2024 file supplies the exact originally chosen
  four-leg identities for **89/89** entry dates (no missing contracts), with usable entry
  quotes on 84/89 and all eight displayed quotes usable on 63/89. Independently re-selecting
  from the new file (247 potential windows, old prior-close spot anchors, no substitution on
  failure) yields usable entries 227/247 and all-eight usable 135/247.
- **Not executable intraday evidence:** EOD date-level snapshot, no timestamps, sizes/README
  unverified, one holiday anomaly; no P&L, no strategy change, no full-dataset download.
- Fallbacks named in the brief (optionsDX full chains; Cboe DataShop one-minute NBBO+sizes)
  were **not** pursued (no account/purchase); the local pilot does not need them yet.

## 5. Files (all under `backtests/spy_2024_pilot_20261220/`)

`options_2024.parquet` (56.9 MB) · `pilot_result.json` · `original_audit.csv` ·
`fresh_audit.csv` · `pilot_run_stdout.txt` · `verify_out.txt` · `manual_checks.py` ·
`manual_checks_out.txt` · `spot_anchor_check.csv` · plus the unmodified US_Events bundle
(`pilot.py`, `verify.py`, `dates.csv`, `original.csv`, `events.csv`, `spy.csv`, …).
