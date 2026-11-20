# Deep audit — v2.5.40

## Scope and confirmed defects

Traced server.api_position_size and the optional dashboard calculator, comparing the generic path with existing broker-aware risk controls. Broker-aware RiskManager, strategy selection and order-execution capabilities are unchanged. Endpoint tests use real Flask requests with the extracted function; browser tests execute actual dashboard functions in Node VM DOM fixtures. No broker was connected or real trade opened.

1. A fixed positive epsilon before volume flooring could move a just-below-step risk budget or volume cap onto the next step. Zero stop distance could also obtain an epsilon-sized positive lot with sufficiently small configured steps. The helper now requires nonzero distance and floors decimal volume without epsilon after both caps; no minimum volume is forced through.
2. Fixed precision erased sub-eight-decimal lots, sub-cent budget/actual risk and small stop distances. It could return approved=true with lot_size=0. The returned float lot and risk must remain positive, grid-aligned, within volume caps and within budget; unsupported representations fail explicitly. Reporting no longer rounds these accounting values.
3. balance*risk_pct/100 could overflow before a mathematically finite result; tiny risk or extreme ratios could underflow/overflow later. Decimal arithmetic with a bounded 2000-digit context handles the finite-float exponent span, then requires finite positive report values. Inputs are normalized to binary64 and round-trip decimal text, not preserved as arbitrary-precision original strings.
4. Nonpositive/malformed inputs and unexpected exceptions previously returned HTTP-success error packets. Known bad input/numeric limits now return 400 with finite zero-lot rejection; unexpected helper faults return 500. Duplicate known query controls are refused instead of silently selecting the first.
5. The optional UI retained old lots on missing selection/account, failures or bad responses; risk input 0/NaN silently became 1 percent. Invalidation now clears prior values; controls are explicitly checked and no positive default replaces invalid intent.
6. Concurrent or delayed responses could update the wrong selection/account/input set. A nonce and captured context/freshness checks prevent stale responses and old failures from replacing newer estimates. Selection clearing invalidates pending estimates immediately, including the existing stale-dashboard flow.
7. Generic dollar labels and cent formatting could imply USD and hide small risk. Legacy risk_usd remains available but is accompanied by risk_budget/risk_units, explicit same-currency pip-value requirements and no-conversion warning. UI actual risk uses known account currency or account units, labeled estimated rather than execution-qualified.

## Tests and evidence

27 added regression methods cover budget/grid/cap/minimum cases across several steps, epsilon/zero-distance edge cases, sub-eight-decimal volume and sub-cent risk, small stop distance, finite extreme arithmetic, duplicate query inputs, explicit status/error packets and pure-helper coercion. Node VM cases cover bad controls, malformed/error/offline responses, missing selection/balance, reversed response order, changed inputs/account/freshness, small estimate display, currency labels, selection invalidation and absent optional widget.

Against v2.5.39 this suite produced 10 assertion failures and 17 errors across subcases. These are not independent bug counts; some errors express newly required helper/metadata fields and stricter contracts. All 1,225 source tests passed. Existing version assertions advanced to 2.5.40; broker risk/ledger/portfolio/MT5 fixture tests remain unchanged. Syntax/staging/extracted-package QA appears in VALIDATION_REPORT_v2.5.40.txt and the release handoff.

## Remaining limitations and upgrade

This remains a generic pip-value estimate, not native broker lot/margin approval or a calibrated trading probability. Spread/slippage, commission, swaps, broker-specific tick/contract values, exposure/margin, account-currency conversion and actual fills require verified broker-aware controls. approved=true only means the specified generic estimate fits its input constraints; execution_enabled stays false.

The existing optional widget is absent in the compact layout. Node VM tests exercise its real functions, not a full rendered UI/browser/network soak. Display values must not be rounded then reused for accounting. risk_usd is a compatibility alias, not a currency guarantee; historical outputs should not be rewritten to match the new precision.

Unknown query fields remain ignored by the endpoint; all known controls reject duplicates. Extremely fine grids that cannot be represented conservatively as returned JSON floats may fail instead of manufacturing a compliant lot. Native scalar conversion and decimal text semantics do not certify input aggregation, authenticity or broker precision.

Schemas stay web/paper/tracker 4/3/3 and OHLC manifest 1. Stop all launchers and back up/preserve full coordinated histories/audit/risk/ownership state before replacing code. Intended Windows/Python/Tk/MT5 startup/reconnect/stale-feed/spread/rollover/DST tests, frozen signal/demo-fill comparisons, sustained concurrent operational soak and forced-kill/WAL/backup recovery remain enhancement gates. Shared live-MT5 SDK backtesting remains disabled. No strategy expansion, dependency, automatic execution, profitability conclusion or claim that all possible bugs are removed is made.
