"""Point-in-time research engine for FVG touch models.

Signals use information available at formation, enter only after a later touch,
and resolve ambiguous stop/target bars against the strategy.
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import math
import statistics

import pandas as pd
import numpy as np
from numbers import Integral
from app_paths import atomic_write_json
from research_inputs import owned_candles



TIMEFRAMES = {"M1", "M5", "M15", "M30", "H1", "H4", "D1", "W1"}


def _configuration(horizon, min_samples):
    for name, value in (("horizon", horizon), ("min_samples", min_samples)):
        if isinstance(value, bool) or not isinstance(value, Integral) or value <= 0:
            raise ValueError(f"{name} must be a genuine positive integer")


def _validated_frame(df, timeframe):
    return owned_candles(df,timeframe,TIMEFRAMES,volume=True)


def _atr_at(df,index):
    sample=df.iloc[:index+1]
    close=sample["Close"].astype(float);high=sample["High"].astype(float);low=sample["Low"].astype(float)
    tr=pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
    value=float(tr.tail(14).mean())
    if not math.isfinite(value):raise ValueError("ATR exceeds finite arithmetic")
    if value>0:return value
    fallback=float(close.iloc[-1])*0.001
    if not math.isfinite(fallback) or fallback<=0:raise ValueError("ATR fallback is not representable")
    return fallback


def _quality(df,index,width,atr):
    middle=df.iloc[index-1]
    candle_range=float(middle["High"]-middle["Low"])
    body=abs(float(middle["Close"]-middle["Open"]))/candle_range*100 if candle_range>0 else 0.0
    baseline=float(df["Volume"].iloc[max(0,index-21):index-1].mean())
    ratio=float(middle.get("Volume",0))/baseline if baseline>0 else 1.0
    score=35+min(25,width/atr*30)+min(20,max(0,body-45)*0.5)+min(15,max(0,ratio-1)*15)
    return max(0,min(100,score)),body,ratio


def _fib_overlap(df,index,bottom,top):
    sample=df.iloc[max(0,index-99):index+1]
    high=float(sample["High"].max());low=float(sample["Low"].min())
    high_pos=int(sample["High"].astype(float).values.argmax())
    low_pos=int(sample["Low"].astype(float).values.argmin())
    span=high-low;direction="UP" if high_pos>low_pos else "DOWN"
    a=high-span*0.618 if direction=="UP" else low+span*0.618
    b=high-span*0.786 if direction=="UP" else low+span*0.786
    return max(bottom,min(a,b))<=min(top,max(a,b))


def backtest_fvg_timeframe(df,timeframe,horizon=30,min_samples=30):
    _configuration(horizon, min_samples)
    horizon, min_samples = int(horizon), int(min_samples)
    df = _validated_frame(df, timeframe)
    trades=[]
    if df is None or len(df)<80:
        return {"timeframe":timeframe,"status":"INSUFFICIENT_DATA","trades":[],
                "sample_size":0,"minimum_sample":min_samples}
    for index in range(22,len(df)-horizon):
        first=df.iloc[index-2];third=df.iloc[index]
        if float(first["High"])<float(third["Low"]):
            direction="BUY";bottom=float(first["High"]);top=float(third["Low"])
        elif float(first["Low"])>float(third["High"]):
            direction="SELL";bottom=float(third["High"]);top=float(first["Low"])
        else:
            continue
        atr=_atr_at(df,index);width=top-bottom
        quality,body,volume_ratio=_quality(df,index,width,atr)
        entry=bottom+(top-bottom)/2
        stop=bottom-0.25*atr if direction=="BUY" else top+0.25*atr
        risk=abs(entry-stop)
        target=entry+2*risk if direction=="BUY" else entry-2*risk
        if not all(math.isfinite(value) and value > 0 for value in (entry, stop, target)) or not (
            stop < entry < target if direction == "BUY" else target < entry < stop
        ):
            raise ValueError("Derived FVG research plan has invalid price geometry")
        touched=None
        for touch_index in range(index+1,min(len(df),index+horizon+1)):
            bar=df.iloc[touch_index]
            if float(bar["Low"])<=entry<=float(bar["High"]):
                touched=touch_index;break
        if touched is None:
            trades.append({"direction":direction,"formed":str(df.index[index]),
                           "outcome":"NO_TOUCH","r":None,"bars_to_touch":None,
                           "quality":round(quality,1),"fib_overlap":_fib_overlap(df,index,bottom,top)})
            continue
        outcome="EXPIRED";result=None;bars_to_exit=None
        entry_bar_target_ambiguous=False
        for exit_index in range(touched,min(len(df),index+horizon+1)):
            bar=df.iloc[exit_index]
            stop_hit=(float(bar["Low"])<=stop if direction=="BUY" else float(bar["High"])>=stop)
            target_hit=(float(bar["High"])>=target if direction=="BUY" else float(bar["Low"])<=target)
            if stop_hit:
                outcome="LOSS";result=-1.0;bars_to_exit=exit_index-touched;break
            if target_hit:
                available_at_open = (
                    float(bar["Open"]) <= entry if direction == "BUY"
                    else float(bar["Open"]) >= entry
                )
                if exit_index == touched and not available_at_open:
                    # The target extreme may precede the midpoint touch. OHLC
                    # alone cannot establish a post-entry target fill here.
                    entry_bar_target_ambiguous=True
                    continue
                outcome="WIN";result=2.0;bars_to_exit=exit_index-touched;break
        hour=getattr(df.index[index],"hour",0)
        session="ASIA" if hour<7 else "LONDON" if hour<13 else "NEW_YORK" if hour<21 else "LATE_US"
        trades.append({
            "direction":direction,"formed":str(df.index[index]),"outcome":outcome,
            "r":result,"bars_to_touch":touched-index,"bars_to_exit":bars_to_exit,
            "quality":round(quality,1),
            "quality_bucket":"HIGH" if quality>=75 else "MEDIUM" if quality>=55 else "LOW",
            "fib_overlap":_fib_overlap(df,index,bottom,top),
            "session":session,"entry":entry,"stop":stop,
            "target":target,"displacement_body_pct":round(body,1),
            "entry_bar_target_ambiguous":entry_bar_target_ambiguous,
            "volume_ratio":round(volume_ratio,2),
        })
    resolved=[row for row in trades if row["outcome"] in {"WIN","LOSS"}]
    wins=[row for row in resolved if row["outcome"]=="WIN"]
    losses=[row for row in resolved if row["outcome"]=="LOSS"]
    sequence=[row["r"] for row in resolved]
    equity=0;peak=0;max_drawdown=0
    for value in sequence:
        equity+=value;peak=max(peak,equity);max_drawdown=max(max_drawdown,peak-equity)
    profit_factor=(sum(row["r"] for row in wins)/abs(sum(row["r"] for row in losses))
                   if losses else None)
    touched=[row for row in trades if row.get("bars_to_touch") is not None]
    metrics={
        "formed_zones":len(trades),"touched_zones":len(touched),
        "resolved_trades":len(resolved),"wins":len(wins),"losses":len(losses),
        "expired_trades":sum(row["outcome"]=="EXPIRED" for row in trades),
        "untouched_zones":sum(row["outcome"]=="NO_TOUCH" for row in trades),
        "resolution_rate_pct":round(len(resolved)/len(touched)*100,1) if touched else None,
        "return_basis":"RESOLVED_OUTCOMES_ONLY",
        "win_rate_pct":round(len(wins)/len(resolved)*100,1) if resolved else None,
        "expectancy_r":round(sum(sequence)/len(sequence),3) if sequence else None,
        "profit_factor":round(profit_factor,3) if profit_factor is not None else None,
        "max_drawdown_r":round(max_drawdown,2),
        "median_bars_to_touch":statistics.median(
            row["bars_to_touch"] for row in touched
        ) if touched else None,
    }
    status="RESEARCH_READY" if len(resolved)>=min_samples else "INSUFFICIENT_SAMPLE"
    return {"timeframe":timeframe,"status":status,"minimum_sample":min_samples,
            "sample_size":len(resolved),"metrics":metrics,"trades":trades}


def build_fib_fvg_research(df_map,horizon=30,min_samples=30):
    _configuration(horizon, min_samples)
    if not isinstance(df_map, dict):
        raise ValueError("FVG research frames must be a timeframe mapping")
    reports={tf:backtest_fvg_timeframe(df,tf,horizon,min_samples)
             for tf,df in (df_map or {}).items()}
    return {
        "generated_utc":datetime.now(timezone.utc).isoformat(),
        "model":"FVG consequent-encroachment touch; 0.25 ATR stop; 2R target",
        "point_in_time":True,"ambiguous_bar_policy":"STOP_FIRST",
        "entry_bar_target_policy":"REQUIRE_ENTRY_AVAILABLE_AT_OPEN_OR_LATER_BAR",
        "horizon_bars":int(horizon),"horizon_origin":"FORMATION_BAR",
        "return_basis":"RESOLVED_OUTCOMES_ONLY",
        "execution_assumptions":"Frictionless theoretical midpoint touch, fixed -1R stop/2R target; not broker fills",
        "drawdown_basis":"RESOLVED_FVG_SEQUENCE_NOT_A_PORTFOLIO_EQUITY_CURVE",
        "timeframes":reports,
        "ready_timeframes":[tf for tf,row in reports.items()
                            if row["status"]=="RESEARCH_READY"],
        "warning":"Historical research is not a forecast or evidence of live profitability.",
    }


def save_fib_fvg_research(report,path="data/latest_fib_fvg_research.json"):
    atomic_write_json(path, report)