"""Validate native broker numbers before coercion can erase bad types."""
from collections.abc import Mapping
from numbers import Real
import math

FLOAT_FIELDS = (
    'trade_tick_size', 'trade_tick_value', 'trade_tick_value_loss',
    'volume_min', 'volume_max', 'volume_step', 'volume_limit', 'point',
    'trade_contract_size',
)
INTEGER_FIELDS = ('trade_stops_level', 'trade_freeze_level', 'digits')
REQUIRED_FIELDS = ('trade_tick_size', 'trade_tick_value', 'volume_min', 'volume_max', 'volume_step')


def broker_number(value, field):
    # numpy booleans are not Real; Python bool is Real but explicitly refused.
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f'Invalid broker {field}: require a real number, not boolean/text/missing')
    # Reject a negative native value before conversion can underflow it to -0.
    if value < 0:
        raise ValueError(f'Invalid broker {field}: require finite nonnegative value')
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f'Invalid broker {field}: require finite nonnegative value') from exc
    if not math.isfinite(number) or number < 0:
        raise ValueError(f'Invalid broker {field}: require finite nonnegative value')
    return number


def normalize_symbol_spec(spec, *, require_native_fields=False):
    if not isinstance(spec, Mapping):
        raise ValueError('Broker symbol specification must be a mapping')
    required = FLOAT_FIELDS + INTEGER_FIELDS if require_native_fields else REQUIRED_FIELDS
    for field in required:
        if field not in spec:
            raise ValueError(f'Missing broker {field}')
    result = {}
    for field in FLOAT_FIELDS + INTEGER_FIELDS:
        if field not in spec:
            continue
        value = broker_number(spec[field], field)
        if field in INTEGER_FIELDS:
            # Validate the finite native domain above, but never use its
            # rounded float projection as the broker's integer constraint.
            integer = int(spec[field])
            if spec[field] != integer:
                raise ValueError(f'Invalid broker {field}: require an integer')
            value = integer
        result[field] = value
    if any(result[field] <= 0 for field in ('trade_tick_size', 'volume_min', 'volume_max', 'volume_step')):
        raise ValueError('Incomplete broker tick-size or volume specification')
    if result['volume_max'] < result['volume_min']:
        raise ValueError('Broker volume_max is below volume_min')
    if max(result.get('trade_tick_value_loss', 0), result['trade_tick_value']) <= 0:
        raise ValueError('Incomplete broker tick-value specification')
    if result.get('trade_stops_level', 0) > 0 and result.get('point', 0) <= 0:
        raise ValueError('Invalid broker point: required for positive stop levels')
    if 'symbol' in spec:
        if not isinstance(spec['symbol'], str) or not spec['symbol'].strip():
            raise ValueError('Invalid broker symbol')
        result['symbol'] = spec['symbol']
    return result
