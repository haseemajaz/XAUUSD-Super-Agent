# v2.5.126 — readable, accessible connection help

## Interface improvements
- Explicit Connection help entry point in the dashboard feed banner, usable in unavailable and verified states.
- Native HTML dialog with an accessible name/description, top Close and bottom Return actions, keyboard focus, Escape dismissal and native modal background isolation.
- Responsive 14–28px typography, clear step hierarchy, status and research-only callouts, both themes and vertically scrolling small-screen layouts.
- Current feed-banner text is copied as literal text; changed status is politely announced without stealing focus. No HTML interpretation, added requests, timers, stored preferences or research-state mutation.
- Help is never automatically opened. Status recovery does not dismiss an intentionally open help window.
- Native open/close fallback works without the optional helper; fallback copy points readers to the feed banner instead of claiming a verified state.
- Troubleshooting no longer asks users to enable algorithmic trading or promises a fixed retry interval.

## Delivery
Complete source-based app, retained docs/assets/tests/launchers, current Start Here guide, this changelog, validation report, preview, reproducible UI test harness and audit evidence. No previous ZIP or patch is required. Python, dependency setup and a separate broker-supported MT5 terminal remain prerequisites.

## Scope
Only dashboard presentation, build identity, release/version test expectations and documentation changed. No research algorithm, backend endpoint, risk rule, freshness gate, launcher or order/execution implementation changed. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain unverified.
