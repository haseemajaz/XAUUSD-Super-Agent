# Deep maintenance audit — v2.5.30

## Scope and baseline
This pass audits broker specification types/scope, symbol fallback, lot caps/grids, structural R:R,
internal risk precision and downstream portfolio reporting. It is not a market-performance study or
strategy enhancement. Delivered v2.5.29 ZIP verified SHA-256:
`6b48c03c9841c5a354964f96b524126ba8bffc5d1ad9ea3226e5104997c5188a`.
ZIP CRC and all 272 payload hashes passed; unchanged baseline suite passed 857 tests (18.727s).

## Reproduced / traced defects
1. With volume_max=.015 and step=.01, the prior sizing code approved .015 lots: it floored raw risk
   size first, then capped it to an off-grid maximum. volume_limit had the same ordering flaw.
2. The round-down helper added an absolute 1e-12 epsilon. Amounts just below a step could be promoted
   above their cap/budget. A floor should not deliberately increase an undersized amount.
3. A broker tick value supplied as True was interpreted as 1 and approved. Native get_symbol_spec
   also converted bools to floats/ints and truncated fractional stops/freezes/digits before downstream
   validation could know the original data was invalid. Missing values were silently coerced to zero.
4. A supplied rr=2 with entry=100, SL=99, TP=100.96 passed minimum 2 although structural R:R was .96.
   Actual Pattern.rr rounds to one decimal, so a genuine 1.96 ratio could similarly become 2 and qualify.
5. With max lot .01 and tick value .0001, an approved plan rounded both stored monetary risk and
   percentage to 0. With min/max/step 1e-9, an approved lot itself rounded to 0. These are direct
   baseline production RiskManager reproductions, not native broker trades.
6. The new real ledger/portfolio integration found another precision loss: even after persisting a
   positive 1e-6 percent exposure, PortfolioDecision.open_risk_pct rounded to 0. Its weekly P&L output
   used the same four-decimal rounding. Internal gate calculations were already unrounded; this was
   an evidence/reporting defect, not a reproduced bypass of the portfolio limit.
7. Configuring EURUSD while only XAUUSD quotes were available resolved XAUUSD through the generic
   alias list. This actual feed-method/mock-SDK reproduction demonstrated wrong-asset fallback.
8. Risk boundaries erased boolean price types through float(), trusted some malformed direct inputs,
   and lacked derived overflow/underflow guards. Point defaulting to tick size could disguise a missing
   actual broker point when positive stop-level constraints required it.
9. Daily anchor write rollback caught only Exception; interruption could leave a changed in-memory
   anchor despite no durable success. The rollback boundary now includes BaseException interruption.

## Corrections
### Shared, type-preserving specification validation
broker_spec validates mappings and native fields before lossy coercion. Real finite nonnegative numbers
are required, booleans (including NumPy), numeric text, None and non-finite/negative inputs are refused.
Tick size and volume min/max/step must be positive, max >= min and an applicable tick value positive.
Stop level, freeze level and digits must be integral; fractional constraints cannot be truncated. An
actual positive point is required when stop levels are positive. Loss tick value fallback remains
available only for an absent/zero loss value, not a malformed supplied value.

Native get_symbol_spec requires its full known field set, includes the resolved symbol and returns {}
with a diagnostic if malformed. RiskManager validates direct specs too and rejects a provided symbol
that does not match the plan. Minimal legacy/direct specs remain supported when their required fields
are valid; an unscoped external spec is not proof of broker identity. Validation of known fields is
not dimensional consistency, trade-mode permission, margin or native order acceptance certification.

### Symbol family
Gold aliases are attempted only if the configured/resolved name is in XAUUSD_ALIASES. Non-gold and
unknown custom names attempt only themselves. Recognized XAUUSD/XAUUSDm/GOLD aliases retain prior
resolution behavior. Unknown gold suffixes require exact broker configuration instead of guessed
fallback. Existing runtime account/symbol/freshness/profile guards remain intact.

### Structural geometry and finite risk
RiskManager parses raw prices/equity/spread as actual real numbers before coercion, rejects booleans,
missing/text/mapping/non-finite values and nonpositive prices, and returns finite rejected-plan values
instead of putting NaN into downstream strict JSON. Directional geometry is required before division.
It recomputes unrounded structural reward/risk from levels. A displayed or supplied pattern ratio cannot
substitute for the actual levels; min_rr still applies to the structural ratio, NOT a spread/slippage/
commission-adjusted executable ratio. No claim of calibrated probability or actual fill R:R is made.

