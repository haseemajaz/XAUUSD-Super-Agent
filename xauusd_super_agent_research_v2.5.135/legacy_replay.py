"""Detached legacy replay history and current-bar candidate contracts."""
from datetime import datetime, timedelta
import math
import pandas as pd
import numpy as np
from data_manager import TIMEFRAME_MINUTES, normalize_ohlc, inspect_quality, assert_usable
from ledger_identity import utc_stamp
from research_statistics import finite_number
from patterns import Pattern, PatternType, Direction


def numeric(value,label):
    if isinstance(value,(pd.Timestamp,pd.Timedelta,datetime,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
        raise ValueError('Unsupported replay scalar '+label)
    return finite_number(value,label)


def timeframe_delta(timeframe):
    if type(timeframe) is not str or timeframe not in TIMEFRAME_MINUTES:
        raise ValueError('Unsupported legacy replay timeframe')
    return timedelta(minutes=TIMEFRAME_MINUTES[timeframe])


def validated_history(df,timeframe,*,as_of=None):
    delta=timeframe_delta(timeframe)
    cutoff=None if as_of is None else utc_stamp(as_of,'replay cutoff')
    if not isinstance(df,pd.DataFrame):raise ValueError('Replay history must be a DataFrame')
    if not isinstance(df.index,pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError('Replay index must be timezone-aware')
    if df.index.hasnans or df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise ValueError('Replay index must be finite, unique and chronological')
    quality=inspect_quality(df,timeframe)
    assert_usable(quality,allow_missing=quality.missing_intervals)
    result=normalize_ohlc(df)
    columns=['Open','High','Low','Close']+[key for key in ('Volume','Spread') if key in result]
    result=result[columns].copy()
    for key in columns:
        result[key]=result[key].map(lambda value:numeric(value,key)).astype(float)
        if key in ('Volume','Spread') and (result[key]<0).any():raise ValueError(key+' must be nonnegative')
    if 'Volume' not in result:result['Volume']=0.0
    result.index=result.index.tz_convert('UTC').as_unit('us')
    try:closed=result.index[-1]+delta
    except (OverflowError,ValueError) as exc:raise ValueError('Replay nominal close exceeds timestamp range') from exc
    if cutoff is not None and closed>cutoff:raise ValueError('Replay includes a future-dated or still-forming candle')
    result.attrs={'replay_evidence':{'rows':len(result),'first_open_utc':result.index[0].isoformat(),
        'last_open_utc':result.index[-1].isoformat(),'last_nominal_close_utc':closed.isoformat(),
        'cutoff_utc':None if cutoff is None else cutoff.isoformat(),'closure_basis':'NOMINAL_FIXED_UTC_INTERVAL',
        'missing_intervals':quality.missing_intervals,'scheduled_closure_intervals':quality.scheduled_closure_intervals}}
    return result


def candidate_snapshot(pattern,timeframe,source_open):
    try:
        if not isinstance(pattern.name,str) or not pattern.name.strip():raise ValueError('Empty replay signal name')
        if pattern.direction not in (Direction.BULLISH,Direction.BEARISH,Direction.NEUTRAL):
            raise ValueError('Unsupported replay signal direction')
        confidence=numeric(pattern.confidence,'signal confidence')
        if not 0<=confidence<=100:raise ValueError('Signal confidence outside percentage range')
        # WATCH contexts are not trades and need not have executable geometry.
        if pattern.direction==Direction.NEUTRAL:return None
        if pattern.timeframe!=timeframe:raise ValueError('Signal/replay timeframe mismatch')
        stamp=utc_stamp(pattern.timestamp,'signal timestamp')
        if stamp!=source_open:raise ValueError('Replay signal does not belong to current source candle')
        kind=PatternType(pattern.ptype.value)
        entry,stop,target=[numeric(getattr(pattern,k),k) for k in ('entry','stop_loss','take_profit')]
        if min(entry,stop,target)<=0 or not (stop<entry<target if pattern.direction==Direction.BULLISH else target<entry<stop):
            raise ValueError('Replay signal has invalid directional geometry')
        ratio=abs(target-entry)/abs(entry-stop)
        if not math.isfinite(ratio):raise ValueError('Replay signal R:R is non-finite')
        return Pattern(str(pattern.name),kind,pattern.direction,confidence,timeframe,stamp,entry,stop,target)
    except (AttributeError,TypeError,ValueError,OverflowError) as exc:
        raise ValueError('Invalid replay candidate: '+str(exc)) from exc
