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
    return {'id': i, 'name': 'RSI', 'direction': 'BUY', 'timeframe': 'M5',
            'grade': 'A', 'confidence': 80, 'entry': 100., 'stop_loss': 99.,
            'take_profit': 102., 'rr': 2., 'resolution_method': method,
            'exit_ts': f'2026-01-01T00:0{i+3}:00+00:00',
            'fired_at': f'2026-01-01T00:0{i}:00+00:00', 'fired_ts': i,
            'outcome': 'win' if pnl > 0 else 'loss', 'pnl_r': pnl,
            'scoring_policy': policy}
