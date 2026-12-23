"""Run point-in-time FVG research on a broker-exported OHLCV CSV."""
import argparse
from pathlib import Path
import json
import sys
import pandas as pd

from fib_fvg_research import backtest_fvg_timeframe


def main():
    parser=argparse.ArgumentParser(description="XAUUSD FIB/FVG point-in-time research")
    parser.add_argument("csv",help="Broker OHLCV CSV")
    parser.add_argument("--timeframe",default="H1")
    parser.add_argument("--horizon",type=int,default=30)
    parser.add_argument("--min-samples",type=int,default=30)
    parser.add_argument("--output",default="data/fib_fvg_research_cli.json")
    args=parser.parse_args()
    try:
        df=pd.read_csv(args.csv)
    except (OSError, ValueError) as exc:
        # v2.5.167 (audit L2): a corrupt input — garbage bytes
        # (UnicodeDecodeError is a ValueError; a malformed CSV
        # raises pandas.errors.ParserError, also a ValueError
        # subclass) or a missing file (FileNotFoundError is an
        # OSError) — fails closed with a clean one-line refusal
        # naming the input file instead of a raw traceback, exit 1,
        # nothing written. Same class as v2.5.167 L1.
        print(f"fib_fvg: cannot read {args.csv}: {exc}", file=sys.stderr)
        raise SystemExit(1)
    rename={name:name.title() for name in ("open","high","low","close","volume")
            if name in df.columns}
    df=df.rename(columns=rename)
    time_column=next((name for name in ("time","Time","timestamp","Timestamp","date","Date")
                      if name in df.columns),None)
    if time_column:
        try:
            df[time_column]=pd.to_datetime(df[time_column],utc=True)
        except (ValueError,TypeError) as exc:
            # v2.5.168 (audit L2b): one garbage timestamp string in
            # the time column was a raw ValueError traceback from
            # pd.to_datetime — a clean one-line refusal naming the
            # input file instead, exit 1, nothing written.
            print(f"fib_fvg: cannot analyse {args.csv}: {exc}",file=sys.stderr)
            raise SystemExit(1)
        df=df.set_index(time_column)
    required={"Open","High","Low","Close","Volume"}
    missing=required-set(df.columns)
    if missing:
        raise SystemExit("Missing CSV columns: "+", ".join(sorted(missing)))
    try:
        report=backtest_fvg_timeframe(df,args.timeframe,args.horizon,args.min_samples)
    except ValueError as exc:
        # v2.5.168 (audit L2a): duplicate / non-chronological
        # timestamps were a raw ValueError traceback from
        # _validated_frame via backtest_fvg_timeframe — a clean
        # one-line refusal naming the input file instead, exit 1,
        # nothing written.
        print(f"fib_fvg: cannot analyse {args.csv}: {exc}",file=sys.stderr)
        raise SystemExit(1)
    path=Path(args.output)
    try:
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    except OSError as exc:
        # v2.5.168 (audit L2c): an unwritable --output — under an
        # existing file (FileExistsError from mkdir) or under /proc
        # (FileNotFoundError) — was a raw traceback. Same class as
        # v2.5.168 L1 (tick_replay --output): a clean one-line
        # refusal naming the output path instead, exit 1.
        print(f"fib_fvg: cannot write {args.output}: {exc}",file=sys.stderr)
        raise SystemExit(1)
    print(f"Saved {path}")
    print(json.dumps(report.get("metrics") or {},indent=2))
    print(f"Status: {report.get('status')} | sample={report.get('sample_size')}")


if __name__=="__main__":
    main()