Derived risk budget, broker minimum distance, executable entry, stop risk, lot count and returned risk
values are guarded for finite/positive representability. Tick-grid checks use Decimal representations
rather than overflowing float units and round(inf). Daily anchor persistence restores prior in-memory
state on BaseException interruption. This does not roll back a durable file already committed before
interruption; coordinated recovery and account binding remain separate requirements.

### Lot/risk precision and downstream evidence
Risk and broker caps are combined first, then floored to the configured volume step with Decimal
arithmetic and no absolute positive epsilon. Returned lots below minimum are refused; derived risk
is recomputed from the returned lots and original configured stop-risk model, kept finite and checked
against the original risk budget. Lot, monetary risk and percent are no longer forcibly rounded to
8/2/3 decimals before ledger/portfolio admission. Display strings may still format values for reading.

PortfolioDecision returns the real finite open-risk/weekly-P&L aggregates, not four-decimal zeros.
The actual portfolio gating calculations already used those aggregates and are unchanged. NumPy bool
risk/configuration inputs are now rejected consistently. A real paper ledger integration persists
positive small lot/risk/percentage values, retrieves them unchanged, evaluates positive open exposure,
closes a small loss and verifies a negative nonzero weekly P&L percentage.

The model assumes a zero-origin broker volume grid. It does not prove compatibility with unusual
min-offset volume lattices; those need intended-broker validation. Gross volume_limit is a cap, not
remaining capacity after actual live positions/orders. There is no margin reservation, fee/slippage/
gap loss bound or automatic execution. Risk estimates are model quantities, not realized dollar loss.

## Evidence
42 new methods cover off-grid max/limit and below-minimum cap, 40 cap/step combinations, tiny lots and
sub-cent risk, returned-lot/risk consistency for BUY/SELL, forged and rounded real Pattern ratios,
exact threshold/structural reporting, raw boolean/text/missing/non-finite/nonpositive inputs and JSON
safety, mismatched symbol, every known broker boolean field, fractional constraints, tick-value fallback,
actual point requirements, invalid mappings, derived overflow/underflow and interrupted anchors.
They also check Decimal floors/no epsilon/full finite exponent span, native scope/precision/missing/
invalid/absent specs, non-gold and custom exact names, recognized gold aliases, shared normalizer and
real ledger/portfolio open-exposure and loss-report precision. SDK operations are mocked; SQLite and
production sizing/portfolio modules are real. Prior Node, Flask, concurrency/fork/lifecycle/full-cycle
scanner regressions remain. One old cents-rounded risk assertion now uses a tight numerical comparison
because internal risk is intentionally unrounded, without changing its expected sizing result.

Linux Python 3.13, isolated Flask 3.1.3 QA dependencies and Node were used. Native MT5/Tk/Windows,
broker symbol acceptance, account margin and demo fills were not tested. No new application dependency;
NumPy already exists in requirements. Validation docs record source/stage/package tests, syntax/hashes.
Schemas remain web/paper/tracker 4/3/3. No previous history, account ownership or risk anchors are reset.

## Remaining enhancement gates
- Confirm exact XAUUSDm/native symbol specs on intended Windows/Python/Tk/MT5 broker, including tick
  size/value-loss, quote digits/point, min/max/step, contract currency, stops and spread extremes.
- Verify native broker volume grid/rounding and limits with frozen advisory signals and demo fills;
  validate existing-position capacity, margin, commissions, slippage/gaps and executable entry/exit.
- min_rr is structural, not executable all-cost R:R. Strategy probabilities remain separate calibration
  work; no probability, profitability or future-performance claim follows from these maintenance tests.
- Spec symbol scope is not a broker signature or account-specific freeze across reconnect/account
  change. Native SDK remains process-global; one feed owner per process, live backtest still disabled.
- Unrounded data may change numerical payload precision and conservative threshold outcomes. Preserve
  history; old rounded rows cannot be reliably reconstructed and are not retroactively repaired.
- Rounded display strings are not authoritative risk values. Consumers should use stored numeric fields
  and must not infer zero exposure solely from a UI cents/percent formatting choice.
- Long concurrent broker soak, Windows shutdown/reconnect, DST/rollover, stale data, forced-kill/WAL/
  tracker/audit recovery remain required. Earlier distributed-transaction/native cleanup limits remain.
No strategy expansion, automatic order execution, formal security, bug-free or production-ready claim.
Keep enhancements paused until those broker-specific checks pass.
