@echo off
setlocal
cd /d "%~dp0"

rem XAUUSD Studio is served by the same Super Agent process.
rem Start the server when it is not already listening.
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:5000/api/ping -TimeoutSec 1 | Out-Null; exit 0 } catch { exit 1 }"
if errorlevel 1 (
  start "XAUUSD Super Agent Server" cmd /c START.bat
  timeout /t 5 /nobreak >nul
)

where msedge.exe >nul 2>&1
if not errorlevel 1 (
  start "" msedge.exe --app=http://127.0.0.1:5000/terminal
) else (
  start "" http://127.0.0.1:5000/terminal
)