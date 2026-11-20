"""Closed-candle moving-average and RSI research engine."""
from __future__ import annotations
from indicator_math import rsi_from_averages, ema_series
from research_geometry import weighted_mean, weighted_price_mean
from research_statistics import finite_mean, integer
from decimal import Decimal, localcontext

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import json

import numpy as np
import pandas as pd
from collections.abc import Mapping
from research_statistics import finite_number
from app_paths import atomic_write_json
from operational_log import warn_rate_limited


EMA_PERIODS=(8,13,21,34,50,100,200)
SMA_PERIODS=(20,50,200)
TF_WEIGHT={"M1":1,"M5":2,"M15":3,"M30":4,"H1":5,"H4":7,"D1":9,"W1":11}


@dataclass(frozen=True)
class MARSIPacket:
    generated_utc: str
    timeframes: dict
    mtf_momentum: dict
    summary: dict
    note: str

    def to_dict(self):
        return asdict(self)


def _analysis_frame(df):
    """Owned OHLCV/index evidence, not candle-finality or cadence attestation."""
    if df is None:return None
    required=('Open','High','Low','Close','Volume')
    if not isinstance(df,pd.DataFrame) or df.columns.has_duplicates or not set(required).issubset(df.columns):
        raise ValueError('MA/RSI data requires unique OHLCV columns')
    if not isinstance(df.index,pd.DatetimeIndex) or df.index.tz is None or df.index.hasnans or df.index.has_duplicates or not df.index.is_monotonic_increasing:
        raise ValueError('MA/RSI index must be aware, finite, unique and chronological')
    values={}
    for key in required:
        col=df[key]
        if col.dtype.kind in ('i','u','f'):numbers=col.to_numpy(dtype=float,copy=True)
        else:
            def scalar(value):
                if isinstance(value,(datetime,pd.Timedelta,np.datetime64,np.timedelta64,np.ndarray,complex,np.complexfloating,list,tuple,dict)):
                    raise ValueError(key+' must contain real scalar numbers')
                return finite_number(value,key)
            numbers=np.asarray([scalar(value) for value in col],dtype=float)
        if not np.isfinite(numbers).all() or (numbers<0 if key=='Volume' else numbers<=0).any():
            raise ValueError('MA/RSI prices must be finite positive and volumes finite nonnegative')
        values[key]=numbers
    o,h,l,c=(values[key] for key in ('Open','High','Low','Close'))
    if ((h<l)|(h<np.maximum(o,c))|(l>np.minimum(o,c))).any():raise ValueError('Invalid MA/RSI OHLC geometry')
    return pd.DataFrame(values,index=df.index.copy().tz_convert('UTC'))


def _positive_atr(atr):
    value=finite_number(atr,'MA/RSI ATR')
    if value<=0:raise ValueError('MA/RSI normalization requires positive ATR')
    return value


def _efficiency(close):
    scaled=close/float(close.abs().max())
    distance=abs(float(scaled.iloc[-1]-scaled.iloc[0]))
    variation=float(scaled.diff().abs().sum())
    return distance/variation if variation>0 else 0.0


def _vwma(close,volume,period=20):
    """Keep SMA warm-up; mature windows use exact-operand price/volume means."""
    period=integer(period,"VWMA period",1)
    if not close.index.equals(volume.index):raise ValueError("VWMA indexes must align")
    prices=close.to_numpy(dtype=float,copy=True);weights=volume.to_numpy(dtype=float,copy=True)
    result=close.astype(float).copy()
    for end in range(1,len(close)+1):
        start=max(0,end-period)
        result.iloc[end-1]=(finite_mean(prices[start:end]) if end<period
                            else weighted_price_mean(prices[start:end],weights[start:end]))
    return result


