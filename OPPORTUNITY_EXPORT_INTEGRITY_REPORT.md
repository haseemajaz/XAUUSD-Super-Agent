# Opportunity export and publication integrity

## Scope

This revision builds on the previous complete ZIP. It improves the desktop dashboard Opportunity Radar CSV endpoint, publication availability, summary endpoint, and export interface. It does not change the opportunity-scanner calculations, signal scoring, broker connection, browser-edition provider, or disabled execution controls.

## Findings and changes

- The previous CSV route could emit formula-like text unchanged, silently index a malformed entry-zone string, or fail while processing malformed rows. Synthetic tests reproduced these cases; they do not establish that real broker data was malformed or that an attack occurred.
- The server now checks the shape and types of **exported** fields before returning any CSV. If an item, context mapping, entry pair, blocker list, text field or numeric field is malformed, it returns HTTP 422 JSON and produces no partial CSV. An unavailable or stale live view still returns 503. Valid empty lists produce a header-only CSV. Missing or null optional fields are blank; in particular, a missing blockers list and an explicitly empty one both export as blank. Blanks do not prove a value or absence of blockers. This is type/shape validation, not validation of trading levels, directions, risk, readiness or market accuracy; finite negative numeric values are preserved, not endorsed.
- CSV column order remains unchanged, numeric Python values retain their string representation without display rounding, and commas, quotes and line breaks are handled by the CSV writer. Text beginning with common formula prefixes `=`, `+`, `-`, or `@` after leading whitespace, or with leading tabs or line breaks, is prefixed with an apostrophe. This deliberately changes those text cells. It is defense-in-depth, **not a guarantee of safe behavior in every spreadsheet or import mode**. Spreadsheets can reinterpret values, alter text or lose numeric precision; check import settings and inspect untrusted files carefully. CSV response headers request no caching and disable MIME sniffing.
- A fresh raw publication with no `opportunities` member is now explicitly marked unavailable rather than conflated with an observed empty list. The normal scanner publishes the member; a publication that omits it is rejected before it can retain an old list through the state update. The dashboard uses the availability marker and disables export. `/api/opportunities` exposes `opportunities_available`; `/api/opportunities/summary` exposes `available` and returns a null total when a fresh scenario list or event item is structurally unavailable. For stale views its historical zero total remains a sentinel accompanied by `ready: false` and `available: false`, not a confirmed empty scan. Summary breakdowns describe raw state/readiness labels, not the dashboard's stricter complete-card classifications.
- The dashboard export remains a full server snapshot rather than the selected filter. An expandable, keyboard-accessible explanation describes blank fields, spreadsheet handling, and precision. Feedback distinguishes preparation, malformed data, stale data, wrong response type, network error, and timeout. Requests are single-flight; a download is canceled if the dashboard feed or scenario list becomes unavailable before completion. The server snapshot can change independently of the screen and is not guaranteed to be the same publication the user was viewing. If enhanced JavaScript is unavailable, the original link still reaches the server-side checks.

## Validation

- The new endpoint/unit tests exercise the real Flask app route with synthetic views, plus an actual synthetic scanner-generated opportunity list, empty and incomplete records, malformed types and entry zones, whole-export rejection, numeric precision and zero, negative numbers, quote/newline round-trip, common formula prefixes, publication absence, and summary behavior. The publication tests also verify that an absent list cannot replace only part of the stored cycle. Tests use synthetic data.
- The complete desktop suite passed **4,151 Python tests** on Linux with test dependencies installed separately. The new Playwright suite passed **200 assertions** across light/dark and 320, 390, 768 and 1280 px, including successful download contents, 422/503, network and timeout feedback, wrong MIME type, duplicate clicks, feed loss during download, availability recovery, overflow, status contrast, GET-only requests, and the server’s Content Security Policy. Synthetic error-state previews are in `validation_previews/opportunity_export_revision/`.
- Retained desktop browser suites passed **298 overview Radar integrity assertions** and **1,256 other Radar, setup, session and chart assertions**. The separate browser edition passed **11 core tests**, **one launcher test**, **722 retained browser assertions**, and **285 chart-integrity assertions**. A further 218 market-snapshot browser assertions passed. Browser tests intercept requests; no broker is contacted.

Run the new endpoint tests from the desktop folder with its Python dependencies installed:

```sh
python -m unittest discover -s tests -p 'test_opportunity_export_integrity.py'
```

With Node, Playwright and Chromium installed, run the browser suite:

```sh
APP_ROOT="$PWD" EVIDENCE_OUT=/tmp/export-previews node tests/browser_opportunity_export.cjs
```

The browser test defaults to `/usr/local/bin/chromium`; set `CHROMIUM_PATH` if needed.

## Limits

This is targeted defensive work, not a comprehensive security, accessibility, spreadsheet-application, financial, or trading audit. Tests did not open Excel or other spreadsheet products and do not prove their formula-handling behavior. They did not test native Windows, MT5, live providers, a real broker, long-running reliability, profitability or trading safety. Use for research/shadow only; execution remains disabled. Back up existing data and extract to a fresh folder rather than overwriting a running installation. Start with `START_HERE.md`.
