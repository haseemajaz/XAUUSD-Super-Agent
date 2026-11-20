# v2.5.90 — ownership and cleanup stabilization

- Retain uncertain lease handles until closed, block reuse and support explicit cleanup retry.
- Prevent false successful worker shutdown after failed lease cleanup.
- Preserve primary acquisition/body/unlock errors across secondary cleanup faults.
- Quarantine failed inherited-descriptor closes without unlocking the parent lease; attempt every fork detach.
- Preserve MT5 initialization failures across shutdown and traceback faults; retain shutdown obligation and readiness refusal.
- Add 32 regression methods and a separate 334-case ownership/error matrix in audit evidence.
- Keep all prior strategy/risk behavior and dependency requirements; enhancements remain paused pending external acceptance.
