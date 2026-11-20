# Browser edition: precision, local security and usability review

Revision date: 2026-11-17. Scope: targeted browser-edition review and improvements; the complete desktop edition and its existing documentation remain included and unchanged. This is not a comprehensive audit or certification of the whole software.

## Findings and changes

### 1. Small price differences could disappear in the interface

The prior browser table, sample range, tooltip and screen-reader chart description always rounded to cents, so distinct sampled prices could appear identical. This was a display risk in synthetic data, not evidence of a provider error. The selected window now uses the fewest decimals from 2 through 8 that distinguish its distinct **browser-parsed** sample prices. The range, table, chart tooltip, mean and chart's accessible description use that precision. Where even 8 decimals is insufficient, the interface explicitly says distinct prices may look the same and points to CSV. The spot card still rounds to cents and says so. The chart axis uses its separate existing scale logic, which can hide a chart when scale precision or available width is inadequate.

The previous first-to-last computation used `(last / first - 1) * 100`, which can lose small differences through floating-point cancellation. It now computes `((last - first) / first) * 100`. A nonzero change that rounds to 0.00% is displayed as `<0.01%` with an increase/decrease label, while an actual zero remains `0.00%`. This is a magnitude bound, not a claim of exact precision. Both formulas can differ slightly due to floating-point rounding; values still depend on JavaScript's parsed numbers and do not recover precision already lost in JSON parsing. The average is rounded using the selected sample display precision, not guaranteed to be distinct from samples.

### 2. Local launcher served more than the app required

The previous Python `SimpleHTTPRequestHandler` exposed directory listings and any readable file placed in the browser edition directory, and accepted arbitrary Host values. A browser DNS-rebinding scenario could potentially turn those files into same-origin content if an attacker also controlled name resolution. This is a preventive hardening change; no exploitation was established.

The bundled launcher now serves an explicit list of six app paths, rejects unexpected or duplicate Host headers, avoids following asset symlinks, and returns no-store, nosniff, no-referrer, frame-denial and Content Security Policy headers. It still listens only on loopback. GET and HEAD are supported; no file writes were added. Security headers and allow-list apply only to the supplied Python launcher, **not** arbitrary alternative static servers. Use the exact printed `http://127.0.0.1:<port>/` URL: `localhost`, proxies or custom hostnames are intentionally rejected. This Host check is not authentication and does not protect against malicious local processes, changes by users with write access, a compromised browser or provider, all DNS/browser vulnerabilities, or denial of service. A static server remains HTTP on localhost, not an authenticated TLS service. The fixed allow-list must be updated when adding new frontend assets. External links remain user-initiated; the policy permits network data requests only to `https://xaus.com`.

### 3. Interface hierarchy and access

The introduction is more compact, the research-only warning is presented as a bounded panel, and the chart has more vertical space. A visible-on-focus skip link reaches the market section. Responsive widths, light/dark themes and reduced-motion behavior remain supported. All existing controls, source status, table, CSV and limitations remain present. This is an incremental browser UI refinement, not a redesign of every desktop screen or a full accessibility audit.

## Validation performed

- Linux, Python 3.13, Node and local headless Chromium. No orders were placed; all provider data in UI tests was synthetic.
- Browser core: 13 Node tests passed, including distinct, duplicate, sub-cent and ultra-fine prices and a cancellation-sensitive change.
- Launcher: 3 Python tests passed, covering normal assets, HEAD, invalid hosts, blocked unlisted paths, no directory listing, disallowed method and key headers.
- Retained browser regression scripts passed: 116 general, 26 edge, 285 chart/time, 3 DST, 36 expiry, 241 identity, 80 independent refresh, 128 response freshness and 128 streaming/timestamp checks. The chart test was updated to match the new precision disclosure, not to remove its chart-scale assertions.
- Additional real-launcher Chromium test passed with 390/1280 px, light/dark, live CSP, synthetic fine and ultra-fine prices, up/down/zero changes, stale data, CSV download, and page/console errors. Visual inspection covered representative populated and unavailable states in both themes and widths. These checks are not a complete accessibility or browser-compatibility certification.
- Desktop `python -m unittest discover -s tests`: 4,177 tests passed with Flask and Flask-CORS installed separately for testing. The first attempt lacked Flask (one failure and 11 import errors); the complete rerun passed with those dependencies available. The desktop's existing `COMPLETE_PACKAGE_SHA256SUMS.txt` also verified after testing. Desktop production source was not changed by this revision.

## Reproduce

From `browser_edition/`:

```sh
node --test tests/core.test.cjs
python3 -m unittest discover -s tests -p 'test_*.py'
CHROMIUM_PATH=/path/to/chromium node tests/browser_precision_and_server.cjs
python3 serve_browser.py --no-browser
```

The browser test also needs Playwright installed. For the desktop suite, install appropriate project test dependencies in a separate environment and run `python -m unittest discover -s tests` in the desktop directory. MT5 is Windows-specific and needs separate setup. See the original documentation for launch instructions and historical reports.

## Remaining limitations and suggested next steps

- This is research/shadow software. Browser prices are indicative references, not executable broker quotes, investment advice or verified market truth. Execution remains disabled; nothing here validates profitability or makes it safe for live trading.
- No fresh live provider data, real broker, MT5 connection, Windows installation, native notifications, prolonged operation, independent security penetration test, or exhaustive screen-reader/browser acceptance was tested. Feed availability and schema can change.
- The 8-decimal display cap, floating-point representation and provider rounding still limit precision. A larger redesign could introduce exact-decimal parsing and end-to-end provenance, but it would need explicit schema, performance and compatibility tests.
- The two provider requests are independent, not an atomic snapshot. Device-clock errors, gaps, outages, stale data and missing identity fields remain material. Existing freshness and fail-closed behavior are not proof of authenticity.
- The desktop contains substantial historical code and many earlier revision reports; this pass did not deeply review or redesign every subsystem. A next phase should prioritize a threat model and dependency review, native Windows/MT5 acceptance, long-running resource tests, and systematic UI/accessibility review across all desktop views before adding new financial features.
