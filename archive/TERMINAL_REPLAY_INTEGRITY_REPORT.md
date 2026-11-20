# Historical replay integrity revision

## Investigation

The desktop chart studio used a fixed 60-candle minimum for replay. Shorter series could set the range maximum below its minimum and start or step outside the available range. A non-active panel also retained its latest chart while the active panel moved backward; additionally, the chart pointer-down handler assigned the active chart before the replay selection guard ran. This could expose a later chart alongside the replay and change the replay target unintentionally. These findings were tested using synthetic local data, not a real broker.

## Changes

- Require a recent verified quote and a loaded matched chart to enter replay. A stale replay-entry warning is cleared if entry subsequently succeeds.
- Set the position bounds to 1 through the actual number of loaded candles. Start with the first candle for up to 100 loaded candles, otherwise 100 before the end. All loaded candles remain reachable via the slider. Steps clamp at each end; play stops automatically at the end. With only one candle, the movement and play controls are disabled.
- Show the candle number and total, provide an accessible slider value, disable unavailable actions, and keep keyboard focus actionable at boundaries. Source timestamps are available in Candle data; the replay clock label may use local device time.
- While replay is open, hide the other chart panels' canvas, indicator legend and OHLC metadata behind an explanatory state and prevent pointer interaction. Guard pointer-down and pointer-move in the chart itself as well as the existing chart-selection guard. On closing replay, reload the current chart publication. Other panels' retained data are hidden in the UI, not securely erased.
- Explicitly warn that quote, Radar and saved drawings are not historical replays and may contain later information. Alerts remain paused. Early indicator results may need more loaded history. Playback advances at a fixed half-second per candle, not according to elapsed market time.
- The replay CSV continues to include only the active chart candles revealed so far. The chart engine, server research calculations and execution-disabled behavior otherwise remain unchanged. The separate browser edition is included unchanged.

## Validation and limits

On Linux, the complete desktop Python suite passed 4,162 tests and the combined desktop Node unit suites passed 40 tests. Synthetic Playwright replay tests passed 692 assertions covering one, two, 25, 60, 75, 101 and 500 candles in light/dark at 320 and 1280 pixels, including entry freshness, boundary clamps, stepping, automatic end-stop, focus, other-chart isolation, offline replay and close. Additional browser regressions cover the candle CSV, publication matching, chart indicators, chart workspace and chart scale. The unchanged browser edition was locally retested. Representative individually inspected visual states are in `validation_previews/terminal_replay_integrity/`.

Example from the desktop directory: `node tests/browser_terminal_replay_integrity.cjs` (requires Playwright and Chromium); `python -m unittest discover -s tests` (requires project test dependencies).

This is a visual replay of the loaded active chart, not a synchronized multi-timeframe market reconstruction or a hindsight-free trading simulation. The quote, Radar and saved drawings can reflect later information; history may have gaps and omit earlier candles; indicators depend on the loaded prefix. Hidden data remain in browser memory. No fills, slippage, intrabar path, broker execution or profitability are modeled. Tests are synthetic and local; no native Windows/MT5 or live-broker validation, exhaustive security review or production certification was performed.
