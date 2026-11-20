# v2.5.133 — Research setup clarity

- Rebuilt the setup list as readable light/dark cards with labelled confidence, category count, directional share, time in list, levels and risk/reward. The confidence-weighted directional share is explicitly not a win probability.
- Replaced the misleading ENTER NOW presentation with a research lifecycle in optional context. Grade and direction remain research classifications, not trade approval. Calendar-risk text is identified as a time/day heuristic, not a verified news event or trading advice.
- Distinguishes an unavailable feed from a verified no-signal snapshot and a no-match result under current rules. A missing or invalid level is Not available instead of NaN or zero.
- Provides a keyboard-accessible View signal detail button, expandable research context, visible focus, and focus/context preservation when a matching setup refreshes. External text is rendered as text rather than HTML. Existing filter choices stay unchanged.
- Confluence scoring, grading, expiry, filter decisions, backend modules and execution restrictions are unchanged except build identity. Tests use synthetic data; native Windows/MT5 and live-broker acceptance remain open.