def _atr(df,period=14):
    close=df["Close"].astype(float);high=df["High"].astype(float);low=df["Low"].astype(float)
    tr=pd.concat([high-low,(high-close.shift()).abs(),
                  (low-close.shift()).abs()],axis=1).max(axis=1)
    value=finite_number(tr.rolling(period).mean().iloc[-1],"MA/RSI ATR")
    if value<0:raise ValueError("Negative MA/RSI ATR")
    return _positive_atr(value if value>0 else float(close.iloc[-1])*0.001)


def _rsi(close,period=14):
    close=close.astype(float)
    delta=close.diff()
    gain=delta.clip(lower=0).ewm(alpha=1/period,adjust=False,min_periods=period).mean()
    loss=(-delta.clip(upper=0)).ewm(alpha=1/period,adjust=False,min_periods=period).mean()
    # Preserve the caller's Wilder EWM smoothing and neutral warm-up display.
    return rsi_from_averages(gain,loss).fillna(50)



def _slope_atr(series,atr,bars=5):
    atr=_positive_atr(atr)
    if len(series)<=bars:return 0.0
    return finite_number((float(series.iloc[-1])-float(series.iloc[-1-bars]))/atr/bars,"MA slope")


def _last_cross(fast,slow,lookback=40):
    diff=fast-slow
    rows=[]
    start=max(1,len(diff)-lookback)
    for i in range(start,len(diff)):
        before=float(diff.iloc[i-1]);now=float(diff.iloc[i])
        if before<=0<now:
            rows.append({"direction":"BULLISH","time":str(diff.index[i]),
                         "age_bars":len(diff)-1-i})
        elif before>=0>now:
            rows.append({"direction":"BEARISH","time":str(diff.index[i]),
                         "age_bars":len(diff)-1-i})
    return rows[-1] if rows else None


def _confirmed_pivots(series,kind,order=3):
    rows=[]
    for i in range(order,len(series)-order):
        window=series.iloc[i-order:i+order+1]
        matched=(series.iloc[i]>=window.max() if kind=="HIGH"
                 else series.iloc[i]<=window.min())
        if matched:
            rows.append({"position":i,"time":str(series.index[i]),
                         "confirmed_time":str(series.index[i+order]),
                         "value":float(series.iloc[i])})
    return rows


def _rsi_divergence(df,rsi14):
    recent=df.tail(220);rsi14=rsi14.loc[recent.index]
    output=[]
    for kind,direction in (("LOW","BULLISH"),("HIGH","BEARISH")):
        source=recent["Low"].astype(float) if kind=="LOW" else recent["High"].astype(float)
        pivots=_confirmed_pivots(source,kind)
        if len(pivots)<2:continue
        left,right=pivots[-2],pivots[-1]
        left_rsi=float(rsi14.iloc[left["position"]]);right_rsi=float(rsi14.iloc[right["position"]])
        regular=(right["value"]<left["value"] and right_rsi>left_rsi
                 if kind=="LOW" else
                 right["value"]>left["value"] and right_rsi<left_rsi)
        hidden=(right["value"]>left["value"] and right_rsi<left_rsi
                if kind=="LOW" else
                right["value"]<left["value"] and right_rsi>left_rsi)
        div_type="REGULAR" if regular else "HIDDEN" if hidden else None
        if div_type:
            age=len(recent)-1-right["position"]
            strength=min(100,50+abs(right_rsi-left_rsi)*2+
                         min(20,abs(right["value"]-left["value"])/
                             abs(left["value"])*1000))
            output.append({
                "type":div_type,"direction":direction,
                "price_left":left["value"],
                "price_right":right["value"],
                "rsi_left":round(left_rsi,1),"rsi_right":round(right_rsi,1),
                "left_time":left["time"],"right_time":right["time"],
                "confirmed_time":right["confirmed_time"],
                "age_bars":age,"strength":round(strength,1),
            })
    output.sort(key=lambda row:(row["age_bars"],-row["strength"]))
    return output


