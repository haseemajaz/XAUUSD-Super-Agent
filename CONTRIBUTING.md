# Contributing

Thanks for looking. Two things matter more than anything else here:

1. **The research-only boundary is absolute.** This project has no
   trade-execution path — no `order_send`, `execution_enabled`
   hard-coded `False` — and it stays that way. Pull requests that
   add order submission, position management, or any route from a
   signal to a broker action will be closed without merge,
   however well written. The same applies to changes that weaken
   the honesty classification (a partially verified packet must
   never be presented as verified).
2. **Never paste secrets** into issues or pull requests: no webhook
   URLs (the path often carries a token), no MT5 logins/passwords,
   no `.env` contents, no database files. See
   [SECURITY.md](SECURITY.md) for private reporting.

## Before you open an issue

Run the read-only self-check and include its output (it prints no
secrets):

```bat
cd xauusd_super_agent_research_v2.5.135
.venv\Scripts\python.exe doctor_cli.py
```

Say which version you run (`build_info.py`), your Python version,
and whether MetaTrader 5 was connected.

## Development

- Python 3.12. Dependencies are pinned exactly in
  `requirements.txt` / `requirements-dev.txt`; bump deliberately
  and re-run the full suite plus `pip-audit`.
- The gate is the full suite, from the project folder:
  `python -m unittest discover -s tests`, plus the ruff gate
  (`python check_lint.py`, E9/F must be 0) and the Node suites
  (`node --test tests/*.test.cjs`).
- New tests go in the motivating release's bundle file
  (`tests/test_v25xxx_bundle_*.py`); add the module to
  `tests/INDEX.md` — a guard test enforces coverage.
- CI (`.github/workflows/ci.yml`) mirrors the local gates; a green
  local run should mean a green CI run.
