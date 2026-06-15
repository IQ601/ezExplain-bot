@echo off
cd /d "%~dp0"
echo Starting EzExplain Bot...
echo.
python bot.py
if %errorlevel% neq 0 (
    echo.
    echo Bot exited with error code %errorlevel%
    pause
)
