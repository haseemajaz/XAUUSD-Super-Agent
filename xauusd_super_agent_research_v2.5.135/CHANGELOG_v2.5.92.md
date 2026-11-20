# v2.5.92 — disposal ownership and main dashboard stabilization

- Retain failed cleanup obligations across worker exit and partial scanner construction.
- Drain work and confirm all registered disposals before releasing the runtime lease.
- Refuse false scanner shutdown success; preserve primary failures and retry pending disposal only.
- Clear stale account/session/setup/chart state; permit zero balances and zero spread.
- Clear charts for missing current-timeframe data; validate candle geometry and pad flat price ranges.
- Serialize dashboard refreshes without changing freshness/timeout policy.
- Refresh the main dashboard's typography, spacing, contrast, light/dark themes, mobile reading order, keyboard access, status banner, candle shapes and EMA legend/patterns.
- Add 41 regression tests. Source/clean-stage/exact-ZIP suites: 3,377 passed each; 6,212 retained scenarios unchanged/matching; 125 new disposal-fault combinations passed.

No strategy, risk policy, dependency requirement, persisted-state schema or existing evidence migration. Other UI routes are not redesigned. No installed system is modified. Native Windows/MT5 and authentic broker replay remain open; no error-free/live-trading-safe certification.
