# Deep stabilization and dashboard review — v2.5.92

## Outcome and scope
This release continues from the verified v2.5.91 ZIP (SHA-256 `8f0c9809bb607e586e3ef7fed1cef0e933620bbc7467d774bf8036b84686d9e0`). Its archive CRC, exact membership, and 536 manifest-listed payload hashes were verified before inspection. Hashes establish consistency, not publisher authenticity.

The work addresses reproduced runtime-disposal/ownership gaps and six reproduced dashboard display/refresh defects. The main `dashboard.html` interface also receives a display-only visual/accessibility refresh. No strategy, risk limit, sizing policy, database schema, dependency requirement, runtime data, or historical evidence is changed. The Studio, Backtest & Analytics, and Advanced Radar Lab routes are not redesigned. Existing historical release reports are preserved and describe their own versions, not this release.

This is a downloadable research-software build, not a change to an installed copy. There is no error-free or live-trading-safe certification. Native Windows/MT5 acceptance and authentic broker-data replay remain open.

## 1. Runtime disposal must finish before ownership release
### Confirmed gaps
The scanner's resource cleanup reports ordinary disposal failure with `False`. Its previous outer lifecycle could ignore that result and release the directory lease. Failed signal restoration could similarly leave outstanding process-global obligations. A background feed thread could exit after failed disposal without retaining that disposal obligation in the runtime coordinator. Thread/request drain alone did not prove all native resources were disposed.

### Correction
`RuntimeWorkers.register_cleanup()` registers strong references to cleanup callbacks before resource use. Shutdown cancels work, drains registered threads and requests, attempts every pending cleanup callback, and only then closes the lease. An exact `False` result or any exception means incomplete disposal and prevents lease release. Successful callbacks are remembered and not repeated by later shutdown retries; unsuccessful callbacks remain retryable. The first error remains primary, secondary errors are noted defensively, and interrupts/exits are not converted into success.

A still-registered worker may register an obligation while shutdown drains it. Other late registrations, use after release, and cross-process reuse are refused. Callback execution is outside the condition lock but inside the serialized shutdown boundary.

The synchronous scanner CLI now uses `scanner_runtime()` for the same ownership/disposal boundary. Scanner construction registers its cleanup obligation before acquiring feed/ledger/dashboard resources, retaining partially initialized objects when disposal fails. The outer owner is also retained by its exit registration. `start()` now refuses a clean success result when resource cleanup returned `False` or signal restoration remains incomplete. Existing body exceptions remain primary.

The server scanner thread registers feed disposal before connecting. Its `finally` path attempts disconnect even after early return. A cleanup-only disconnect error is visible; it cannot replace an already escaping body error. The runtime coordinator retains the callback after the thread exits, so a later shutdown retries disposal rather than releasing ownership prematurely.

### Limits
This is a cooperative in-process contract, not proof of hardware/SDK disposal. Callbacks must be bounded and idempotent; Python cannot safely interrupt an arbitrary blocking native cleanup call. A callback that falsely reports success cannot be detected by this interface. Process death, external native resources, and recovery after uncertain persisted outcomes still need independent acceptance tests. Signal restoration must run on a thread allowed by Python's signal rules. Automatic cleanup does not silently repair or overwrite persisted evidence.

## 2. Dashboard defects reproduced against unchanged baseline
The same synthetic browser probes ran against baseline and patched software:

| Probe | Baseline v2.5.91 | Patched v2.5.92 |
| --- | --- | --- |
| Account balance becomes zero | Previous $10,000.00 remains | $0.00 displayed |
| Feed paused after account display | Previous $100.00 remains | Explicit unavailable mark |
| Select a timeframe without candles | Prior timeframe's candles retained | Previous chart cleared |
| New publication omits current candles | Prior publication's candles retained | Previous chart cleared |
| Valid flat-price candles | Non-finite canvas coordinates | Finite, nonzero price extent |
| Three simultaneous refresh calls | Three requests dispatched | One in-flight request |

`dashboard_reproduction.json` and its browser script record these observations. They are synthetic UI checks, not market/backtest/broker evidence.

### Related display hardening
- Account fields require finite numeric values; missing/invalid account objects clear all four values rather than preserving a previous account. A legitimate zero balance is not treated as absent.
- Pausing also clears selected setup, quote-derived state, account values, session/bias/context, stale error text and transient setup notification. Existing freshness and current-signal checks remain in force.
- Draw refuses empty/malformed candle geometry and non-finite/negative volume. Time labels tolerate a missing/non-string timestamp. Invalid selected-level values are not drawn.
- Flat price ranges receive padding. Extreme finite price labels have bounded scientific notation; the grid calculation avoids an intermediate multiplication overflow. Adjacent axis labels are suppressed near the last-price label to avoid overlap.
- A single-flight guard prevents overlapping polls from continuously invalidating each other; the existing abort timeout, freshness watchdog and sequence check remain. Failures release the in-flight flag in `finally`.
- Zero spread is displayed as zero; floating-point spread noise is formatted to at most six decimal places for display only. Stored and API values are not rounded by this change.

