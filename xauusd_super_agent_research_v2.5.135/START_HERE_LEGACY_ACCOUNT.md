# Legacy account and freshness revision

This complete bundle includes the full desktop research app and the separate browser edition. To install the desktop app, follow `START_HERE_v2.5.135.md`; no older ZIP or patch is needed. The research engine retains its v2.5.135 identifier. This is a bundle-level presentation and GUI freshness revision.

## What changed

- The legacy Tk and console views display the supplied account currency instead of assuming USD. If currency is missing or malformed, it is labelled unavailable. Equity, P&L and free margin are withheld together when required amounts are missing or invalid. Values may be rounded; no currency conversion is performed. Confirm exact amounts in the broker terminal.
- The Tk view clears displayed quote, account values and current observations if a quote is missing or fails the existing freshness check. Missing or omitted account data no longer retains a previous account. A fixed, uncalculated +0.00% label now says “Change unavailable.” The account strip uses a two-line layout with higher-contrast text.
- The console explicitly identifies its account data as a caller-supplied snapshot; the console does not independently verify its freshness.
- The main web dashboard highlights the missing-currency warning while preserving its text and privacy behavior. Previous history filters remain included.

## Limits

Tk logic was tested with mocked widgets; native Tk layout was not visually tested. Real Windows, MT5 and broker acceptance, full-system regression and security testing were not performed. Tick freshness is not itself proof that an account is correct or that its values are current at the broker. Research/shadow only; execution remains disabled.
