"""Presentation-only legacy account formatting; never converts or mutates amounts."""
import math
import re
from numbers import Real

_CURRENCY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,15}\Z", re.ASCII)


def _finite(value):
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    try:
        value = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return value if math.isfinite(value) else None


def _amount(value, *, signed=False):
    if value == 0:
        value = 0.0  # avoid treating IEEE negative zero as a loss
    magnitude = abs(value)
    if magnitude and (magnitude < 1e-8 or magnitude >= 1e12):
        text = f"{value:.6e}"
    else:
        text = f"{value:,.8f}"
        whole, _, fraction = text.partition('.')
        fraction = fraction.rstrip('0').ljust(2, '0')
        text = whole + '.' + fraction
    return ('+' if signed and value > 0 else '') + text


def account_display(account):
    """Return safe strings for a single caller-supplied observation, or None.

    A currency label is never inferred; values are display-rounded, not converted.
    The caller must separately decide whether the observation is fresh.
    """
    if not isinstance(account, dict):
        return None
    values = {k: _finite(account.get(k)) for k in ('equity','profit','free_margin')}
    if any(value is None for value in values.values()):
        return None
    raw = account.get('currency')
    raw = raw.strip() if isinstance(raw, str) else ''
    currency = raw if _CURRENCY.fullmatch(raw) else None
    server = account.get('server')
    if isinstance(server, str):
        server = ''.join(ch if ch.isprintable() else '?' for ch in server.strip())
        server = server[:23] + '…' if len(server) > 24 else server
    else:
        server = ''
    leverage = _finite(account.get('leverage'))
    leverage_text = '1:' + str(int(leverage)) if leverage is not None and leverage.is_integer() and 0 < leverage <= 1000000 else 'unavailable'
    return {'currency': currency or 'unavailable',
            'equity': _amount(values['equity']),
            'profit': _amount(values['profit'], signed=True),
            'free_margin': _amount(values['free_margin']),
            'server': server or 'unavailable', 'leverage': leverage_text}
