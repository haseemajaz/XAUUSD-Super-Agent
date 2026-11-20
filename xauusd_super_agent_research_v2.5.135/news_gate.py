"""Deterministic economic-calendar safety gate."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from audit_log import _unique_keys
from research_statistics import finite_number


@dataclass(frozen=True)
class NewsEvent:
    time_utc: datetime
    currency: str
    impact: str
    title: str


@dataclass(frozen=True)
class NewsDecision:
    blocked: bool
    reason: str
    event: NewsEvent | None
    minutes_to_event: float | None
    source_available: bool = True


class NewsGate:
    def __init__(
        self,
        events=(),
        *,
        currencies=("USD",),
        impacts=("HIGH",),
        minutes_before=30,
        minutes_after=30,
        source_available=True,
        fail_closed_if_unavailable=False,
        require_coverage=False,
        max_source_age_hours=24,
        coverage_metadata=None,
    ):
        minutes_before = finite_number(minutes_before, "News minutes_before")
        minutes_after = finite_number(minutes_after, "News minutes_after")
        if (
            not math.isfinite(minutes_before)
            or not math.isfinite(minutes_after)
            or minutes_before < 0
            or minutes_after < 0
        ):
            raise ValueError("News windows must be nonnegative")
        events = list(events)
        normalized = []
        for event in events:
            if (
                not isinstance(event, NewsEvent)
                or not isinstance(event.time_utc, datetime)
                or event.time_utc.utcoffset() is None
            ):
                raise ValueError("News event timestamps must be timezone-aware")
            if any(not isinstance(x, str) or not x.strip()
                   for x in (event.currency, event.impact, event.title)):
                raise ValueError("News event labels must be non-empty strings")
            normalized.append(NewsEvent(
                event.time_utc.astimezone(timezone.utc),
                event.currency.strip().upper(), event.impact.strip().upper(),
                event.title.strip(),
            ))
        if not isinstance(source_available, bool):
            raise ValueError("source_available must be boolean")
        if not isinstance(fail_closed_if_unavailable, bool):
            raise ValueError("fail_closed_if_unavailable must be boolean")
        if not isinstance(require_coverage, bool):
            raise ValueError("require_coverage must be boolean")
        max_source_age_hours = finite_number(max_source_age_hours, "max_source_age_hours")
        if not math.isfinite(max_source_age_hours) or max_source_age_hours <= 0:
            raise ValueError("max_source_age_hours must be finite and positive")
        self.require_coverage = require_coverage
        self.max_source_age_hours = max_source_age_hours
        self.coverage = None
        if coverage_metadata is not None:
            if not isinstance(coverage_metadata, dict):
                raise ValueError("Calendar coverage metadata must be an object")
            self.coverage = {}
            for key in ("created_utc", "coverage_start_utc", "coverage_end_utc"):
                value = coverage_metadata.get(key)
                if not isinstance(value, str):
                    raise ValueError(f"Calendar metadata requires {key}")
                stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
                if stamp.utcoffset() is None:
                    raise ValueError("Calendar metadata timestamps must be timezone-aware")
                self.coverage[key] = stamp.astimezone(timezone.utc)
            if self.coverage["coverage_end_utc"] < self.coverage["coverage_start_utc"]:
                raise ValueError("Calendar coverage end precedes its start")
        self.events = sorted(normalized, key=lambda x: x.time_utc)
        def labels(values, name):
            if isinstance(values, str):
                raise ValueError(f"{name} must be a non-empty collection of labels")
            try:
                values = list(values)
            except TypeError as exc:
                raise ValueError(f"{name} must be a collection of labels") from exc
            if not values or any(not isinstance(x, str) or not x.strip() for x in values):
                raise ValueError(f"{name} must contain non-empty string labels")
            return {x.strip().upper() for x in values}
        self.currencies = labels(currencies, "currencies")
        self.impacts = labels(impacts, "impacts")
        try:
            self.before = timedelta(minutes=minutes_before)
            self.after = timedelta(minutes=minutes_after)
        except OverflowError as exc:
            raise ValueError("News windows exceed supported duration") from exc
        self.source_available = bool(source_available)
        self.fail_closed_if_unavailable = bool(fail_closed_if_unavailable)

    @classmethod
    def from_csv(cls, path, **kwargs):
        events = []
        path = Path(path)
        if not path.exists():
            kwargs["source_available"] = False
            return cls([], **kwargs)
        # Read each CSV snapshot once, and bind metadata to these exact bytes.
        csv_bytes = path.read_bytes()
        metadata_path = path.with_suffix(".metadata.json")
        supplied = kwargs.get("coverage_metadata")
        metadata = supplied
        if metadata_path.exists():
            try:
                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys
                )
            except RecursionError as exc:
                raise ValueError("Calendar metadata JSON nesting exceeds supported depth") from exc
            # A present sidecar must be evidence, not JSON null masquerading
            # as an absent optional file. Keep the no-sidecar policy unchanged.
            if not isinstance(metadata, dict):
                raise ValueError("Calendar metadata must be an object")
            if supplied is not None and supplied != metadata:
                raise ValueError("Calendar supplied and sidecar metadata conflict")
        if metadata is not None:
            if (not isinstance(metadata, dict)
                or metadata.get("csv_sha256") != hashlib.sha256(csv_bytes).hexdigest()):
                raise ValueError("Calendar metadata does not match CSV content")
            kwargs["coverage_metadata"] = metadata
        with io.StringIO(csv_bytes.decode("utf-8-sig"), newline="") as handle:
            reader = csv.DictReader(handle, strict=True)
            if reader.fieldnames and len(reader.fieldnames) != len(set(reader.fieldnames)):
                raise ValueError("News CSV contains duplicate headers")
            required = {"time_utc", "currency", "impact", "title"}
            if not required.issubset(reader.fieldnames or []):
                raise ValueError("News CSV requires time_utc,currency,impact,title headers")
            for row in reader:
                if None in row:
                    raise ValueError("News CSV row contains extra fields")
                if any(not isinstance(row.get(key), str) or not row[key].strip()
                       for key in required):
                    raise ValueError("News CSV contains missing or empty required fields")
                when = datetime.fromisoformat(
                    row["time_utc"].replace("Z", "+00:00")
                )
                if when.utcoffset() is None:
                    raise ValueError("News CSV timestamps must be timezone-aware")
                events.append(NewsEvent(
                    when.astimezone(timezone.utc),
                    row["currency"].upper(),
                    row["impact"].upper(),
                    row["title"],
                ))
        return cls(events, **kwargs)

    def evaluate(self, as_of: datetime) -> NewsDecision:
        if not isinstance(as_of, datetime) or as_of.utcoffset() is None:
            raise ValueError("as_of must be timezone-aware")
        now = as_of.astimezone(timezone.utc)
        unavailable_reason = None
        if not self.source_available:
            unavailable_reason = "Economic calendar source unavailable"
        elif self.require_coverage and self.coverage is None:
            unavailable_reason = "Economic calendar coverage metadata unavailable"
        elif self.coverage is not None:
            age = (now - self.coverage["created_utc"]).total_seconds() / 3600
            if age < -1 / 3600 or age > self.max_source_age_hours:
                unavailable_reason = "Economic calendar source timestamp is stale or in the future"
            elif (
                now - self.coverage["coverage_start_utc"] < self.after
                or self.coverage["coverage_end_utc"] - now < self.before
            ):
                unavailable_reason = "Economic calendar coverage does not include the full event window"
        if unavailable_reason is not None and (
            self.fail_closed_if_unavailable or self.require_coverage
        ):
            return NewsDecision(
                self.fail_closed_if_unavailable or self.require_coverage,
                unavailable_reason,
                None,
                None,
                False,
            )
        for event in self.events:
            if event.currency not in self.currencies or event.impact not in self.impacts:
                continue
            if event.time_utc - now <= self.before and now - event.time_utc <= self.after:
                minutes = (event.time_utc - now).total_seconds() / 60
                return NewsDecision(
                    True,
                    f"{event.impact} {event.currency} event: {event.title}"
                    + (f"; {unavailable_reason}" if unavailable_reason else ""),
                    event,
                    round(minutes, 2),
                    unavailable_reason is None,
                )
        if unavailable_reason is not None:
            return NewsDecision(False, unavailable_reason, None, None, False)
        return NewsDecision(False, "No blocking event", None, None)