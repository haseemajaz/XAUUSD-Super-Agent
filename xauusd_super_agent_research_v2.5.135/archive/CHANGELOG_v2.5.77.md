# v2.5.77 — timed legacy replay artifact coherence

- Records declaring replay timing now require exit_bar = bar_index + bars_held - 1 and at least one observed holding bar. Here bar_index is the entry-bar index, not the source-signal index.
- Timed winning/loss exits must match target/stop; expired marks must remain inside their unhit bracket. Exit price must be positive.
- Raw pnl_r must agree with directional exit movement divided by initial risk; one-decimal rr must agree with the producer's displayed bracket ratio. Excursion fields must cover the exit move.
- Checks live in the shared artifact validator, covering pre-aggregation analysis, retained tails (including incomplete tails), publication and saved/memory HTTP reads. Contradictory artifacts fail closed; saved files are not rewritten.
- Untimed historical rows retain their existing, less-corroborated compatibility path. No format migration, fill-policy change, strategy tuning, feature, dependency or live execution is added.
- 40 new regression/control methods; 2,787 tests pass on source, clean stage and exact final ZIP extraction. Prior tests unchanged except three build-identity expectations.
- All 527 prior frozen replay cases plus 180 valid timed artifact cases succeed and are identical after excluding only declared generation/build identity fields.

Read DEEP_AUDIT_REPORT_v2.5.77.md and VALIDATION_REPORT_v2.5.77.txt. Back up runtime data/evidence and extract fresh. Real broker replay and native Windows/MT5 shadow acceptance remain open gates.