def _failure_swing(rsi14):
    values=rsi14.tail(30)
    lows=_confirmed_pivots(values,"LOW",order=2)
    highs=_confirmed_pivots(values,"HIGH",order=2)
    current=float(values.iloc[-1])
    if len(lows)>=2:
        first,second=lows[-2],lows[-1]
        between=values.iloc[first["position"]:second["position"]+1]
        interim=float(between.max())
        if first["value"]<30 and second["value"]>first["value"] and current>interim:
            return {"direction":"BULLISH","state":"CONFIRMED",
                    "trigger_rsi":round(interim,1),
                    "first_extreme":round(first["value"],1),
                    "second_extreme":round(second["value"],1)}
    if len(highs)>=2:
        first,second=highs[-2],highs[-1]
        between=values.iloc[first["position"]:second["position"]+1]
        interim=float(between.min())
        if first["value"]>70 and second["value"]<first["value"] and current<interim:
            return {"direction":"BEARISH","state":"CONFIRMED",
                    "trigger_rsi":round(interim,1),
                    "first_extreme":round(first["value"],1),
                    "second_extreme":round(second["value"],1)}
    return None


def _wma(series, period):
    period=integer(period,"WMA period",1)
    # Do not round normalized weights before multiplication. HMA intermediates
    # may be signed, so this is deliberately not the positive-price wrapper.
    weights=list(range(1,period+1))
    return series.rolling(period).apply(lambda values: weighted_mean(values,weights),raw=True)


