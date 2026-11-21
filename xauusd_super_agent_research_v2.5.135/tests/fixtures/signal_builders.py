"""Synthetic setup / pattern / live-state builders shared across test
modules (v2.5.139, T5 consolidation tranche).

Extracted verbatim from the test modules that originally defined
them — `setup` from test_v2524_web_resolution, `pattern`/`SPEC` from
test_risk_manager, `pattern_sample` from test_v2517_startup_hotfix
(there named `sample`), and `live_sample` from
test_v2527_live_publication (there named `sample`). The original
modules re-export the names, so existing importers keep working;
new code should import from here.
"""
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from patterns import Direction, Pattern, PatternType

UTC = timezone.utc


def setup(name='fixture', side='BUY'):
    return {'name': name, 'direction': side, 'timeframe': 'M5', 'entry': 100.,
            'sl': 99. if side == 'BUY' else 101., 'tp': 102. if side == 'BUY' else 98.,
            'rr': 2., 'confidence': 80.}


SPEC = {
    "trade_tick_size": 0.01,
    "trade_tick_value": 1.0,
    "trade_tick_value_loss": 1.0,
    "volume_min": 0.01,
    "volume_max": 100.0,
    "volume_step": 0.01,
}


def pattern(side="BUY", grade="A", entry=3000, stop=2990, target=3020):
    return SimpleNamespace(
        signal=side,
        _grade=grade,
        entry=entry,
        stop_loss=stop,
        take_profit=target,
        rr=abs(target - entry) / abs(entry - stop),
    )


def pattern_sample(direction=Direction.NEUTRAL):
    return Pattern('fixture', PatternType.CANDLE, direction, 90, 'M5',
                   datetime.now(UTC) - timedelta(seconds=1), 100., 99., 102.)


_A = 'a' * 64


def live_sample(**overrides):
    now = time.time()
    result = {'connected': True, 'error': '', 'price': 100.001234, 'bid': 100., 'ask': 100.002468, 'spread': .002468,
              'last_scan_epoch': now, 'last_quote_epoch': now, 'scan_count': 1, 'account_identity_sha256': _A,
              'symbol': 'XAUUSDm', 'account': {'account_identity_sha256': _A}, 'timestamp': 'now',
              'signals': [{'name': 'signal'}], 'opportunities': [{'id': 'candidate'}], 'opportunity_events': [],
              'radar': {'candidates': [{'id': 'candidate'}]}, 'ma_rsi': {}, 'smc_price_action': {}, 'fib_fvg': {},
              'candles': {'M1': [{'t': datetime.now(timezone.utc).isoformat(), 'o': 100., 'h': 101., 'l': 99., 'c': 100., 'v': 1.}]},
              'ai_export_snapshot': {'internal': 'large cached evidence'}}
    result.update(overrides)
    return result
