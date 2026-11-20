"""Point-in-time Fibonacci, fair-value-gap, and level maps for XAUUSD."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import math

import pandas as pd
from app_paths import atomic_write_json
from operational_log import warn_rate_limited
from research_inputs import owned_candles
from collections.abc import Mapping
from research_geometry import midpoint, weighted_price_mean, price_std
from research_statistics import finite_mean


FIB_RATIOS = (0.0, 0.236, 0.382, 0.5, 0.618, 0.65, 0.705, 0.786, 1.0)
FIB_EXTENSIONS = (1.272, 1.618, 2.0)
TF_WEIGHT = {"M1":1,"M5":2,"M15":3,"M30":4,"H1":5,"H4":7,"D1":9,"W1":11}


@dataclass(frozen=True)
class FibFVGPacket:
    generated_utc: str
    timeframes: dict
    confluence_zones: list[dict]
    mtf_confluence_zones: list[dict]
    balanced_price_ranges: list[dict]
    summary: dict
    note: str

    def to_dict(self):
        return asdict(self)


def _atr(df):
    close=df["Close"].astype(float)
    high=df["High"].astype(float)
    low=df["Low"].astype(float)
    tr=pd.concat([high-low,(high-close.shift()).abs(),(low-close.shift()).abs()],axis=1).max(axis=1)
    value=float(tr.rolling(14).mean().iloc[-1])
    if not math.isfinite(value):raise ValueError("ATR exceeds finite arithmetic")
    if value>0:return value
    fallback=float(close.iloc[-1])*0.001
    if not math.isfinite(fallback) or fallback<=0:raise ValueError("ATR fallback is not representable")
    return fallback


def _cluster_levels(values, tolerance, current):
    clusters=[]
    for value in sorted(float(v) for v in values):
        if not clusters or abs(value-clusters[-1]["mean"])>tolerance:
            clusters.append({"values":[value],"mean":value})
        else:
            clusters[-1]["values"].append(value)
            clusters[-1]["mean"]=finite_mean(clusters[-1]["values"])
    rows=[{"price":round(c["mean"],2),"touches":len(c["values"]),
           "side":"SUPPORT" if c["mean"]<current else "RESISTANCE"}
          for c in clusters]
    rows.sort(key=lambda row:(-row["touches"],abs(row["price"]-current)))
    return rows[:12]


def _level_map(df, current, atr):
    recent=df.tail(100)
    high=recent["High"].astype(float); low=recent["Low"].astype(float)
    pivots=[]
    for index in range(2,len(recent)-2):
        if high.iloc[index]>=high.iloc[index-2:index+3].max():
            pivots.append(float(high.iloc[index]))
        if low.iloc[index]<=low.iloc[index-2:index+3].min():
            pivots.append(float(low.iloc[index]))
    levels=_cluster_levels(pivots,max(atr*0.22,current*0.00035),current)
    anchors=[
        {"name":"100_BAR_HIGH","price":round(float(high.max()),2)},
        {"name":"100_BAR_LOW","price":round(float(low.min()),2)},
        {"name":"PREVIOUS_CANDLE_HIGH","price":round(float(high.iloc[-2]),2)},
        {"name":"PREVIOUS_CANDLE_LOW","price":round(float(low.iloc[-2]),2)},
    ]
    return {"clustered":levels,"anchors":anchors}


def _active_swing(df, atr):
    """Select the latest meaningful alternating pivot leg without future data."""
    recent=df.tail(200)
    highs=recent["High"].astype(float); lows=recent["Low"].astype(float)
    pivots=[]
    order=3
    for index in range(order,len(recent)-order):
        if highs.iloc[index]>=highs.iloc[index-order:index+order+1].max():
            pivots.append({"kind":"HIGH","pos":index,"price":float(highs.iloc[index]),
                           "time":str(recent.index[index])})
        if lows.iloc[index]<=lows.iloc[index-order:index+order+1].min():
            pivots.append({"kind":"LOW","pos":index,"price":float(lows.iloc[index]),
                           "time":str(recent.index[index])})
    pivots.sort(key=lambda row:row["pos"])
    minimum=max(atr*3,float(recent["Close"].iloc[-1])*0.004)
    for end_index in range(len(pivots)-1,0,-1):
        end=pivots[end_index]
        for start in reversed(pivots[:end_index]):
            if start["kind"]==end["kind"]: continue
            if abs(end["price"]-start["price"])<minimum: continue
            direction="UP" if start["kind"]=="LOW" else "DOWN"
            return start,end,direction,"PIVOT_LEG"
    high_pos=int(highs.values.argmax());low_pos=int(lows.values.argmin())
    high={"kind":"HIGH","pos":high_pos,"price":float(highs.iloc[high_pos]),
          "time":str(recent.index[high_pos])}
    low={"kind":"LOW","pos":low_pos,"price":float(lows.iloc[low_pos]),
         "time":str(recent.index[low_pos])}
    return ((low,high,"UP","RANGE_FALLBACK") if high_pos>low_pos
            else (high,low,"DOWN","RANGE_FALLBACK"))


def _fib_map(df, current, atr):
    recent=df.tail(200)
    highs=recent["High"].astype(float); lows=recent["Low"].astype(float)
    start,end,direction,method=_active_swing(df,atr)
    low=min(start["price"],end["price"]);high=max(start["price"],end["price"])
    span=high-low
    levels={}
    for ratio in FIB_RATIOS:
        price=high-span*ratio if direction=="UP" else low+span*ratio
        levels[f"{ratio:.3f}"]=price
    extensions={}
    for ratio in FIB_EXTENSIONS:
        price=(high+span*(ratio-1) if direction=="UP"
               else low-span*(ratio-1))
        extensions[f"{ratio:.3f}"]=price
    ote_values=[levels["0.618"],levels["0.786"]]
    ote_low=min(ote_values); ote_high=max(ote_values)
    in_ote=ote_low<=current<=ote_high
    distance=0.0 if in_ote else min(abs(current-ote_low),abs(current-ote_high))
    golden_values=[levels["0.618"],levels["0.650"]]
    golden_low=min(golden_values);golden_high=max(golden_values)
    equilibrium=levels["0.500"]
    location=("PREMIUM" if current>equilibrium else
              "DISCOUNT" if current<equilibrium else "EQUILIBRIUM")
    return {
        "impulse_direction":direction,"swing_method":method,
        "swing_low":low,"swing_high":high,
        "swing_low_time":start["time"] if start["kind"]=="LOW" else end["time"],
        "swing_high_time":start["time"] if start["kind"]=="HIGH" else end["time"],
        "swing_start_time":start["time"],"swing_end_time":end["time"],
        "swing_size":span,"swing_size_atr":span/atr,
        "levels":levels,"ote_low":ote_low,"ote_high":ote_high,
        "in_ote":in_ote,"distance_to_ote":distance,
        "golden_pocket_low":golden_low,
        "golden_pocket_high":golden_high,
        "in_golden_pocket":golden_low<=current<=golden_high,
        "equilibrium_50":equilibrium,"price_location":location,
        "extensions":extensions,
    }


def _range_fib(df, bars, current):
    recent=df.tail(min(bars,len(df)))
    high=float(recent["High"].max());low=float(recent["Low"].min())
    high_pos=int(recent["High"].astype(float).values.argmax())
    low_pos=int(recent["Low"].astype(float).values.argmin())
    direction="UP" if high_pos>low_pos else "DOWN"
    span=high-low
    levels={}
    for ratio in FIB_RATIOS:
        price=high-span*ratio if direction=="UP" else low+span*ratio
        levels[f"{ratio:.3f}"]=price
    return {
        "name":f"RANGE_{bars}","bars":len(recent),"direction":direction,
        "low":low,"high":high,"levels":levels,
        "equilibrium":levels["0.500"],
        "price_location":"PREMIUM" if current>levels["0.500"] else "DISCOUNT" if current<levels["0.500"] else "EQUILIBRIUM",
    }


def _fib_ensemble(df,active,current,atr):
    legs=[
        {"name":"ACTIVE_PIVOT","direction":active["impulse_direction"],
         "low":active["swing_low"],"high":active["swing_high"],
         "levels":active["levels"],"equilibrium":active["equilibrium_50"],
         "price_location":active["price_location"]},
        _range_fib(df,50,current),_range_fib(df,200,current),
    ]
    points=[]
    for leg in legs:
        for ratio,price in leg["levels"].items():
            if ratio in {"0.000","1.000"}:continue
            points.append({"price":float(price),"ratio":ratio,"source":leg["name"]})
    tolerance=max(atr*0.18,current*0.00025)
    points.sort(key=lambda row:row["price"])
    clusters=[]
    for point in points:
        if not clusters or abs(point["price"]-clusters[-1]["centre"])>tolerance:
            clusters.append({"items":[point],"centre":point["price"]})
        else:
            clusters[-1]["items"].append(point)
            clusters[-1]["centre"]=finite_mean(x["price"] for x in clusters[-1]["items"])
    result=[]
    for cluster in clusters:
        sources=sorted({x["source"] for x in cluster["items"]})
        if len(cluster["items"])<2 or len(sources)<2:continue
        result.append({
            "price":round(cluster["centre"],2),
            "strength":len(cluster["items"]),
            "sources":sources,
            "ratios":[x["ratio"] for x in cluster["items"]],
            "distance_from_price":round(abs(current-cluster["centre"]),2),
            "side":"SUPPORT" if cluster["centre"]<current else "RESISTANCE",
        })
    result.sort(key=lambda row:(-row["strength"],row["distance_from_price"]))
    return {"legs":legs,"clusters":result[:15],"tolerance":round(tolerance,2)}


def _fib_time_windows(df, fib):
    """Describe Fibonacci time symmetry without treating time as a trigger."""
    index=list(df.tail(200).index)
    try:
        start=index.index(pd.Timestamp(fib["swing_start_time"]))
        end=index.index(pd.Timestamp(fib["swing_end_time"]))
    except (ValueError, TypeError):
        return {"impulse_bars":None,"bars_since_swing":None,"windows":[],
                "note":"Swing timestamps are outside the retained sample."}
    impulse=max(1,abs(end-start))
    bars_since=max(0,len(index)-1-end)
    windows=[]
    for ratio in (0.618,1.0,1.618,2.0):
        expected=max(1,round(impulse*ratio))
        distance=abs(bars_since-expected)
        windows.append({
            "ratio":ratio,"expected_bars_after_swing":expected,
            "distance_bars":distance,
            "state":"ACTIVE_WINDOW" if distance<=max(1,round(impulse*0.08))
                    else "PASSED" if bars_since>expected else "UPCOMING",
        })
    return {
        "impulse_bars":impulse,"bars_since_swing":bars_since,
        "windows":windows,
        "note":"Time symmetry is context only and never authorizes an entry.",
    }


def _liquidity_pools(df,current,atr):
    """Cluster repeated pivot highs/lows into buy/sell-side liquidity pools."""
    recent=df.tail(180)
    high=recent["High"].astype(float);low=recent["Low"].astype(float)
    tolerance=max(atr*0.16,current*0.00025)
    pivots=[]
    for i in range(2,len(recent)-2):
        if high.iloc[i]>=high.iloc[i-2:i+3].max():
            pivots.append({"side":"BUY_SIDE","price":float(high.iloc[i]),
                           "time":str(recent.index[i]),"pos":i})
        if low.iloc[i]<=low.iloc[i-2:i+3].min():
            pivots.append({"side":"SELL_SIDE","price":float(low.iloc[i]),
                           "time":str(recent.index[i]),"pos":i})
    pools=[]
    for side in ("BUY_SIDE","SELL_SIDE"):
        rows=sorted((p for p in pivots if p["side"]==side),key=lambda p:p["price"])
        groups=[]
        for row in rows:
            if not groups or abs(row["price"]-groups[-1]["mean"])>tolerance:
                groups.append({"rows":[row],"mean":row["price"]})
            else:
                groups[-1]["rows"].append(row)
                groups[-1]["mean"]=finite_mean(x["price"] for x in groups[-1]["rows"])
        for group in groups:
            if len(group["rows"])<2:continue
            price=group["mean"];latest=max(x["pos"] for x in group["rows"])
            after=recent.iloc[latest+3:]
            if side=="BUY_SIDE":
                wicked=bool(len(after) and float(after["High"].max())>price+tolerance)
                reclaimed=bool(len(after) and (
                    (after["High"].astype(float)>price+tolerance)&
                    (after["Close"].astype(float)<price)
                ).any())
            else:
                wicked=bool(len(after) and float(after["Low"].min())<price-tolerance)
                reclaimed=bool(len(after) and (
                    (after["Low"].astype(float)<price-tolerance)&
                    (after["Close"].astype(float)>price)
                ).any())
            state="SWEPT_RECLAIMED" if reclaimed else "SWEPT" if wicked else "RESTING"
            distance=abs(current-price)
            pools.append({
                "side":side,"price":round(price,2),"touches":len(group["rows"]),
                "state":state,"distance_from_price":round(distance,2),
                "distance_atr":round(distance/atr,2),
                "first_touch_time":min(group["rows"],key=lambda row:row["pos"])["time"],
                "last_touch_time":max(group["rows"],key=lambda row:row["pos"])["time"],
                "quality_score":round(min(100,45+len(group["rows"])*10+
                                      TF_WEIGHT.get("",0)+(12 if state=="RESTING" else 0)),1),
            })
    pools.sort(key=lambda row:(row["state"]!="RESTING",row["distance_from_price"],
                              -row["touches"]))
    return pools[:16]


def _displacement_events(df,atr):
    """Find recent closed-candle displacement with a structure break."""
    recent=df.tail(100)
    rows=[]
    for i in range(12,len(recent)):
        row=recent.iloc[i]
        body=abs(float(row["Close"])-float(row["Open"]))
        body_atr=body/atr
        prior_high=float(recent["High"].iloc[i-10:i].max())
        prior_low=float(recent["Low"].iloc[i-10:i].min())
        direction=("BULLISH" if float(row["Close"])>prior_high else
                   "BEARISH" if float(row["Close"])<prior_low else None)
        if direction is None or body_atr<0.75:continue
        volume=float(row.get("Volume",0))
        baseline=float(recent["Volume"].iloc[max(0,i-20):i].mean())
        volume_ratio=volume/baseline if baseline>0 else None
        rows.append({
            "time":str(recent.index[i]),"direction":direction,
            "body_atr":round(body_atr,2),
            "range_atr":round((float(row["High"])-float(row["Low"]))/atr,2),
            "volume_ratio":round(volume_ratio,2) if volume_ratio is not None else None,
            "broke_level":round(prior_high if direction=="BULLISH" else prior_low,2),
            "age_bars":len(recent)-1-i,
            "quality_score":round(min(100,50+body_atr*20+
                                  (max(0,(volume_ratio or 1)-1)*15)),1),
        })
    rows.sort(key=lambda row:(row["age_bars"],-row["quality_score"]))
    return rows[:10]


def _nested_fvgs(fvgs,timeframe):
    active=[row for row in fvgs if row["status"]!="FILLED" and not row["inverted"]]
    rows=[]
    for index,outer in enumerate(active):
        for inner in active[index+1:]:
            if outer["type"]!=inner["type"]:continue
            large,small=(outer,inner) if outer["gap_size"]>=inner["gap_size"] else (inner,outer)
            if large["low"]<=small["low"] and large["high"]>=small["high"]:
                rows.append({
                    "timeframe":timeframe,"direction":large["type"],
                    "outer_low":large["low"],"outer_high":large["high"],
                    "inner_low":small["low"],"inner_high":small["high"],
                    "inner_midpoint":small["midpoint"],
                    "score":round(min(100,(large["quality_score"]+
                                          small["quality_score"])/2+10),1),
                    "description":"A smaller active imbalance is nested inside a broader FVG.",
                })
    rows.sort(key=lambda row:-row["score"])
    return rows[:8]


def _fvg_map(df, current, atr, limit=30):
    recent=df.tail(220)
    rows=[]
    for i in range(2,len(recent)):
        first=recent.iloc[i-2]; third=recent.iloc[i]
        kind=None; bottom=top=None
        if float(first["High"])<float(third["Low"]):
            kind="BULLISH"; bottom=float(first["High"]); top=float(third["Low"])
        elif float(first["Low"])>float(third["High"]):
            kind="BEARISH"; bottom=float(third["High"]); top=float(first["Low"])
        if not kind:
            continue
        future=recent.iloc[i+1:]
        status="OPEN"
        fill_pct=0.0
        width=top-bottom
        inversion=False; inversion_direction=None
        if kind=="BULLISH" and len(future):
            reached=float(future["Low"].min())
            if reached<=bottom: status="FILLED"; fill_pct=100.0
            elif reached<top: status="PARTIAL"; fill_pct=(top-reached)/width*100
            if (future["Close"].astype(float)<bottom).any():
                inversion=True;inversion_direction="BEARISH"
        elif kind=="BEARISH" and len(future):
            reached=float(future["High"].max())
            if reached>=top: status="FILLED"; fill_pct=100.0
            elif reached>bottom: status="PARTIAL"; fill_pct=(reached-bottom)/width*100
            if (future["Close"].astype(float)>top).any():
                inversion=True;inversion_direction="BULLISH"
        age=len(recent)-1-i
        touch_rows=future[
            (future["High"].astype(float)>=bottom)&
            (future["Low"].astype(float)<=top)
        ] if len(future) else future
        first_touch_time=str(touch_rows.index[0]) if len(touch_rows) else None
        first_touch_bars=(
            int(recent.index.get_loc(touch_rows.index[0])-i)
            if len(touch_rows) else None
        )
        reaction_atr=None
        if len(touch_rows):
            start=recent.index.get_loc(touch_rows.index[0])
            after=recent.iloc[start:]
            reaction=(
                float(after["High"].max())-top if kind=="BULLISH"
                else bottom-float(after["Low"].min())
            )
            reaction_atr=round(max(0,reaction)/atr,2)
        middle=recent.iloc[i-1]
        middle_range=float(middle["High"]-middle["Low"])
        displacement=(abs(float(middle["Close"]-middle["Open"]))/middle_range*100 if middle_range>0 else 0.0)
        volume=float(middle.get("Volume",0))
        baseline=float(recent["Volume"].iloc[max(0,i-21):i-1].mean()) if i>2 else 0
        volume_ratio=volume/baseline if baseline>0 else None
        size_atr=width/atr
        quality=35+min(25,size_atr*30)+min(20,max(0,displacement-45)*0.5)
        if volume_ratio is not None:quality+=min(15,max(0,volume_ratio-1)*15)
        quality-=min(20,age/5)
        if inversion:quality=max(20,quality-15)
        formed_ts=recent.index[i]
        hour=getattr(formed_ts,"hour",0)
        session=("ASIA" if 0<=hour<7 else "LONDON" if 7<=hour<13
                 else "NEW_YORK" if 13<=hour<21 else "LATE_US")
        close_through_count=int(
            (future["Close"].astype(float)<bottom).sum() if kind=="BULLISH"
            else (future["Close"].astype(float)>top).sum()
        ) if len(future) else 0
        distance=(
            0 if bottom<=current<=top else min(abs(current-bottom),abs(current-top))
        )
        proximity_atr=distance/atr
        revisit_state=(
            "FAILED_INVERSION" if inversion else
            "FULLY_MITIGATED" if status=="FILLED" else
            "TESTING_NOW" if bottom<=current<=top else
            "REACTED" if len(touch_rows) and (reaction_atr or 0)>=0.5 else
            "PARTIAL_TEST" if status=="PARTIAL" else
            "UNTOUCHED"
        )
        remaining_pct=max(0,100-fill_pct)
        decay_score=max(0,100-min(70,age*1.15)-min(30,fill_pct*0.3))
        rows.append({
            "type":kind,"formed_time":str(recent.index[i]),"low":bottom,
            "high":top,"midpoint":bottom + (top-bottom)/2,
            "status":status,"fill_pct":round(min(100,max(0,fill_pct)),1),
            "mitigation_pct":round(min(100,max(0,fill_pct)),1),
            "consequent_encroachment":bottom + (top-bottom)/2,
            "quarter_25":bottom+width*0.25,
            "quarter_75":bottom+width*0.75,
            "gap_size":width,"size_atr":round(size_atr,3),
            "age_bars":age,
            "freshness":"FRESH" if age<=20 else "MATURE" if age<=60 else "OLD",
            "displacement_body_pct":round(displacement,1),
            "formation_volume_ratio":round(volume_ratio,2) if volume_ratio is not None else None,
            "quality_score":round(max(0,min(100,quality)),1),
            "revisit_state":revisit_state,
            "remaining_imbalance_pct":round(remaining_pct,1),
            "proximity_atr":round(proximity_atr,2),
            "decay_score":round(decay_score,1),
            "zone_role":(
                "INVERSE_RESISTANCE" if inversion and kind=="BULLISH" else
                "INVERSE_SUPPORT" if inversion else
                "SUPPORT" if kind=="BULLISH" else "RESISTANCE"
            ),
            "inverted":inversion,"inversion_direction":inversion_direction,
            "close_through_count":close_through_count,
            "touch_count":len(touch_rows),
            "first_touch_time":first_touch_time,
            "first_touch_bars":first_touch_bars,
            "max_reaction_atr":reaction_atr,
            "formation_session_utc":session,
            "entry_models":{
                "aggressive":top if kind=="BULLISH" else bottom,
                "consequent_encroachment":bottom + (top-bottom)/2,
                "deep_mitigation":bottom+width*0.25 if kind=="BULLISH" else bottom+width*0.75,
            },
            "distance_from_price":distance,
        })
    rows.sort(key=lambda row:(
        row["status"]=="FILLED" and not row["inverted"],
        -row["quality_score"],row["distance_from_price"]
    ))
    return rows[:limit]


def _balanced_price_ranges(fvgs,timeframe):
    bullish=[row for row in fvgs if row["type"]=="BULLISH" and row["status"]!="FILLED"]
    bearish=[row for row in fvgs if row["type"]=="BEARISH" and row["status"]!="FILLED"]
    rows=[]
    for bull in bullish:
        for bear in bearish:
            low=max(bull["low"],bear["low"]);high=min(bull["high"],bear["high"])
            if low<=high:
                rows.append({
                    "timeframe":timeframe,"low":round(low,2),"high":round(high,2),
                    "midpoint":midpoint(low,high),
                    "quality_score":round((bull["quality_score"]+bear["quality_score"])/2,1),
                    "description":"Opposing open FVGs overlap into a balanced price range",
                })
    rows.sort(key=lambda row:-row["quality_score"])
    return rows[:8]


def _stacked_fvgs(fvgs,timeframe):
    active=[row for row in fvgs if row["status"]!="FILLED" and not row["inverted"]]
    stacks=[]
    for index,left in enumerate(active):
        for right in active[index+1:]:
            if left["type"]!=right["type"]:continue
            low=max(left["low"],right["low"]);high=min(left["high"],right["high"])
            if low>high:continue
            stacks.append({
                "timeframe":timeframe,"direction":left["type"],
                "low":round(low,2),"high":round(high,2),
                "gap_count":2,
                "score":round(min(100,(left["quality_score"]+right["quality_score"])/2+12),1),
                "formed_times":[left["formed_time"],right["formed_time"]],
                "description":"Two active same-direction FVGs overlap",
            })
    stacks.sort(key=lambda row:-row["score"])
    return stacks[:10]


def _liquidity_voids(fvgs,timeframe):
    active=sorted(
        [row for row in fvgs if row["status"]!="FILLED" and not row["inverted"]],
        key=lambda row:row["formed_time"],
    )
    groups=[]
    for row in active:
        if (groups and groups[-1]["direction"]==row["type"] and
                abs(row["age_bars"]-groups[-1]["last_age"])<=12):
            group=groups[-1];group["rows"].append(row);group["last_age"]=row["age_bars"]
        else:
            groups.append({"direction":row["type"],"rows":[row],"last_age":row["age_bars"]})
    output=[]
    for group in groups:
        if len(group["rows"])<2:continue
        rows=group["rows"]
        output.append({
            "timeframe":timeframe,"direction":group["direction"],
            "low":min(row["low"] for row in rows),
            "high":max(row["high"] for row in rows),
            "gap_count":len(rows),
            "score":round(min(100,sum(row["quality_score"] for row in rows)/len(rows)+
                              min(20,len(rows)*5)),1),
            "description":"Sequence of nearby same-direction imbalances",
        })
    output.sort(key=lambda row:-row["score"])
    return output[:8]


def _anchored_vwap(df,fib,current,atr):
    """Anchor broker tick-volume VWAP at the active swing start."""
    start_time=str(fib.get("swing_start_time") or "")
    positions=[i for i,value in enumerate(df.index.astype(str)) if value==start_time]
    start=positions[-1] if positions else max(0,len(df)-100)
    sample=df.iloc[start:]
    typical=pd.Series([finite_mean(row) for row in sample[["High","Low","Close"]].itertuples(index=False,name=None)],index=sample.index)
    volume=sample["Volume"].astype(float).clip(lower=0)
    value=weighted_price_mean(typical,volume)
    deviation=price_std(typical)
    return {
        "anchor_time":str(sample.index[0]),"value":value,
        "price_side":"ABOVE" if current>=value else "BELOW",
        "distance_atr":round((current-value)/atr,2),
        "upper_band_1sd":value+deviation,
        "lower_band_1sd":value-deviation,
        "bars":len(sample),
        "volume_note":"Broker tick-volume weighted; not centralized futures volume.",
    }


def _volume_profile(df,current,bins=24):
    """Approximate a tick-volume-at-price profile from closed bars."""
    sample=df.tail(200)
    low=float(sample["Low"].min());high=float(sample["High"].max())
    if isinstance(bins,bool) or not isinstance(bins,int) or bins<=0:raise ValueError("Profile bins must be a positive integer")
    span=high-low
    if span==0:
        return {"point_of_control":low,"value_area_low":low,"value_area_high":high,
                "price_location":"ABOVE_VALUE" if current>high else "BELOW_VALUE" if current<low else "INSIDE_VALUE",
                "distance_to_poc":current-low,"coverage_pct":70,
                "volume_note":"Approximate closed-bar broker tick-volume profile."}
    weights=[0.0]*bins
    typical=pd.Series([finite_mean(row) for row in sample[["High","Low","Close"]].itertuples(index=False,name=None)],index=sample.index)
    volumes=sample["Volume"].astype(float)
    scale=float(volumes.max())
    for price,volume in zip(typical,volumes):
        index=min(bins-1,max(0,int((float(price)-low)/span*bins)))
        weights[index]+=max(0,float(volume))/scale if scale>0 else 0.0
    total=sum(weights)
    poc_index=max(range(bins),key=lambda i:weights[i])
    # Build a contiguous value area around the POC. Selecting the globally
    # largest bins can produce disconnected islands, while reporting the
    # entire span between them as value area.
    selected=[poc_index];running=weights[poc_index]
    left=poc_index-1;right=poc_index+1
    while total>0 and running<total*.70 and (left>=0 or right<bins):
        left_weight=weights[left] if left>=0 else -1.0
        right_weight=weights[right] if right<bins else -1.0
        if right_weight>left_weight:
            selected.append(right);running+=weights[right];right+=1
        else:
            selected.append(left);running+=weights[left];left-=1
    value_low=low+span*(min(selected)/bins)
    value_high=low+span*((max(selected)+1)/bins)
    poc=low+span*((poc_index+.5)/bins)
    return {
        "point_of_control":poc,
        "value_area_low":value_low,
        "value_area_high":value_high,
        "price_location":"ABOVE_VALUE" if current>value_high else
                         "BELOW_VALUE" if current<value_low else "INSIDE_VALUE",
        "distance_to_poc":current-poc,
        "coverage_pct":70,
        "volume_note":"Approximate closed-bar broker tick-volume profile.",
    }


def _fib_reaction(df,fib,atr):
    recent=df.tail(8)
    low=float(recent["Low"].min());high=float(recent["High"].max())
    close=float(recent["Close"].iloc[-1])
    zone_low=float(fib["ote_low"]);zone_high=float(fib["ote_high"])
    touched=high>=zone_low and low<=zone_high
    direction=fib["impulse_direction"]
    if not touched:
        state="NOT_TESTED"
    elif direction=="UP" and close>zone_high:
        state="BULLISH_REJECTION"
    elif direction=="DOWN" and close<zone_low:
        state="BEARISH_REJECTION"
    elif zone_low<=close<=zone_high:
        state="ACCEPTING_IN_OTE"
    else:
        state="FAILED_REACTION"
    return {
        "state":state,"touched_recently":touched,
        "close":round(close,2),
        "displacement_from_zone_atr":round(
            (close-(zone_high if direction=="UP" else zone_low))/atr,2
        ),
        "confirmation_required":state not in ("BULLISH_REJECTION","BEARISH_REJECTION"),
    }


def analyze_timeframe(df, timeframe):
    df=owned_candles(df,timeframe,TF_WEIGHT,volume=True)
    if df is None or len(df)<55:
        return None
    current=float(df["Close"].iloc[-1]); atr=_atr(df)
    fib=_fib_map(df,current,atr); fvgs=_fvg_map(df,current,atr)
    ensemble=_fib_ensemble(df,fib,current,atr)
    anchored_vwap=_anchored_vwap(df,fib,current,atr)
    volume_profile=_volume_profile(df,current)
    fib_reaction=_fib_reaction(df,fib,atr)
    time_windows=_fib_time_windows(df,fib)
    liquidity=_liquidity_pools(df,current,atr)
    displacement=_displacement_events(df,atr)
    open_fvgs=[row for row in fvgs if row["status"]!="FILLED"]
    inverted=[row for row in fvgs if row["inverted"]]
    overlaps=[]
    for row in open_fvgs:
        low=max(row["low"],fib["ote_low"]); high=min(row["high"],fib["ote_high"])
        if low<=high:
            overlaps.append({
                "timeframe":timeframe,"direction":row["type"],
                "low":round(low,2),"high":round(high,2),
                "fvg_formed_time":row["formed_time"],
                "fvg_quality_score":row["quality_score"],
                "fvg_freshness":row["freshness"],
                "score":round(min(100,55+row["quality_score"]*0.35+
                                  TF_WEIGHT.get(timeframe,1)*1.5),1),
                "description":"FVG overlaps the 61.8%–78.6% Fibonacci OTE zone",
            })
    bprs=_balanced_price_ranges(fvgs,timeframe)
    stacks=_stacked_fvgs(fvgs,timeframe)
    voids=_liquidity_voids(fvgs,timeframe)
    nested=_nested_fvgs(fvgs,timeframe)
    nearest=min(
        (row for row in fvgs if row["status"]!="FILLED" or row["inverted"]),
        key=lambda row:row["distance_from_price"],default=None,
    )
    setup_score=0.0
    if fib["in_ote"]:setup_score+=35
    if fib["in_golden_pocket"]:setup_score+=15
    if nearest:
        setup_score+=max(0,30-nearest["distance_from_price"]/atr*10)
        setup_score+=nearest["quality_score"]*0.2
    if overlaps:setup_score+=20
    if abs(anchored_vwap["distance_atr"])<=0.35:setup_score+=8
    if fib_reaction["state"] in ("BULLISH_REJECTION","BEARISH_REJECTION"):
        setup_score+=10
    prior_high=float(df["High"].iloc[-21:-1].max())
    prior_low=float(df["Low"].iloc[-21:-1].min())
    structure=("BOS_UP" if current>prior_high else
               "BOS_DOWN" if current<prior_low else "RANGE")
    delivery="BALANCED"
    execution=None
    if nearest:
        direction=(nearest["inversion_direction"] if nearest["inverted"]
                   else nearest["type"])
        delivery=("INVERSE_"+direction if nearest["inverted"]
                  else direction+"_IMBALANCE")
        side="BUY" if direction=="BULLISH" else "SELL"
        last=df.iloc[-1]
        trigger=(float(last["High"])+0.08*atr if side=="BUY"
                 else float(last["Low"])-0.08*atr)
        invalidation=(nearest["low"]-0.2*atr if side=="BUY"
                      else nearest["high"]+0.2*atr)
        risk=max(abs(trigger-invalidation),0.5*atr)
        swing_target=(fib["swing_high"] if side=="BUY" else fib["swing_low"])
        target1=(swing_target if (side=="BUY" and swing_target>trigger) or
                 (side=="SELL" and swing_target<trigger)
                 else trigger+(2*risk if side=="BUY" else -2*risk))
        extension=fib["extensions"]["1.272"]
        target2=(extension if (side=="BUY" and extension>target1) or
                 (side=="SELL" and extension<target1)
                 else trigger+(3*risk if side=="BUY" else -3*risk))
        valid_prices=all(math.isfinite(x) and x>0 for x in (trigger,invalidation,target1,target2))
        valid_geometry=(invalidation<trigger<target1<=target2 if side=="BUY"
                        else target2<=target1<trigger<invalidation)
        execution={
            "direction":side,"status":"CONDITIONAL_RESEARCH_PLAN",
            "trigger":trigger,"invalidation":invalidation,
            "target1":target1,"target2":target2,
            "preferred_entry_models":nearest["entry_models"],
            "requirements":[
                "closed-candle trigger",
                "higher-timeframe alignment",
                "normal signal, news, spread, risk, and portfolio gates",
            ],
        }
        if not valid_prices or not valid_geometry:execution=None
    nearest_buy=next((row for row in liquidity if row["side"]=="BUY_SIDE"),None)
    nearest_sell=next((row for row in liquidity if row["side"]=="SELL_SIDE"),None)
    draw_on_liquidity=(
        nearest_buy if fib["impulse_direction"]=="UP" else nearest_sell
    )
    latest_displacement=displacement[0] if displacement else None
    delivery_chain={
        "impulse_direction":fib["impulse_direction"],
        "price_location":fib["price_location"],
        "retracement_zone":"OTE" if fib["in_ote"] else
                          "GOLDEN_POCKET" if fib["in_golden_pocket"] else "OUTSIDE",
        "latest_displacement":latest_displacement,
        "nearest_draw_on_liquidity":draw_on_liquidity,
        "active_fvg":nearest,
        "sequence_state":(
            "LIQUIDITY_SWEEP_AND_DISPLACEMENT"
            if latest_displacement and any(x["state"]=="SWEPT_RECLAIMED" for x in liquidity)
            else "DISPLACEMENT_CONFIRMED" if latest_displacement
            else "AWAITING_DISPLACEMENT"
        ),
        "conflicts":[
            text for condition,text in (
                (latest_displacement and latest_displacement["direction"]!=
                 ("BULLISH" if fib["impulse_direction"]=="UP" else "BEARISH"),
                 "Latest displacement opposes the selected Fibonacci leg"),
                (nearest and nearest["inverted"],
                 "Nearest imbalance has inverted polarity"),
            ) if condition
        ],
    }
    result = {
        "timeframe":timeframe,"current_price":current,"atr":atr,
        "fibonacci":fib,"fair_value_gaps":fvgs,
        "fibonacci_ensemble":ensemble,
        "anchored_vwap":anchored_vwap,
        "volume_profile":volume_profile,
        "fib_reaction":fib_reaction,
        "fibonacci_time_windows":time_windows,
        "open_fvg_count":len(open_fvgs),"inverted_fvg_count":len(inverted),
        "nearest_actionable_fvg":nearest,
        "balanced_price_ranges":bprs,
        "stacked_fvgs":stacks,"liquidity_voids":voids,
        "nested_fvgs":nested,
        "liquidity_pools":liquidity,
        "displacement_events":displacement,
        "delivery_chain":delivery_chain,
        "levels":_level_map(df,current,atr),
        "confluence_zones":overlaps,
        "setup_quality_score":round(min(100,setup_score),1),
        "market_structure_confirmation":structure,
        "delivery_state":delivery,
        "conditional_execution_plan":execution,
    }
    try:json.dumps(result,allow_nan=False)
    except (ValueError,TypeError,OverflowError) as exc:raise ValueError("Fibonacci result exceeds finite JSON arithmetic") from exc
    return result


def _mtf_confluence(timeframes):
    zones=[]
    for timeframe,row in timeframes.items():
        fib=row["fibonacci"]
        zones.append({
            "timeframe":timeframe,"kind":"OTE","direction":"BULLISH" if fib["impulse_direction"]=="UP" else "BEARISH",
            "low":fib["ote_low"],"high":fib["ote_high"],
            "weight":TF_WEIGHT.get(timeframe,1),"quality":65,
        })
        for fvg in row["fair_value_gaps"]:
            if fvg["status"]=="FILLED" and not fvg["inverted"]:continue
            zones.append({
                "timeframe":timeframe,
                "kind":"IFVG" if fvg["inverted"] else "FVG",
                "direction":fvg["inversion_direction"] or fvg["type"],
                "low":fvg["low"],"high":fvg["high"],
                "weight":TF_WEIGHT.get(timeframe,1),
                "quality":fvg["quality_score"],
            })
    overlaps=[]
    for index,left in enumerate(zones):
        for right in zones[index+1:]:
            if left["timeframe"]==right["timeframe"]:continue
            low=max(left["low"],right["low"]);high=min(left["high"],right["high"])
            if low>high:continue
            same=left["direction"]==right["direction"]
            score=min(100,35+(left["weight"]+right["weight"])*2+
                      (left["quality"]+right["quality"])*0.2+(15 if same else 0))
            overlaps.append({
                "low":round(low,2),"high":round(high,2),
                "midpoint":midpoint(low,high),
                "timeframes":[left["timeframe"],right["timeframe"]],
                "components":[left["kind"],right["kind"]],
                "direction":left["direction"] if same else "MIXED",
                "score":round(score,1),
                "conflict":not same,
            })
    overlaps.sort(key=lambda row:(row["conflict"],-row["score"]))
    return overlaps[:20]


def build_fib_fvg_analysis(df_map):
    timeframes={}; confluence=[];bprs=[]
    if df_map is None:df_map={}
    if not isinstance(df_map,Mapping):raise ValueError("Fibonacci input batch must be a mapping")
    for timeframe,df in dict(df_map).items():
        row=analyze_timeframe(df,timeframe)
        if row:
            timeframes[timeframe]=row
            confluence.extend(row["confluence_zones"])
            bprs.extend(row["balanced_price_ranges"])
    confluence.sort(key=lambda row:-row.get("score",0))
    mtf=_mtf_confluence(timeframes)
    summary={
        "timeframes_analyzed":len(timeframes),
        "open_fvgs":sum(row["open_fvg_count"] for row in timeframes.values()),
        "inverted_fvgs":sum(row["inverted_fvg_count"] for row in timeframes.values()),
        "fib_fvg_overlaps":len(confluence),
        "mtf_overlaps":len(mtf),
        "balanced_price_ranges":len(bprs),
        "stacked_fvgs":sum(len(row["stacked_fvgs"]) for row in timeframes.values()),
        "liquidity_voids":sum(len(row["liquidity_voids"]) for row in timeframes.values()),
        "fib_level_clusters":sum(
            len(row["fibonacci_ensemble"]["clusters"]) for row in timeframes.values()
        ),
        "nested_fvgs":sum(len(row["nested_fvgs"]) for row in timeframes.values()),
        "resting_liquidity_pools":sum(
            sum(1 for pool in row["liquidity_pools"] if pool["state"]=="RESTING")
            for row in timeframes.values()
        ),
        "recent_displacements":sum(
            sum(1 for event in row["displacement_events"] if event["age_bars"]<=12)
            for row in timeframes.values()
        ),
        "anchored_vwap_confluence":sum(
            abs(row["anchored_vwap"]["distance_atr"])<=0.35
            for row in timeframes.values()
        ),
        "confirmed_fib_reactions":sum(
            row["fib_reaction"]["state"] in (
                "BULLISH_REJECTION","BEARISH_REJECTION"
            ) for row in timeframes.values()
        ),
        "highest_quality_timeframe":max(
            timeframes,key=lambda tf:timeframes[tf]["setup_quality_score"],
            default=None,
        ),
    }
    return FibFVGPacket(
        datetime.now(timezone.utc).isoformat(),timeframes,confluence,
        mtf,bprs,summary,
        "Fibonacci and FVG zones are deterministic research levels, not guaranteed reversal points.",
    )


def save_fib_fvg(packet,path="data/latest_fib_fvg.json"):
    try:
        atomic_write_json(path, packet.to_dict())
    except OSError as exc:
        warn_rate_limited("save_fib_fvg", f"Fib/FVG persistence degraded: {exc}")