"""Shared RSI zero cases and legacy rolling-mean ADX arithmetic.

These primitives do not attest timestamps, candle finality or broker conventions.
RSI smoothing is supplied by callers; ADX preserves the existing SMA convention.
"""
from datetime import datetime,timedelta
import math
import numpy as np
import pandas as pd
from research_statistics import finite_number,integer


def _series(value,label,allow_nan=False):
    if not isinstance(value,pd.Series) or len(value)==0:
        raise ValueError(label+' must be a nonempty Series')
    if value.dtype.kind in ('i','u','f'):
        numbers=value.to_numpy(dtype=float,copy=True)
    else:
        def scalar(item):
            if isinstance(item,(datetime,timedelta,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
                raise ValueError(label+' must contain real numeric scalars')
            if allow_nan and isinstance(item,(float,np.floating)) and math.isnan(item):return math.nan
            return finite_number(item,label)
        numbers=np.asarray([scalar(item) for item in value],dtype=float)
    valid=np.isfinite(numbers) | (np.isnan(numbers) if allow_nan else False)
    if not valid.all():raise ValueError(label+' contains invalid numbers')
    return pd.Series(numbers,index=value.index.copy(),name=value.name)


def _aligned(*series):
    if any(not item.index.equals(series[0].index) for item in series[1:]):
        raise ValueError('Indicator Series indexes must align exactly')


def rsi_from_averages(gain,loss):
    """0/0=50, positive/0=100, 0/positive=0; missing means stay missing."""
    g=_series(gain,'RSI gain',True);l=_series(loss,'RSI loss',True);_aligned(g,l)
    gv,lv=g.to_numpy(),l.to_numpy()
    if (gv<0).any() or (lv<0).any():raise ValueError('RSI averages must be nonnegative')
    valid=np.isfinite(gv)&np.isfinite(lv);scale=np.maximum(gv,lv)
    result=np.full(len(g),np.nan);flat=valid&(scale==0);result[flat]=50.
    active=valid&(scale>0)
    gs=gv[active]/scale[active];ls=lv[active]/scale[active]
    result[active]=100.*gs/(gs+ls)
    return pd.Series(result,index=g.index.copy())


def _dm(h,l):
    up=h.diff();down=-l.diff()
    positive=up.where((up>0)&(up>down),0.)
    negative=down.where((down>0)&(down>up),0.)
    positive.iloc[0]=negative.iloc[0]=np.nan
    return positive,negative


def directional_movement(high,low):
    h=_series(high,'High');l=_series(low,'Low');_aligned(h,l)
    if (h<=0).any() or (l<=0).any() or (h<l).any():raise ValueError('Invalid High/Low geometry')
    return _dm(h,l)


def _mature(series,first,label):
    if not np.isfinite(series.iloc[first:].to_numpy(dtype=float)).all():
        raise ValueError(label+' exceeds finite arithmetic or has invalid mature values')


def adx_components(high,low,close,period=14):
    """SMA DM/TR followed by SMA DX. First mature ADX is row 2*period-1."""
    p=integer(period,'ADX period',1)
    h=_series(high,'High');l=_series(low,'Low');c=_series(close,'Close');_aligned(h,l,c)
    if (l<=0).any() or (h<l).any() or (c<l).any() or (c>h).any():
        raise ValueError('Invalid HLC geometry')
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1)
    positive,negative=_dm(h,l)
    atr=tr.rolling(p).mean();pm=positive.rolling(p).mean();nm=negative.rolling(p).mean()
    _mature(atr,p-1,'ATR');_mature(pm,p,'Positive movement mean');_mature(nm,p,'Negative movement mean')
    av,pv,nv=atr.to_numpy(),pm.to_numpy(),nm.to_numpy()
    valid=np.isfinite(av)&np.isfinite(pv)&np.isfinite(nv)
    zero=valid&(av==0)
    if ((pv[zero]!=0)|(nv[zero]!=0)).any():raise ValueError('Zero ATR with positive movement')
    di_plus=np.full(len(c),np.nan);di_minus=di_plus.copy();di_plus[zero]=di_minus[zero]=0.
    active=valid&(av>0)
    di_plus[active]=pv[active]/av[active]*100.;di_minus[active]=nv[active]/av[active]*100.
    dip=pd.Series(di_plus,index=c.index);din=pd.Series(di_minus,index=c.index)
    _mature(dip,p,'Positive DI');_mature(din,p,'Negative DI')
    total=di_plus+di_minus;dx=np.full(len(c),np.nan)
    flat=valid&(total==0);dx[flat]=0.
    active=valid&(total>0);dx[active]=np.abs(di_plus[active]-di_minus[active])/total[active]*100.
    adx=pd.Series(dx,index=c.index).rolling(p).mean();_mature(adx,2*p-1,'ADX')
    return {'tr':tr,'atr':atr,'dip':dip,'din':din,'adx':adx}


def _ema_series(values, span, *, positive):
    p=integer(span,"EMA span",1)
    try:alpha=2.0/(p+1)
    except (ValueError,TypeError,OverflowError) as exc:raise ValueError("EMA span is not representable") from exc
    if not 0<alpha<=1:raise ValueError("EMA alpha is not representable")
    series=_series(values,"EMA prices" if positive else "EMA values")
    if positive and (series<=0).any():raise ValueError("EMA prices must be positive")
    # span=1 is the identity. Delta arithmetic can cancel a small current
    # endpoint to zero after a huge previous value, even for valid prices.
    if p==1:return series.copy(deep=True)
    result=np.empty(len(series),dtype=float)
    previous=float(series.iloc[0]);result[0]=previous
    for i,current in enumerate(series.to_numpy()[1:],1):
        current=float(current);delta=current-previous
        if math.isfinite(delta):previous=previous+delta*alpha
        else:
            # Signed oscillator endpoints may have an unrepresentable
            # difference although their convex combination is finite.
            from decimal import Decimal,localcontext
            with localcontext() as context:
                context.prec=2000
                a=Decimal.from_float(previous);b=Decimal.from_float(current)
                previous=float(a+(b-a)*Decimal.from_float(alpha))
        if not math.isfinite(previous) or positive and previous<=0:
            raise ValueError("EMA exceeds finite"+(" positive" if positive else "")+" arithmetic")
        result[i]=previous
    return pd.Series(result,index=series.index.copy(),name=series.name)


def ema_series(values,span):
    """Positive finite first-seeded adjust=False price EMA; span=1 is identity."""
    return _ema_series(values,span,positive=True)


def signed_ema_series(values,span):
    """Finite first-seeded adjust=False EMA for signed oscillators, including zero."""
    return _ema_series(values,span,positive=False)


def money_flow_index(high, low, close, volume, period=14):
    """Four aligned finite Series; 0/0 flow is neutral, with SMA warm-up.

    Typical-price sums are compared before division by three. That common
    factor cancels in positive/negative money-flow ratios and avoids rounded
    typical prices hiding a measured direction. Products remain Decimal until
    the final bounded [0,100] value; zero volumes are legitimate.
    """
    from decimal import Decimal,localcontext
    p=integer(period,"MFI period",1)
    h=_series(high,"MFI High");l=_series(low,"MFI Low")
    c=_series(close,"MFI Close");v=_series(volume,"MFI Volume");_aligned(h,l,c,v)
    if (l<=0).any() or (h<l).any() or (c<l).any() or (c>h).any() or (v<0).any():
        raise ValueError("Invalid MFI HLC/volume geometry")
    result=np.full(len(c),np.nan)
    with localcontext() as context:
        context.prec=3000+len(str(len(c)))
        totals=[sum((Decimal.from_float(float(x)) for x in row),Decimal(0)) for row in zip(h,l,c)]
        positive=[];negative=[];pos=neg=Decimal(0)
        for i,(total,weight) in enumerate(zip(totals,v)):
            flow=total*Decimal.from_float(float(weight))
            up=flow if i and total>totals[i-1] else Decimal(0)
            down=flow if i and total<totals[i-1] else Decimal(0)
            positive.append(up);negative.append(down);pos+=up;neg+=down
            if i>=p:pos-=positive[i-p];neg-=negative[i-p]
            if i>=p-1:result[i]=float(100*pos/(pos+neg)) if pos+neg else 50.
    return pd.Series(result,index=c.index.copy(),name="MFI")
