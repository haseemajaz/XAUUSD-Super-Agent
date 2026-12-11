"""Per-observation quote-coverage assessment (v2.5.137, coverage v1).

A stored outcome is only as trustworthy as the sampled quotes behind it.
This module turns the broker-timestamped samples observed during one
setup's window into a versioned coverage record:

- first/last valid broker-timestamped quote, sample count, maximum gap,
  interruption count (gaps above the configured threshold), and whether
  the window was completely covered;
- a resolution state distinguishing an adequately observed crossing
  ("observed-crossing"), coverage too thin to support the outcome
  ("insufficient-or-unknown"), a fully covered expiry ("expiry"), and
  "error".

Rules that keep the record honest:
- No crossing is ever reconstructed: a gap across a boundary means the
  crossing time/order is unknown, so the state is insufficient, not
  observed.
- Out-of-order and duplicate timestamps are de-duplicated/sorted, never
  treated as extra coverage.
- Corrupted (non-finite / non-positive) timestamps are discarded and
  counted, never repaired.
- Thresholds are CONFIGURABLE and provisional: they have not been
  validated against a real feed (market closures, session breaks and
  broker outages all create legitimate long gaps), so the defaults are
  deliberately conservative and must be revisited with real data.
"""
from __future__ import annotations

import math
from datetime import datetime, timezone

COVERAGE_VERSION = 1

# Tolerance for "this sample IS the crossing tick" (see assess_coverage).
CROSSING_EPSILON = 1e-6

# Provisional defaults — see module docstring. max_gap_seconds: the
# largest in-window silence still treated as continuous coverage.
DEFAULT_CONFIG = {
    "max_gap_seconds": 300.0,
    "min_samples": 2,
}

STATES = ("observed-crossing", "insufficient-or-unknown", "expiry", "error", "unknown")


def thresholds():
    """The provisional coverage thresholds, for display (v2.5.149).

    Single source for every surface that prints the numbers (digest,
    dashboard guard): max_gap_seconds / min_samples from
    DEFAULT_CONFIG, always labelled provisional — they have not been
    validated against a real feed."""
    return {"max_gap_seconds": float(DEFAULT_CONFIG["max_gap_seconds"]),
            "min_samples": int(DEFAULT_CONFIG["min_samples"]),
            "provisional": True}


def _utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).isoformat()


def assess_coverage(samples, window_start, window_end, *, outcome,
                    crossing_ts=None, config=None):
    """Build a coverage record from raw sample timestamps (epoch seconds).

    samples: iterable of candidate broker timestamps (may be unordered,
    duplicated, or corrupted). outcome: the resolver's outcome for the
    setup ('win'/'loss'/'expired'/'error'). crossing_ts: timestamp of
    the observed boundary crossing for win/loss, else None.
    """
    cfg = dict(DEFAULT_CONFIG)
    if config:
        cfg.update(config)
    max_gap = float(cfg["max_gap_seconds"])
    min_samples = int(cfg["min_samples"])

    valid = []
    corrupted = 0
    for raw in samples or []:
        try:
            ts = float(raw)
        except (TypeError, ValueError):
            corrupted += 1
            continue
        if not math.isfinite(ts) or ts <= 0:
            corrupted += 1
            continue
        valid.append(ts)
    # De-duplicate and sort: duplicates add no coverage, order in the
    # input must not change the assessment.
    stamps = sorted(set(valid))
    in_window = [t for t in stamps if window_start <= t <= window_end]

    gaps = []
    points = [window_start, *in_window, window_end]
    for a, b in zip(points, points[1:]):
        gaps.append(b - a)
    max_gap_seen = max(gaps) if gaps else float(window_end - window_start)
    interruptions = sum(1 for g in gaps[1:-1] if g > max_gap) if len(gaps) > 2 else 0
    edge_gaps = (gaps[0] if gaps else 0.0, gaps[-1] if gaps else 0.0)
    window_complete = (
        len(in_window) >= min_samples
        and max_gap_seen <= max_gap
    )

    if outcome == "error":
        state = "error"
    elif outcome in ("win", "loss"):
        # The crossing is "observed" only if coverage up to the crossing
        # is continuous: no gap above threshold anywhere in
        # [window_start, crossing], and the crossing is anchored in the
        # samples. v2.5.138 (T4): the anchor test is tolerance-based, not
        # exact float equality (which silently downgraded every outcome
        # if a resolver ever recorded a crossing from a derived
        # timestamp). A crossing is anchored when either a sample lies
        # within CROSSING_EPSILON of it (the same tick, allowing for
        # float round-trips through storage — broker timestamps are
        # second-resolution, so 1e-6 s cannot merge distinct ticks), or
        # it falls strictly inside a bracketing sample pair whose gap is
        # within max_gap (continuous coverage across the crossing).
        if crossing_ts is None:
            state = "insufficient-or-unknown"
        else:
            sampled = any(abs(t - crossing_ts) <= CROSSING_EPSILON for t in in_window)
            bracketed = any(
                a < crossing_ts < b and b - a <= max_gap
                for a, b in zip(in_window, in_window[1:])
            )
            if not (sampled or bracketed):
                state = "insufficient-or-unknown"
            else:
                upto = [t for t in in_window if t <= crossing_ts + CROSSING_EPSILON]
                seg = [window_start, *upto]
                seg_gaps = [b - a for a, b in zip(seg, seg[1:])]
                state = (
                    "observed-crossing"
                    if seg_gaps and max(seg_gaps) <= max_gap and len(upto) >= 1
                    else "insufficient-or-unknown"
                )
    elif outcome == "expired":
        state = "expiry" if window_complete else "insufficient-or-unknown"
    else:
        state = "insufficient-or-unknown"

    return {
        "coverage_version": COVERAGE_VERSION,
        "state": state,
        "first_quote_utc": _utc(in_window[0]) if in_window else "",
        "last_quote_utc": _utc(in_window[-1]) if in_window else "",
        "sample_count": len(in_window),
        "max_gap_seconds": round(float(max_gap_seen), 3),
        "interruptions": int(interruptions),
        "window_complete": bool(window_complete),
        "window_start_utc": _utc(float(window_start)),
        "window_end_utc": _utc(float(window_end)),
        "threshold_seconds": max_gap,
        "corrupted_samples": corrupted,
        "edge_gaps_seconds": [round(float(edge_gaps[0]), 3), round(float(edge_gaps[1]), 3)],
    }
