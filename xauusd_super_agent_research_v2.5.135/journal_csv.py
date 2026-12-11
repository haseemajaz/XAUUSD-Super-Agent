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
"""
import csv
import io

FIELDS = (
    "cycle_id", "state", "scan_count", "started_utc", "committed_utc",
    "owner", "heartbeat_utc",
)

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


def journal_csv(cycles, total=None, limit=None):
    """Return the complete CSV, or reject the whole export.

    ``total`` is how many cycles match the filters in all; when it
    exceeds the rows given, the trailing truncation marker is added.
    ``limit`` (the page size that produced the rows) is named in the
    marker when known. A total smaller than the row count is a
    caller error, never silently reconciled.
    """
    if not isinstance(cycles, list):
        raise InvalidJournalExport("Journal rows unavailable")
    if total is not None:
        if isinstance(total, bool) or not isinstance(total, int) \
                or total < len(cycles):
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
    if total is not None and total > len(rows):
        marker = (f"# truncated: showing {len(rows)} of {total} "
                  f"matching cycles")
        if limit is not None:
            marker += f" (limit {limit})"
        marker += ("; narrow the state/window filters or raise the "
                   "limit (max 500) for the rest")
        # One quoted-when-needed field, so the marker stays a single
        # comment row a reader can spot and a parser can skip.
        csv.writer(stream, lineterminator="\r\n").writerow([marker])
    return stream.getvalue()
