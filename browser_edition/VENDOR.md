# Vendored assets — browser edition

`chart.umd.js` (Chart.js 4.4.1) is **not** kept in this directory any more
(v2.5.136 deduplication). The single canonical copy lives in the desktop
project at `xauusd_super_agent_research_*/static/vendor/chart.umd.js` (the desktop project directory).

- In a release package, `build_release.py` injects the canonical file at
  `browser_edition/chart.umd.js`, so the packaged edition is self-contained.
- In the source tree, `serve_browser.py` falls back to the canonical copy
  in the sibling desktop project when serving `/chart.umd.js`.
- The desktop terminal (`xau_terminal.html`) deliberately uses a hand-drawn
  canvas chart instead of Chart.js — see the desktop README ("Charting").
