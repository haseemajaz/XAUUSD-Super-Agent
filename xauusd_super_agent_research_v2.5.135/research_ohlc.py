"""Shared exact-byte offline OHLC CSV parsing; no strategy/MT5 imports."""
import csv
import io
import hashlib
import re
from pathlib import Path
import pandas as pd
from ledger_identity import stored_stamp
from research_statistics import finite_number


def load_ohlc(path, *, spread_column=None):
    """Load one exact CSV snapshot; indices are explicitly offset bar opens.

    Valid unsorted input remains supported, with reordering disclosed in attrs.
    Gaps are reported later, not filled. This does not prove candles were closed.
    """
    if spread_column is not None and (not isinstance(spread_column, str) or not spread_column.strip()):
        raise ValueError("spread_column must be a nonempty column name")
    path = Path(path)
    return parse_ohlc_snapshot(path.read_bytes(), path.name, spread_column=spread_column)


def parse_ohlc_snapshot(snapshot, source_name, *, spread_column=None):
    """Parse the exact bytes already selected/verified by a caller."""
    if spread_column is not None and (not isinstance(spread_column, str) or not spread_column.strip()):
        raise ValueError("spread_column must be a nonempty column name")
    with io.StringIO(snapshot.decode("utf-8-sig"), newline="") as handle:
        reader = csv.reader(handle, strict=True)
        headers = next(reader, [])
        headers = [value.strip() for value in headers]
        folded = [value.casefold() for value in headers]
        if not headers or any(not value for value in headers) or len(set(folded)) != len(headers):
            raise ValueError("OHLC CSV requires unique nonempty case-insensitive headers")
        time_columns = [index for index, value in enumerate(folded) if value in {"time", "datetime", "date"}]
        if len(time_columns) != 1:
            raise ValueError("OHLC CSV requires exactly one time, datetime, or date column")
        standard = {value: index for index, value in enumerate(folded)}
        if not {"open", "high", "low", "close"}.issubset(standard):
            raise ValueError("OHLC CSV requires Open, High, Low, Close")
        if spread_column and spread_column.strip().casefold() not in standard:
            raise ValueError("Requested spread column is missing")
        rows, stamps = [], []
        for row_number, row in enumerate(reader, start=2):
            if len(row) != len(headers):
                raise ValueError(f"OHLC CSV row {row_number}: wrong column count")
            try:
                raw_stamp = row[time_columns[0]].strip()
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:[.,]\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})", raw_stamp):
                    raise ValueError("Bar time requires explicit-offset ISO format at microsecond precision or coarser")
                stamp = stored_stamp(raw_stamp, "bar opening timestamp")
                prices = {name: finite_number(row[standard[name]], name)
                          for name in ("open", "high", "low", "close")}
                if (min(prices.values()) <= 0
                        or prices["high"] < max(prices.values())
                        or prices["low"] > min(prices.values())):
                    raise ValueError("Invalid positive OHLC geometry")
                numeric = dict(prices)
                for name in ("volume", "spread"):
                    if name in standard:
                        numeric[name] = finite_number(row[standard[name]], name)
                        if numeric[name] < 0:
                            raise ValueError(f"{name} must be nonnegative")
                if spread_column:
                    key = spread_column.strip().casefold()
                    numeric[key] = finite_number(row[standard[key]], "requested spread")
                    if numeric[key] < 0:
                        raise ValueError("Requested spread must be nonnegative")
            except (ValueError, TypeError, OverflowError) as exc:
                raise ValueError(f"OHLC CSV row {row_number}: {exc}") from exc
            stamps.append(stamp)
            record = {name: value for name, value in zip(headers, row) if name != headers[time_columns[0]]}
            for name, value in numeric.items():
                record[headers[standard[name]]] = value
            rows.append(record)
    if not rows:
        raise ValueError("OHLC CSV is empty")
    try:
        index = pd.DatetimeIndex(stamps)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("OHLC timestamps exceed supported datetime range") from exc
    if index.has_duplicates:
        raise ValueError("OHLC CSV has duplicate UTC bar opening instants")
    renamed = {headers[index]: name.title() for name, index in standard.items()
               if name in {"open", "high", "low", "close", "volume", "spread"}}
    frame = pd.DataFrame(rows, index=index).rename(columns=renamed)
    reordered = not frame.index.is_monotonic_increasing
    frame = frame.sort_index()
    frame.index.name = headers[time_columns[0]]
    frame.attrs["research_source"] = {
        "source_csv": source_name, "sha256": hashlib.sha256(snapshot).hexdigest(),
        "rows_reordered": reordered, "timestamp_semantics": "EXPLICIT_OFFSET_BAR_OPEN",
        "closed_candles_verified": False,
    }
    if spread_column:
        original = headers[standard[spread_column.strip().casefold()]]
        frame.attrs["spread_column"] = renamed.get(original, original)
    return frame

