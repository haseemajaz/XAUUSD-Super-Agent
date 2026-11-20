# Deep Software Audit — v2.5.6

## Outcome

This audit reviewed stateful runtime paths that remain active after a signal is
created: lifecycle freshness, portfolio risk, paper-trade transitions, audit
lineage, and news-gate inputs. Twelve related correctness and integrity issues
were fixed.

## Fixed findings

### Lifecycle integrity

1. **Future signals became age zero**
   - Negative age was clamped to zero.
   - Future timestamps now produce an explicit invalid result.

2. **Missing timestamps bypassed freshness**
   - Missing signal/evaluation time returned zero age.
   - Directional signals now require valid datetime inputs.

3. **Unknown timeframe inherited M1 behavior**
   - A typo used a three-minute default freshness window.
   - Unsupported timeframes now fail explicitly.

4. **Threshold normalization was incomplete**
   - Values were converted for finiteness but the original string/object was
     later compared.
   - Normalized finite floats are used consistently.

### Portfolio controls

5. **Malformed portfolio configuration was accepted**
   - Zero/negative count limits and non-finite percentages produced unsafe or
     inconsistent SQL/cooldown behavior.
   - Configuration is validated at guard creation.

6. **Invalid plan risk entered aggregation**
   - NaN or negative incoming risk could bypass meaningful comparison.
   - Invalid plan risk blocks approval.

7. **Missing historical risk undercounted exposure**
   - SQLite `SUM` ignored null risk on legacy rows.
   - Missing/negative risk in relevant open or completed rows now blocks until
     data is repaired.

### Ledger state machine

8. **Duplicate open looked successful**
   - `INSERT OR IGNORE` was followed by a query returning the existing ID.
   - Duplicate insertion now returns no new trade.

9. **Closed trades remained mutable**
   - Late checks and repeated closes could overwrite final state.
   - Updates require `status='OPEN'` and report whether they changed a row.

10. **Signal approval became stale**
    - Repeated decisions for the same deterministic signal ID were ignored.
    - Signal persistence now updates the latest decision and opening verifies
      persisted approval.

11. **Ledger reads were unlocked**
    - Shared SQLite connection reads could race scanner/checker writes.
    - Open-trade, summary, and close operations use the reentrant lock.

### Audit and news boundaries

12. **Audit/news inputs could corrupt meaning**
    - Payload keys could replace audit lineage fields, NaN produced nonstandard
      JSON, and news windows accepted weakly typed values.
    - Reserved keys, finite JSON, event types, news windows, and timestamps are
      validated.

## Verification

- 196/196 unit and regression tests passed.
- Python compilation passed.
- Eight new tests cover future/missing lifecycle time, threshold normalization,
  portfolio configuration and missing risk, news/audit input integrity,
  duplicate open, immutable close, and signal decision updates.
- No order-placement code was introduced.

## Remaining risks before enhancements

### Operational validation

1. Exercise scanner and trade checker concurrently for multi-hour demo runs.
2. Add forced process-kill/restart tests around SQLite WAL recovery.
3. Decide a fail-closed policy for missing or stale economic-calendar data;
   the current empty-calendar behavior remains permissive.

### Engineering debt

4. Add a tamper-evident hash chain across audit records; per-record hashes do
   not detect deletion or reordering.
5. Introduce explicit schema versioning and migrations for the paper ledger.
6. Use one shared session classifier across the ledger, pattern engine, and
   signal filter.
7. Validate all ledger numeric writes at the repository boundary.

### Research governance

8. Repair or quarantine legacy rows missing risk percentage before evaluating
   portfolio performance.
9. Keep paper-ledger results separate from broker-fill evidence.
10. Continue requiring prospective calibration and shadow execution before
    strategy additions.

## Recommendation

Use v2.5.6 as the next baseline. Before further enhancements, run concurrent
scanner/checker soak tests and define how stale or unavailable news data should
affect qualification.