@echo off
setlocal
title Repair XAUUSD Super Agent Environment
color 0E
cd /d "%~dp0"

echo.
echo ============================================================
echo   XAUUSD Super Agent - Environment Repair
echo ============================================================
echo.
echo This removes only the private .venv dependency folder.
echo Project files, settings, research data, and MT5 are not removed.
echo.
echo Close other XAUUSD Super Agent and Python windows before continuing.
pause

if exist ".venv" (
  echo Removing damaged .venv...
  rmdir /s /q ".venv"
  if exist ".venv" (
    echo.
    echo [ERROR] Windows is still locking .venv.
    echo Restart Windows, then run this repair before opening Super Agent.
    pause
    exit /b 1
  )
)

call SETUP_WINDOWS.bat
exit /b %errorlevel%