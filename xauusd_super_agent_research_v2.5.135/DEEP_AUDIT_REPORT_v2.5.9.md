# Deep Software Audit — v2.5.9

## Outcome

This audit targeted two remaining trust boundaries: the closed-candle package
exported for external analysis and direct writes into the paper ledger. Ten
related validation, precision, and accounting issues were fixed.

## Fixed findings

### Export integrity

1. **Closed-candle claim was not validated**
   - Naive, duplicate, unordered, empty, or malformed frames could be exported
     under `closed_candles_only=true`.
   - Frame type, timestamps, candle geometry, and volume are now validated.

2. **Broker precision was discarded**
   - Exported candle and signal prices were rounded to two decimals.
   - Up to eight decimal places are retained.

3. **Signal group and timestamp could disagree**
   - A signal placed under H1 could still declare M5, and timestamps could be
     naive.
   - Group/timeframe consistency and timezone awareness are required.

4. **Signal numeric content was unchecked**
   - NaN confidence, wrong-side levels, and non-finite key levels could enter
     the portable package.
   - Confidence, positive levels, geometry, and key levels are validated.

### Ledger repository boundary

5. **Signal writes trusted caller objects**
   - Invalid symbols, side, timestamp, confidence, levels, approval, or context
     could be persisted.
   - The repository now validates all signal fields and uses strict JSON.

6. **Paper-open plans trusted prior layers**
   - Non-finite lot/risk values or wrong-side plan geometry could open a row.
   - Plan economics and geometry are revalidated at persistence.

7. **Checks accepted invalid excursions**
   - NaN MFE/MAE or bad prices could overwrite open state.
   - Check fields are finite and range validated.

8. **Close states were unconstrained**
   - Arbitrary status strings and non-finite P&L could become final outcomes.
   - Final status, price, P&L, excursions, and reason are validated.

9. **Event type was unconstrained**
   - Empty event types could consume the unique event key.
   - Event type must be non-empty.

10. **Summary mixed censored/error outcomes**
    - Any non-null P&L entered completed paper performance.
    - Summary now uses resolved wins and losses only.

## Verification

- 219/219 unit and regression tests passed.
- Python compilation passed.
- New tests cover malformed export frames, precision, signal consistency,
  signal/context validation, plan validation, check/close validation, and
  resolved-only summaries.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Operational

1. Frame validation cannot prove that the final bar is closed; that remains a
   feed/caller contract. Preserve `closed_only=True` at MT5 retrieval.
2. Add a data-cutoff timestamp and broker/server identity to portable exports.
3. Multi-process writers still need a single-writer policy or file/database
   locking beyond the current in-process controls.

### Engineering debt

4. Consolidate repeated numeric and geometry validators across database,
   ledger, backtest, export, and risk modules.
5. Add recent-versus-baseline windows to drift monitoring.
6. Add backup-before-migration for the paper ledger.
7. Replace residual two-decimal formatting in user-interface-only paths with
   broker-digit-aware presentation.

### Research governance

8. External analysis should reject packages without matching provenance,
   configuration hash, and data cutoff.
9. Do not combine expired/error records with resolved performance.
10. Continue broker demo/shadow validation before strategy expansion.

## Recommendation

Use v2.5.9 as the next baseline. Before strategy work, add export cutoff/broker
identity and recent-window drift checks, then complete an MT5 shadow run.