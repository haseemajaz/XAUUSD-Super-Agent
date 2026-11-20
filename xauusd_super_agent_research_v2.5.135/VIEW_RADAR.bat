@echo off
title XAUUSD Super Agent - Upcoming Trade Radar
if not exist ".venv\Scripts\python.exe" (
  echo [SETUP] Private Python environment not found. Run SETUP_WINDOWS.bat first.
  pause
  exit /b 1
)
.venv\Scripts\python.exe view_radar.py
pause