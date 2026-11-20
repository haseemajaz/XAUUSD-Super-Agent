"""Nominal closed-candle availability and contained fixed-UTC session ranges.

Not a broker calendar/finality attestation. Caller supplies completed candles and
an independently correct timeframe; source bar-open identities remain unchanged.
"""
from datetime import timedelta
import pandas as pd
from ledger_identity import utc_stamp
from signal_lifecycle import TIMEFRAME_SECONDS


def utc_index(df):
    if not isinstance(df,pd.DataFrame) or df.empty:
        raise ValueError('Session clock requires nonempty candle history')
    index=df.index
    if not isinstance(index,pd.DatetimeIndex) or index.tz is None:
        raise ValueError('Session candle index must be timezone-aware')
    if index.hasnans or index.has_duplicates or not index.is_monotonic_increasing:
        raise ValueError('Session candle index must be finite, unique and chronological')
    if any(stamp.nanosecond for stamp in index):
        raise ValueError('Session clock requires microsecond precision or coarser')
    return index.tz_convert('UTC').as_unit('us')


def duration(tf):
    if type(tf) is not str or tf not in TIMEFRAME_SECONDS:
        raise ValueError('Unsupported session timeframe')
    return timedelta(seconds=TIMEFRAME_SECONDS[tf])


def nominal_closes(df,tf):
    delta=duration(tf)
    try:return utc_index(df)+delta
    except (OverflowError,ValueError,TypeError) as exc:
        raise ValueError('Invalid nominal session close times: '+str(exc)) from exc


def decision_time(df,tf):
    return utc_stamp(nominal_closes(df,tf)[-1],'nominal decision time')


def session_bars(df,tf,start,end):
    """Fully contained candles, with knowledge available by the end instant.

    A candle opening at start is eligible; one closing exactly at end is eligible.
    Candles crossing either boundary are not reconstructable from OHLC and omitted.
    """
    start=utc_stamp(start,'session start');end=utc_stamp(end,'session end')
    if end<start:raise ValueError('Session end precedes start')
    index=utc_index(df);closes=nominal_closes(df,tf)
    return df.loc[(index>=start)&(closes<=end)].copy()


def asian_bars(df,tf,moment):
    current=pd.Timestamp(utc_stamp(moment,'Asian evaluation time'))
    midnight=current.normalize()
    if current.hour>=22:
        start=midnight+pd.Timedelta(hours=22);scheduled_end=midnight+pd.Timedelta(days=1,hours=7)
    else:
        start=midnight-pd.Timedelta(hours=2);scheduled_end=midnight+pd.Timedelta(hours=7)
    end=min(current,scheduled_end)
    return session_bars(df,tf,start.to_pydatetime(),end.to_pydatetime())
