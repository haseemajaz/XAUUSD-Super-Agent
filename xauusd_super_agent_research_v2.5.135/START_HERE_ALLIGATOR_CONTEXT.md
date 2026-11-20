# Start here — Alligator context revision

This is the complete source-based desktop app, based on v2.5.135 with all earlier improvements. The separate browser edition is included at the project root. For installation follow `START_HERE_v2.5.135.md`; see root `START_HERE.md` for both editions. Back up your runtime data and extract into a fresh folder, not over a running copy. Python, dependencies, Windows and MT5 require separate setup.

## What changed

The research checklist previously searched only the published directional signal list. The Alligator detector's sleeping observation is neutral and normally never entered that list; other observations could be filtered or truncated. The checklist could therefore show unavailable even when the detector had produced a sleeping state.

The scanner now publishes a separate `alligator_context` list from its existing closed-candle detector for M1, M5, M15 and H1. This list is not added to directional signals, scores, setup filtering, saved setup history, research alerts or orders. On detector failure, missing/conflicting/invalid context, invalid timestamp or feed loss, the checklist shows unavailable instead of treating that as a pass. When connected to an older server that lacks the field entirely, the checklist falls back to the older directional-signal behavior; a present empty or malformed field does not fall back.

The checklist labels the exact recognized state and nominal closed-candle decision time in UTC. **“Matched” means the Alligator is recognized as not sleeping; it does not mean it agrees with the selected direction.** Sleeping is marked not met. Both observations and time come from the existing heuristic detector, not an independent indicator, market-session check or trade approval. The detector uses its existing moving averages and thresholds, not a newly validated broker indicator.

The separate confluence category rules and stored-outcome logic remain unchanged; see `START_HERE_CONTEXT_EVIDENCE.md` and the project-root `AUDIT_AND_VALIDATION.md`. No native Windows/MT5 or authentic broker tests were performed. Execution remains disabled and there is no guarantee of accuracy, profitability or continuous operation.
