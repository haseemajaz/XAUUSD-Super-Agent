# v2.5.102 — Saved-alert visual design and clarity

## Outcome
A focused presentation upgrade based on reproduced behaviour in v2.5.101. Manually pausing an alert previously displayed FIRED beneath ACTIVE ALERTS with a zero count. Saved state only distinguishes active from inactive; it cannot reliably distinguish manually paused from previously triggered. The accurate label is now INACTIVE, with explicit explanatory help. No durable trigger-history claim is made.

## Improvements
- Saved alerts replaces the misleading list title; the badge explicitly says how many are active.
- All alerts / Active only / Inactive only filtering, independent global saved/active/inactive totals, and useful empty-filter recovery text. Filter selection is transient, not new stored data.
- Clear condition and timeframe, prominent price, readable wrapped notes and textual state badges; active styling is not color-only.
- Full-width labelled filter and 44px-minimum action targets, both themes, narrow mobile through desktop, single and four-chart layouts.
- Pause/Arm and Delete accessible names identify the alert price and timeframe. Filtering preserves original saved indexes, so actions target the correct item.
- List updates retain an existing action's focus; disappearing/deleted rows return focus to the filter. Unchanged summaries are not repeatedly announced.
- Long unbroken alert notes wrap inside cards and notifications instead of spilling past their bounds. All note text remains escaped.

## Verification scope
Baseline: 3554 unit tests. Release acceptance requires source, staged and exact extracted ZIP runs of 3578 each, including 24 new presentation regressions. Retained scenarios: 6337 (5484 replay/matrix, 728 launcher, 125 cleanup). Exact extracted browser acceptance: 208 new checks plus 1572 retained workspace/feature checks, 30 Overview and 28 helper assertions. 575 payload hashes plus manifest (576 ZIP entries), CRC, source/stage/extracted equality and portable exact reconstruction are required. Companion delivery_gate.json and logs contain final results; this report is frozen before the isolated gate.

Synthetic browser fixtures only: light/dark; widths 320, 390, 768, 1440; layouts 1 and 4; keyboard rearming, filtered original-index actions, escaped/long notes, focus after list updates, trigger regression, replay and offline state preservation, empty states. Sequential visual review and the required local HTML preview are in companion evidence. No claim of full accessibility or all-device certification.

## Integrity and safety
Verified baseline ZIP SHA256: 32951d9b1b2de4f47344a199cfbb35c1bd933e5234da0b7addbcb4bb27592765. Companion evidence verifies baseline release/evidence manifests, records scope checks and provides a portable patch. Only build version, terminal alert presentation, scoped CSS, version-dependent tests, the new presentation tests and release documentation change. createAlert, addAlertAtLast, toggleAlert, removeAlert and checkAlerts are byte-identical. Remaining terminal runtime outside alert view helpers/rendering is byte-identical. No requirements, strategy, risk, formulas, API/backend, MT5 ownership, chart geometry, replay, alert triggering or execution changes.

Declared Flask dependencies were restored locally before the baseline suite; requirements were not edited and no tests were skipped. Development-only harness corrections (label locator, whitespace normalization and responsive panel reopening) are retained in evidence and are not acceptance results.

## Limits and rollout
Active means configured active, not guaranteed feed freshness or external delivery. Existing replay/offline alert gating, immediate actions and browser-local storage remain unchanged. Inactive combines paused and previously triggered records; no new event history, server alerts, notification permissions or execution capability. Taller cards intentionally trade density for readability; desktop panel scrolling remains available. Synthetic previews are NOT broker data.

No installed system modified. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN. Back up runtime state, stop the old process, verify checksums, extract into a fresh directory and complete native shadow acceptance before use. Do not overwrite a running installation.
