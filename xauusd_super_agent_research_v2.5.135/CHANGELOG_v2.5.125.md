# v2.5.125 — readable Radar cards and complete delivery

## Visual and interaction improvements
- Semantic scenario heading, labelled Grade and Score, and a visible research-ranking caveat.
- Seven labelled metric cells: entry zone, trigger, invalidation, target, risk/reward, distance and estimated candle range. Target and risk/reward no longer share one crowded cell.
- Original displayed numeric strings are retained, not recalculated. Currency and units appear in labels.
- Eight research-context fields in a native keyboard-operable disclosure. Context starts collapsed; the same unique, current scenario keeps its open state across ordinary rendering.
- Disclosure state clears when the scenario leaves the displayed set or the feed becomes unavailable. Duplicate IDs do not share saved state. No local storage or cross-session persistence.
- Replaced focused disclosures regain keyboard focus without scrolling or taking focus from another control. Visible focus rings and 44px minimum summary target.
- Light/dark styles, aligned metric/context rows, single-column narrow layouts and safe long-value wrapping.

## Delivery
- Current Start Here guide and README navigation, complete app archive, all existing helping documents and tests, preview and audit materials.
- Full source-based application, not a patch or a standalone Windows installer. Python, MT5, third-party dependencies and private account credentials are external requirements.

## Scope boundaries
No strategy, score, freshness gate, order/execution path, API endpoint, calculation, chart timeframe or filter semantics were changed. The inline Radar renderer only gained an escaped raw identity attribute. The new helper enhances existing rendered text. If it cannot load, the prior card remains visible.
