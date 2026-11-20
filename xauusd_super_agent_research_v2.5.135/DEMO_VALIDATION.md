# Forward-demo validation protocol

Run one unchanged ruleset for at least 4–8 weeks. Do not tune thresholds during
the observation window.

1. Use a broker demo account with the same symbol specification intended for
   later deployment.
2. Start the scanner. Qualified decisions are appended to
   `data/audit_events.jsonl` with a hash, rule version, data timestamp, filter
   context, and risk-plan result.
3. Copy `data/demo_outcomes.example.csv` to `data/demo_outcomes.csv`.
4. For each completed paper trade, record its audit `event_hash`, realized
   `pnl_r` **net of observed spread, commission, and slippage**, actual fills,
   and slippage.
5. Before collecting outcomes, freeze and record the acceptance parameters.
   The defaults are 100 completed outcomes, maximum 10R drawdown, no more than
   80% of positive R from one regime, and a positive lower bound for the
   deterministic bootstrap 95% expectancy interval.
6. Generate a report with:

```bash
python demo_report.py \
  --min-outcomes 100 \
  --max-drawdown-r 10 \
  --max-regime-concentration 0.80 \
  --bootstrap-seed 2300
```

The report is saved atomically to `data/demo_report.json`. Invalid JSONL lines,
unknown or duplicate hashes, non-finite outcomes, mixed rule versions, or a
failed statistical gate force `acceptance_status` to `NOT_READY`.

Minimum promotion evidence:

- at least 100 completed demo outcomes
- positive expectancy after observed costs
- positive lower bound of the bootstrap 95% expectancy interval
- acceptable drawdown under the fixed risk policy
- no single direction, session, or regime responsible for nearly all profit
- actual spread and slippage close to research assumptions
- no rule changes during the measured window

If a rule changes, increment the rule version in `AuditLogger` and restart the
validation clock. A `PASS` report is evidence for further review only; live and
automatic execution remain intentionally absent.