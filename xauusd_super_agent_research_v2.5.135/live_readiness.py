"""Scoped live gates and canonical research lineage; no broker calendar attestation.

Historical research remains wall-clock independent. Nominal age windows retain
existing policy. Cache digests detect accidental changes, not authenticity.
"""
from datetime import datetime
from collections import OrderedDict
from collections.abc import Mapping
import copy
import hashlib
import json
import threading
import uuid
import numpy as np
import pandas as pd
from research_statistics import finite_number
from signal_lifecycle import TIMEFRAME_SECONDS

_BUILDER_TOKENS=OrderedDict()
_BUILDER_LOCK=threading.RLock()


def _utc(value):
    if not isinstance(value,datetime) or value.utcoffset() is None or pd.isna(value):
        raise ValueError('Live evaluation timestamp must be timezone-aware')
    try:return pd.Timestamp(value).tz_convert('UTC').as_unit('ns')
    except (ValueError,OverflowError) as exc:raise ValueError('Timestamp exceeds supported UTC nanosecond range') from exc


def _timeframe(tf):
    if not isinstance(tf,str) or tf not in TIMEFRAME_SECONDS:raise ValueError(f'Unsupported live timeframe: {tf}')
    return tf


def _requirements(required):
    if required is None:return None
    if not isinstance(required,(list,tuple)) or not required:raise ValueError('Required live timeframes must be a nonempty list/tuple')
    result=[_timeframe(tf) for tf in required]
    if len(result)!=len(set(result)):raise ValueError('Required live timeframes must not contain duplicates')
    return result


def _frame_batch(frames):
    if not isinstance(frames,Mapping) or not frames:raise ValueError('Live candle frames are required')
    result=dict(frames)
    for tf in result:_timeframe(tf)
    return result


def _structure(df,tf):
    names=('Open','High','Low','Close')
    if not isinstance(df,pd.DataFrame) or df.empty or df.columns.has_duplicates or not set(names).issubset(df.columns):
        raise ValueError(f'{tf} candle data requires nonempty unique OHLC columns')
    if not isinstance(df.index,pd.DatetimeIndex) or df.index.tz is None:raise ValueError(f'{tf} candle index must be timezone-aware')
    if df.index.hasnans or df.index.has_duplicates or not df.index.is_monotonic_increasing:raise ValueError(f'{tf} candle index must be finite, unique and chronological')
    try:return df.index.copy().tz_convert('UTC').as_unit('ns')
    except (ValueError,OverflowError) as exc:raise ValueError('Candle index exceeds supported UTC nanosecond range') from exc


