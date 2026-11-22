"""Synthetic signal/trade row builders shared by the analytics tests.

Extracted in v2.5.138 (T6) from test_history_cohort_revision.py, where
`trade` was already imported by the analytics-contract tests.
"""


def signal(name, confidence=80, direction='BULLISH', tf='M5', rr=2):
    return {'name': name, 'direction': direction, 'timeframe': tf,
            'confidence': confidence, 'rr': rr, 'type': 'INDICATOR',
            'entry': 100., 'sl': 99., 'tp': 102.,
            'signal': 'BUY' if direction == 'BULLISH' else 'SELL', 'notes': ''}


def trade(i, pnl, policy='exclusive-matching-v2', method='sampled_bid_ask'):
    # v2.5.140: real, monotonic ISO timestamps. The previous
    # f'2026-01-01T00:0{i}' format produced invalid, non-monotonic
    # stamps for i >= 10, which the old contract ignored; the
    # recent-trades record-sanity checks (ordering, exit >= fired)
    # require the fixture to model the producer's real timestamps.
    from datetime import datetime, timedelta, timezone
    fired = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=i)
    return {'id': i, 'name': 'RSI', 'direction': 'BUY', 'timeframe': 'M5',
            'grade': 'A', 'confidence': 80, 'entry': 100., 'stop_loss': 99.,
            'take_profit': 102., 'rr': 2., 'resolution_method': method,
            'exit_ts': (fired + timedelta(minutes=30)).isoformat(),
            'fired_at': fired.isoformat(), 'fired_ts': i,
            'outcome': 'win' if pnl > 0 else 'loss', 'pnl_r': pnl,
            'scoring_policy': policy}
