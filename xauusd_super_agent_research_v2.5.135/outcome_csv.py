"""Spreadsheet-aware CSV for the webhook-outcome history export.

v2.5.154 Bundle B: ``GET /api/webhook/outcomes?format=csv`` renders
the same filtered outcome records the JSON form returns, following
the journal CSV pattern exactly (journal_csv.py): records are
written verbatim — filtering and exporting select records, they
never rewrite one — and the only rewrite is spreadsheet safety: a
text cell whose first non-whitespace character is one of ``= + - @``,
or which starts with tab/CR/LF whitespace, gains a leading
apostrophe so a spreadsheet cannot interpret it as a formula.
Truncation is never silent: when more outcomes match the filters
than the limit returned, a trailing ``# truncated: ...`` comment row
states how many of how many matching outcomes the file carries.

v2.5.156 Bundle B (audit L2): a downloaded CSV carries its
filters with it — the exporter names the active event/window
filters in the truncation marker, so a saved file is
attributable to the selection that produced it; absent filters
are omitted, never invented.
"""
import csv
import io

FIELDS = (
    "ts_utc", "event", "outcome", "host", "process", "error",
    "reason",
)

_TEXT_FIELDS = FIELDS

_WINDOW_LABELS = {"24h": "24 hours", "7d": "7 days", "30d": "30 days"}


class InvalidOutcomeExport(ValueError):
    """An outcome record cannot be exported faithfully; no CSV is made."""


def _text(value):
    if value is None:
        return ""
    if not isinstance(value, str) or "\x00" in value:
        raise InvalidOutcomeExport("Invalid text field")
    stripped = value.lstrip()
    leading = value[:len(value) - len(stripped)]
    # Preserve values except for the explicit spreadsheet-safety
    # apostrophe. Tabs and line breaks at the start can themselves
    # be interpreted specially by spreadsheet importers.
    if stripped[:1] in ("=", "+", "-", "@") or any(
            char in leading for char in "\t\r\n"):
        return "'" + value
    return value


def outcome_csv(records, total=None, limit=None, event=None,
                window=None, offset=0):
    """Return the complete CSV, or reject the whole export.

    ``total`` is how many outcomes match the filters in all; when
    more rows exist past the served page (``offset + rows < total``),
    the trailing truncation marker is added. ``limit`` (the page
    size that produced the rows) is named in the marker when known.
    A total smaller than the row count is a caller error, never
    silently reconciled.

    v2.5.159 Bundle B (audit L2): the truncation condition is
    page-aware — the old ``total > len(rows)`` over-claimed at
    offset > 0, so the last page and an empty out-of-range page
    both promised a rest ("; page with ?offset= for the rest")
    that did not exist. Now the marker and its suffix appear
    only when a rest exists; an empty out-of-range page keeps a
    disclosure line ("# showing no rows (offset N) of M …")
    that promises no rest.

    ``event``/``window`` (v2.5.156 Bundle B) name the active
    filters in the truncation marker — "matching outcomes for
    event X in the last 24 hours" — so a saved file records the
    selection that produced it. Absent filters are omitted, never
    invented; an event outside the vocabulary cannot reach here
    (the route validates it first), and an unknown window is a
    caller error.

    ``offset`` (v2.5.158 Bundle A) names the slice when set:
    the marker says "showing rows 101–200 of 950 matching
    outcomes" instead of a bare "showing 100 of 950" on page 2,
    so a saved page-2 file cannot be mistaken for the first
    100. An empty page at an out-of-range offset says so
    ("showing no rows (offset N) of M"). The total must cover
    the slice (total >= offset + rows), never silently
    reconciled.
    """
    if not isinstance(records, list):
        raise InvalidOutcomeExport("Outcome records unavailable")
    if event is not None and not isinstance(event, str):
        raise InvalidOutcomeExport("Invalid outcome event")
    if window is not None and window not in _WINDOW_LABELS:
        raise InvalidOutcomeExport("Invalid outcome window")
    if not isinstance(records, list):
        raise InvalidOutcomeExport("Outcome records unavailable")
    if isinstance(offset, bool) or not isinstance(offset, int) \
            or offset < 0:
        raise InvalidOutcomeExport("Invalid outcome offset")
    if total is not None:
        if isinstance(total, bool) or not isinstance(total, int) \
                or (len(records) > 0
                    and total < offset + len(records)):
            raise InvalidOutcomeExport("Invalid outcome total")
    rows = []
    for record in records:
        if not isinstance(record, dict):
            raise InvalidOutcomeExport("Invalid outcome record")
        row = {name: _text(record.get(name)) for name in _TEXT_FIELDS}
        rows.append(row)
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=FIELDS,
                            lineterminator="\r\n")
    writer.writeheader()
    writer.writerows(rows)
    truncated = total is not None and offset + len(rows) < total
    empty_page = total is not None and not rows and offset > 0
    if truncated or empty_page:
        if not rows:
            marker = (f"# {'truncated: ' if truncated else ''}"
                      f"showing no rows (offset {offset}) of "
                      f"{total} matching outcomes")
        elif offset:
            marker = (f"# truncated: showing rows {offset + 1}–"
                      f"{offset + len(rows)} of {total} "
                      f"matching outcomes")
        else:
            marker = (f"# truncated: showing {len(rows)} of {total} "
                      f"matching outcomes")
        if event is not None:
            marker += f" for event {event}"
        if window is not None:
            marker += f" in the last {_WINDOW_LABELS[window]}"
        if limit is not None:
            marker += f" (limit {limit})"
        if truncated:
            if offset:
                marker += "; page with ?offset= for the rest"
            else:
                marker += ("; narrow the event filter or raise the "
                           "limit (max 100) for the rest")
        # One quoted-when-needed field, so the marker stays a single
        # comment row a reader can spot and a parser can skip.
        csv.writer(stream, lineterminator="\r\n").writerow([marker])
    return stream.getvalue()
