# LAST30 × opening-drive variants — frozen probe (2026-12-18)

Base: strategies/last30_overnight_spec.md (R30 = close 15:59 / close 15:29 − 1 < 0 → buy 15:59 close).
Variants now ask whether the OPENING DRIVE of the next session (or the signal day) adds exit/entry value:
  A. Exit timing: 09:30 open (base) vs 09:34, 09:44, 09:59, 10:29, 10:59, next 15:59 close.
  B. Signal-day opening drive split: first30 > 0 vs < 0.
  C. Next-open gap sign split (gap-up vs gap-down nights), exit at open vs hold to 09:59.
Cost 2bp round trip. Data: 1m LSE, 5 symbols, 2017-2026.
Report: backtests/last30_opening_drive_report.md
