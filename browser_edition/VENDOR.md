# Vendored assets — browser edition

`chart.umd.js` (Chart.js 4.6.5) is **not** kept in this directory any more
(v2.5.136 deduplication). The single canonical copy lives in the desktop
project at `xauusd_super_agent_research_*/static/vendor/chart.umd.js` (the desktop project directory).

- In a release package, `build_release.py` injects the canonical file at
  `browser_edition/chart.umd.js`, so the packaged edition is self-contained.
- In the source tree, `serve_browser.py` falls back to the canonical copy
  in the sibling desktop project when serving `/chart.umd.js`.
- In the GitHub Pages demo (`.github/workflows/pages.yml`, v2.5.150), the
  canonical file is staged at the site root as `chart.umd.js`, the path
  `index.html` expects, alongside the four public assets and
  `CHARTJS_LICENSE.txt` — an allowlist, nothing else.
- The desktop terminal (`xau_terminal.html`) deliberately uses a hand-drawn
  canvas chart instead of Chart.js — see the desktop README ("Charting").

## Provenance (v2.5.175 bump, 4.6.4 → 4.6.5)

Unmodified `dist/chart.umd.js` from the official npm package
`chart.js@4.6.5` (https://registry.npmjs.org/chart.js/-/chart.js-4.6.5.tgz),
verified against the registry metadata before vendoring: tarball
`dist.integrity` sha512
`VGHuiFGRQhUGgMZ/VZGPinNXE+cKX3UsuAVUDdOtRkn1JiRcVDOAyjnaHN2bJ0//O953IdCARYE7uvKV0I8Fow==`
and `dist.shasum` `caf895d5765ecb076868a359ae37146b365992eb` both match.
Vendored file: 232,751 bytes, SHA-256
`51c7d79f7ab6cd5d8e1303729f05fef01beaeabef1806b55b3fc545308cdf2b8`.
Licence banner preserved in the file; full MIT text in
`CHARTJS_LICENSE.txt` (replaced with the 4.6.5 package's LICENSE.md,
headed "Chart.js 4.6.5"; the copyright line is still
2014-2024 Chart.js Contributors). A guard test
(`tests/test_v25150_bundle_b.py`) pins the size/hash and the Node-load
API surface the app relies on. Chart rendering itself is not verified
headlessly (no canvas in the test environment; Playwright suites have
never been executed) — the app's chart-unavailable fallbacks remain the
mitigation until a browser eyeball. 4.6.5 is a performance + bugfix
patch only (no security fix in the release notes); no user-visible demo
change is claimed for it. One vendoring note: the 4.6.5 package
declares `"type": "module"`, so requiring its `dist/chart.umd.js`
from inside the extracted package scope loads it as ESM (empty
namespace object, Chart set on `globalThis` instead); the vendored
copy sits outside any such package scope and loads as CommonJS, as
the guard test proves.

## Provenance (v2.5.172 bump, 4.6.3 → 4.6.4)

Unmodified `dist/chart.umd.js` from the official npm package
`chart.js@4.6.4` (https://registry.npmjs.org/chart.js/-/chart.js-4.6.4.tgz),
verified against the registry metadata before vendoring: tarball
`dist.integrity` sha512
`gY/VvLgTTN1lLn3CPDjkaNp3SGj8rYbE0mQy3DAGJO4Gi8wyRz3045j8srUntjZpJCwErHBJ/bww1X9OGnZdAQ==`
and `dist.shasum` `93ff37901c9bb94580dfbbc9d1b029146dd83099` both match.
Vendored file: 225,793 bytes, SHA-256
`00b420295b61f4b3828c7fa0cce0498028597240923b3576d34242ae5a752fb4`.
Licence banner preserved in the file; full MIT text in
`CHARTJS_LICENSE.txt` (replaced with the 4.6.4 package's LICENSE.md,
headed "Chart.js 4.6.4"; the copyright line is still
2014-2024 Chart.js Contributors). A guard test
(`tests/test_v25150_bundle_b.py`) pins the size/hash and the Node-load
API surface the app relies on. Chart rendering itself is not verified
headlessly (no canvas in the test environment; Playwright suites have
never been executed) — the app's chart-unavailable fallbacks remain the
mitigation until a browser eyeball. 4.6.4 is a bugfix/performance patch
only (no security fix in the release notes); no user-visible demo
change is claimed for it.

## Provenance (v2.5.150 swap, 4.4.1 → 4.6.3)

Unmodified `dist/chart.umd.js` from the official npm package
`chart.js@4.6.3` (https://registry.npmjs.org/chart.js/-/chart.js-4.6.3.tgz),
verified against the registry metadata before vendoring: tarball
`dist.integrity` sha512
`KbF9XJ3USE/eqhh5yNJh5fNIu/yDtVabYaNk2SueG86wpmN4XPAp+EAiOsTMQWdvnhUEDfvqd3RJuM37cWEKXg==`
and `dist.shasum` `50bcd26b173fc31dda6221ca6629af58c4e29e4a` both match.
Vendored file: 222,339 bytes, SHA-256
`7d1d695f6f0837c5e13dbda1b4935096bd75dd5de766104b0585a41dce46a67b`.
