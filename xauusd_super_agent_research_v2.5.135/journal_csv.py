"""Spreadsheet-aware CSV for the scan-cycle journal export.

v2.5.151 Bundle C: ``GET /api/system/cycles?format=csv`` renders the
same filtered journal rows the JSON form returns. States are written
verbatim — filtering and exporting select rows, they never upgrade a
cycle's honesty state (``recovered_incomplete`` stays exactly that).
The only rewrite is spreadsheet safety: a text cell whose first
non-whitespace character is one of ``= + - @``, or which starts with
tab/CR/LF whitespace, gains a leading apostrophe so a spreadsheet
cannot interpret it as a formula (the opportunity_csv precedent).
Truncation is never silent: when more cycles match the filters than
the limit returned, a trailing ``# truncated: ...`` comment row
states how many of how many matching cycles the file carries.

v2.5.157 Bundle B (audit L2): a downloaded CSV carries its
filters with it — the exporter names the active state/window
filters in the truncation marker, so a saved file is
attributable to the selection that produced it; absent filters
are omitted, never invented. The mirror of v2.5.156 Bundle B
for the outcomes CSV; the outcomes CSV is untouched here.
"""
import csv
import io

FIELDS = (
    "cycle_id", "state", "scan_count", "started_utc", "committed_utc",
    "owner", "heartbeat_utc",
)

_WINDOW_LABELS = {"24h": "24 hours", "7d": "7 days", "30d": "30 days"}

_TEXT_FIELDS = tuple(name for name in FIELDS if name != "scan_count")


class InvalidJournalExport(ValueError):
    """A journal row cannot be exported faithfully; no CSV is made."""


def _text(value):
    if value is None:
        return ""
    if not isinstance(value, str) or "\x00" in value:
        raise InvalidJournalExport("Invalid text field")
    stripped = value.lstrip()
    leading = value[:len(value) - len(stripped)]
    # Preserve values except for the explicit spreadsheet-safety
    # apostrophe. Tabs and line breaks at the start can themselves
    # be interpreted specially by spreadsheet importers.
    if stripped[:1] in ("=", "+", "-", "@") or any(
            char in leading for char in "\t\r\n"):
        return "'" + value
    return value


def _scan_count(value):
    if value is None:
        return ""
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidJournalExport("Invalid scan_count field")
    return value


def journal_csv(cycles, total=None, limit=None, state=None,
                window=None, offset=0):
    """Return the complete CSV, or reject the whole export.

    ``total`` is how many cycles match the filters in all; when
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

    ``state``/``window`` (v2.5.157 Bundle B) name the active
    filters in the truncation marker — "matching cycles for state
    committed in the last 7 days" — so a saved file records the
    selection that produced it. Absent filters are omitted, never
    invented; a state outside the vocabulary cannot reach here
    (the route validates it first), and an unknown window is a
    caller error.

    ``offset`` (v2.5.158 Bundle B) names the slice when set:
    the marker says "showing rows 501–1000 of 1500 matching
    cycles" instead of a bare "showing 500 of 1500" on page 2,
    so a saved page-2 file cannot be mistaken for the first
    500. An empty page at an out-of-range offset says so
    ("showing no rows (offset N) of M"). The total must cover
    the slice when rows are present (total >= offset + rows),
    never silently reconciled.
    """
    if not isinstance(cycles, list):
        raise InvalidJournalExport("Journal rows unavailable")
    if state is not None and not isinstance(state, str):
        raise InvalidJournalExport("Invalid journal state")
    if window is not None and window not in _WINDOW_LABELS:
        raise InvalidJournalExport("Invalid journal window")
    if isinstance(offset, bool) or not isinstance(offset, int) \
            or offset < 0:
        raise InvalidJournalExport("Invalid journal offset")
    if total is not None:
        if isinstance(total, bool) or not isinstance(total, int) \
                or (len(cycles) > 0
                    and total < offset + len(cycles)):
            raise InvalidJournalExport("Invalid journal total")
    rows = []
    for cycle in cycles:
        if not isinstance(cycle, dict):
            raise InvalidJournalExport("Invalid journal row")
        row = {name: _text(cycle.get(name)) for name in _TEXT_FIELDS}
        row["scan_count"] = _scan_count(cycle.get("scan_count"))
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
                      f"{total} matching cycles")
        elif offset:
            marker = (f"# truncated: showing rows {offset + 1}–"
                      f"{offset + len(rows)} of {total} "
                      f"matching cycles")
        else:
            marker = (f"# truncated: showing {len(rows)} of {total} "
                      f"matching cycles")
        if state is not None:
            marker += f" for state {state}"
        if window is not None:
            marker += f" in the last {_WINDOW_LABELS[window]}"
        if limit is not None:
            marker += f" (limit {limit})"
        if truncated:
            if offset:
                marker += "; page with ?offset= for the rest"
            else:
                marker += ("; narrow the state/window filters or raise "
                           "the limit (max 500) for the rest")
        # One quoted-when-needed field, so the marker stays a single
        # comment row a reader can spot and a parser can skip.
        csv.writer(stream, lineterminator="\r\n").writerow([marker])
    return stream.getvalue()