def _hma(series, period):
    period=integer(period,"HMA period",1)
    half=max(2,period//2);root=max(2,int(period**0.5))
    short=_wma(series,half);long=_wma(series,period)
    intermediate=long.copy()
    with localcontext() as context:
        context.prec=2000
        for i,(a,b) in enumerate(zip(short,long)):
            if pd.isna(a) or pd.isna(b):continue
            # 2*a may overflow although 2*a-b is representable. Round only
            # the complete extrapolation; fail closed if it truly overflows.
            value=float(2*Decimal.from_float(float(a))-Decimal.from_float(float(b)))
            intermediate.iloc[i]=finite_number(value,"HMA extrapolation")
    return _wma(intermediate,root)


def _kama(series, period=10, fast=2, slow=30):
    scaled=series/float(series.abs().max())
    change=(scaled-scaled.shift(period)).abs()
    volatility=scaled.diff().abs().rolling(period).sum()
    efficiency=(change/volatility.replace(0,float("nan"))).fillna(0)
    fast_sc=2/(fast+1);slow_sc=2/(slow+1)
    smoothing=(efficiency*(fast_sc-slow_sc)+slow_sc)**2
    output=series.astype(float).copy()
    if len(output):
        output.iloc[0]=series.iloc[0]
    for i in range(1,len(output)):
        prior=output.iloc[i-1]
        output.iloc[i]=prior+smoothing.iloc[i]*(series.iloc[i]-prior)
    return output


def _adaptive_ma_context(close,volume,atr):
    hma21=_hma(close,21);hma55=_hma(close,55)
    atr=_positive_atr(atr)
    vwma20=_vwma(close,volume,20)
    kama10=_kama(close,10)
    current=float(close.iloc[-1])
    values={
        "hma_21":finite_number(hma21.iloc[-1],"hma_21"),
        "hma_55":finite_number(hma55.iloc[-1],"hma_55"),
        "vwma_20":finite_number(vwma20.iloc[-1],"vwma_20"),
        "kama_10":finite_number(kama10.iloc[-1],"kama_10"),
    }
    aligned_bull=current>values["hma_21"]>values["hma_55"] and current>values["vwma_20"]
    aligned_bear=current<values["hma_21"]<values["hma_55"] and current<values["vwma_20"]
    efficiency=_efficiency(close.tail(21))
    return {
        **values,
        "state":"BULLISH" if aligned_bull else "BEARISH" if aligned_bear else "MIXED",
        "trend_efficiency":round(efficiency,3),
        "price_vwma_distance_atr":round(
            (current-values["vwma_20"])/atr,2
        ),
        "hma21_slope_atr":round(
            (float(hma21.iloc[-1])-float(hma21.iloc[-6]))/atr,3
        ),
        "note":"HMA, VWMA and KAMA are confirmation context, not independent trade signals.",
    }


def _ma_state(close,volume,atr):
    atr=_positive_atr(atr)
    emas={period:ema_series(close,period) for period in EMA_PERIODS}
    smas={period:close.rolling(period,min_periods=min(period,20)).mean()
          for period in SMA_PERIODS}
    values={f"ema_{p}":finite_number(s.iloc[-1],"moving average") for p,s in emas.items()}
    values.update({f"sma_{p}":finite_number(s.iloc[-1],"moving average") for p,s in smas.items()})
    current=float(close.iloc[-1])
    bull_stack=all(float(emas[a].iloc[-1])>float(emas[b].iloc[-1])
                   for a,b in zip(EMA_PERIODS,EMA_PERIODS[1:]))
    bear_stack=all(float(emas[a].iloc[-1])<float(emas[b].iloc[-1])
                   for a,b in zip(EMA_PERIODS,EMA_PERIODS[1:]))
    ribbon=[float(emas[p].iloc[-1]) for p in (8,13,21,34)]
    width=(max(ribbon)-min(ribbon))/atr
    compression=width<=0.35
    historical_width=pd.concat(
        [emas[p] for p in (8,13,21,34)],axis=1
    ).apply(lambda row:(row.max()-row.min())/atr,axis=1)
    prior_compressed=bool((historical_width.iloc[-6:-1]<=0.35).sum()>=3)
    squeeze_release=prior_compressed and width>=0.45
    fast_slope=_slope_atr(emas[21],atr)
    slow_slope=_slope_atr(emas[50],atr)
    prior_fast=(
        float(emas[21].iloc[-6])-float(emas[21].iloc[-11])
    )/atr/5 if len(close)>=11 else fast_slope
    state=("BULLISH_STACK" if bull_stack else "BEARISH_STACK" if bear_stack else
           "COMPRESSED" if compression else "MIXED")
    price_position=("ABOVE_RIBBON" if current>max(ribbon) else
                    "BELOW_RIBBON" if current<min(ribbon) else "INSIDE_RIBBON")
    distances={f"ema_{p}_distance_atr":round((current-float(emas[p].iloc[-1]))/
                                             atr,2)
               for p in (8,21,50,200)}
    crosses={}
    for fast,slow in ((8,21),(21,50),(50,200)):
        crosses[f"ema_{fast}_{slow}"]=_last_cross(emas[fast],emas[slow])
    return {
        "values":values,"state":state,"price_position":price_position,
        "ribbon_width_atr":round(width,3),"compression":compression,
        "squeeze_release":squeeze_release,
        "ema21_slope_atr_per_bar":fast_slope,
        "ema50_slope_atr_per_bar":slow_slope,
        "ema21_slope_acceleration":round(fast_slope-prior_fast,3),
        "crosses":crosses,**distances,
        "adaptive":_adaptive_ma_context(close,volume,atr),
    }


def _rsi_state(df):
    close=df["Close"].astype(float)
    series={p:_rsi(close,p) for p in (7,14,21)}
    r7=float(series[7].iloc[-1]);r14=float(series[14].iloc[-1]);r21=float(series[21].iloc[-1])
    prior=float(series[14].iloc[-6]) if len(series[14])>=6 else r14
    slope=(r14-prior)/5
    zone=("EXTREME_OVERBOUGHT" if r14>=80 else "OVERBOUGHT" if r14>=70 else
          "EXTREME_OVERSOLD" if r14<=20 else "OVERSOLD" if r14<=30 else
          "BULLISH" if r14>=55 else "BEARISH" if r14<=45 else "NEUTRAL")
    recent=series[14].tail(60)
    regime=("BULL_RANGE" if float(recent.quantile(.25))>=40 and float(recent.max())>=65
            else "BEAR_RANGE" if float(recent.quantile(.75))<=60 and float(recent.min())<=35
            else "RANGE")
    centre_event=None
    if float(series[14].iloc[-2])<=50<r14:centre_event="BULLISH_50_RECLAIM"
    elif float(series[14].iloc[-2])>=50>r14:centre_event="BEARISH_50_LOSS"
    alignment=("BULLISH" if r7>r14>r21 else "BEARISH" if r7<r14<r21 else "MIXED")
    history=series[14].dropna().tail(100)
    percentile=round(float((history<=r14).mean()*100),1) if len(history) else 50.0
    deviation=float(history.std(ddof=0)) if len(history)>1 else 0
    zscore=(r14-float(history.mean()))/deviation if deviation>0 else 0.0
    impulse=("IMPULSE_UP" if r14>=55 and slope>=1.0 else
             "IMPULSE_DOWN" if r14<=45 and slope<=-1.0 else
             "EXHAUSTION_RISK" if r14>=75 or r14<=25 else "BALANCED")
    return {
        "rsi_7":round(r7,1),"rsi_14":round(r14,1),"rsi_21":round(r21,1),
        "zone":zone,"regime":regime,"alignment":alignment,
        "slope_per_bar":round(slope,2),"centreline_event":centre_event,
        "percentile_100":percentile,"zscore_100":round(zscore,2),
        "momentum_phase":impulse,
        "divergences":_rsi_divergence(df,series[14]),
        "failure_swing":_failure_swing(series[14]),
    }


def analyze_timeframe(df,timeframe):
    if not isinstance(timeframe,str) or timeframe not in TF_WEIGHT:raise ValueError("Unsupported MA/RSI timeframe")
    df=_analysis_frame(df)
    # EMA/SMA 200 values are not considered ready until a full 200-bar
    # window plus a small stabilization buffer is available.
    if df is None or len(df)<220:return None
    close=df["Close"].astype(float);current=float(close.iloc[-1]);atr=_atr(df)
    ma=_ma_state(close,df["Volume"].astype(float),atr);rsi=_rsi_state(df)
    bullish=0;bearish=0;reasons=[]
    if ma["state"]=="BULLISH_STACK":bullish+=30;reasons.append("Bullish EMA stack")
    elif ma["state"]=="BEARISH_STACK":bearish+=30;reasons.append("Bearish EMA stack")
    if ma["ema21_slope_atr_per_bar"]>0.03:bullish+=15
    elif ma["ema21_slope_atr_per_bar"]<-0.03:bearish+=15
    if rsi["alignment"]=="BULLISH":bullish+=20;reasons.append("RSI 7/14/21 bullish alignment")
    elif rsi["alignment"]=="BEARISH":bearish+=20;reasons.append("RSI 7/14/21 bearish alignment")
    if rsi["regime"]=="BULL_RANGE":bullish+=15
    elif rsi["regime"]=="BEAR_RANGE":bearish+=15
    if rsi["divergences"]:
        if rsi["divergences"][0]["direction"]=="BULLISH":bullish+=15
        else:bearish+=15
    if ma["adaptive"]["state"]=="BULLISH":bullish+=10;reasons.append("Adaptive MA layer bullish")
    elif ma["adaptive"]["state"]=="BEARISH":bearish+=10;reasons.append("Adaptive MA layer bearish")
    if rsi["momentum_phase"]=="IMPULSE_UP":bullish+=8
    elif rsi["momentum_phase"]=="IMPULSE_DOWN":bearish+=8
    bias=("BULLISH" if bullish>bearish+10 else
          "BEARISH" if bearish>bullish+10 else "NEUTRAL")
    score=max(bullish,bearish)
    conflict=(ma["state"].startswith("BULLISH") and rsi["alignment"]=="BEARISH") or (
              ma["state"].startswith("BEARISH") and rsi["alignment"]=="BULLISH")
    result={
        "timeframe":timeframe,"current_price":current,"atr":atr,
        "moving_averages":ma,"rsi":rsi,
        "bias":bias,"confluence_score":round(min(100,score),1),
        "conflict":bool(conflict),"reasons":reasons,
    }
    try:json.dumps(result,allow_nan=False)
    except (ValueError,TypeError) as exc:raise ValueError("MA/RSI output contains invalid arithmetic") from exc
    return result


def _mtf_momentum(timeframes):
    bull=bear=neutral=0;rows=[]
    for tf,row in timeframes.items():
        weight=TF_WEIGHT.get(tf,1);bias=row["bias"]
        if bias=="BULLISH":bull+=weight
        elif bias=="BEARISH":bear+=weight
        else:neutral+=weight
        rows.append({"timeframe":tf,"bias":bias,"weight":weight,
                     "ma_state":row["moving_averages"]["state"],
                     "rsi_14":row["rsi"]["rsi_14"],
                     "rsi_regime":row["rsi"]["regime"],
                     "conflict":row["conflict"]})
    bias=("BULLISH" if bull>bear*1.25 else "BEARISH" if bear>bull*1.25 else "MIXED")
    total=max(1,bull+bear+neutral)
    return {"bias":bias,"bullish_weight":bull,"bearish_weight":bear,
            "neutral_weight":neutral,"alignment_pct":round(max(bull,bear)/total*100,1),
            "timeframes":rows}


def build_ma_rsi_analysis(df_map):
    if df_map is None:df_map={}
    if not isinstance(df_map,Mapping):raise ValueError("MA/RSI batch must be a mapping")
    provided=dict(df_map)
    if any(not isinstance(tf,str) or tf not in TF_WEIGHT for tf in provided):raise ValueError("Unsupported MA/RSI timeframe")
    captured={tf:_analysis_frame(df) for tf,df in provided.items()}
    timeframes={}
    for timeframe,df in captured.items():
        row=analyze_timeframe(df,timeframe)
        if row:timeframes[timeframe]=row
    mtf=_mtf_momentum(timeframes)
    summary={
        "timeframes_analyzed":len(timeframes),
        "bullish_stacks":sum(r["moving_averages"]["state"]=="BULLISH_STACK"
                             for r in timeframes.values()),
        "bearish_stacks":sum(r["moving_averages"]["state"]=="BEARISH_STACK"
                             for r in timeframes.values()),
        "compressed_ribbons":sum(r["moving_averages"]["compression"]
                                 for r in timeframes.values()),
        "active_divergences":sum(len(r["rsi"]["divergences"])
                                 for r in timeframes.values()),
        "confirmed_failure_swings":sum(bool(r["rsi"]["failure_swing"])
                                       for r in timeframes.values()),
        "ma_rsi_conflicts":sum(r["conflict"] for r in timeframes.values()),
        "adaptive_bullish":sum(r["moving_averages"]["adaptive"]["state"]=="BULLISH"
                               for r in timeframes.values()),
        "adaptive_bearish":sum(r["moving_averages"]["adaptive"]["state"]=="BEARISH"
                               for r in timeframes.values()),
        "squeeze_releases":sum(r["moving_averages"]["squeeze_release"]
                               for r in timeframes.values()),
    }
    return MARSIPacket(
        datetime.now(timezone.utc).isoformat(),timeframes,mtf,summary,
        "Moving-average and RSI states are closed-candle research context, not trade approvals.",
    )


def save_ma_rsi(packet,path="data/latest_ma_rsi.json"):
    try:
        atomic_write_json(path, packet.to_dict())
    except OSError as exc:
        warn_rate_limited("save_ma_rsi", f"MA/RSI persistence degraded: {exc}")