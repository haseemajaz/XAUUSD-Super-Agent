# v2.5.112 — Account snapshot and screen privacy

## New visual work
The Overview account summary now matches Feed & scanner: a named semantic region, paired labels and values, quieter two-column surfaces, consistent spacing, tabular figures and wrapping for unusually long amounts. All four account values and existing rAcc formatting are retained without recomputation. The labels are Balance, Equity, P & L and Free margin.

A keyboard-accessible Hide/Show button masks the account grid in the rendered page and accessibility tree. Incoming account updates do not unmask it. Reveal shows the latest values. A visible note explains that masking resets on reload. The button remains unavailable when its helper script is missing; when only the stylesheet is missing, masking still works through native hidden state plus an inline display guard. The feature makes no API requests and stores no preference.

Screen privacy is NOT encryption, access control, redaction of source data or protection against developer tools. Values remain in the page's underlying DOM. It masks only the account summary, not balances/amounts elsewhere. Existing screenshots or exports are not changed. Reload starts with amounts visible. Do not use it as a security boundary.

## Cumulative v111 work retained
The Feed & scanner redesign, precise labels, removal of the obsolete version badge and health-not-approval note are included. Existing Dashboard inline scripts are byte-identical to the verified v110 baseline. In particular HEALTHY with 0/4 ready timeframes remains possible and is not setup approval.

The narrowly scoped legacy UTC identity correction is also included in ledger_identity.py: retain the original SQL second bucket and adjacent buckets as coarse candidates, then use the existing exact aware-UTC equality check. Equivalent offset timestamps near fractional-second boundaries are not silently missed; adjacent microseconds remain distinct, calendar-edge buckets are retained, IDs/foreign keys preserved, ambiguous duplicates rejected rather than merged. No schema migration. This cumulative release is not solely cosmetic.

## Provenance
Built cumulatively from the verified v110 ZIP (SHA256 4da95d49eebde4b9deac9375e5c05e35411a45b688401470e2954a0ea5c2e50b), with the reviewed v111 production changes and 23 tests reconstructed from the saved command. The earlier v111 attachment handoff was blocked; no claim is made that this archive is a byte-identical reproduction of the lost v111 ZIP. v112 adds 12 unit contracts and 128 new browser assertions.

## Verification
The accompanying evidence records actual results and final gate status. Acceptance requires 3,774 unit tests on source, staging and fresh extraction of the delivered ZIP; 128 account-card browser assertions in both themes across eight widths; retained UI suites, launcher/cleanup matrices, replay comparison, release manifests and exact reconstruction. The source and exact-ZIP captures must match. Individual visual inspection and the bundled independent static capture are recorded separately. All fixtures are synthetic, not broker data.

## Unchanged and open
The account masking helper changes only presentation. Signal/risk calculations, data API contracts, execution restrictions, Analytics, Radar and Chart studio are unchanged from v110, apart from the explicitly retained ledger identity correction. Backend bytes are otherwise unchanged. This is a downloadable build, NOT an installed upgrade. Execution is disabled. Native Windows/MT5 and authentic broker acceptance remain OPEN.
