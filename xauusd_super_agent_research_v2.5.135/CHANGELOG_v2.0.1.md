# Changelog — XAUUSD Super Agent v2.0.1

## Windows installer repair

- Removed the in-place pip self-upgrade that could fail with Windows
  `WinError 32` while pip was uninstalling its own active files.
- Detects partial `~ip` folders left by an interrupted pip upgrade.
- Automatically rebuilds damaged or incompatible `.venv` environments.
- Verifies a real 64-bit Python 3.11 or 3.12 runtime.
- Retries dependency installation up to three times.
- Verifies MetaTrader5, pandas, NumPy, SciPy, and Flask imports.
- Runs `pip check` before declaring setup complete.
- Adds `REPAIR_WINDOWS_ENVIRONMENT.bat` for a one-click clean dependency
  rebuild without deleting project files or research data.