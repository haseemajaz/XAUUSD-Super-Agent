@echo off
setlocal
cd /d "%~dp0"
title XAUUSD Super Agent - Release Builder
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" build_release.py %*
) else (
  python build_release.py %*
)
if errorlevel 1 (
  echo [ERROR] Release build failed. See output above.
  pause
  exit /b 1
)
echo Release build complete.
pause
