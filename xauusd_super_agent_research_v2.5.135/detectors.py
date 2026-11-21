"""Modular detector registry.

The legacy implementations remain in the patterns package for compatibility.  New code
should use this registry so detector groups can be tested and replaced
independently without changing the scanner or backtester.
"""

from patterns import (
    detect_candles, detect_smc, detect_chart, detect_sr, detect_indicators,
    detect_bill_williams, detect_volume, detect_session_and_gold,
    detect_killzones, detect_htf_bias, detect_fibonacci,
    detect_sr_flip, detect_breakout_retest, detect_ema_pullback,
    detect_liquidity_sweep_reversal, detect_momentum_shift,
    detect_swing_failure, detect_inside_bar_breakout,
    detect_trendline_break_retest, detect_volume_reversal_bar,
    detect_triple_confluence, detect_asian_range_fade, detect_hh_hl_pullback,
    detect_probability_score, valid_pattern_geometry,
)
from playbook_strategies import detect_playbooks
from asian_studies import detect_asian_studies


BASE_DETECTORS = {
    "validated_playbooks": detect_playbooks,
    "candles": detect_candles,
    "smc": detect_smc,
    "chart": detect_chart,
    "support_resistance": detect_sr,
    "indicators": detect_indicators,
    "bill_williams": detect_bill_williams,
    "volume": detect_volume,
    "session_gold": detect_session_and_gold,
    "killzones": detect_killzones,
    "htf_bias": detect_htf_bias,
    "fibonacci": detect_fibonacci,
}

EXPERIMENTAL_DETECTORS = {
    "asian_studies": detect_asian_studies,
    "sr_flip": detect_sr_flip,
    "breakout_retest": detect_breakout_retest,
    "ema_pullback": detect_ema_pullback,
    "liquidity_sweep": detect_liquidity_sweep_reversal,
    "momentum_shift": detect_momentum_shift,
    "swing_failure": detect_swing_failure,
    "inside_bar": detect_inside_bar_breakout,
    "trendline_retest": detect_trendline_break_retest,
    "volume_reversal": detect_volume_reversal_bar,
    "triple_confluence": detect_triple_confluence,
    "asian_range_fade": detect_asian_range_fade,
    "hh_hl_pullback": detect_hh_hl_pullback,
}


def run_detectors(df, timeframe, enabled=None, include_experimental=False):
    registry = dict(BASE_DETECTORS)
    if include_experimental:
        registry.update(EXPERIMENTAL_DETECTORS)
    names = list(registry) if enabled is None else list(enabled)
    results = []
    for name in names:
        if name not in registry:
            raise KeyError(f"Unknown detector: {name}")
        results.extend(registry[name](df, timeframe))
    # Match scan_all's pre-score guard: rejected detector plans must not
    # manufacture a valid-looking composite direction before later filtering.
    results=[row for row in results if valid_pattern_geometry(row)]
    if results:
        results.extend(detect_probability_score(df,timeframe,results))
    return [row for row in results if valid_pattern_geometry(row)]