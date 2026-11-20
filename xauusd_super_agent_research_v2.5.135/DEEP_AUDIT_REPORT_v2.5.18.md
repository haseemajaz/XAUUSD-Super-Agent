# Deep related-integration audit — v2.5.18

## Scope and evidence

Baseline: v2.5.17. The previous Windows failures showed that syntax/unit checks
were not sufficient evidence of whole-application readiness. This pass examines
real dashboard refresh methods, scanner alert/admission control flow, tracker
lifecycle persistence, FVG price serialization, and detector-to-export contracts.

43 new tests bring the suite to 440. Initial focused tests reproduced retained
trade guidance, stale LIVE labeling, tracker path disagreement and silent resets,
zone ID collisions, consumed cooldowns on blocked setups and duplicate signal-log
calls. Missing new APIs also produced errors; test/subtest failure totals are not
counts of independent bugs. A real detector/builders/export smoke test subsequently
exposed impossible SELL geometry from historical broken resistance levels.

Environment: local Linux with fake Tk widgets and MT5 boundaries; real analytical
builders run on synthetic candles. No intended Windows terminal, live broker fills,
real Tk rendering/thread behavior, profitability or security certification occurred.

## Findings and corrections

### 1. Desktop guidance outlived current evidence — high

The empty-scan path did not clear the prior best entry/stop/target or context text.
Scanner errors did not update the GUI at all, so the last successful tick could
continue to display LIVE. GUI status treated any non-empty tick mapping as live,
without checking timestamp age/timezone.

Empty current scans now clear best-trade fields and context. Missing quote/scanner
exception paths invalidate live buffers under the GUI lock; historical alert rows
remain history. Refresh uses the timestamp freshness guard (30 seconds, one-second
future tolerance) before current signal panels/status. Missing account/quote data
gets explicit unavailable labels. An old displayed price can remain a last-observed
value when a tick goes stale, but status is unavailable and signal guidance is clear.
This is a presentation safety gate, not a synchronized broker execution snapshot.

### 2. GUI lifecycle failures were hidden — medium/high

Refresh exceptions were swallowed. Startup construction occurred in a thread with
no success/failure acknowledgment to the scanner; a dead GUI thread could coexist
with a misleading launched message. Callbacks could reschedule after root destruction.

A readiness event reports construction success/failure. Startup failure is surfaced
and scanning continues in console mode. A ten-second timeout cancels late GUI
construction rather than deliberately spawning an orphan window. Refresh errors
are rate-limited in logging and shown as UI UPDATE FAILED; closed roots stop future
scheduling. Fake independent widget instances exercise real construction/refresh
methods, including actual MarketContext data. This does not replace a Windows Tk
thread/window-close test. A truly hung native GUI constructor cannot be forcibly
terminated safely by this Python readiness protocol.

### 3. Tracker read/write paths disagreed — high for research integrity

atomic_write_json anchored relative writes at the project directory, while tracker
loads read relative to the current shell directory. A shortcut/service with another
cwd could rediscover the same zone every cycle. Load errors (including invalid JSON
and permission errors) also returned empty history, creating apparent new zones.

Both paths now resolve through one installation root. Only a missing state file
means first initialization. Corrupt/duplicate-key/nonfinite JSON, unexpected root
shape, inaccessible state, malformed records, invalid cycles and unsupported schemas
are errors, not resets. Packet/geometry/duplicate checks happen before writes. State
and event-output paths cannot be identical. Malformed evidence remains untouched.

### 4. FVG geometry and identities collapsed at cent precision — high

_fvg_map serialized distinct sub-cent bounds/entry models to the same rounded price.
The tracker separately rounded bounds to two decimals in its ID, letting separate
zones with the same formation timestamp collide. Price-scale rounding is not an
identity boundary.

FVG low/high/midpoint/quarter/size/entry-model/distance fields now retain source
float precision. Tracker IDs hash timeframe, direction, canonical aware UTC
formation time and hexadecimal source-float geometry (24 hex digest characters).
Offset aliases for the same formation instant share an ID. This is a stable research
identifier, not a cryptographic evidence/authentication protocol. Other legacy
analytical packet fields still use presentation rounding; this pass does not claim
universal precision preservation across every module.

Tracker JSON advances to schema 2. Valid legacy zone records are re-keyed with their
legacy_id and first-seen time retained. Original historical event IDs remain historical;
the legacy_id provides the link. Exact-geometry matches are not falsely announced
as new by migration. A byte-for-byte .pre-v2518.bak snapshot precedes replacement;
an existing conflicting/partial backup blocks migration. Previously rounded or lost
geometry cannot be reconstructed automatically. Higher-precision incoming geometry
can produce a new identity compared with older rounded evidence. Old collapsed
low==high records fail validation instead of being silently rewritten.

### 5. Blocked candidates reserved cooldowns — medium/high

