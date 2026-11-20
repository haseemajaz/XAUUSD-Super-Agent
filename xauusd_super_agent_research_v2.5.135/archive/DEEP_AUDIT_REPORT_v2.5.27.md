# Deep maintenance audit — v2.5.27

## Scope and verified baseline
This pass audits remaining live-consumer freshness, in-memory publication and client alerts,
not strategy performance or a profitability claim. Verified exact v2.5.26 ZIP SHA-256:
`09c15420acea81bbf7c79e5d8e687b7c7b87bb2bf09338b6fb687bb279185408`.
CRC and all 257 payload hashes passed; baseline source suite passed 751 tests. Reproductions
used synthetic state/quotes, AST-extracted production functions and JavaScript harnesses.
No real account connection, order placement or Windows/MT5 execution was performed.

## Reproduced / traced defects
1. Recent polling plus a broker quote 60 seconds old still yielded connected=True and price=100
   from /api/state and /api/terminal/snapshot. Dedicated packet gating did not protect those paths.
2. The actual baseline checkAlerts function disarmed an ABOVE alert using a positive cached price
   despite state.connected=False. Poll called it unconditionally; replay also lacked an alert guard.
3. Pausing the baseline writer after its real chart-store phase exposed chart open=200 while the
   quote view remained price=100. Quote/chart locks were independent publication phases.
4. Native OHLC 100.00123 became 100.0 through the old two-decimal legacy chart adapter; the other
   adapter rounded to five decimals. /api/chart also hard-coded the generic symbol.
5. UI code kept previously rendered prices/selected levels/charts on some unavailable responses
   or fetch failures. Async poll/chart loads lacked request-order checks; old timeframe results
   could arrive after a new timeframe selection and populate the wrong displayed chart.
6. Appending Z to an already UTC-offset timestamp produces an invalid JavaScript Date. The old
   label function then silently used a substring, bypassing its intended locale conversion.
7. Cleanup referenced traceback although it was only imported in an earlier loop error branch.
   A disconnect failure after a clean run could therefore hide its original exception in NameError.

These are software reproductions/code-path findings, not evidence of a real trade incident.

## Corrections
### One public live policy
live_publication.safe_live_view copies a completed snapshot and checks true connection/no error,
finite scan/quote timestamps, future tolerance, configured scan age and independent 30-second quote
age, completed scan count, identity digest, exact resolved symbol, account context and executable
quote geometry. Midpoint/spread must agree with bid/ask. JSON must be finite and decision/event
arrays and analysis mappings have valid outer shapes. Invalid views contain no usable old quote,
account, signal/opportunity or research-packet values. Reads do not delete stored history.

The same view protects main state, terminal, charts, opportunities/list summary/CSV, confluence,
regime, operational status, dedicated packets and AI-export cache access. Shutdown requests mask
old publications immediately and prevent a later publication commit. API state/terminal/chart retain
200 JSON compatibility while explicitly unready/empty; stale opportunity CSV is 503. Existing
packet and AI unavailable behavior stays fail-closed. Root ready means recent publication context,
not model readiness, all-timeframe coverage, continuously proven broker connection or trade approval.

The internal AI snapshot is excluded from ordinary state payloads to avoid copying a large evidence
bundle to every three-second dashboard request. Dedicated AI export still obtains the internal
completed snapshot and validates its scope. Stored/exported/history data are not reset.

### Prepared, coherent publication
The scanner builds all public values and chart maps before modifying either store. Converted packets
and chart timestamps/finite geometry/volume are validated first. Broker price precision is retained
through both chart adapters. Combined state→chart locking is used for commit, invalidation and
combined reads. Freshness is rechecked after waiting for locks. A publication UUID identifies the
completed generation; separate HTTP calls can legitimately observe different subsequent generations,
so the ID is exposed instead of pretending all requests are a distributed transaction.

This prevents ordinary preparation exceptions or cooperating readers from seeing a half-published
quote/chart pair. It is not an OOM/process-crash atomicity theorem or a transaction across SQLite,
tracker/audit and every output file. Source feed/frame gates still establish closed-bar provenance;
the chart cache validator is not a substitute for real broker feed validation.

