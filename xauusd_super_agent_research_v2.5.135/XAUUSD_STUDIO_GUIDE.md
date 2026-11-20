# XAUUSD Studio Guide

## Start

Run `START.bat`, then choose **Open XAUUSD Studio** in Super Agent.

For a desktop-style window, run `OPEN_XAUUSD_STUDIO.bat`. Microsoft Edge app
mode is used when available; otherwise the default browser opens the terminal.

## Core chart controls

- Select any MT5 timeframe from M1 through W1.
- Mouse wheel zooms; drag the chart to inspect older candles.
- **Auto fit** returns to the latest candles.
- Choose one, two, or four synchronized workspace panels.
- The active chart has a blue inner border.

## Live chart consistency and historical replay

Live chart and quote responses are fetched separately. The studio displays a live chart only when the chart and currently verified quote have matching publication identity, account, symbol, scan count, and timing/age metadata, and the chart reports closed, ready and non-stale candles. The prior chart and its derived data are cleared while a replacement loads. A mismatch or unavailable response is withheld, with a message; use **Refresh charts** or wait for the next scan. Rapidly advancing publications can leave a chart temporarily unavailable. This matching is not proof that the feed or its timestamps are accurate, nor a guarantee of an atomic market snapshot.

Historical replay starts only from an available matching chart. During replay, the active chart is frozen while the separately labeled quote may continue to update; alerts are paused. Close replay before changing chart, timeframe or layout, and the active chart reloads against the current quote. A change of account or symbol clears the prior quote used for the displayed delta.

Compatibility: chart and terminal endpoints must provide the matching publication fields used by this version, including the 32-character lowercase hexadecimal publication ID, and the chart readiness, stale, closed-only, symbol and timeframe fields. An older or incompatible endpoint will display an unavailable chart. Use the bundled server and UI together.

## Indicators

Use **Indicators** or the right-side Indicators tab. Available studies:

- EMA 20 and EMA 50
- SMA 200
- Bollinger Bands 20, 2
- Tick-weighted day average (typical price weighted by broker tick activity)
- Tick volume
- RSI 14
- MACD 12, 26, 9
- ATR 14

The tick-weighted average is a chart-local proxy, not an exchange-traded VWAP or a broker trading-session VWAP. It resets on the calendar date in each source timestamp and starts at the first loaded candle for that date; a full day and gap-free data are not guaranteed. MT5 timestamps from the included feed are UTC. It uses the serialized tick volume (rounded to two decimals), not traded volume, and stays unavailable until a positive weight is present. Zero-weight candles do not contribute. RSI 14 first becomes available after 14 price changes (15 closes); ATR and other not-yet-computed numbers show an em dash rather than a fabricated zero.

Only one lower study is rendered per chart at a time to preserve price-chart
space. Save and restore a preferred indicator template from the Indicators tab.

## Drawings

The left toolbar provides cursor, trend line, horizontal line, vertical line,
rectangle, Fibonacci retracement, and measurement tools. Drawings are stored
locally in the browser workspace, grouped by timeframe. Time-based drawings
created in this revision use the exact unique source timestamp for each anchor
and the verified account/symbol feed identity. They are hidden if either
anchor is missing or ambiguous in the loaded candles, or the feed identity
changes; they reappear if the matching candles and feed return. Only the
visible plotting area is drawn, without forcing off-screen anchors to its edge.
Price-only horizontal lines remain shared across feeds for the same timeframe;
review them after changing accounts or feeds. In the Objects panel, older
index-based time drawings are retained but hidden because their original candle
cannot be recovered reliably. Recreate them against the intended candles or
delete them. A two-point drawing must be completed while its first candle and
feed remain available. Values are visual research annotations, not orders.
A saved drawing may incorporate information from later than the replay position;
replay is not hindsight-free.

## Replay

Choose **Replay** only after a recent matched chart loads. Replay starts at the first candle if the series has 100 or fewer candles; otherwise it starts 100 candles before the end. The slider can reach any loaded candle. Step, scrub or play forward; playback stops at the last available candle. One candle can be displayed but cannot be played. The position and accessible slider label show the current candle count. Exact source timestamps are in Candle data; replay's time label may use the device's local time.

Only the active chart is replayed; other chart panels are hidden until replay closes. Close replay before changing the active chart, timeframe or layout. The quote and Radar are not replayed, and saved drawings can reflect later analysis. Alerts are paused while replay is open. The chart's indicators are recalculated using the revealed loaded candles; early readings may lack warm-up and the data may not cover the full past. Playback advances one candle per half-second, not according to elapsed market time or gaps. CSV exports only the candles revealed so far. Closing replay requests the current matched chart; it may remain unavailable if the feed is stale or responses do not match.

Replay is a visual research aid, not a complete historical simulation, hindsight-free backtest, execution, order or fill record. It never submits orders.

## Alerts

Alerts evaluate the verified broker mid price on new observations while the
Studio page is open. The displayed timeframe is a label only, not a candle
condition. Create or arm an alert only with a recent verified feed and outside
replay. Each new alert is bound to that feed's account identity hash and symbol;
it waits when another feed is connected and resumes when the original returns.
Existing unscoped alerts are retained but made inactive on upgrade. Review them
and explicitly arm them to assign the current feed. An already scoped alert
cannot be rebound to a different feed: reconnect its original feed, or delete
and recreate it. Price-only drawing lines have different sharing rules.

A crossing requires a move from one side to or past the level. The first quote
after reload, disconnection or replay resets the crossing baseline, so crossings
between observations can be missed. Above/below alerts may trigger on the next
new observation even when the current price already meets the condition. A hit
makes the alert inactive. Displayed prices are rounded, with the comparison value
shown separately as a browser-parsed number. Alerts and their feed identities
are stored in this browser; if storage fails they may not persist. Browser and OS
notifications are best-effort, require permission, and may not be delivered.
There is no reliable alerting while the page is closed, a complete alert history,
order execution or guarantee of notification delivery.

## Export

- **Export candle CSV** in More tools, or **Download candle CSV** in Candle data, exports all candles currently loaded for the active chart, not just the latest 10 shown in the panel. In historical replay it exports only the candles revealed so far and adds `_replay` to the filename. A download request is not confirmation that the file was saved. The `volume` column is broker tick volume, not exchange-traded volume.
- Timestamp text is CSV-quoted; common formula-like text is prefixed with an apostrophe. Invalid, non-finite, inconsistent, missing or unsupported candle fields stop the whole export. The numeric cells contain browser-parsed numbers, so original source precision is not guaranteed. Spreadsheet software may transform values or apply different formula rules; review import settings and handle untrusted files cautiously. The headers remain `time,open,high,low,close,volume`.
- **Snapshot** saves the active chart canvas as PNG.
- **Strategy tester** opens the existing Super Agent backtest module.

## Important limitations

XAUUSD Studio is an original focused charting product, not a copy of
TradingView or Pine Script. It does not include TradingView's proprietary
social network, marketplace, cloud infrastructure, or brokerage execution.
It remains research and paper-trading software.