SignalFilter registered duplicates before the later gates, and should_alert reserved
another cooldown before candle/news/risk/admission decisions. A setup blocked by
spread/news/risk could remain suppressed after the blocker cleared. Scanner also
logged a successful signal explicitly and then called fire_alert, which logged it again.

The live scanner disables filter predecision dedup, passes the observed tick time
for temporal filters, uses non-mutating can_alert, and registers only after admitted
paper state plus successful audit-outbox flush. Denied plans, candle blocks and
publication exceptions do not consume the cooldown. Compatibility should_alert
still atomically checks/reserves for direct callers. Cooldowns use monotonic time,
valid positive finite settings and a lock. fire_alert is now the single signal-log
call; logs resolve to the installation path.

Tests execute actual admission-loop code for denial, success, and publication failure.
The alert protocol is not exactly-once notification delivery: a crash after durable
admission can still lose the external alert; process restart resets in-memory cooldowns.
Ledger/outbox evidence remains separate from notification delivery and research files.

### 6. HTF collection wrote before account validation — high

_fetch_htf_data persisted candles during collection, before the later account check.
That could leave foreign-account data in the ledger even though the overall cycle
subsequently failed. HTF data also could be persisted twice in one cycle.

Collection now has no ledger side effects. The guarded persistence phase records
collected HTF/scan frames after identity recheck. This reduces the observed gap but
does not make MT5 calls, account observations and SQLite a single transaction; an
A-to-B-to-A account switch between bracket checks remains undetectable.

### 7. Historical broken SR generated impossible stops — high

On valid synthetic candles, scan_all emitted SELL Resistance rows with stop below
entry. Broken historic levels were still described as directional reversal setups.
Strict export validation caught these, aborting the real raw-detector export smoke.

Resistance reversals are now restricted to levels at/above entry; support reversals
to levels at/below entry. SR pivot merging retains source prices rather than rounding
to tenths. Common geometry checks remove impossible/nonfinite/boolean outputs before
directional arithmetic scoring and after context scoring; SignalFilter also rejects
invalid geometry. Strict export validation remains unchanged. This is rejection of
invalid existing setups, not a new strategy or evidence of predictive usefulness.

## Validation

- 440/440 complete regression tests; 43 new.
- Real GUI methods with independent fake widgets, aware/stale/naive observations,
  constructor failure, cancellation, cleared guidance and refresh error visibility.
- Real tracker path/migration/backup/corruption/geometry/identity tests.
- Actual alert-loop control flow covering blocked plans, durable publication ordering,
  publication failure, cooldown retention and duplicate logging elimination.
- Real candle matrix, FVG/SMC/MA-RSI/gold/radar/research builders, pattern detectors,
  tracker and export serialization on synthetic M5/H1 candles; strict JSON roundtrip.
- Prior mocked full scanner/web loops and independent-process/crash tests remain.
- Static and packaged-copy/archive checks are recorded in the validation report.

## Upgrade precautions

Stop every old scanner/research writer. Back up data/logs/configuration as a
coordinated set. Preserve paper ledger, risk anchor, complete audit log, calendar,
tracker state and previous tracker events. Ledger stays schema 3; tracker becomes
schema 2. Run only one standard live launcher per installation. Other standalone
writers/embedded loops need separate coordination; do not mix tracker versions.

Valid legacy tracker JSON is backed up before migration. If validation reports
corrupt/collapsed geometry or conflicting backup, retain the original and backup
for review. Restore a verified tracker snapshot or reconstruct research state from
trusted source evidence; do not blindly delete it or unrelated ledger/audit/risk
files. Changing account paths or adopting legacy ownership must not bypass risk.

## Remaining gates before enhancements

1. Verify v2.5.18 on Windows/Tk/MT5: startup/fallback, repeated success/empty/error
   cycles, closed window, reconnect/stale/future ticks, symbol suffixes, filesystem
   contention and long running scans. Local passing tests are not broker readiness.
2. Tracker state, latest-events file and audit publication are not one transaction.
   A failure after state update but before event mirroring/audit can lose a research
   transition on retry. No durable tracker-event outbox or forensic repair was added.
3. Some analytical save wrappers log OSError and continue; API/current memory packets
   can differ from old persisted research files. Define snapshot generation/cutoff
   consistency and explicit persistence health before treating exports as evidence.
4. Legacy FVG research modeling/configuration, additional price-rounding fields,
   performance/retention and recent-versus-baseline drift remain separate audit work.
5. Web legacy research DB is session-pinned, not persistently account-owned. Keep
   isolated directories. Manual CSV outcomes and sampled paper fills are not verified
   broker execution. Compare frozen signals/full bid-ask replay with demo fills.
6. Preserve audit chain/outbox/risk state; partial audit tails still fail closed and
   require forensic recovery. Do not infer physical power-loss safety or zero bugs.

Recommendation: use v2.5.18 as a maintenance candidate and keep strategy expansion
paused until the user's Windows startup and sustained shadow-validation gates pass.
