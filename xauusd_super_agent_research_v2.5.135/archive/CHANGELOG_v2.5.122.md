# v2.5.122
- Clear page-session signal history heading and reload scope; observed signals are not executed trades.
- Full USD levels, research-score/ratio labels and supplied timestamp; full-width entry, paired stop/target and score/ratio fields, long-value rows.
- Native keyboard details button only for exact signals in the verified current snapshot; older/unavailable entries remain reference-only.
- Original log accumulation, deduplication, memory limit, clickS guard, filtering and research calculations preserved. One display-only DOM identity reference added to original addLog; no new API calls, timers or execution.
