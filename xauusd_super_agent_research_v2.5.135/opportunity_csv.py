"""Shape-checked, spreadsheet-aware CSV for the current research snapshot.

This protects common spreadsheet formula prefixes, not every importer or
spreadsheet application. Values remain research data, not trade approval.
"""
import csv
import io
import math

FIELDS = (
    'timestamp', 'id', 'timeframe', 'direction', 'scenario', 'state',
    'decision_grade', 'score', 'readiness', 'trigger', 'entry_low',
    'entry_high', 'invalidation', 'target', 'estimated_rr',
    'distance_atr', 'session', 'volatility', 'mtf', 'blockers',
)

class InvalidOpportunityExport(ValueError):
    """The snapshot contains a field that cannot be exported faithfully."""


def _text(value):
    if value is None:
        return ''
    if not isinstance(value, str) or '\x00' in value:
        raise InvalidOpportunityExport('Invalid text field')
    stripped=value.lstrip()
    leading=value[:len(value)-len(stripped)]
    # Preserve values except for the explicit spreadsheet-safety apostrophe.
    # Tabs and line breaks at the start can themselves be interpreted specially.
    if stripped[:1] in ('=', '+', '-', '@') or any(c in leading for c in '\t\r\n'):
        return "'" + value
    return value


def _number(value):
    if value is None:
        return ''
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidOpportunityExport('Invalid numeric field')
    try:
        if not math.isfinite(value):
            raise InvalidOpportunityExport('Non-finite numeric field')
    except OverflowError as exc:
        raise InvalidOpportunityExport('Numeric field out of range') from exc
    return value


def _mapping(item, key):
    value=item.get(key)
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InvalidOpportunityExport('Invalid context mapping')
    return value


def opportunity_csv(items):
    """Return a complete CSV, or reject the whole export before responding."""
    if not isinstance(items, list):
        raise InvalidOpportunityExport('Scenario list unavailable')
    rows=[]
    for item in items:
        if not isinstance(item, dict):
            raise InvalidOpportunityExport('Invalid scenario')
        entry=item.get('entry_zone')
        if entry is None:
            entry=[None, None]
        if not isinstance(entry, list) or len(entry)!=2:
            raise InvalidOpportunityExport('Invalid entry zone')
        ready=_mapping(item, 'readiness')
        session=_mapping(item, 'session')
        volatility=_mapping(item, 'volatility')
        mtf=_mapping(item, 'multi_timeframe')
        blockers=ready.get('blockers')
        if blockers is None:
            blockers=[]
        if not isinstance(blockers, list) or not all(isinstance(x, str) and '\x00' not in x for x in blockers):
            raise InvalidOpportunityExport('Invalid blocker list')
        row={name:_text(item.get(name)) for name in ('timestamp','id','timeframe','direction','scenario','state','decision_grade')}
        row.update({name:_number(item.get(name)) for name in ('score','trigger','invalidation','target','estimated_rr','distance_atr')})
        row.update(readiness=_text(ready.get('status')),entry_low=_number(entry[0]),entry_high=_number(entry[1]),
                   session=_text(session.get('name')),volatility=_text(volatility.get('regime')),
                   mtf=_text(mtf.get('label')),blockers=_text(' | '.join(blockers)))
        rows.append(row)
    stream=io.StringIO(newline='')
    writer=csv.DictWriter(stream,fieldnames=FIELDS,lineterminator='\r\n')
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()
