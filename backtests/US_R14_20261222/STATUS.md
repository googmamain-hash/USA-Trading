# US-R14 — STATUS

Started: 2026-12-22 00:20 IST. Updated: 2026-12-22 01:20 IST. Owner: Hermes. Workdir: `C:/USA Trading/backtests/US_R14_20261222`.
Scope: offline paper research; new files only in this folder; no broker/orders/schedules/production edits.

| Stage | State | Notes |
|---|---|---|
| 0. Setup / read inputs | DONE | AGENTS.md, TimingReview (README, timing.py, breadth.py, CSVs) read; FeedReview receipts + paper_watch evidence read |
| 1. Reproduce + audit | DONE | stage1_repro.py → exact vs reference (max diff 0.005 rounding); 11,848 / 7,876 / 13,651 / 2,236 / 2,483 of 2,511; stage1_audit.py → stage1_audit.txt |
| 2. Frozen rules (A: PEAD volume filter; B: LAST30 20% cap) | DONE | FROZEN_RULES.md wrote first; stage2_frozen_tests.py → both **NOT SUPPORTED** (A: filter HAC 1.83, only 117 fails; B: CAP net lower both halves, DD lower but matched by cash control) |
| 3. Data/timestamp/ops audit + offline tests + TTM requirements | DONE | stage3_audit.py → stage3_audit.{txt,json}; test_offline_regressions.py 26/26 OK; iso paper_watch 111 tests OK; TTM_REQUIREMENTS.md; TTM/BCCS BLOCKED |
| 4. REPORT.md + run tests | DONE | REPORT.md written; tests run (26 + 111 pass) |

Blocked: **TTM / BCCS** (NSE strategies; no valid inputs here, no NSE work allowed) — see TTM_REQUIREMENTS.md.
Open observations (not changed): pre-close job 380180734503 never ran yet (next 01:25 IST 12-22; its "latest bar ≤ 15:54/15:24" estimate is not exact); 09:40 capture failure fixed by V13.2 Python-3.12 pin but unverified until next run 12-22 09:40 ET; 1550 capture never ran yet; interval VIX/VIX3M (Yahoo) unavailable → regime INPUT GAP on 12-21.

Resume:
```
cd "C:/USA Trading/backtests/US_R14_20261222"
PY="C:/Users/HOME/AppData/Local/hermes/hermes-agent/venv/Scripts/python.exe"
$PY stage1_repro.py && $PY stage1_compare.py && $PY stage1_audit.py
$PY stage2_frozen_tests.py && $PY stage3_audit.py
$PY -m unittest -v test_offline_regressions
(cd iso/jobs/paper_watch && $PY -B -m unittest discover)
```
