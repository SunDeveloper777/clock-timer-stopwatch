@echo off
cd /d "%~dp0"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "clock_timer_stopwatch.py"
) else (
    start "" python "clock_timer_stopwatch.py"
)
