# US-R15 — STATUS (FINAL)

Started: 2026-12-22. Completed: 2026-12-22. Owner: Hermes.
Workdir: `C:/USA Trading/backtests/US_R15_20261222`.
Scope honoured: offline; read-only on all existing files; new files only in this folder; no NSE
work, network, credentials, accounts, broker, orders, notifications, installs, schedules or
production/monitor changes. No monitoring jobs touched.

| Stage | State | Notes |
|---|---|---|
| 0. Setup / read inputs | DONE | AGENTS.md, R14 REPORT, paper_watch lab/regime/simulator/books/scanner/README, pead_us_paper, data files read |
| 1. R14 TTM/BCCS correction + read-only replay audit | DONE | `STAGE1_RULES.md` corrects R14 (US SPY TTM/BCCS exist in lab.py; NSE TTM/BCCS is the other system). `stage1_replay_audit.py` → `stage1_audit_2026-12-21.{json,txt}`: primary **INPUT_GAP_MISSING_VIX_VIX3M** (price bar fresh 66.5 s; intraday VIX/VIX3M empty; daily 2026-12-18); all 5 arms GAP; 0 positions, 0 unpriced; 68 SPY receipts audited, 67 stale-leg flagged, 0 fresh legs overall. `test_stage1_audit.py` 20/20 OK |
| 2. PEAD R14 reproduction + 7759/51/66 split + concentration | DONE | `stage2_pead_audit.py`; exact R14 reconciliation; **7,759 PASS / 51 valid FAIL / 66 UNKNOWN**; outputs `stage2_*.csv/json` + `stage2_run.out`; `test_stage2_outputs.py` 3/3 OK |
| 3. Standalone forward-only PEAD paper shadow | DONE | `pead_shadow.py`, `pead_historical_replay.py` (separate), `stage3_prepare_input.py`, `STAGE3_SHADOW_SPEC.md`; local snapshot as_of 2026-12-18: 503 future bar rows ignored, 29 historical rejected, 2 weak ignored, 2 signals CCL/DRI PENDING_ENTRY (entry 2026-12-21, exit 2027-01-05), no entry filled; idempotent hashes verified; `test_stage3_shadow.py` 13/13 OK |
| 4. REPORT.md + tests + CSVs | DONE | `REPORT.md`, `tests_run.out` (36/36 OK), all deliverable files under this folder. Not scheduled or deployed |

Key numbers:
- Stage 1: 2026-12-21 decision LOCKED 10:31:06 ET, UNKNOWN/CASH; missing intraday VIX/VIX3M bar,
  and separately 67/68 SPY receipts stale-leg (0 fresh legs).
- Stage 2 (5 bp, retrospective): VOL_PASS n=7,759 mean +17.921 bp, eq-date 21.732, HAC10 1.834,
  halves 29.155/6.913, win 50.52%, PF 1.094, port DD −24.61%; VOL_ELIGIBLE n=7,810 mean 16.712,
  HAC 1.758; VOL_FAIL_VALID n=51 mean −167.236 (median −84.16; −33.65 after dropping worst 5);
  VOL_UNKNOWN n=66 mean +65.883 (65/66 in 2015 short-history). PASS−ELIGIBLE eq-date +0.517 bp
  HAC 1.173; PASS−FAIL_VALID eq-date +14.584 HAC 2.180 (1.775 at 10 bp; paired HAC 1.674).
  Frozen Rule A gate: **NOT SUPPORTED**; no tuning. SPY B&H 2015-01-02..2026-11-30 +256.77%.
  Logged and fixed intermediate baseline bug (10,074.7/10,052.6 bp → 74.73/52.60 bp).
- Stage 3: shadow state has 2 pending signals from local data as_of 2026-12-18 (CCL +6.51%,
  DRI +5.99%); no fills, no forward evidence. Historical replay separate: 4 events / 2 dates
  (in-sample, tiny), writes no shadow state.

No blockers. Resume/verify: see REPORT.md "Reproduce" (3 commands + 36 offline tests).
