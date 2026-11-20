# v2.5.113 — Compact navigation and accurate disclosure states

## Visual improvements
Shared navigation now uses the visible labels Chart and Radar at widths up to 480px. Overview and Analytics are unchanged. The four targets stay on one line at the tested 320/390/480 widths without shrinking the existing 14px type. Full Chart studio and Radar lab labels return above 480px. Full accessible names, destination URLs and active-page indications are retained at every width. A missing new stylesheet shows the original full labels, not duplicated text. There is no new navigation JavaScript, API call or storage.

The native keyboard focus outline remains visible. The Overview’s existing skip link is moved before global navigation so it is reached on the first Tab. Its existing focusable main landmark target is preserved; no duplicate skip link or second main landmark is added. The account card heading now really renders at 16px: the v112 font declaration had been overridden by a legacy important 14px reset.

## Privacy accessibility correction
The v112 privacy control combined a changing Show/Hide action label with a pressed state. This is now a disclosure: aria-expanded=true while amounts are visible, false while hidden; aria-controls still identifies the amount grid. This avoids announcing Show as pressed while its amounts are hidden. Existing Hide/Show behavior, masking through refresh, latest-value reveal, screen-only scope, missing-asset fallback and reset-on-reload limitation remain intact. The two corresponding assertions in the retained v112 browser harness and its existing static test are deliberately updated; the evidence includes the exact browser-harness diff. Tests are not weakened to ignore the state.

Masking is NOT encryption, access control or source-data redaction. The underlying values remain in the DOM, only the account summary is masked, and reload starts with amounts visible.

## Verification
The evidence and delivery gate record final results. Requirements: 3,788 unit methods on source, staging and fresh extraction of the exact delivered ZIP (14 new methods); 460 new browser assertions across four routes, both themes and nine widths; 128 retained account checks with updated disclosure expectations; 154 retained feed checks and earlier workspace checks; 5,484 replay/matrix cases; launcher and cleanup matrices; archive membership/CRC/manifests and exact reconstruction. Individual visual inspection covers the final navigation states on all routes at 320px in both themes, 390px and desktop samples, account shown/hidden states, focus, and independent integrated captures.

## Scope and provenance
Built from verified v112 ZIP SHA256 f643be22f9c5e20e94503aa15a4e8df9a17ba2b59d7f7eaa7d48646bb861b4af. Eleven existing payloads change: four page shells, account CSS/JS, its existing test, build_info.py and three version tests. Four payloads are added: a navigation stylesheet, one new test module, this report and a changelog. All inline page scripts are byte-identical. Existing shared workspace scripts/styles and all research/runtime backend modules except build-version metadata are byte-identical to v112, including its retained UTC identity correction. No signal/risk formulas or execution permissions change.

## Operational limits
All preview data is synthetic, not broker data. This is a downloadable tested build, NOT an installed upgrade. Execution remains disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN. Visual examples of LIVE/HEALTHY are not acceptance evidence.
