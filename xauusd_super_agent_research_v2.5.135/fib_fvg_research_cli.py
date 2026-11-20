"""Run point-in-time FVG research on a broker-exported OHLCV CSV."""
import argparse
from pathlib import Path
import json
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
    df=pd.read_csv(args.csv)
    rename={name:name.title() for name in ("open","high","low","close","volume")
            if name in df.columns}
    df=df.rename(columns=rename)
    time_column=next((name for name in ("time","Time","timestamp","Timestamp","date","Date")
                      if name in df.columns),None)
    if time_column:
        df[time_column]=pd.to_datetime(df[time_column],utc=True)
        df=df.set_index(time_column)
    required={"Open","High","Low","Close","Volume"}
    missing=required-set(df.columns)
    if missing:
        raise SystemExit("Missing CSV columns: "+", ".join(sorted(missing)))
    report=backtest_fvg_timeframe(df,args.timeframe,args.horizon,args.min_samples)
    path=Path(args.output);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(f"Saved {path}")
    print(json.dumps(report.get("metrics") or {},indent=2))
    print(f"Status: {report.get('status')} | sample={report.get('sample_size')}")


if __name__=="__main__":
    main()