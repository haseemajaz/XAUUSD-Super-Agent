# Deep Software Audit — v2.5.12

## Outcome

This pass focused on remaining pre-enhancement operational risks: optional
research packets entering the trade radar, multi-process evidence logging,
ledger migration safety, drift masking, and portable artifact provenance.
Twelve related defects and integrity gaps were corrected.

## Fixed findings

### Trade-radar ingestion

1. **Malformed candle frames could bypass the radar consumer boundary**
   - The radar relied on upstream validation.
   - It now independently rejects naive, duplicate, unordered, non-finite,
     nonpositive, or geometrically invalid candle frames.

2. **Optional packet roots and timeframe rows were trusted**
   - Non-mapping values could fail deep inside candidate construction.
   - Packet and timeframe-row structure is now checked before use.

3. **Nested NaN and Infinity values could enter packet calculations**
   - Recursive finite-value validation now rejects them at ingestion.

4. **Unknown directional labels silently became sells**
   - Invalid Fibonacci, FVG, block, raid, displacement, cluster, and RSI
     labels now fail explicitly.

5. **Invalid packet price and ATR values could reach trigger math**
   - Current price and ATR must now be finite and positive.

### Operational integrity

6. **Audit hash-chain locking was process-local**
   - Independent scanner/server processes could verify the same chain head and
     fork the append sequence.
   - A sidecar operating-system file lock now serializes verify-plus-append
     across processes while retaining the existing thread lock.

7. **Paper-ledger migrations changed the only database copy**
   - Existing ledgers now receive a consistent SQLite backup before schema
     creation or migration begins.

8. **All-history drift statistics could hide recent deterioration**
   - Quarantine decisions now use a bounded recent window.
   - The preceding resolved outcomes are reported as a baseline, including
     expectancy and win-rate changes.

### Portable export provenance

9. **Exports did not identify the broker/server source**
   - Non-secret MT5 provider, broker, server, terminal build, and resolved
     symbol identity are now included.

10. **A single generation timestamp obscured mixed timeframe cutoffs**
    - Every exported timeframe now carries its exact latest closed-candle
      timestamp, normalized to UTC, with oldest and latest aggregate cutoffs.

11. **Offset timestamps could be mislabeled and compared lexically**
    - Cutoffs with non-UTC offsets are converted to UTC before serialization
      and aggregate oldest/latest selection.

12. **Export identity inputs were weakly typed**
    - Blank symbols and non-dictionary source metadata are rejected.
    - Account login and balance fields are intentionally excluded.

## Verification

- 250/250 unit and regression tests passed.
- Cross-process audit writers produced one valid 40-record hash chain.
- A legacy ledger migration produced a readable pre-migration backup and
  preserved its existing row.
- Recent-loss drift regression quarantined a pattern despite a profitable
  older baseline.
- Python compilation passed across 101 source and test files.
- The bundled JavaScript file passed syntax checking.
- No automatic order-placement calls were found.

## Remaining risks before enhancements

1. Run the audit-lock test on the intended Windows filesystem and under the
   actual scanner/server process model.
2. Validate recent-window and baseline-window drift settings using enough
   forward-demo outcomes; the defaults are safeguards, not evidence of edge.
3. Run forced-kill and WAL recovery tests while a paper-ledger migration,
   signal write, and trade check are active.
4. Convert remaining broad detector exception suppression into rate-limited,
   structured diagnostics.
5. Finish broker-specific MT5 shadow validation across reconnects, DST,
   rollover, spread spikes, stale bars, and symbol-digit variants.

## Recommendation

Use v2.5.12 as the next maintenance baseline. Keep strategy expansion paused
until Windows/MT5 shadow validation confirms that the new provenance, lock,
migration backup, and recent-drift behavior operate correctly on the intended
broker installation.