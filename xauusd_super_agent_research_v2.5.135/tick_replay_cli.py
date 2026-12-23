"""Command-line broker-tick replay for one advisory trade hypothesis."""

from __future__ import annotations

import argparse
import csv
import io
import re
import hashlib
import json
import sys
from pathlib import Path
import pandas as pd

from build_info import provenance
from tick_replay import replay_trade, validate_ticks
from app_paths import atomic_write_text
from research_statistics import finite_number


def load_ticks(path) -> pd.DataFrame:
    path = Path(path)
    snapshot = path.read_bytes()
    reader = csv.reader(io.StringIO(snapshot.decode("utf-8-sig"), newline=""), strict=True)
    headers = [value.strip().casefold() for value in next(reader, [])]
    if not headers or any(not v for v in headers) or len(set(headers)) != len(headers):
        raise ValueError("Tick CSV requires unique nonempty case-insensitive headers")
    clocks = [v for v in headers if v in {"time", "time_msc"}]
    if len(clocks) != 1 or not {"bid", "ask"}.issubset(headers):
        raise ValueError("Tick CSV requires exactly one time/time_msc column and bid/ask")
    stamps, bids, asks = [], [], []
    for number, row in enumerate(reader, 2):
        if len(row) != len(headers):
            raise ValueError(f"Tick CSV row {number}: wrong column count")
        values = dict(zip(headers, row))
        try:
            clock = values[clocks[0]].strip()
            if clocks[0] == "time_msc":
                if not re.fullmatch(r"[+-]?\d+", clock):
                    raise ValueError("time_msc requires integer Unix milliseconds")
                stamp = pd.to_datetime(int(clock), unit="ms", utc=True)
            else:
                if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,9})?)?(?:Z|[+-]\d{2}:\d{2})", clock):
                    raise ValueError("time requires explicit-offset ISO timestamp")
                stamp = pd.Timestamp(clock).tz_convert("UTC")
            if pd.isna(stamp):
                raise ValueError("Missing tick timestamp")
            bid, ask = finite_number(values["bid"], "bid"), finite_number(values["ask"], "ask")
            if bid <= 0 or ask <= 0 or ask < bid:
                raise ValueError("Invalid positive bid/ask geometry")
        except (ValueError, TypeError, OverflowError) as exc:
            raise ValueError(f"Tick CSV row {number}: {exc}") from exc
        stamps.append(stamp); bids.append(bid); asks.append(ask)
    if not stamps:
        raise ValueError("Tick CSV is empty")
    frame = pd.DataFrame({"bid": bids, "ask": asks}, index=pd.DatetimeIndex(stamps))
    reordered = not frame.index.is_monotonic_increasing
    frame = validate_ticks(frame.sort_index(kind="stable"))
    frame.attrs["research_source"] = {
        "source_csv": path.name, "sha256": hashlib.sha256(snapshot).hexdigest(),
        "rows_reordered": reordered, "timestamp_semantics": "EXPLICIT_UTC_TICK",
        "source_authenticated": False,
    }
    return frame


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("ticks_csv")
    parser.add_argument("--side", required=True, choices=("BUY", "SELL"))
    parser.add_argument("--entry-not-before", required=True)
    parser.add_argument("--stop", required=True, type=float)
    parser.add_argument("--target", required=True, type=float)
    parser.add_argument("--exit-not-after", default="")
    parser.add_argument("--slippage", type=float, default=0.0)
    parser.add_argument("--output", default="data/tick_replay_result.json")
    args = parser.parse_args()
    try:
        ticks = load_ticks(args.ticks_csv)
        outcome = replay_trade(
            ticks,
            side=args.side,
            entry_not_before=pd.Timestamp(args.entry_not_before),
            stop_loss=args.stop,
            take_profit=args.target,
            exit_not_after=(
                pd.Timestamp(args.exit_not_after)
                if args.exit_not_after else None
            ),
            slippage_per_side=args.slippage,
        )
    except (ValueError, OSError) as exc:
        # v2.5.167 (audit L1): a corrupt input — garbage bytes
        # (UnicodeDecodeError is a ValueError), wrong headers or
        # column count, a non-numeric bid, a missing file
        # (FileNotFoundError is an OSError), a bad --entry-not-before
        # — fails closed with a clean one-line refusal naming the
        # input file instead of a raw traceback, exit 1, nothing
        # written.
        print(f"tick_replay: cannot replay {args.ticks_csv}: {exc}",
              file=sys.stderr)
        raise SystemExit(1)
    configuration = {
        "side": args.side,
        "entry_not_before": args.entry_not_before,
        "stop": args.stop,
        "target": args.target,
        "exit_not_after": args.exit_not_after or None,
        "slippage_per_side": args.slippage,
    }
    result = {
        "provenance": provenance(
            configuration,
            command="tick_replay_cli",
            source_csv=Path(args.ticks_csv).name,
            tick_rows=len(ticks),
            research_source=ticks.attrs["research_source"],
        ),
        "outcome": outcome.to_dict(),
    }
    output = Path(args.output)
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        atomic_write_text(output.resolve(), json.dumps(result, indent=2, allow_nan=False))
    except OSError as exc:
        # v2.5.168 (audit L1): --output to an unwritable path —
        # under an existing file (FileExistsError from mkdir) or
        # under /proc (FileNotFoundError), or a blocked atomic
        # commit (PermissionError) — fails closed with a clean
        # one-line refusal naming the output path instead of a raw
        # traceback, exit 1, nothing written. The v2.5.167
        # deliberate-surfacing rationale does not survive the
        # comparison: the refusal surfaces the failure just as
        # honestly, and it is what the project's own standard now
        # requires everywhere else. test_v2536 asserts the old
        # result file is byte-identical after a blocked commit.
        print(f"tick_replay: cannot write {args.output}: {exc}",
              file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(outcome.to_dict(), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()