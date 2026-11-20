# Desktop account display revision

This is the complete source-based desktop application with the earlier history enhancement and an account-panel correction. Start setup with `START_HERE_v2.5.135.md`; no previous package or patch is needed. The engine version remains v2.5.135; the new bundle revision changes presentation, not research calculations or execution restrictions.

## Main web dashboard: account snapshot

The account panel no longer assumes account balances, equity, P&L and free margin are in USD. It shows the broker-reported account currency, without conversion. If that label is missing or fails basic validation, the panel says currency is unavailable rather than guessing. Missing or invalid account amounts are displayed as unavailable. Unavailable/stale feed snapshots clear both amounts and currency. Values may be rounded; verify the exact values in the broker terminal. Very small and large amounts use scientific notation instead of displaying an apparent zero or an excessively long number.

The Hide/Show control only masks amounts on this screen; it is not access control, and the currency label remains visible. It resets on reload. The previous session-history search and direction controls remain included; see `START_HERE_DESKTOP_HISTORY.md`.

**Later bundle update:** The older terminal dashboard (`dashboard.py`) and Tk GUI (`gui_dashboard.py`) were subsequently updated to display account currency without assuming dollars. See `START_HERE_LEGACY_ACCOUNT.md` for scope and remaining limitations. Verify exact currency and amounts in MT5. Native Windows/MT5, actual broker behavior and the complete desktop regression suite were not tested for this revision. Research/shadow only; execution remains disabled.
