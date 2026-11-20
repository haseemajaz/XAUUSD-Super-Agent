@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>&1
if not errorlevel 1 (
  py -3 serve_browser.py
) else (
  python serve_browser.py
)
echo.
echo The browser server has stopped. If Python was not found, install Python 3 first.
pause