def _capture(frames):
    result={}
    for tf,df in sorted(_frame_batch(frames).items()):
        index=_structure(df,tf)
        index=pd.to_datetime(index.asi8.copy(),unit='ns',utc=True)
        values={}
        for name in ('Open','High','Low','Close','Volume'):
            if name not in df:continue
            col=df[name]
            if col.dtype.kind in ('i','u','f'):numbers=col.to_numpy(dtype=float,copy=True)
            else:
                def scalar(value):
                    if isinstance(value,(datetime,pd.Timedelta,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
                        raise ValueError(f'{tf} {name} must contain real numeric scalars')
                    return finite_number(value,f'{tf} {name}')
                numbers=np.asarray([scalar(value) for value in col],dtype=float)
            if not np.isfinite(numbers).all() or (numbers<0 if name=='Volume' else numbers<=0).any():raise ValueError(f'{tf} candle prices must be finite positive and volume finite nonnegative')
            numbers[numbers==0]=0.0
            values[name]=numbers
        o,h,l,c=(values[name] for name in ('Open','High','Low','Close'))
        if ((h<l)|(h<np.maximum(o,c))|(l>np.minimum(o,c))).any():raise ValueError(f'{tf} candle data has invalid OHLC geometry')
        result[tf]=pd.DataFrame(values,index=index)
    return result


def candle_readiness(timeframe,open_time,*,as_of):
    seconds=TIMEFRAME_SECONDS[_timeframe(timeframe)]
    now,opened=_utc(as_of),_utc(open_time)
    try:closed=opened+pd.Timedelta(seconds=seconds);elapsed=now-closed
    except (ValueError,OverflowError) as exc:raise ValueError('Nominal candle interval exceeds supported timestamp range') from exc
    limit=seconds*(3 if timeframe=='D1' else 2)+30
    if elapsed<pd.Timedelta(0):raise ValueError(f'{timeframe} candle is future-dated or still forming')
    if elapsed>pd.Timedelta(seconds=limit):raise ValueError(f'{timeframe} closed-candle evidence is stale')
    return {'last_open_utc':opened.isoformat(),'nominal_close_utc':closed.isoformat(),
            'close_age_seconds':float(elapsed/pd.Timedelta(seconds=1)),
            'max_close_age_seconds':limit,'closure_basis':'NOMINAL_UTC_INTERVAL'}


def require_live_frames(frames,*,as_of,required=None,validate_contents=True):
    now=_utc(as_of);required=_requirements(required)
    if type(validate_contents) is not bool:raise ValueError('validate_contents must be boolean')
    supplied=_frame_batch(frames)
    if required is not None:
        missing=[tf for tf in required if tf not in supplied or supplied[tf] is None]
        if missing:raise ValueError('Required live candle frames unavailable: '+', '.join(missing))
    captured=_capture(supplied) if validate_contents else supplied
    result={}
    for tf,df in captured.items():
        index=_structure(df,tf)
        seconds=TIMEFRAME_SECONDS[tf];minimum=seconds-(3600 if tf in {'D1','W1'} else 0)
        if len(index)>1 and (index.to_series().diff().dropna()<pd.Timedelta(seconds=minimum)).any():raise ValueError(f'{tf} candles are spaced closer than their timeframe')
        result[tf]=candle_readiness(tf,index[-1],as_of=now)
    return {'evaluated_utc':now.isoformat(),'frames':result,'status':'READY',
            'contents_validated':validate_contents,
            'validation_scope':'OHLCV_STRUCTURE_MINIMUM_SPACING_AND_NOMINAL_AGE' if validate_contents else 'STRUCTURE_MINIMUM_SPACING_AND_NOMINAL_AGE',
            'policy':'NOMINAL_CLOSE_PLUS_2_INTERVALS_30S;D1_PLUS_3_INTERVALS_30S'}


def _identity(captured):
    hashes,opens={},{}
    for tf,df in sorted(captured.items()):
        columns=list(df.columns)
        envelope=json.dumps({'identity_version':2,'timeframe':tf,'columns':columns,'rows':len(df),'values':'LE_FLOAT64','index':'UTC_NS_INT64'},sort_keys=True,separators=(',',':')).encode()
        digest=hashlib.sha256(envelope)
        digest.update(np.asarray(df.index.asi8,dtype='<i8').tobytes())
        for column in columns:digest.update(np.asarray(df[column].to_numpy(),dtype='<f8').tobytes())
        hashes[tf]=digest.hexdigest();opens[tf]=df.index[-1].isoformat()
    return {'identity_version':2,'frame_set_sha256':hashlib.sha256(json.dumps(hashes,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            'frame_sha256':hashes,'last_bar_open_utc':opens,
            'binding':'CANONICAL_FLOAT64_OHLCV_AND_UTC_NS_V2'}


def frame_identity(frames):
    """Direct SHA-256 of the canonical numerical candles supplied to builders."""
    return _identity(_capture(frames))


def _json_digest(value):
    try:data=json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode('utf-8')
    except (ValueError,TypeError,OverflowError) as exc:raise ValueError('Research/cache context must be finite JSON data') from exc
    return hashlib.sha256(data).hexdigest()


def _builder_token(builder):
    if not callable(builder):raise ValueError('Research builder must be callable')
    key=id(builder)
    with _BUILDER_LOCK:
        entry=_BUILDER_TOKENS.get(key)
        if entry is None or entry[0] is not builder:
            entry=(builder,uuid.uuid4().hex);_BUILDER_TOKENS[key]=entry
        _BUILDER_TOKENS.move_to_end(key)
        while len(_BUILDER_TOKENS)>128:_BUILDER_TOKENS.popitem(last=False)
        return entry[1]


def research_for_frames(frames,cached,builder,*,cache_context=None):
    """Owned builder input, payload-change detection, process-local cache reuse.

    Callers must include changing algorithm parameters in cache_context. Builder
    ambient state and fabricated/rehashed reports are not authenticated here.
    """
    token=_builder_token(builder);context=_json_digest(cache_context)
    if cached is not None and not isinstance(cached,Mapping):raise ValueError('Cached research must be a mapping')
    captured=_capture(frames);identity=_identity(captured)
    if cached is not None and cached.get('source_frames')==identity:
        metadata=cached.get('cache_binding')
        if isinstance(metadata,Mapping) and set(metadata)=={'schema_version','builder_session_token','context_sha256','report_sha256','policy'} and type(metadata.get('schema_version')) is int and metadata.get('schema_version')==1 and metadata.get('policy')=='PROCESS_LOCAL_CALLABLE_CONTEXT_AND_REPORT_DIGEST' and metadata.get('builder_session_token')==token and metadata.get('context_sha256')==context:
            try:digest=_json_digest({key:value for key,value in cached.items() if key!='cache_binding'})
            except ValueError:digest=None
            if digest is not None and digest==metadata.get('report_sha256'):return cached
    working={tf:df.copy(deep=True) for tf,df in captured.items()}
    raw=builder(working)
    if not isinstance(raw,Mapping):raise ValueError('Research builder must return a mapping')
    if frame_identity(working)!=identity:raise ValueError('Research builder mutated its candle inputs')
    if 'source_frames' in raw or 'cache_binding' in raw:raise ValueError('Research builder cannot supply reserved lineage/cache fields')
    report=copy.deepcopy(dict(raw));report['source_frames']=copy.deepcopy(identity)
    digest=_json_digest(report)
    report['cache_binding']={'schema_version':1,'builder_session_token':token,'context_sha256':context,
                             'report_sha256':digest,'policy':'PROCESS_LOCAL_CALLABLE_CONTEXT_AND_REPORT_DIGEST'}
    return report
