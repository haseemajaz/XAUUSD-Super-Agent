# Windows startup hotfix — v2.5.17

## What the logs established

The terminal successfully connected and resolved the broker symbol. HTTP 200
responses only show the Flask routes responded; they do not establish successful
scan completion. Reconnecting could not fix local GUI/caller-contract exceptions.

Three concrete application failures were reproduced from the v2.5.16 source:

1. GUI _build_guidance packed `sep` without defining it. Headless execution of
   the entire real UI construction with fake widgets reproduced that NameError.
2. The paper scanner treated `latest_events` as a list. The tracker actually
   returns an object containing generated_utc, event_count, and events. Iteration
   yielded string keys, which the audit logger correctly rejected. Even an empty
   event list triggered the failure. The caller now iterates the nested list.
3. The web scanner passed legitimate Pattern(Direction.NEUTRAL).signal == WATCH
   into the strict directional candle gate. The caller now skips non-trade context
   before that gate; BUY/SELL handling is retained and gate validation is not weakened.

Related fixes: web state exposes the nested event list; startup banners reflect
2.5.17 instead of the obsolete hardcoded 0.6.3. General error handlers print full
tracebacks and no longer repeatedly reconnect a healthy terminal for code/file
errors. Feed read methods retain terminal-loss recovery.

## Windows access-denied: mitigation, not a proven root cause

The reported WinError 5 occurred during os.replace of the zone-state JSON file.
The logs do not identify the holder or establish whether its cause was transient
sharing, antivirus/sync interference, file attributes, directory ACLs, or another
writer. Running desktop and web scan writers in the same installation is unsafe
for shared read/modify/write tracker state even when replacements succeed.

The standard launchers now hold one nonblocking OS lease for the installation's
live output directory. A second standard live scanner exits rather than compete.
The lease uses POSIX flock or Windows byte-range locking; it is not implemented
by mere lock-file existence. It releases on exit/crash. Never unlink a held lock:
that could let another process acquire a different file object. Embedded loops,
standalone research utilities, and separately copied directories are not covered
by this lease and still require operator coordination. Server import-time research
DB initialization is not itself covered; the lease guards starting its live loop.

Atomic JSON replacement retries Windows error codes 5, 32, and 33 with delays of
0.05/0.10/0.20/0.40/0.80 seconds (six attempts total). Each uses the same closed,
fsynced temporary document. Other errors fail immediately. Persistent denial
raises the last error, leaves the prior destination unchanged, and cleans the
uncommitted temporary file. There is no destination deletion or silent success.
This helper is not a transactional tracker read/modify/write lock, a multi-file
commit, or a cure for persistent Windows permissions/readonly/network-share issues.

## Install without losing state

1. Stop all old desktop/web scanner windows using Ctrl+C. Confirm those scanner
   processes exited before copying files; do not kill unrelated Python programs.
2. Back up the entire existing data and logs directories plus configuration. If
   backing up SQLite manually, do so after all writers have stopped and retain
   its related WAL/SHM files where present. Prefer a consistent SQLite backup.
3. Extract the v2.5.17 ZIP into a new local folder that your Windows user can write.
   Use the inner application directory containing START.bat and scanner.py.
4. Copy your verified existing data/logs/configuration into that new application
   directory. Preserve the ledger, complete audit log, daily-risk anchor, calendar
   and profile ownership. Do not copy the old .venv; let the launcher setup create
   one in its new location. Keep the old folder as a stopped backup.
5. Start exactly ONE launcher:
   - START.bat: browser dashboard/read-only research scanner.
   - START_SCANNER.bat: desktop/console scanner with paper tracking.
   Do not launch the other simultaneously from the same installation. Separate
   copies also must not be configured to write shared state paths.
6. Confirm the banner says v2.5.17. XAUUSD resolving to broker XAUUSDm is expected;
   keep the exact bound symbol/account consistent. Ledger schema remains 3, so this
   hotfix adds no migration. Do not use legacy-adoption flags to bypass a mismatch.
7. Check for several completed scan cycles, not just MT5 connection/HTTP 200. If
   an error remains, copy the full traceback now printed by the scanner.

If access-denied persists after retries: stop all writers, verify that the chosen
folder and destination file are writable/not read-only, and identify antivirus,
sync or other applications holding the file. Move a backed-up installation to a
local user-writable folder if necessary. Do not grant broad permissions, disable
security software, run as Administrator by default, or delete risk/audit state.

## Validation and limits

19 new tests: 397 in the complete suite. The initial focused 11-test run reproduced
nine failing checks (six errors and three assertions); these are not nine distinct
reported bugs. It included the exact NameError and two ValueErrors plus related
contract, banner and fault-injected replacement behavior.

Post-fix tests include GUI construction (fake widgets, not a real Tk window), real
tracker/audit event delivery, mixed direction trade paths, and full scanner/web
control-flow cycles with a fake feed and stubbed analytical builders. Process-lock
contention/forced-exit release was tested on Linux; Windows byte-range operations
and replace failures were mocked. No Windows machine, live MT5 terminal, account
execution, or Windows antivirus/ACL environment was available here.

The previously successful 378-test suite missed these GUI/caller integration
paths. Passing tests were insufficient to establish your Windows readiness. This
release adds direct regressions for the failures you supplied, but a Windows
smoke run is still required before declaring the application operational.

The logs' account balance changes do not establish their cause. This application
remains research/paper-only; no automatic order-execution capability was added.
Previous schema-3 ownership, audit-tail recovery, sampled-fill, and broker shadow
validation limitations remain. Keep strategy enhancements paused until startup
and sustained scanning are verified on the intended environment.
