# Deep pre-enhancement audit — v2.5.13

## Scope and evidence

Baseline: v2.5.12. This pass traced quote ingestion → paper exits, persisted
approval → paper opens, news ingestion → gating, daily-risk state → approval,
and audit JSON → chain append. It adds boundary regression tests rather than
strategy variants. Seventeen initial boundary tests failed on the unmodified
baseline (15 assertion failures and two errors). Two further portfolio tests
and two daily-risk tests reproduced additional fail-open behavior before fixes.

## Confirmed findings and fixes

### Paper exits and broker data (high severity)

1. **A crossed quote or an invalid unused quote side could mutate a trade.**
   The checker validated only the executable side for each open trade. It now
   validates both bid and ask before any ledger mutation, rejecting non-finite,
   nonpositive, missing, or crossed prices.
2. **Old/future broker ticks could become current exits.** Timestamped ticks now
   require aware datetimes, a maximum age of 30 seconds, and no more than one
   second of future skew. Quotes predating the opening instant are ignored.
3. **A target/stop exit masked invalid opening time.** Future or malformed
   stored opening timestamps now produce ERROR before evaluating price exits.
4. **MT5 symbol resolution used weaker validation than live quote retrieval.**
   Both now use one finite-price/representable-timestamp predicate. Tests mock
   MT5; no actual terminal or broker connection was available.

### Approval and portfolio integrity (high severity)

5. **Persisted approval could be reused for a different symbol/pattern.** Paper
   opens now compare the signal ID, stored symbol/side/timeframe/pattern, and
   any symbol/side declared by the supplied plan.
6. **A persisted portfolio block was not enforced by the ledger opener.** If
   portfolio context is present, opening requires `allowed` to be exactly true.
   Context must be a dictionary at signal persistence.
7. **Truthiness and non-finite aggregates could bypass portfolio checks.** The
   guard requires boolean approval and blocks non-finite open-risk/weekly-P&L
   totals. Unknown totals are reported as null. Its query sequence now holds
   the ledger's thread lock to prevent interleaved same-connection operations.

### Calendar ingestion and gating (medium/high severity)

8. **Event generators were exhausted by validation.** Events are materialized
   once, normalized, validated, then sorted. Whitespace/lowercase event and
   filter labels no longer silently miss the configured gate.
9. **Malformed CSV headers could appear to be an empty, available calendar;
   naive event times were silently assigned UTC.** Required headers/fields and
   explicit offsets are now mandatory. Invalid files fail initialization rather
   than silently release signals.
10. **The scanner could not configure the existing missing-source fail-closed
    option.** `news_fail_closed_if_unavailable` is now passed through. Default
    remains false; this release does not silently choose deployment policy.

### Persistence and evidence (high/medium severity)

11. **A valid last audit record without a newline was corrupted by append.** The
    writer inserts a separator while holding the existing writer locks. Non-object
    JSON roots now raise an explicit validation error rather than AttributeError.
12. **Corrupt daily-risk anchors were silently replaced with current equity.**
    Existing unreadable/invalid state now blocks approval and is not overwritten.
    Missing first-run state remains allowed; valid prior-day state rolls over.
13. **A failed anchor write left the anchor marked initialized in memory.** A
    later cycle could skip persistence and approve. Failed saves now restore the
    previous in-memory state and propagate the error, so later attempts retry.

## Validation

- 275/275 tests passed, including 25 new tests.
- Complete Python source/test compilation and AST parsing passed.
- Bundled and embedded JavaScript syntax checks passed.
- Existing four-process audit append regression still produced a valid chain.
- Forced-kill disposable SQLite workers demonstrated both preservation of a
  committed WAL write and rollback of an uncommitted write; integrity_check=ok.
- Package checksums and ZIP integrity independently verified after assembly.
- Static inspection found no automatic order-submission calls.

All executed runtime checks were on Linux. Mocked broker tests and process-kill
recovery are not Windows filesystem validation, power-loss simulation, a long
soak test, or evidence of trading profitability.

## Unresolved risks / gates before enhancements

1. **Portfolio admission is not atomic with paper open.** Holding the query lock
   protects reads on one connection, but two scanner processes can both approve
   before either inserts a trade. Use one scanner writer until admission and
   insertion share a transactional reservation. Persisted approval is not a fresh
   portfolio re-evaluation and does not bind every sizing field to an immutable plan.
2. **News availability is not coverage/freshness.** A present, header-valid empty
   or outdated file remains available; the scanner loads it at initialization.
   Establish source cutoff/coverage policy and refresh behavior before production.
3. **Daily-risk anchor ownership remains deployment-specific.** Missing initial
   state cannot distinguish first installation from deleted evidence. Multiple
   processes/accounts can still conflict if they share one state path. Scope and
   protect the anchor per account; test rollover/concurrent initialization.
4. **Hash chains require an external trust anchor.** A surviving valid prefix
   does not prove its tail was not removed, and a fully recomputed log is not
   authenticated. Readers are not locked against in-flight writer appends; a
   partial read can fail verification. Add pinned heads/read snapshots as needed.
   Full-chain verification on every append also grows in cost with log length.
5. **Recovery coverage is narrow.** These tests killed workers after a signal
   INSERT, not mid-migration or during a scanner/checker soak. Validate forced-kill,
   disk-full, and recovery behavior on the intended Windows filesystem.
6. **Broker shadow validation is still mandatory.** Cover stale ticks/bars,
   reconnects, quote precision, rollover, DST, spread spikes, and concurrent
   lifecycle checks against frozen signals and demo fills.

## Recommendation

Treat v2.5.13 as a tested maintenance candidate, not a production certification.
Keep strategy enhancements paused. The next highest-priority engineering work
is atomic portfolio admission, explicit calendar coverage/freshness policy,
and broker-specific Windows/MT5 shadow validation. No automatic execution exists.