## 3. Main dashboard visual and accessibility improvements
- Quiet neutral surfaces, restrained blue navigation, semantic green/red status and higher-contrast supporting text.
- Light/dark colors follow the operating-system preference. Charts redraw after theme or container-size changes.
- Larger readable text and controls, spaced panels and a persistent verified/unavailable feed banner with an explicit research-only/execution-disabled reminder.
- Responsive layouts with the chart first in narrow-screen reading order. All essential quote/account/status information remains available; dense filter rails scroll locally rather than overflowing the page.
- Keyboard activation/focus for existing custom controls, pressed-state annotations, a skip link and descriptive canvas text.
- Hollow-up/solid-down candles and explicit EMA labels. Solid/dashed/dotted EMA lines distinguish series without relying only on color.
- Clearly readable waiting/unavailable states; no fabricated trading results or broker connectivity is embedded in the production interface. Preview images have an explicit synthetic-data label added only by the test harness.

Browser checks cover desktop 1440px and mobile 390px, light/dark themes, disconnected/empty states, all four alternate panels and populated selected-signal layouts. Visual inspection is limited to this main dashboard and synthetic states, not every possible runtime value or the other application routes. Accessibility improvements are not a full WCAG certification or an assistive-technology audit.

## 4. Regression and release gates
The companion evidence ZIP contains raw logs, baseline probes, test scripts, comparisons, screenshots, source inventory, reproduction patch and a machine-readable delivery gate. Passing counts are enforced before delivery:

- Unchanged v2.5.91 baseline: **3,336 tests passed**.
- Patched source, clean staging copy and fresh extraction of the exact final ZIP: **3,377 tests passed** each.
- **5,484 retained replay/matrix scenarios** unchanged, plus **728 retained launcher-fault scenarios** matching their prior independent reference: **6,212 retained scenarios** total.
- **125 new disposal-fault combinations** match an independent expected contract, including lock retention during every callback, all-attempt cleanup and retry-only-pending behavior.
- **26 new lifecycle tests** cover ownership retention, request/worker drain, late registration, interrupts, partial construction, signal obligations and a real Linux lock-contention check.
- **15 new dashboard tests**, including Node-executed JavaScript boundaries and structural safeguards. The standalone helper checks **28** normal/extreme/invalid inputs; browser harness records **30** UI assertions across the two themes. Counts overlap in scope and must not be added as independent coverage percentages.
- Exact ZIP CRC, duplicate/path-safe membership, 543 payload hashes, source/stage/extracted equivalence and post-test payload hashes verified. Python/JavaScript syntax checks, local asset references, and bounded direct `order_send` AST checks are recorded. A bounded source scan is not proof that every indirect execution path is safe.
- The baseline-to-final patch reconstructs all delivered payload bytes. No generated caches, runtime databases, logs, credentials or local testing dependencies are added to the software archive.

The environment initially lacked declared web/scientific packages and the Node browser-testing module. They were installed for this audit only; `requirements.txt` remains byte-identical to baseline. Node/Playwright are used for audit/browser evidence, not introduced as application runtime dependencies. Node-specific unit tests explicitly skip if Node is unavailable; they did run in all three audited release suites.

### Deliberate retained-test contract updates
Three older test files contain narrowly scoped updates: the scanner CLI source expectation and AST execution scope now include the owning context; a previously accepted ordinary incomplete-cleanup result must now raise; and an isolated disconnect snippet now expects a cleanup-only failure to propagate with explicit no-primary context. These obsolete expectations are not counted as unchanged. Their other assertions remain. The previous 728-case launcher oracle and all retained replay outputs are unchanged. Four version assertions in three older test files are updated for the new release identity.

## 5. Remaining acceptance gates and next improvements
1. **Native Windows/MT5 shadow acceptance:** real SDK initialization, disconnect/reconnect, failed cleanup/retry, Windows file locks, cancellation, terminal/account changes and shutdown. Linux tests and mocked Windows behavior do not close this gate.
2. **Authentic broker-data replay:** actual symbols, tick precision, spread, gaps, timezone/session boundaries, restart/recovery and provenance. Synthetic previews must never substitute for this evidence.
3. **Operational fault testing:** disk-full/permission loss, abrupt process/OS failure, network stalls, native calls that hang and external resource disposal verification. Cooperative timeout budgets do not bound arbitrary native callbacks.
4. **Expanded browser/accessibility QA:** real signal/opportunity distributions, long localized text, assistive technologies, additional browsers/zoom levels and the separate Studio/Backtest/Radar Lab pages.
5. **Release operations:** pin an approved deployment environment, keep offline backups, independently review changes and consider signed release provenance. Current SHA-256 files detect inconsistency, not publisher identity.

Keep strategy/risk/execution enhancements and live-deployment promotion paused until those acceptance gates are met. Further improvements should follow reproduced defects or explicit requirements rather than treating passing test totals as a guarantee.

## Installation precautions
Back up runtime data. Stop the existing process. Verify the provided ZIP checksum and extract to a fresh directory; do not overlay a running installation. Use the existing documented setup, run `python -m unittest discover -s tests`, then complete native shadow/broker acceptance before promoting the build. Preserve previous runtime/evidence files; do not automatically reset or repair them. The code remains research-oriented and does not add an order-execution capability.
