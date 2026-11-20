"""Owned UTC research candles; content validation is not live readiness."""
from datetime import datetime
import numpy as np
import pandas as pd
from research_statistics import finite_number


def owned_candles(df,timeframe,supported,*,volume=False):
    if not isinstance(timeframe,str) or timeframe not in supported:raise ValueError('Unsupported candle timeframe')
    if df is None:return None
    names=('Open','High','Low','Close') + (('Volume',) if volume else ())
    if not isinstance(df,pd.DataFrame) or df.columns.has_duplicates or not set(names).issubset(df.columns):
        raise ValueError(f'{timeframe} candle data requires unique OHLC columns')
    if not isinstance(df.index,pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError(f'{timeframe} candle index must be a timezone-aware DatetimeIndex')
    if df.index.hasnans or df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise ValueError(f'{timeframe} candle timestamps must be finite, unique and chronological')
    values={}
    for name in names:
        col=df[name]
        if col.dtype.kind in ('i','u','f'):numbers=col.to_numpy(dtype=float,copy=True)
        else:
            def scalar(value):
                if isinstance(value,(datetime,pd.Timedelta,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
                    raise ValueError('Candle prices must be real numeric scalars')
                return finite_number(value,'Candle price')
            numbers=np.asarray([scalar(value) for value in col],dtype=float)
        if not np.isfinite(numbers).all() or (numbers<0 if name=='Volume' else numbers<=0).any():raise ValueError(f'{timeframe} candle prices must be finite and positive')
        values[name]=numbers
    o,h,l,c=(values[name] for name in ('Open','High','Low','Close'))
    if ((h<l)|(h<np.maximum(o,c))|(l>np.minimum(o,c))).any():raise ValueError(f'{timeframe} candle data contains invalid OHLC geometry')
    return pd.DataFrame(values,index=df.index.copy().tz_convert('UTC'))

