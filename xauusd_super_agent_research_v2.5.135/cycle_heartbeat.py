"""Periodic scan-cycle heartbeat (v2.5.140, audit T3).

Before v2.5.140 the cycle journal was heartbeated only at phase
boundaries. One long phase — an MT5 stall, a slow timeframe fetch —
could exceed the 300 s recovery lease, so a live cycle was reaped as
recovered_incomplete and, when its owner finally committed, the commit
silently no-oped and the cycle stayed mislabelled forever.

Two defences now:

* This timer refreshes the staged cycle's heartbeat every
  DEFAULT_INTERVAL_SECONDS while the cycle runs, independent of phase
  progress. The beat is best-effort: a failing store must never kill
  the scan loop, so beat exceptions are swallowed here (the loop's own
  writes surface real store failures).
* commit_cycle() in both journal stores (database.py, trade_ledger.py)
  transitions a reaped cycle to 'committed_after_recovery' and reports
  it, so even a cycle that outran the timer ends truthfully labelled.

Threading: one daemon thread per live cycle, started at begin_cycle
and stopped after commit. The ledger journal serialises its operations
behind its own lock and the database journal opens a short write
connection per beat, so a timer beat cannot interleave inside another
journal write; no new shared state is introduced.
"""

import threading

DEFAULT_INTERVAL_SECONDS = 60.0


class CycleHeartbeat:
    """Daemon timer that beats ``beat(cycle_id)`` until stopped."""

    def __init__(self, beat, cycle_id, interval=DEFAULT_INTERVAL_SECONDS):
        self._beat = beat
        self._cycle_id = cycle_id
        self._interval = max(0.01, float(interval))
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="cycle-heartbeat", daemon=True)

    def _run(self):
        while not self._stop.wait(self._interval):
            try:
                self._beat(self._cycle_id)
            except Exception:
                # Best-effort by design (see module docstring).
                pass

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2.0)


def start_cycle_heartbeat(beat, cycle_id, interval=DEFAULT_INTERVAL_SECONDS):
    """Start a CycleHeartbeat, or return None when there is no cycle.

    Construction/start failures also yield None: the heartbeat is a
    safety improvement, never a reason to fail a scan cycle (the
    journal still has its phase-boundary beats and the truthful
    commit transition as backstops)."""
    if not cycle_id:
        return None
    try:
        return CycleHeartbeat(beat, cycle_id, interval).start()
    except Exception:
        return None
