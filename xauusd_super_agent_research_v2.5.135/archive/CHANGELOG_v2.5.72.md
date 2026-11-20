# v2.5.72 — volume evidence and pre-score plan integrity

- Flat OBV now means no accumulation/distribution evidence, not falling OBV. Price equality no longer counts as a price divergence. The five-increment comparison avoids integer cumulative overflow and huge-prefix cancellation; fewer than six rows supply no OBV comparison.
- VWAP uses finite typical prices and shared exact-operand weighted-price arithmetic instead of overflowing products/cumulative sums. Exact close/VWAP equality produces NEUTRAL/WATCH rather than a bearish label. Percentage text uses finite Decimal arithmetic.
- Added finite aligned money_flow_index with explicit zero-flow neutrality (50), positive-only flow 100, negative-only flow 0, and original 14-row rolling warm-up. Raw typical-price sums and Decimal flows avoid epsilon-volume bias, price-sum/product overflow and direction loss through prematurely rounded typical prices.
- Volume spikes with an unchanged close are neutral WATCH activity, not invented selling evidence.
- Volume spikes retain sample-standard-deviation and >2 sigma policy, using scaled-safe Decimal arithmetic rather than overflowing/underflowing variance intermediates.
- Volume detection captures and validates its consumed HLCV values before analysis; malformed numbers/geometry no longer yield partial evidence behind broad exception handlers. Missing Volume and empty/all-zero valid inputs remain supported.
- Detector registry now filters impossible raw plans before deriving directional scores, and checks derived plans too. Direct directional-score and confluence functions ignore invalid geometry. The real-scalar guard also rejects unrepresentable R:R.
- Raw detector outputs require real numeric scalars. Public scoring still supports numeric-text/Decimal adapters by normalizing an owned copy before the strict geometry guard. No caller mutation or retained-test relaxation.
- 49 new regression/control methods; 2,563 total retained/new executed tests. Only three prior build-version expectations change; other retained test files are byte-identical.
- No strategy optimization, new live-order capability, dependency, tracker schema/history migration or feature enhancement.

See DEEP_AUDIT_REPORT_v2.5.72.md and VALIDATION_REPORT_v2.5.72.txt. Back up evidence and use a fresh extraction. Real broker-data replay and native Windows/MT5 shadow validation remain required.
