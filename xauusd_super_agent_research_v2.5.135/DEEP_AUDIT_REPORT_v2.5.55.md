# Deep audit — v2.5.55

## Scope and baseline
Verified the delivered v2.5.54 archive SHA-256 before restoring its source:
7836ce083eda8c3a9a4c71b68bd4833fb6db45600ad45e5ad200d6e5aac9ed74.
The pass audits its legacy Monte Carlo helper, serialization/reader contracts and
Monte Carlo dashboard interpretation. Research strategy expansion stayed paused.

## Reproduced issues
Raw terminal balances were rounded before final profit/half-balance comparisons;
small genuine gains became zero-profit and small threshold breaches disappeared.
Multiply-before-divide risk sizing could overflow even for representable actual
risk. Simulated paths could become non-finite without rejection. Percentile
interpolation could overflow its difference across finite signed extrema.

Boolean settings were accepted as numbers; text/seeds could produce inconsistent
TypeErrors; NumPy counts/seeds could survive into non-serializable JSON. There
was no supported workload cap before RNG allocation and every full trajectory
was retained. Ten sample slots duplicated paths when fewer than ten simulations
ran. Insolvent paths stopped at different lengths, without aligned display marks.

The dashboard labelled an arithmetic mean Median, treated missing marks as zero,
implied p5/p95 were worst/best extremes, assumed dollar units, and labelled a
terminal half-balance comparison as loss/ruin-like risk without its path limitation.
New schema fields and sampled assumptions were not validated by the old reader.

48 focused methods on unchanged v2.5.54: 30 failures, 9 errors, 9 passes; no skips.
These are regression outcomes, not a count of independent bugs. Baseline errors
include invalid-seed/text TypeErrors, NumPy serialization and absent metadata.
All 48 focused methods pass after correction; no existing assertions relaxed.

## Implemented contracts
The model remains two-point IID fixed-fraction compounding with historical
average winning/losing R. Winning R may be zero (e.g. rounded parent summary);
losing R is nonpositive. Win probability 0..100, positive initial balance and
risk (0,100] are validated as finite real non-booleans, not text. Counts and
nonnegative seeds are genuine integers; NumPy values normalize to Python values.
None seeds remain nondeterministic and cannot be replayed from that seed alone.

Per-call bounds: <=100,000 trades, <=100,000 simulations, <=5,000,000 nominal
steps; checked before RNG allocation. Actual early-stopped paths may use fewer
steps. These are supported operational budgets, not a stochastic or trading policy.
Only O(simulations + ten selected paths of at most 51 marks) storage is retained.
Runtime remains O(nominal steps) worst case, plus sorting final balances.

Raw balance compounding feeds terminal probabilities and percentiles. Any
unrepresentable float change/balance rejects the whole simulation. Fractional
risk and convex percentile interpolation avoid avoidable intermediate overflow.
Raw percentile and selected-path values are returned; presentation handles digits.
This remains floating-point arithmetic, not arbitrary-precision accounting.

A nonpositive balance stops that path without clamping debt or simulating further
trades. Selected paths carry the terminal value through the displayed horizon.
The stop rule is retained; padding changes display alignment, not terminal P&L.
Unique evenly spaced simulation indices select min(simulations,10) paths, not
quantile representatives. Display horizon=min(trades,50), indices=0..horizon.

Simulation schema 1 declares used rate/average R, model, terminal risk semantics,
absorption and selected simulation/trade indices. Its reader checks alignment,
initial marks, allowed two-point steps and probability-zero/one support, plus
absorbed-state consistency. Used inputs must match parent reported metrics.
Legacy schema-less artifacts remain on the earlier finite/shape reader; their
paths can be shorter or duplicated and lack used-input/model attestation. A new
reader does not silently rewrite those artifacts or infer absent provenance.

The prob_profit field means strictly terminal balance >start; legacy prob_ruin
means strictly terminal balance <half start. Exact-half cases are not included.
It is NOT probability of ever hitting a drawdown/ruin barrier. No new path-risk
measure was added. Percentiles use all raw terminal balances. Displayed median
uses the available selected path values per mark, not the full simulated population;
legacy missing marks are omitted, not fabricated zeros. Axis uses balance units,
and p5/p95 are percentiles, not extremes. Straight segments avoid spline-created
intermediate peaks. The first-50 display horizon and limited samples are explicit.

## Verification
Full source, clean staged and extracted release suites: 1,703 tests passed each,
no skips. New focused methods: 48; prior methods: 1,655. Python AST/compile:
159 files. JavaScript syntax: 2 standalone and 5 inline bundles. Selected renderMC
functions execute under Node with stub DOM/Chart to verify median, missing points,
zero probability, labels and units; no native browser rendering claim.
Payload manifest: 384 entries; archive CRC, exact membership and every SHA verified.
No packaged runtime databases, Python caches/bytecode or logs. No direct order_send
call sites found; no automatic execution capability added. Isolated QA dependencies
were installed after sandbox restoration; native MT5 is not installed or exercised.

## Limitations and enhancement gates
These fixes do not establish predictive accuracy, calibration, profitable setups
or genuine broker fills. Gross historical report inputs are still rounded before
projection. The two-point IID model omits fees, swaps, slippage, serial dependence,
regime changes, heterogeneity, selection uncertainty and broker margin/liquidation.
Negative absorbed balances are model values, not a broker margin policy.

A matching config/shape or feasible sample step is not authentication. Full final
balances, all trajectories and RNG state are not retained in the artifact; large
simulation probabilities/quantiles cannot be independently reconstructed from ten
selected paths. Pointwise sample median need not be any actual simulated path.
Extremely small increments may still be lost at floating-point precision. The
work cap is not a latency guarantee. Cooperative cancellation checks surround
Monte Carlo, but this pass does not interrupt it internally or native calls/writes.

No native Windows/Tk/Python3.12/MT5 broker session or demo fills were tested.
Before enhancements, run frozen replay comparisons and broker-specific demo/shadow
validation across rollover/DST, spread spikes, stale feeds and reconnects; retain
concurrency/forced-kill/coordinated recovery gates. An empirical distribution,
path-level drawdown model or prospective calibration needs a separately scoped
change, not additional certainty from this maintenance release. Back up operational
data and use a fresh extraction; historical data/artifacts are not auto-repaired.
