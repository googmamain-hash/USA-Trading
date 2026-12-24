# US-R16–18 — STATUS (FINAL)

Started: 2026-12-22T17:45+05:30. Completed: 2026-12-22. Owner: Hermes.
Workdir: `C:/USA Trading/backtests/US_R18_review` (new; all writes here only).
Scope honoured: offline; read-only on existing project files; R15 untouched; no network, orders,
credentials, broker, alerts, schedules, NSE, monitor, install or production changes.

| Stage | State | Evidence |
|---|---|---|
| 0. Read `C:\USA Trading\AGENTS.md`, create folder, save STATUS immediately | DONE | this folder; initial STATUS saved before work |
| 1. Reusable runner around `US_R15_20261222/pead_shadow.py` | DONE | `pead_r18_runner.py`: fresh input auto-built from local parquet for supplied completed session; complete SPY benchmark required; stale/missing/gap rows fail closed with no state write; separate immutable forward boundary minimum **2026-12-22** (strictly after Dec 21 2026) |
| 2. Synthetic tests | DONE | `test_r18_runner.py` 17/17 **OK** (`tests_r18_runner_run.out`); covers data gaps, reruns, no lookahead, historical-replay separation, boundary immutability |
| 3. Real local runner checks | DONE | 2026-12-21 → `SPY_BENCHMARK_INCOMPLETE` (SPY ends 2026-12-18); 2026-12-18 → `OK`, 0 signals/0 positions, boundary 2026-12-22; rerun byte-identical; 2026-12-22/23 stale fail closed; see `reports/` |
| 4. Independent saved-file audit: SPY option quotes + VIX/VIX3M | DONE | `audit_saved_quotes_vix.py` exit 0 → `saved_quotes_vix_audit.json`; exact schema/gaps recorded in REPORT |
| 5. `REPORT.md` with test commands/results | DONE | `REPORT.md` |

Key numbers:
- Tests: `Ran 17 tests in ~2.3s — OK` (0 failures/errors).
- Real forward boundary state: `shadow_state/state.json` has `schema=pead_shadow_v1`,
  `asof=2026-12-18`, `forward_start=2026-12-22`, **0 positions**, ledger empty (sha256
  `e3b0c442…b855`), state sha256 `6b634d99…8dc7`. No entries or forward observations.
- SPY option quotes saved files: partial only — OHLC tape through 2026-12-15 (no bid/ask/OI/IV);
  one 2026-12-21 20:50:34Z snapshot with 2 OTM SPY puts (716/727) + 2 SPXW; chains metadata only;
  2020–2025 EOD snapshots in backtests (2025 ends 2025-12-12); no 12-16..12-18 or 12-22 SPY quotes.
- VIX/VIX3M: daily files complete through 2026-12-18 (243/243 2026 sessions); last VIX 17.39,
  VIX3M 20.29; no 2026-12-21/22; no intraday VIX/VIX3M anywhere under data; backups end 12-16.

No production changes. No simulated entries presented as actual observations.
