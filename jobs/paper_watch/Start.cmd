@echo off
cd /d "%~dp0"
set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
"%PY%" -B -c "import monitor, dashboard, pyarrow" || goto failed
if exist board.html start "" "%~dp0board.html"
"%PY%" -B -u daily.py
if not errorlevel 1 exit /b
:failed
pause
