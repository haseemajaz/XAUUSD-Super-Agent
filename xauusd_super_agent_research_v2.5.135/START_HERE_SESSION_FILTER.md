> **Historical note:** This was superseded by `START_HERE_CONTEXT_EVIDENCE.md`. The preceding revision did not account for neutral session observations being excluded from the scanner signal list; use the current guide.

# Setup session filter revision — start here

This one ZIP contains both editions, the complete desktop source, tests, launchers and documentation. No older ZIP or patch is required. For desktop setup, follow `START_HERE_v2.5.135.md`; for the independent browser edition, read `../START_HERE.md`. Stop the app, back up runtime data and extract into a fresh folder. The desktop research-engine identifier remains v2.5.135.

## What changed

The desktop Setups **Session quality** filter is on by default. It now considers recognized session labels only in each setup’s own timeframe. While on, it hides setups when context is missing, unrecognized, conflicting, or explicitly flagged as Asian/dead-zone. Other session-type records such as day profiles do not count as session labels. Duplicate identical labels are accepted. A scanner snapshot must still pass existing feed checks; this label-based heuristic does not independently verify the session or the underlying data.

This is a functional change to the **displayed research setup filter**. It can show fewer setups and produce fewer corresponding Grade A research alerts. The selection can differ from prior versions. Other setup ranking, confidence thresholds, confluence and execution rules were not changed. Users may explicitly turn the session filter off; then setups may appear with flagged or unavailable context. The interface says when the filter is off and labels those cards. Toggle choices remain page-session state and are not saved after reload.

The new Session filter status panel shows the evidence state for timeframes containing directional observations, not counts of eligible setups. A missing or conflicting label can be normal if the scanner does not publish it; it is not proof that the market is closed. When a focused setup disappears, keyboard focus returns to the setup heading where possible.

**Remaining limitation:** The separate setup confluence “Session” category is an existing name/type-based research heuristic. It is not the corrected session filter, may count other directional session-type observations, and is not proof of session quality. A matched label or checklist item is not trade approval. Refer to `../AUDIT_AND_VALIDATION.md` for the exact behavior and test scope. Prior checklist, market, account, history and browser improvements remain included.

## Limits

The desktop app is source-based, not a standalone Windows installer, and requires Python, dependencies and MT5 setup. The independent browser edition uses indicative public reference data; it is not the MT5 scanner. This revision was tested with synthetic browser data, mocked GUI widgets and local Flask endpoint clients. Native Windows/MT5, a real broker, full-system regression and penetration testing were not performed. Research/shadow only; execution remains disabled. No guarantee of accuracy, availability or profitability.
