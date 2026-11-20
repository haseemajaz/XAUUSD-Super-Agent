@echo off
setlocal EnableExtensions EnableDelayedExpansion
title XAUUSD Super Agent - Windows Setup
color 0B
cd /d "%~dp0"

echo.
echo ============================================================
echo   XAUUSD Super Agent - Windows Environment Setup v2.0.1
echo ============================================================
echo.

set "PY_CMD="
del /q ".python_runtime_ok" >nul 2>&1

REM Prefer a real 64-bit Python 3.12 runtime. The marker avoids false
REM detection from the Microsoft Store/Windows launcher placeholder.
py -3.12 -c "import struct; from pathlib import Path; assert struct.calcsize('P')*8 == 64; Path('.python_runtime_ok').write_text('312')" >nul 2>&1
if exist ".python_runtime_ok" set "PY_CMD=py -3.12"

if not defined PY_CMD (
  del /q ".python_runtime_ok" >nul 2>&1
  py -3.11 -c "import struct; from pathlib import Path; assert struct.calcsize('P')*8 == 64; Path('.python_runtime_ok').write_text('311')" >nul 2>&1
  if exist ".python_runtime_ok" set "PY_CMD=py -3.11"
)

if not defined PY_CMD (
  del /q ".python_runtime_ok" >nul 2>&1
  python -c "import sys,struct; from pathlib import Path; assert sys.version_info[:2] in ((3,11),(3,12)) and struct.calcsize('P')*8 == 64; Path('.python_runtime_ok').write_text('default')" >nul 2>&1
  if exist ".python_runtime_ok" set "PY_CMD=python"
)

del /q ".python_runtime_ok" >nul 2>&1

if not defined PY_CMD (
  echo [NOTICE] Compatible 64-bit Python 3.11 or 3.12 was not found.
  echo.
  set /p INSTALL_PY="Install 64-bit Python 3.12 now? (Y/N): "
  if /I not "!INSTALL_PY!"=="Y" goto :no_python
  py install 3.12
  if errorlevel 1 goto :no_python
  py -3.12 -c "import struct; assert struct.calcsize('P')*8 == 64" >nul 2>&1
  if errorlevel 1 goto :no_python
  set "PY_CMD=py -3.12"
)

echo [1/4] Checking the private Python environment...
set "REBUILD=0"
if not exist ".venv\Scripts\python.exe" set "REBUILD=1"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -c "import sys; assert sys.version_info[:2] in ((3,11),(3,12))" >nul 2>&1
  if errorlevel 1 set "REBUILD=1"
  ".venv\Scripts\python.exe" -m pip --version >nul 2>&1
  if errorlevel 1 set "REBUILD=1"
)

REM A failed pip self-upgrade leaves folders such as ~ip and ~ip-*.dist-info.
REM Rebuild the venv instead of trying to repair files that Windows may lock.
if exist ".venv\Lib\site-packages\~ip*" set "REBUILD=1"

if "!REBUILD!"=="1" (
  if exist ".venv" (
    echo       Removing incomplete or damaged .venv...
    rmdir /s /q ".venv" >nul 2>&1
    if exist ".venv" goto :venv_locked
  )
  echo       Creating .venv with %PY_CMD%...
  %PY_CMD% -m venv ".venv"
  if errorlevel 1 goto :venv_failed
)
if not exist ".venv\Scripts\python.exe" goto :venv_failed

echo [2/4] Verifying installer tools...
REM Do not upgrade pip from inside the running venv. On some Windows systems
REM antivirus/indexing locks pip files during self-uninstall and causes WinError 32.
".venv\Scripts\python.exe" -m pip --version
if errorlevel 1 goto :pip_failed

echo [3/4] Installing project requirements...
set /a INSTALL_TRY=1
:install_requirements
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-input -r requirements.txt
if not errorlevel 1 goto :verify
if !INSTALL_TRY! GEQ 3 goto :requirements_failed
set /a INSTALL_TRY+=1
echo.
echo       Install attempt !INSTALL_TRY!/3 after a short wait...
timeout /t 4 /nobreak >nul
goto :install_requirements

:verify
echo [4/5] Verifying MT5 and application modules...
".venv\Scripts\python.exe" -c "import MetaTrader5 as mt5; import pandas,numpy,scipy,flask; print('MetaTrader5 module OK:', mt5.__version__); print('Application dependencies OK')"
if errorlevel 1 goto :requirements_failed
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto :requirements_failed

echo [5/5] Auditing pinned dependencies for known vulnerabilities...
REM pip-audit checks the exact pins in requirements.txt against the
REM vulnerability database. A failure here is a warning, not a setup
REM failure: pip-audit needs network access and its own resolver venv,
REM which some locked-down machines block. If it reports actual
REM vulnerabilities, do not use this install until they are fixed.
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check --no-input "pip-audit==2.10.1" >nul 2>&1
if errorlevel 1 (
  echo [WARN] pip-audit could not be installed; dependency audit skipped.
) else (
  ".venv\Scripts\python.exe" -m pip_audit -r requirements.txt
  if errorlevel 1 echo [WARN] pip-audit reported findings or could not complete; see output above.
)

echo.
echo ============================================================
echo   SETUP COMPLETE
 echo ============================================================
echo Open and log in to MetaTrader 5, then run START.bat.
pause
exit /b 0

:no_python
echo.
echo [ERROR] 64-bit Python 3.11 or 3.12 is required.
echo Install it manually, then run SETUP_WINDOWS.bat again.
pause
exit /b 1

:venv_locked
echo.
echo [ERROR] The existing .venv is locked by another process.
echo Close every XAUUSD Super Agent window and Command Prompt using this folder,
echo then delete the .venv folder and run SETUP_WINDOWS.bat again.
pause
exit /b 1

:venv_failed
echo.
echo [ERROR] The private Python environment could not be created.
echo Close running Python processes, delete .venv, and retry.
pause
exit /b 1

:pip_failed
echo.
echo [ERROR] pip in .venv is damaged.
echo Close running XAUUSD/Python windows, delete .venv, and rerun this setup.
pause
exit /b 1

:requirements_failed
echo.
echo [ERROR] Requirements did not install or verify after three attempts.
echo Confirm internet access and that MetaTrader 5 and Python are both 64-bit.
echo If a file-lock error appears, restart Windows, delete .venv, and retry.
pause
exit /b 1
