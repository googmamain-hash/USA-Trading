@echo off
REM ===========================================================================
REM  OPTIONAL Windows schedule definition for the read-only options quote
REM  collector (backtests\local_ai_20261220\collector).
REM
REM  THIS FILE WAS NEVER EXECUTED by the build.  Persistent scheduling is
REM  DISABLED until the user explicitly approves it, and live capture is not
REM  activated (the consolidated quote entitlement is missing - see README.md).
REM
REM  Usage:
REM      schedule.example.cmd            - print the commands only (safe)
REM      schedule.example.cmd register   - actually register the two tasks
REM      schedule.example.cmd remove     - delete them again
REM ===========================================================================
setlocal

set "PY=C:\Users\HOME\AppData\Local\hermes\hermes-agent\venv\Scripts\python.exe"
set "DIR=C:\USA Trading\backtests\local_ai_20261220\collector"

REM Entry-window run: starts 09:39 ET (subscribes before 09:40), captures the
REM 09:40:00 window, then exits.  Fixtures only, output under collector\dry_run.
set "CMD1=%PY% "%DIR%\collector.py" --provider fixture --window 094000 --out "%DIR%\dry_run""

REM Exit-window run: starts 15:49 ET, captures the 15:50:00 window (it picks
REM the exact opening contracts up from the 09:40 raw snapshot), then exits.
set "CMD2=%PY% "%DIR%\collector.py" --provider fixture --window 155000 --out "%DIR%\dry_run""

if /I "%~1"=="register" goto register
if /I "%~1"=="remove" goto remove

echo [example - NOT registered] entry window:
echo   schtasks /Create /TN "local_ai_quotes_0940" /TR "%CMD1%" /SC WEEKDAYS /ST 09:39 /F
echo [example - NOT registered] exit window:
echo   schtasks /Create /TN "local_ai_quotes_1550" /TR "%CMD2%" /SC WEEKDAYS /ST 15:49 /F
echo.
echo Nothing was scheduled.  Run with "register" only after explicit approval,
echo and switch --provider/--out only once an authorized quote source exists.
goto :eof

:register
schtasks /Create /TN "local_ai_quotes_0940" /TR "%CMD1%" /SC WEEKDAYS /ST 09:39 /F
schtasks /Create /TN "local_ai_quotes_1550" /TR "%CMD2%" /SC WEEKDAYS /ST 15:49 /F
echo Registered (fixture/dry-run only).  Remove with: %~nx0 remove
goto :eof

:remove
schtasks /Delete /TN "local_ai_quotes_0940" /F
schtasks /Delete /TN "local_ai_quotes_1550" /F
echo Removed.
goto :eof
