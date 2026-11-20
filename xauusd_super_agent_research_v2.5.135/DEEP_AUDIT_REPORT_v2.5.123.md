# v2.5.123 — Selected-signal navigation and visual wayfinding

## Investigation and scope
The supplied conversation ends with an unfinished navigation change. The supplied v2.5.122 archive contains no review shortcuts. On narrow screens the detail panel is above Research signals and well above Session history; selecting a card or current history item can update details outside the viewport without a direct return route. This is a usability gap, not a finding that the selection callback is broken.

This release completes that specific presentation improvement. It is not an exhaustive new audit of all backend modules and is not an error-free or live-trading-safety certification.

## Changes
Research signals and Session history now show the currently selected signal name, timeframe and signal label, plus a native “Go to selected detail” link when the selection is still valid. Signal detail provides a clearly grouped “Continue reviewing” area linking back to Research signals and Session history. These links work with the desktop scroll containers and stacked mobile layout.

The helper reads the existing feed gate and requires strict freshness plus exact equality of name, timeframe, timestamp, signal, entry, sl and tp against a current signal. It rechecks this when a detail shortcut is clicked. Rounded prices and the legacy card-highlight text are not used as identity. Empty and unavailable states hide the selected-detail shortcuts and explain why; section navigation remains useful when no signal is selected.

Only explicit shortcut activation or an explicit known URL fragment moves focus/scroll. Normal selection and rendering do not programmatically reposition the page. History navigation invokes the original tab button, preserving the tab function's visibility and ARIA state. Direct History fragments are revealed on initial load and hash changes. Ordinary shortcut clicks stay in place in browser history; modified clicks retain native link behavior. No application request, timer or storage write is added.

The new cards use the existing light/dark tokens, full-width wrapping links, 44px minimum targets, visible destination focus and safely assigned text. One polite, atomic selection announcement avoids duplicate live-region announcements; the History copy remains visible without being a second live region. Focusable headings use tabindex -1 and do not add ordinary Tab stops.

## Unchanged behavior
All inline script bodies in dashboard.html are identical to the original v2.5.122 archive. Existing signal selection, history buttons, chart callbacks, list filters, research calculations, order restrictions and rendered price values are unchanged. All existing runtime Python files other than build_info.py version metadata remain byte-identical to the input archive. Other workspace pages and existing shared JS/CSS assets are unchanged.

Five existing files change: dashboard.html, build_info.py and three version-expectation test files. New payloads are review_navigation.css/js, one 16-test contract module, this report and the changelog. The old release manifest is replaced by the new manifest. Test-generated runtime logs and caches are excluded from delivery.

If the helper is unavailable, the existing dashboard remains usable, unverified detail/history shortcuts remain hidden, and the ordinary native link back to Research signals still works. Missing styling degrades presentation, not execution permissions. A full helper-free accessibility guarantee is not claimed.

## Verification
The evidence delivery gate and final logs are authoritative for the exact archive results.

- Original archive SHA256 and CRC verified; 657 input payload hashes and 320 supplied evidence hashes verified.
- Unchanged baseline: 3,940 unit tests and 176 retained history browser assertions pass.
- Final source and fresh extraction of the exact release ZIP: 3,956 unit tests per copy.
- Focused navigation suite: 192 assertions per tested release copy, covering both themes and ten widths (320–1440px), focus destinations, nested scrolling, preserved filters/state, empty/offline/recovery behavior, exact raw identity, click-time freshness, explicit fragments, literal long titles, missing-helper fallback and no added requests.
- Retained compatibility: 29 suites / 5,298 assertions, including 28 helper contracts. The historical v104 header-height comparison is not claimed: its historical before-header fixture is absent from the supplied evidence. Unchanged terminal/shared assets and later retained checks still cover those pages.
- 5,484 retained replay/fault cases match. Historical timed-artifact comparisons differ only in 180 recorded Python provenance strings (3.13.14 to this environment's 3.13.15); an independent rerun of v2.5.122 under this same runtime matches those 180 outputs exactly. No financial-output normalization is applied. The original JSONs, differences and same-runtime baseline are retained.
- 728 launcher and 125 cleanup matrix cases match their independent references.
- Twenty primary captures individually reviewed: both themes, 320/390px mobile, desktop scrollers, selected/empty/unavailable states and long literal names. Final ZIP/source captures are compared separately. A one-pixel antialiasing difference between two source-preview runs was individually reviewed; it is not represented as byte-identical output.
- Scoped normal-text contrast for the new selection feedback and shortcut: light 5.88:1 / 6.06:1; dark 7.70:1 / 7.93:1. This is not blanket legacy accessibility certification.

During preparation, an exact old heading-string unit assertion required retaining the original id-to-text ordering while adding tabindex before it. Some supplied browser harnesses used unavailable absolute Playwright paths; only their module/fixture paths were adapted, without removing assertions. These attempts and the passing final results are distinguished in the evidence.

## Remaining limits and safe upgrade
Synthetic UI fixtures only; screenshots are not broker data, performance evidence or trading recommendations. No live account was connected. Authentic broker replay and native Windows/MT5 shadow acceptance remain OPEN. Existing legacy card-highlight identity and the session-history retention policy are unchanged; this work does not validate them beyond the retained tests.

Nothing is installed or deployed. Back up runtime data, verify SHA256SUMS, and extract into a fresh directory rather than overlaying a running installation. Keep execution disabled. Do not treat automated or visual acceptance as a guarantee of future behavior or live-trading suitability.
