# v2.5.26 — Coherent exports and recovery safeguards

## Corrected defects
- Exported setups/signals and analytics could come from different DB snapshots.
- Sequential export file replacements could leave a mixed, partially updated generation.
- Clearing research left old exports readable with no persistent invalidation check.
- Live packet endpoints could expose prior-session/partial disk packets even after the
  in-memory scanner state was invalidated or the account/symbol was blocked.
- The web AI export also read potentially stale/incomplete source files instead of the
  last successfully completed cycle.
- AI text exports reused second-resolution filenames and could overwrite earlier clicks;
  an interrupted direct text write could expose an incomplete output file.

## Maintenance changes
- One authoritative, atomically replaced research_export.json from a single reserved DB transaction.
- Checksummed content, export ID, history identity, storage revision and clear-generation metadata.
- Source signal count and explicit newest-10,000 truncation; bounded 64 MiB file read/publication.
- Guarded snapshot library reader and GET /api/db/export/snapshot; missing 404, invalid/stale 409,
  unverified ownership 503 and other failures 500.
- Compatibility files retained but labeled non-authoritative; mirror failures return warnings,
  and the dashboard distinguishes them from authoritative publication failure.
- Web DB schema 4 with pre-migration backup, transactional mutation revision triggers and clear epoch.
- Missing/invalid current export state fails closed rather than being silently regenerated.
- Live packet endpoints use only completed in-memory cycles, fresh broker observations and
  verified account/symbol context; existing packet readiness is preserved.
- Web AI text export uses the completed cache. Standalone file exports are labeled historical.
- Unique UTC microsecond/UUID text filenames, strict source JSON and atomic text publication.

## Verification and compatibility
751 source tests passed; 56 new regressions include spawned exporter races and abrupt process
exit before/after snapshot rename and before clear commit, with uncommitted WAL recovery.
120 Python files and 1 standalone + 5 inline JavaScript bundles passed syntax checks.
Web schema 3 -> 4; paper ledger and FVG tracker remain 3. Existing ownership and terminal
outcomes are unchanged; no IDs/outcomes/risk history are reset or retroactively revalidated.
No automatic order execution or strategy expansion was added. Windows/MT5, actual fills,
physical power-loss and large-history broker soak remain unverified. Read README before upgrade.
