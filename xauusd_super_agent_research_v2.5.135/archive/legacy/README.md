# Retired legacy code

`dashboard.py` — ANSI terminal dashboard (393 LOC), retired in v2.5.136 (Step 1).

Why: no production module imports it. The standalone scanner uses the Tkinter `gui_dashboard.py`; the web UI is served by `server.py`. Keeping it in the shipping tree meant account-presentation fixes were applied to a screen no entry point can reach. The module is preserved here, unmodified from v2.5.135, and its two render tests in `tests/test_legacy_account_presentation.py` (ConsoleTests) now load it from this location with unchanged assertions, so the archived code stays verified. To revive it as a `--no-gui` fallback, move it back to the project root and restore the plain `import dashboard` in those tests.
