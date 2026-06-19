@echo off
setlocal enabledelayedexpansion
cd /d "%~dp0"
title EzExplain Bot

:: ── Colors (simple, no box chars with [ brackets) ──────────────────────────
set "GREEN=[92m"
set "YELLOW=[93m"
set "RED=[91m"
set "CYAN=[96m"
set "BOLD=[1m"
set "RESET=[0m"

echo ===== EzExplain Bot Launcher =====
echo.

:: ── 1. Find Python 3.12+ ───────────────────────────────────────────────────
set PYTHON=

:: 1a. Venv Python (fast path)
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -c "import sys; exit(0 if sys.version_info >= (3,12) else 1)" 2>nul
    if !errorlevel! equ 0 (
        set PYTHON=.venv\Scripts\python.exe
        echo [OK] Using venv Python 3.12+
    )
)

:: 1b. Python launcher
if not defined PYTHON (
    py -3.12 -c "import sys; exit(0)" 2>nul
    if !errorlevel! equ 0 (
        set PYTHON=py -3.12
        echo [OK] Found Python 3.12 via launcher
    )
)

:: 1c. System python
if not defined PYTHON (
    python -c "import sys; exit(0 if sys.version_info >= (3,12) else 1)" 2>nul
    if !errorlevel! equ 0 (
        set PYTHON=python
        echo [OK] System Python 3.12+
    )
)

if not defined PYTHON (
    echo [FAIL] Python 3.12+ not found.
    echo        Install from: https://www.python.org/downloads/
    pause
    exit /b 1
)
echo.

:: ── 2. Ensure venv exists ──────────────────────────────────────────────────
if not exist ".venv\Scripts\python.exe" (
    echo [..] Creating virtual environment ...
    %PYTHON% -m venv .venv
    if !errorlevel! neq 0 (
        echo [FAIL] Failed to create virtual environment.
        pause
        exit /b 1
    )
    set PYTHON=.venv\Scripts\python.exe
    echo [OK] Virtual environment created
    echo.
)

:: ── 3. Ensure pip is up to date ────────────────────────────────────────────
echo [..] Upgrading pip ...
%PYTHON% -m pip install --upgrade pip --quiet
if !errorlevel! equ 0 (
    echo [OK] pip ready
) else (
    echo [WARN] pip upgrade skipped
)
echo.

:: ── 4. Install dependencies if missing ─────────────────────────────────────
echo [..] Checking dependencies ...
%PYTHON% -c "import telegram, groq, pydantic, aiosqlite, structlog, httpx" 2>nul
if !errorlevel! neq 0 (
    echo [..] Installing dependencies ...
    %PYTHON% -m pip install -e ".[dev]"
    if !errorlevel! neq 0 (
        echo [FAIL] Dependency installation failed.
        pause
        exit /b 1
    )
    echo [OK] Dependencies installed
) else (
    echo [OK] Dependencies up to date
)
echo.

:: ── 5. Check .env ─────────────────────────────────────────────────────────
if not exist ".env" (
    echo [FAIL] No .env file found.
    if exist ".env.example" (
        echo        Run: copy .env.example .env
    ) else (
        echo        Create one with TELEGRAM_TOKEN and GROQ_API_KEY
    )
    pause
    exit /b 1
)

findstr /b "TELEGRAM_TOKEN=your_" ".env" >nul 2>&1
if !errorlevel! equ 0 (
    echo [FAIL] TELEGRAM_TOKEN is still the placeholder.
    echo        Edit .env and set your real token from @BotFather.
    pause
    exit /b 1
)

findstr /b "GROQ_API_KEY=your_" ".env" >nul 2>&1
if !errorlevel! equ 0 (
    echo [FAIL] GROQ_API_KEY is still the placeholder.
    echo        Edit .env and set your real key from console.groq.com.
    pause
    exit /b 1
)
echo [OK] .env configured
echo.

:: ── 6. Ensure data directory ───────────────────────────────────────────────
if not exist "data" (
    mkdir data >nul 2>&1
    echo [OK] Created data directory
    echo.
)

:: ── 7. Launch bot ──────────────────────────────────────────────────────────
echo ===== Starting EzExplain Bot ... =====
echo.
%PYTHON% -c "from config import settings; t=settings.telegram_token; print('  Bot token: '+t[:6]+'...'+t[-4:])" 2>nul
echo   Stop: Ctrl+C in this window
echo.

%PYTHON% bot.py
set EXIT_CODE=%errorlevel%

echo.
if %EXIT_CODE% neq 0 (
    echo [FAIL] Bot exited with code %EXIT_CODE%
    echo.
    echo   Troubleshooting:
    if %EXIT_CODE% equ 1 echo   - Check your .env tokens and internet connection
    echo   - Scroll up to see any error messages
    echo.
    pause
) else (
    echo [OK] Bot stopped cleanly
    timeout /t 2 >nul
)

endlocal
exit /b %EXIT_CODE%
