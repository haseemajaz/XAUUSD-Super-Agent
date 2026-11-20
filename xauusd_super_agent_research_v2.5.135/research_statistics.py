"""Finite research statistics. No trading policy or display rounding here."""
from decimal import Decimal, localcontext
from datetime import datetime, date, timedelta
from fractions import Fraction
from statistics import mean as exact_mean
import math
from numbers import Integral
from numpy import bool_ as numpy_bool, ndarray, complexfloating, datetime64, timedelta64


def finite_number(value, label='value'):
    if isinstance(value, (bool, numpy_bool)):
        raise ValueError(f'{label} must not be boolean')
    if isinstance(value, (complex, complexfloating, ndarray, datetime, date,
                          timedelta, datetime64, timedelta64, list, tuple, dict)):
        raise ValueError(f'{label} must be a real numeric scalar')
    try:
        number = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f'{label} must be a finite number') from exc
    if not math.isfinite(number):
        raise ValueError(f'{label} must be a finite number')
    return number


def stored_number(value, label='stored value'):
    """Native SQLite numeric evidence; never coerce corrupt TEXT or BLOB."""
    if type(value) not in (int, float):
        raise ValueError(f'{label} must be a native stored number')
    return finite_number(value, label)


def stored_resolved_r(status, value):
    """Only sign-consistent native WIN/LOSS evidence is resolved performance."""
    number = stored_number(value, 'stored resolved pnl_r')
    if (status not in ('WIN', 'LOSS') or status == 'WIN' and number <= 0
            or status == 'LOSS' and number >= 0):
        raise ValueError('Resolved status contradicts stored pnl_r')
    return number


def finite_values(values):
    return [finite_number(value, 'outcome') for value in values]


def integer(value, label, minimum=0):
    if isinstance(value, (bool, numpy_bool)) or not isinstance(value, Integral) or minimum is not None and value < minimum:
        raise ValueError(f'{label} must be an integer' + (f' >= {minimum}' if minimum is not None else ''))
    return int(value)


def finite_sum(values):
    values = finite_values(values)
    try:
        result = math.fsum(values)
    except OverflowError:
        # Exact float operands have at most ~1383 decimal places across their
        # exponent range. Extra precision also accommodates realistic row counts.
        with localcontext() as context:
            context.prec = 2000 + len(str(len(values)))
            result = float(sum((Decimal.from_float(value) for value in values), Decimal(0)))
    if not math.isfinite(result):
        raise ValueError('Outcome sum exceeds finite reporting range')
    return result


def finite_mean(values):
    values = finite_values(values)
    if not values:
        raise ValueError('Mean requires outcomes')
    # statistics.mean sums exact integer ratios and rounds only after division.
    # Rounding fsum first can move the final mean by one ULP at a gate boundary.
    result = exact_mean(values)
    if not math.isfinite(result):
        raise ValueError('Mean exceeds finite reporting range')
    if result == 0.0 and finite_sum(values) != 0.0:
        raise ValueError('Nonzero mean/expectancy underflows representable precision')
    return result


def drawdown(values):
    values = finite_values(values)
    with localcontext() as context:
        context.prec = 2000 + len(str(len(values)))
        equity = peak = worst = Decimal(0)
        for value in values:
            equity += Decimal.from_float(value)
            peak = max(peak, equity)
            worst = max(worst, peak - equity)
        result = float(worst)
    if not math.isfinite(result):
        raise ValueError('Drawdown exceeds finite reporting range')
    return result


def finite_equity(values):
    """Exact-operand cumulative curve, refusing any unrepresentable prefix."""
    values = finite_values(values)
    result = []
    with localcontext() as context:
        context.prec = 2000 + len(str(len(values)))
        equity = Decimal(0)
        for value in values:
            equity += Decimal.from_float(value)
            point = float(equity)
            if not math.isfinite(point):
                raise ValueError('Equity prefix exceeds finite reporting range')
            result.append(point)
    return result


def profit_factor(values):
    values = finite_values(values)
    if not any(value < 0 for value in values):
        return None
    # Sum exact binary-float operands before dividing: scaling each observation
    # both double-rounds finite ratios and can erase an entire positive gross.
    wins = sum((Fraction.from_float(value) for value in values if value > 0), Fraction())
    losses = -sum((Fraction.from_float(value) for value in values if value < 0), Fraction())
    try:
        ratio = float(wins / losses)
    except OverflowError as exc:
        raise ValueError('Profit factor exceeds finite reporting range') from exc
    if not math.isfinite(ratio):
        raise ValueError('Profit factor exceeds finite reporting range')
    if wins and ratio == 0.0:
        raise ValueError('Nonzero profit factor underflows representable precision')
    return ratio
