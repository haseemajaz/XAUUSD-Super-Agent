# Market snapshot revision — start here

This single bundle includes the complete desktop source and the separate browser edition. No previous ZIP or patch is required. For desktop setup, follow `START_HERE_v2.5.135.md`; for the browser edition, read `../START_HERE.md`. The research engine retains its v2.5.135 identifier. Extract into a fresh folder after stopping the app and backing up runtime data.

## Desktop market snapshot

- A first completed scan has no previous completed scan: the dashboard now shows the comparison as unavailable, not as a measured zero. The server publishes a new `change_baseline_known` boolean; the dashboard needs the updated server and UI together. A missing flag from an older server fails safely as unavailable.
- Invalid or absent comparison values no longer masquerade as zero or prevent the rest of a valid snapshot from rendering. A genuine numeric zero remains visible. Comparisons are rounded and the preceding completed scan can be separated by gaps.
- The snapshot uses the validated publication scan count and validates the server-local clock string. Prices and spread may be rounded; unusually small or large values may use scientific notation. These are display changes, not a change to quote or strategy calculations.
- The web panel has a clearer unavailable warning, larger change text and wrapping in light and dark themes. Existing account and history revisions remain included; see `START_HERE_LEGACY_ACCOUNT.md` and `START_HERE_DESKTOP_HISTORY.md`.

## Important limits

The browser edition uses separate indicative public reference data; it is not the MT5 scanner. The desktop app is source-based, not a Windows installer, and requires Python, dependencies and MT5 setup. This revision was tested with synthetic fixtures, mocked GUI widgets and local endpoint clients; it was not tested with native Windows/MT5, a real broker or a live account. It is research/shadow software; execution remains disabled. No guarantee of availability, accuracy or profitability. See `../AUDIT_AND_VALIDATION.md` for exact scope.
