"""Validated, reproducible OHLC data snapshots."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path, PurePosixPath, PureWindowsPath
import math
import pandas as pd
import numpy as np
import os
import tempfile
import app_paths
from ledger_identity import stored_stamp
from research_statistics import finite_number, integer
from research_ohlc import parse_ohlc_snapshot


TIMEFRAME_MINUTES = {
    "M1": 1, "M5": 5, "M15": 15, "M30": 30,
    "H1": 60, "H4": 240, "D1": 1440, "W1": 10080,
}


@dataclass(frozen=True)
class DataQuality:
    rows: int
    start: str
    end: str
    duplicates: int
    missing_intervals: int
    scheduled_closure_intervals: int
    nonfinite_prices: int
    nonpositive_prices: int
    invalid_ohlc: int
    timezone: str
    invalid_price_types: int = 0
    off_cadence_intervals: int = 0


def normalize_ohlc(df: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(df, pd.DataFrame):
        raise ValueError("OHLC input must be a DataFrame")
    if any(not isinstance(col, str) or not col.strip() for col in df.columns):
        raise ValueError("OHLC columns must have nonempty string names")
    names = [col.strip().casefold() for col in df.columns]
    if len(names) != len(set(names)):
        raise ValueError("Duplicate OHLC column aliases")
    rename = {col: col.strip().casefold().title() if col.strip().casefold() in
              {"open", "high", "low", "close", "volume", "spread"} else col.strip()
              for col in df.columns}
    out = df.rename(columns=rename).copy()
    required = ["Open", "High", "Low", "Close"]
    missing = [c for c in required if c not in out.columns]
    if missing:
        raise ValueError(f"Missing OHLC columns: {missing}")
    if not isinstance(out.index, pd.DatetimeIndex):
        raise ValueError("DataFrame index must be a DatetimeIndex")
    if out.index.tz is None:
        raise ValueError("DatetimeIndex must be timezone-aware")
    if out.index.hasnans:
        raise ValueError("OHLC timestamps cannot contain NaT")
    if any(stamp.nanosecond for stamp in out.index):
        raise ValueError("OHLC timestamps require microsecond precision or coarser")
    return out.sort_index()


def inspect_quality(df: pd.DataFrame, timeframe: str) -> DataQuality:
    df = normalize_ohlc(df)
    if timeframe not in TIMEFRAME_MINUTES:
        raise ValueError(f"Unsupported timeframe: {timeframe}")
    duplicates = int(df.index.duplicated().sum())
    unique = df[~df.index.duplicated(keep="first")]
    expected = pd.Timedelta(minutes=TIMEFRAME_MINUTES[timeframe])
    diffs = unique.index.to_series().diff().dropna()
    off_cadence_intervals = 0
    missing_intervals = 0
    scheduled_closure_intervals = 0
    for current, delta in diffs.items():
        if delta < expected or delta % expected != pd.Timedelta(0):
            off_cadence_intervals += 1
        missing = max(0, int(delta // expected) - 1)
        previous = current - delta
        # XAUUSD is not a 24/7 market.  A Friday-to-Sunday/Monday gap is a
        # scheduled closure, not missing broker history.
        weekend = (
            previous.weekday() == 4
            and current.weekday() in {6, 0}
            and pd.Timedelta(hours=24) <= delta <= pd.Timedelta(days=4)
        )
        if weekend:
            scheduled_closure_intervals += missing
        else:
            missing_intervals += missing
    raw_prices = unique[["Open", "High", "Low", "Close"]]
    invalid_type_rows = raw_prices.apply(lambda col: col.map(lambda value: isinstance(
        value, (bool, np.bool_, datetime, pd.Timestamp, pd.Timedelta, np.datetime64, np.timedelta64, np.ndarray, list, tuple, dict)))).any(axis=1)
    def numeric_price(value):
        try:
            if isinstance(value, (datetime, pd.Timestamp, pd.Timedelta, np.datetime64, np.timedelta64, np.ndarray, list, tuple, dict)):
                return math.nan
            return finite_number(value, "price")
        except ValueError:
            return math.nan
    prices = raw_prices.apply(lambda col: col.map(numeric_price))
    finite_rows = prices.apply(
        lambda column: column.map(math.isfinite)
    ).all(axis=1)
    nonfinite = int((~finite_rows).sum())
    nonpositive = int(
        ((prices <= 0).any(axis=1) & finite_rows).sum()
    )
    invalid = int((
        (
            prices["High"] < prices[["Open", "Close", "Low"]].max(axis=1)
        )
        | (
            prices["Low"] > prices[["Open", "Close", "High"]].min(axis=1)
        )
    )[finite_rows].sum())
    return DataQuality(
        rows=len(df),
        start=str(df.index.min()),
        end=str(df.index.max()),
        duplicates=duplicates,
        missing_intervals=missing_intervals,
        scheduled_closure_intervals=scheduled_closure_intervals,
        nonfinite_prices=nonfinite,
        nonpositive_prices=nonpositive,
        invalid_ohlc=invalid,
        timezone=str(df.index.tz),
        invalid_price_types=int(invalid_type_rows.sum()),
        off_cadence_intervals=off_cadence_intervals,
    )


def assert_usable(quality: DataQuality, *, allow_missing=0) -> None:
    allow_missing = integer(allow_missing, "allow_missing")
    if not isinstance(quality, DataQuality):
        raise ValueError("quality must be a DataQuality record")
    for field in ("rows", "duplicates", "missing_intervals", "scheduled_closure_intervals",
                  "nonfinite_prices", "nonpositive_prices", "invalid_ohlc",
                  "invalid_price_types", "off_cadence_intervals"):
        integer(getattr(quality, field), field)
    failures = []
    if quality.rows == 0:
        failures.append("dataset is empty")
    if quality.duplicates:
        failures.append(f"{quality.duplicates} duplicate timestamps")
    if quality.missing_intervals > allow_missing:
        failures.append(f"{quality.missing_intervals} missing intervals")
    if quality.nonfinite_prices:
        failures.append(f"{quality.nonfinite_prices} nonfinite rows")
    if quality.nonpositive_prices:
        failures.append(f"{quality.nonpositive_prices} nonpositive rows")
    if quality.invalid_ohlc:
        failures.append(f"{quality.invalid_ohlc} invalid OHLC rows")
    if quality.invalid_price_types:
        failures.append(f"{quality.invalid_price_types} invalid price types")
    if quality.off_cadence_intervals:
        failures.append(f"{quality.off_cadence_intervals} off-cadence intervals")
    if failures:
        raise ValueError("Data quality failure: " + "; ".join(failures))


def _timeframe(timeframe):
    if not isinstance(timeframe, str) or timeframe not in TIMEFRAME_MINUTES:
        raise ValueError("Unsupported snapshot timeframe")
    return timeframe


def _atomic_bytes(path, payload):
    temporary = None
    primary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix="."+path.name+".", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        app_paths._replace_with_retry(temporary, path)
        if os.name != "nt":
            try:
                fd = os.open(path.parent, os.O_RDONLY)
                try: os.fsync(fd)
                finally: os.close(fd)
            except OSError:
                pass
    except BaseException as error:
        primary = error
        raise
    finally:
        if temporary is not None:
            app_paths._discard_temporary(temporary, primary=primary)


def write_snapshot(df: pd.DataFrame, timeframe: str, directory) -> dict:
    timeframe = _timeframe(timeframe)
    df = normalize_ohlc(df)
    source_timezone = str(df.index.tz)
    df.index = df.index.tz_convert("UTC")
    payload = df.to_csv(index_label="time").encode("utf-8")
    parsed = parse_ohlc_snapshot(payload, f"{timeframe}.csv")
    quality = inspect_quality(parsed, timeframe)
    # Preserve diagnostic-only treatment of whole missing slots. Never fill gaps.
    assert_usable(quality, allow_missing=quality.missing_intervals)
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(payload).hexdigest()
    csv_path = directory / f"{timeframe}.{digest}.csv"
    if csv_path.is_symlink():
        raise ValueError("Snapshot generation path must not be a symlink")
    if csv_path.exists():
        if csv_path.read_bytes() != payload:
            raise ValueError("Existing content-addressed snapshot is corrupted")
    else:
        _atomic_bytes(csv_path, payload)
    manifest = {
        "schema_version": 1, "created_utc": datetime.now(timezone.utc).isoformat(),
        "timeframe": timeframe, "sha256": digest, "quality": asdict(quality),
        "file": csv_path.name, "source_timezone": source_timezone,
    }
    # The immutable generation exists first. Atomic manifest replacement is the
    # commit point; a failed publication leaves the previous manifest/data intact.
    app_paths.atomic_write_json(directory / f"{timeframe}.manifest.json", manifest)
    return manifest


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate snapshot manifest key")
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError("Non-finite snapshot manifest token")


def load_snapshot(directory, timeframe: str, *, verify=True) -> pd.DataFrame:
    timeframe = _timeframe(timeframe)
    if type(verify) is not bool:
        raise ValueError("verify must be boolean")
    directory = Path(directory).resolve()
    try:
        manifest = json.loads((directory / f"{timeframe}.manifest.json").read_text(encoding="utf-8"),
                              object_pairs_hook=_unique_keys, parse_constant=_invalid_constant)
    except RecursionError as exc:
        raise ValueError("Snapshot manifest JSON nesting exceeds supported depth") from exc
    if not isinstance(manifest, dict):
        raise ValueError("Snapshot manifest must be an object")
    if type(manifest.get("schema_version")) is not int or manifest["schema_version"] != 1:
        raise ValueError("Unsupported snapshot schema version")
    if manifest.get("timeframe") != timeframe:
        raise ValueError("Snapshot timeframe does not match request")
    stored_stamp(manifest.get("created_utc"), "snapshot creation time")
    digest = manifest.get("sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
        raise ValueError("Invalid snapshot SHA-256")
    file_name = manifest.get("file")
    reserved = {"CON", "PRN", "AUX", "NUL"} | {prefix+str(n) for prefix in ("COM", "LPT") for n in range(1,10)} | {prefix+n for prefix in ("COM", "LPT") for n in "¹²³"}
    if (not isinstance(file_name, str) or file_name in {"", ".", ".."}
            or PurePosixPath(file_name).name != file_name
            or PureWindowsPath(file_name).name != file_name
            or PureWindowsPath(file_name).drive or "\x00" in file_name
            or not file_name.endswith(".csv")
            or any(char in '<>:"|?*' or ord(char) < 32 for char in file_name)
            or file_name.split('.',1)[0].rstrip(' ').upper() in reserved):
        raise ValueError("Snapshot manifest contains an unsafe file path")
    path = directory / file_name
    if path.is_symlink() or path.resolve().parent != directory:
        raise ValueError("Snapshot file resolves to an unsafe path")
    # One read supplies both checksum verification and parsing. No second path
    # open can substitute different CSV bytes after a successful verification.
    payload = path.read_bytes()
    if verify and hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f"Snapshot hash mismatch for {timeframe}")
    df = parse_ohlc_snapshot(payload, file_name)
    quality = inspect_quality(df, timeframe)
    assert_usable(quality, allow_missing=quality.missing_intervals)
    declared = manifest.get("quality")
    if not isinstance(declared, dict):
        raise ValueError("Snapshot quality metadata must be an object")
    timezone_label = declared.get("timezone")
    if not isinstance(timezone_label, str) or not timezone_label.strip():
        raise ValueError("Snapshot timezone label must be nonempty")
    # Legacy writers computed weekday/weekend diagnostics in their source zone.
    # Replay that declared context for metadata comparison; return UTC diagnostics.
    contextual = df.copy()
    try:
        contextual.index = contextual.index.tz_convert(timezone_label)
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("Unsupported snapshot timezone label") from exc
    declared_context_quality = inspect_quality(contextual, timeframe)
    for name in ("rows", "duplicates", "missing_intervals", "scheduled_closure_intervals",
                 "nonfinite_prices", "nonpositive_prices", "invalid_ohlc"):
        if integer(declared.get(name), "quality "+name) != getattr(declared_context_quality, name):
            raise ValueError("Snapshot quality metadata contradicts CSV: "+name)
    for name in ("invalid_price_types", "off_cadence_intervals"):
        if integer(declared.get(name, 0), "quality "+name) != getattr(quality, name):
            raise ValueError("Snapshot quality metadata contradicts CSV: "+name)
    for name, actual in (("start", df.index[0]), ("end", df.index[-1])):
        if stored_stamp(declared.get(name), "quality "+name) != actual:
            raise ValueError("Snapshot quality timestamp contradicts CSV: "+name)
    if not isinstance(declared.get("timezone"), str) or not declared["timezone"].strip():
        raise ValueError("Snapshot timezone label must be nonempty")
    df.attrs["snapshot"] = {"checksum_verified": verify, "file": file_name,
                            "sha256": digest, "quality": asdict(quality),
                            "declared_timezone_label": declared["timezone"]}
    return df
