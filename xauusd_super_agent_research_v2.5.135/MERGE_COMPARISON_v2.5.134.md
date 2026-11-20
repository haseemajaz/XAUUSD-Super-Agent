# Merge comparison — v2.5.134

## Inputs
- Supplied v2.5.133 COMPLETE ZIP SHA256: `eec2dac05de8a9b052df2eb70c05874c00080074dac5abdbd2e5786a50975317`. Its accompanying ZIP checksum matched; its current RELEASE_MANIFEST_v2.5.133.sha256 matched all 975 entries.
- Earlier chart-workspace v2.5.126 COMPLETE ZIP SHA256: `b8800fdf91f2ba07727b95bccf52207e8883020a1709389f1d06d633cc5a46f6`.

## Findings
The versions are separate branches from v2.5.125, and both used the label v2.5.126 for different work. The supplied branch had later connection-help, stored-outcome, alert, Active-observation, selection, signal, detail/checklist and setup-card improvements. The earlier chart-workspace branch had compact chart controls, a visible mobile chart summary and protection against displaying old summary text when the chart is unavailable. Its chart CSS was unchanged from v2.5.125 in the supplied branch.

## Merge
The supplied v2.5.133 is the base. The other branch's chart CSS and dedicated chart checks are added without replacing v2.5.133's newer dashboard, backend or features. Apart from chart CSS, changes to existing v2.5.133 files are limited to the build version, version-dependent tests, README and refreshed complete-package manifest. No supplied files were removed. Historical alternate-branch 126 guides are included separately in HELPING_DOCS/VALIDATION_v2.5.134/alternate_v2.5.126_history.

The supplied archive's older COMPLETE_PACKAGE_SHA256SUMS.txt was stale: 15 listed hashes no longer matched, and it did not cover all later files. This did not affect the matching external ZIP checksum or current v2.5.133 release manifest. v2.5.134 replaces the stale complete-package manifest with a fresh manifest covering the current package, except the manifest itself. Other older manifests and reports are retained as historical records and are not current checksums.

## Limits
The merged chart tests and newer-feature tests use synthetic data. No live broker replay, native Windows/MT5 or OS notification/audio acceptance was performed. Research only; execution remains disabled. See START_HERE_v2.5.134.md.