### Clients and alert context
Bundled static/live_safety.js validates publication and quote freshness/scope/geometry and provides
strict price-alert semantics. There is no CDN or new external browser runtime dependency. The
terminal/dashboard timeout polls after five seconds, ignore obsolete request responses and use a
one-second freshness watchdog. Unavailable state clears usable price/candidate/selected-setup/chart
views and healthy badges. Historical logs/drawings remain, but selection requires current signal
membership. Only a fresh completed AI cache can be exported by the live web endpoint.

Terminal alerts require a fresh quote and are not evaluated again for a duplicate broker observation
key. Detected outage/scope change/replay transitions reset crossing baselines. The first recovered
quote seeds CROSS rather than fabricating a path through missing observations. ABOVE/BELOW are level
conditions and may legitimately fire on the first fresh observation. Replay pauses price alerts.
These are local notifications, not broker orders or a guarantee that every market crossing is seen.

Chart loads have per-request/timeframe generations, clear obsolete data on failures and surface
server errors (including unsupported configured timeframes). Aware ISO timestamps are parsed as
provided; naive historical strings are not silently assigned UTC. Source API quote values stay
native precision; ordinary UI formatting may still round numbers for display.

Cleanup now imports traceback in its own error path. The original disconnect error can be reported
even without a previous loop failure. Hardware disconnect success itself was not verified here.

## Regression and environment evidence
33 new test methods exercise age/future/config/quote/scope/shape boundaries, precision and copied
payload isolation, private AI omission, consistent stale state/terminal/chart/opportunity/status and
derived responses, empty/invalid requests, invalidation, prepared publication rejection, freshness
loss during lock wait, concurrent paired reads, shutdown and disconnect error reporting.

A reader/writer test performs real overlapping guarded reads while publishing 50 synthetic cycles;
quote and chart markers never disagree. Existing full-cycle scanner fixtures include the actual
publication function, preserving prior mixed-direction/persistence/stale-frame checks.

The actual terminal JavaScript functions are evaluated in a Node VM to check offline/replay alerts,
reset cross baselines, duplicate observations, out-of-order polling, network failure, outdated chart
responses and aware date labels. Actual dashboard cleanup is also evaluated. These are function
harnesses, not an interactive browser rendering or native notification test.

Flask 3.1.3 and its dependencies were installed in an isolated QA directory because the Linux
computer lacked Flask. Real Flask test clients exercise production route definitions without
importing the full server/startup/MT5 threads: stale/fresh JSON, precision/private-cache masking,
invalid chart query/CSV refusal and serving the bundled static helper. The existing requirements
already include Flask; no new application dependency is added. Browser tests need Node and skip
when Node is absent; this run had Node and executed them.

Prior AST fixtures were updated only for the prepared publication seam and local bundled script
allowance, rather than weakening their event/precision/no-external-CDN purpose. Build assertions
advance to 2.5.27. Schemas remain web 4, paper ledger 3, tracker 3. Validation/package reports record
final source/release tests, syntax and checksum/CRC verification.

## Remaining enhancement gates / limits
- Not actual Windows/Python 3.12/Tk/MetaTrader5/broker/demo-fill validation. Verify intended setup,
  reconnect, stale tick/frame, spread spikes, rollover/DST, notification permissions and shutdown.
- Browser clocks must be synchronized. Timers can be throttled or suspended in background tabs;
  watchguards act when JavaScript runs. This is not a continuously authenticated live-feed guarantee.
- Only configured server chart timeframes are available. Expanding coverage is not part of this
  maintenance release; unsupported selection now clears data and explains the failure.
- The underlying snapshot is a sampled quote. CROSS detects crossings between accepted samples,
  not unobserved intratick events. No market path, probability calibration or profitability proof.
- JSON copying/validation while holding the live lock can add latency with large packets. Test
  realistic history/candidate volumes and long reader/writer broker soak; no performance guarantee.
- Ledger/tracker/audit/file side effects earlier in a cycle may persist before later failure or
  shutdown. There is no whole-system distributed transaction or cryptographic rollback prevention.
- Local APIs/default localhost protections and ownership digests are not broker authentication,
  arbitrary privileged-editor protection or production WSGI/security certification.
- No existing historical terminal results, account ownership, daily risk or trade IDs are reset or
  retroactively revalidated. Earlier migration/adoption safeguards remain required for old installs.

Keep strategy enhancements paused until those broker-specific shadow and operational tests pass.
No automatic order-execution capability was added. This is not a declaration that all bugs are gone.
