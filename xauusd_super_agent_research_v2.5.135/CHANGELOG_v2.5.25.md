# v2.5.25 — Persistent web research scope isolation

## Corrected
- Web research history no longer silently crosses account/symbol boundaries after restart.
- Account-identity hash, exact symbol and dataset generation persist in web schema 3.
- Owned database access requires a fresh current-process binding; child processes cannot inherit it.
- Live scanner verifies ownership before fetching analysis frames or writing research observations.
- Failed scanner cycles/feed loss suspend database access as well as cached live publication.
- Setup/signal/tick writes, pending resolution, dedup reads, analytics, signals API, exports,
  backups and clear all enforce the database scope.
- Clear preserves immutable ownership; even explicit adoption cannot reassign an existing owner.
- UPDATE, DELETE and INSERT OR REPLACE cannot change ownership through ordinary SQL paths.
- Legacy rows are retained unowned until explicit operator adoption; adoption requires a
  frozen, non-pruned pre-bind backup and labels the provenance assumption in metadata.
- Web schema upgrades retain pre-migration backups; incompatible database types are rejected.
- Database API scope failures return 503, malformed signals queries 400 and other failures 500.
- System status now reports the loaded web database schema rather than hard-coded version 1.

## Verification
695 tests, including 31 new regressions; Python AST/compilation and JavaScript syntax checks.
Package manifest, exact ZIP membership, checksum and CRC checked; no execution code added.

## Compatibility and limitations
Web database schema 2 -> 3. Paper ledger and FVG tracker remain schema 3. Existing terminal
outcomes are not altered or revalidated. Offline unbound library use is explicitly labeled.
New CLI flag: --adopt-legacy-research-profile (never set by the default launcher).
Use separate installation directories for different account/symbol scopes; do not reset history
as a workaround. See README for the deliberate, backed-up legacy adoption procedure.
No real Windows, Tk, broker/MT5 feed, demo fills or production validation was performed.
