# v2.5.73 — replay admission, execution evidence and lifecycle integrity

- Event replay validates and owns candidate prices/confidence before calibration/ranking. Wrong-sided plans cannot become valid-looking trades through absolute-distance rebasing. Numeric-text/Decimal, mutable Pattern, frozen dataclass and namedtuple adapters remain supported without changing caller objects.
- Replay captures an owned normalized OHLC execution frame and gives each callback its own history. Callback mutations of the caller frame or prior histories cannot rewrite future execution data. Unique columns, real scalar prices and valid positive OHLC geometry are required.
- Configuration is validated and normalized at construction, including modes even with no candidates. Integer parameters and decision bounds reject booleans/fractions; boolean flags require actual booleans. Numeric arithmetic adapters remain supported.
- BUY/SELL stop/target exits at a bar open no longer consume the later high/low of that bar when reporting MFE/MAE. Existing non-gap OHLC bounds and same-bar fill policies remain unchanged.
- EventTrade stores unrounded measured prices, costs, cash, R and excursion values instead of destroying tiny prices/returns. Compensated fill sums and exact-operand Decimal cash/R calculations avoid recoverable intermediate overflow/underflow; nonrepresentable nonzero evidence fails explicitly.
- Shared real-scalar validation now covers lifecycle prices/thresholds, tick-replay levels/slippage, per-bar replay spreads, and paper-checker quotes/configuration. Lifecycle rejects nonfinite derived ratios instead of publishing Infinity.
- 57 new regression/control methods; 2,620 total tests passed. All prior test files remain identical except three build-version expectations. No enhancement, live-order feature, dependency or ledger migration added.

See DEEP_AUDIT_REPORT_v2.5.73.md and VALIDATION_REPORT_v2.5.73.txt. Back up runtime evidence and extract fresh. Real broker-data replay and native Windows/MT5 shadow checks remain required.
