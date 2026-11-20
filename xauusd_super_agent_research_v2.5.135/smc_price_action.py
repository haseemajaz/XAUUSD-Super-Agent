"""Closed-candle Smart Money Concepts and price-action research map.

The module describes confirmed structure and developing zones.  It never
authorizes execution and intentionally avoids unconfirmed swing points.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import math

import pandas as pd

from candle_logic import candle_features
from research_inputs import owned_candles
from collections.abc import Mapping
from research_statistics import finite_mean
from research_geometry import midpoint, range_position
from app_paths import atomic_write_json
from operational_log import warn_rate_limited


TF_WEIGHT = {"M1":1,"M5":2,"M15":3,"M30":4,"H1":5,"H4":7,"D1":9,"W1":11}


@dataclass(frozen=True)
class SMCPriceActionPacket:
    generated_utc: str
    timeframes: dict
    mtf_structure: dict
    summary: dict
    note: str

    def to_dict(self):
        return asdict(self)


def _atr(df):
    close=df["Close"].astype(float)
    high=df["High"].astype(float)
    low=df["Low"].astype(float)
    tr=pd.concat([high-low,(high-close.shift()).abs(),
                  (low-close.shift()).abs()],axis=1).max(axis=1)
    value=float(tr.rolling(14).mean().iloc[-1])
    if not math.isfinite(value):raise ValueError("ATR exceeds finite arithmetic")
    if value>0:return value
    fallback=float(close.iloc[-1])*0.001
    if not math.isfinite(fallback) or fallback<=0:raise ValueError("ATR fallback is not representable")
    return fallback


def _confirmed_swings(df,order=3,limit=24):
    recent=df.tail(240)
    highs=recent["High"].astype(float);lows=recent["Low"].astype(float)
    rows=[]
    for i in range(order,len(recent)-order):
        if highs.iloc[i]>=highs.iloc[i-order:i+order+1].max():
            rows.append({
                "kind":"HIGH","price":float(highs.iloc[i]),
                "time":str(recent.index[i]),
                "confirmed_time":str(recent.index[i+order]),"position":i,
            })
        if lows.iloc[i]<=lows.iloc[i-order:i+order+1].min():
            rows.append({
                "kind":"LOW","price":float(lows.iloc[i]),
                "time":str(recent.index[i]),
                "confirmed_time":str(recent.index[i+order]),"position":i,
            })
    rows.sort(key=lambda row:row["position"])
    # Collapse consecutive same-kind pivots to the more extreme one.
    collapsed=[]
    for row in rows:
        if collapsed and collapsed[-1]["kind"]==row["kind"]:
            more_extreme=(row["price"]>=collapsed[-1]["price"]
                          if row["kind"]=="HIGH"
                          else row["price"]<=collapsed[-1]["price"])
            if more_extreme:collapsed[-1]=row
        else:collapsed.append(row)
    return collapsed[-limit:]


def _structure_state(swings):
    highs=[row for row in swings if row["kind"]=="HIGH"]
    lows=[row for row in swings if row["kind"]=="LOW"]
    if len(highs)<2 or len(lows)<2:
        return {"trend":"INSUFFICIENT","high_sequence":"UNKNOWN",
                "low_sequence":"UNKNOWN","last_swing_high":highs[-1] if highs else None,
                "last_swing_low":lows[-1] if lows else None}
    high_sequence="HH" if highs[-1]["price"]>highs[-2]["price"] else "LH" if highs[-1]["price"]<highs[-2]["price"] else "EH"
    low_sequence="HL" if lows[-1]["price"]>lows[-2]["price"] else "LL" if lows[-1]["price"]<lows[-2]["price"] else "EL"
    trend=("BULLISH" if high_sequence=="HH" and low_sequence=="HL" else
           "BEARISH" if high_sequence=="LH" and low_sequence=="LL" else
           "TRANSITION")
    return {
        "trend":trend,"high_sequence":high_sequence,"low_sequence":low_sequence,
        "last_swing_high":highs[-1],"previous_swing_high":highs[-2],
        "last_swing_low":lows[-1],"previous_swing_low":lows[-2],
    }


def _structure_events(df,swings):
    recent=df.tail(240)
    closes=recent["Close"].astype(float)
    events=[]
    for swing in swings:
        try:
            confirmed_pos=recent.index.get_loc(pd.Timestamp(swing["confirmed_time"]))
        except (KeyError,TypeError):
            continue
        future=closes.iloc[confirmed_pos+1:]
        if swing["kind"]=="HIGH":
            crossed=future[future>float(swing["price"])]
            direction="BULLISH"
        else:
            crossed=future[future<float(swing["price"])]
            direction="BEARISH"
        if crossed.empty:continue
        break_time=crossed.index[0]
        events.append({
            "direction":direction,
            "broken_level":swing["price"],"swing_time":swing["time"],
            "break_time":str(break_time),
            "close_price":float(closes.loc[break_time]),
            "age_bars":len(recent)-1-recent.index.get_loc(break_time),
        })
    # One event per break candle/direction/level, newest first.
    unique={}
    for row in events:
        unique[(row["direction"],row["broken_level"],row["break_time"])]=row
    chronological = sorted(unique.values(), key=lambda row: (
        pd.Timestamp(row["break_time"]), row["direction"], row["broken_level"],
        pd.Timestamp(row["swing_time"])))
    prior_bias = "NEUTRAL"
    # All levels broken by the same close use the bias BEFORE that close.
    # This avoids a fabricated within-candle order from pivot/list ordering.
    from itertools import groupby
    for _, group in groupby(chronological, key=lambda row: row["break_time"]):
        group = list(group)
        directions = {row["direction"] for row in group}
        for row in group:
            row["type"] = "CHOCH" if prior_bias not in ("NEUTRAL", row["direction"]) else "BOS"
        prior_bias = next(iter(directions)) if len(directions) == 1 else "NEUTRAL"
    return list(reversed(chronological))[:12]


def _order_blocks(df,events,atr):
    recent=df.tail(240)
    rows=[]
    for event in events:
        try:break_pos=recent.index.get_loc(pd.Timestamp(event["break_time"]))
        except (KeyError,TypeError):continue
        direction=event["direction"]
        start=max(0,break_pos-10)
        candidates=[]
        for i in range(start,break_pos):
            row=recent.iloc[i]
            opposite=(float(row["Close"])<float(row["Open"])
                      if direction=="BULLISH"
                      else float(row["Close"])>float(row["Open"]))
            if opposite:candidates.append(i)
        if not candidates:continue
        pos=candidates[-1];candle=recent.iloc[pos]
        body_low=min(float(candle["Open"]),float(candle["Close"]))
        body_high=max(float(candle["Open"]),float(candle["Close"]))
        wick_low=float(candle["Low"]);wick_high=float(candle["High"])
        future=recent.iloc[break_pos+1:]
        touched=future[(future["High"].astype(float)>=body_low)&
                       (future["Low"].astype(float)<=body_high)]
        if direction=="BULLISH":
            invalidated=bool(len(future) and (future["Close"].astype(float)<wick_low).any())
        else:
            invalidated=bool(len(future) and (future["Close"].astype(float)>wick_high).any())
        breaker=False;breaker_direction=None
        if invalidated:
            breaker=True
            breaker_direction="BEARISH" if direction=="BULLISH" else "BULLISH"
        age=len(recent)-1-pos
        impulse=abs(float(recent["Close"].iloc[break_pos])-float(candle["Close"]))/atr
        quality=max(0,min(100,48+min(30,impulse*10)+
                          (12 if event["type"]=="CHOCH" else 6)-
                          min(25,age*0.35)-min(15,len(touched)*3)))
        rows.append({
            "type":"BREAKER_BLOCK" if breaker else "ORDER_BLOCK",
            "direction":breaker_direction or direction,
            "origin_direction":direction,
            "formed_time":str(recent.index[pos]),
            "event_type":event["type"],"event_time":event["break_time"],
            "body_low":body_low,"body_high":body_high,
            "wick_low":wick_low,"wick_high":wick_high,
            "midpoint":midpoint(body_low,body_high),
            "touch_count":len(touched),"mitigated":bool(len(touched)),
            "invalidated":invalidated,"age_bars":age,
            "quality_score":round(quality,1),
        })
    rows.sort(key=lambda row:(row["invalidated"] and row["type"]!="BREAKER_BLOCK",
                              -row["quality_score"],row["age_bars"]))
    return rows[:16]


def _price_action(df,atr):
    row=df.iloc[-1];prev=df.iloc[-2]
    f=candle_features(row);p=candle_features(prev)
    recent_ranges=(df["High"].astype(float)-df["Low"].astype(float)).tail(20)
    current_range=float(recent_ranges.iloc[-1])
    median_range=float(recent_ranges.median())
    close_location=range_position(f["close"],f["low"],f["high"])
    inside=f["high"]<p["high"] and f["low"]>p["low"]
    outside=f["high"]>p["high"] and f["low"]<p["low"]
    bull_engulf=p["bearish"] and f["bullish"] and f["open"]<=p["close"] and f["close"]>=p["open"]
    bear_engulf=p["bullish"] and f["bearish"] and f["open"]>=p["close"] and f["close"]<=p["open"]
    nr7=current_range<=float(recent_ranges.tail(7).min())
    compression_count=0
    for i in range(len(df)-1,max(0,len(df)-7),-1):
        current=df.iloc[i];prior=df.iloc[i-1]
        if float(current["High"])<float(prior["High"]) and float(current["Low"])>float(prior["Low"]):
            compression_count+=1
        else:break
    rejection=("LOWER_WICK_REJECTION" if f["lower_pct"]>=0.55 else
               "UPPER_WICK_REJECTION" if f["upper_pct"]>=0.55 else "NONE")
    regime=("EXPANSION" if current_range>=median_range*1.45 and f["body_pct"]>=0.60 else
            "COMPRESSION" if nr7 or inside or compression_count else "NORMAL")
    direction=("BULLISH" if (bull_engulf or rejection=="LOWER_WICK_REJECTION") else
               "BEARISH" if (bear_engulf or rejection=="UPPER_WICK_REJECTION") else
               "NEUTRAL")
    return {
        "regime":regime,"direction":direction,
        "body_pct":round(f["body_pct"]*100,1),
        "body_atr":round(f["body"]/atr,2),
        "range_atr":round(f["range"]/atr,2),
        "close_location_pct":round(close_location*100,1),
        "inside_bar":inside,"outside_bar":outside,"nr7":nr7,
        "inside_bar_run":compression_count,
        "bullish_engulfing":bull_engulf,"bearish_engulfing":bear_engulf,
        "rejection":rejection,
        "trigger_high":f["high"],"trigger_low":f["low"],
    }


def _inducement_levels(swings,structure,current):
    if not swings:return []
    external_high=(structure.get("last_swing_high") or {}).get("price")
    external_low=(structure.get("last_swing_low") or {}).get("price")
    rows=[]
    for swing in swings[-8:]:
        if swing["kind"]=="LOW" and external_high and swing["price"]<current<external_high:
            rows.append({"direction":"BULLISH","price":swing["price"],
                         "kind":"INTERNAL_SELL_SIDE","time":swing["time"]})
        elif swing["kind"]=="HIGH" and external_low and external_low<current<swing["price"]:
            rows.append({"direction":"BEARISH","price":swing["price"],
                         "kind":"INTERNAL_BUY_SIDE","time":swing["time"]})
    rows.sort(key=lambda row:abs(current-row["price"]))
    return rows[:6]


def _equal_levels(swings,df,atr,current):
    """Cluster confirmed swing highs/lows into explicit liquidity shelves."""
    tolerance=max(0.15*atr,current*0.00005)
    output=[]
    for kind,side in (("HIGH","BUY_SIDE"),("LOW","SELL_SIDE")):
        points=[row for row in swings if row["kind"]==kind]
        clusters=[]
        for row in sorted(points,key=lambda item:item["price"]):
            if clusters and abs(row["price"]-clusters[-1]["center"])<=tolerance:
                clusters[-1]["rows"].append(row)
                clusters[-1]["center"]=finite_mean(x["price"] for x in clusters[-1]["rows"])
            else:
                clusters.append({"center":row["price"],"rows":[row]})
        for cluster in clusters:
            if len(cluster["rows"])<2:continue
            level=float(cluster["center"])
            # A shelf stays swept after the raid candle; inspecting only the
            # latest candle incorrectly changed it back to RESTING one bar
            # later. Start after the newest pivot has been confirmed so the
            # pivot itself cannot count as its own sweep.
            chronological = sorted(cluster["rows"], key=lambda row: pd.Timestamp(row["time"]))
            last_confirmed=max(pd.Timestamp(row["confirmed_time"]) for row in cluster["rows"])
            future=df.loc[df.index>last_confirmed]
            if kind=="HIGH":
                sweep_mask=future["High"].astype(float)>level+0.05*atr
                reclaim_mask=sweep_mask & (future["Close"].astype(float)<level)
            else:
                sweep_mask=future["Low"].astype(float)<level-0.05*atr
                reclaim_mask=sweep_mask & (future["Close"].astype(float)>level)
            swept=bool(sweep_mask.any())
            reclaimed=bool(reclaim_mask.any())
            sweep_time=str(future.index[sweep_mask][0]) if swept else None
            output.append({
                "side":side,"price":level,
                "touches":len(cluster["rows"]),
                "first_time":chronological[0]["time"],
                "last_time":chronological[-1]["time"],
                "sweep_time":sweep_time,
                "distance_atr":abs(current-level)/atr,
                "state":"SWEPT_RECLAIMED" if reclaimed else "SWEPT" if swept else "RESTING",
            })
    return sorted(output,key=lambda row:(row["state"]!="RESTING",row["distance_atr"]))[:12]


def _dealing_range(structure,current):
    high=(structure.get("last_swing_high") or {}).get("price")
    low=(structure.get("last_swing_low") or {}).get("price")
    if high is None or low is None or high<=low:return {}
    span=high-low;position=(current-low)/span
    location=("PREMIUM" if position>0.55 else "DISCOUNT" if position<0.45
              else "EQUILIBRIUM")
    return {
        "low":low,"high":high,
        "equilibrium":midpoint(low,high),
        "position_pct":round(position*100,1),
        "location":location,
        "discount_zone":[low,low+span*0.45],
        "premium_zone":[low+span*0.55,high],
    }


def _liquidity_raids(df,atr):
    raids=[]
    start=max(20,len(df)-14)
    for i in range(start,len(df)):
        prior=df.iloc[i-20:i]
        row=df.iloc[i]
        high=float(prior["High"].max());low=float(prior["Low"].min())
        if float(row["High"])>high+0.05*atr and float(row["Close"])<high:
            raids.append({
                "side":"BUY_SIDE","direction":"BEARISH","level":high,
                "extreme":float(row["High"]),"time":str(df.index[i]),
                "reclaimed":True,"range_atr":round(
                    (float(row["High"])-float(row["Low"]))/atr,2
                ),
            })
        if float(row["Low"])<low-0.05*atr and float(row["Close"])>low:
            raids.append({
                "side":"SELL_SIDE","direction":"BULLISH","level":low,
                "extreme":float(row["Low"]),"time":str(df.index[i]),
                "reclaimed":True,"range_atr":round(
                    (float(row["High"])-float(row["Low"]))/atr,2
                ),
            })
    return list(reversed(raids[-6:]))


def _session_levels(df,current):
    try:
        index=pd.DatetimeIndex(df.index)
    except Exception:
        return {}
    if not len(index):return {}
    if index.tz is None or index.hasnans or index.has_duplicates or not index.is_monotonic_increasing:
        raise ValueError("SMC session index must be aware, unique and chronological")
    index=index.tz_convert("UTC")
    latest=index[-1]
    rows={}
    for name,start,end in (("ASIA",0,7),("LONDON",7,12),("NEW_YORK",12,21)):
        mask=(index.date==latest.date()) & (index.hour>=start) & (index.hour<end)
        sample=df.loc[mask]
        if sample.empty:continue
        high=float(sample["High"].max());low=float(sample["Low"].min())
        rows[name]={
            "high":high,"low":low,
            "midpoint":midpoint(high,low),
            "price_location":"ABOVE" if current>high else "BELOW" if current<low else "INSIDE",
        }
    return rows


def analyze_timeframe(df,timeframe):
    df=owned_candles(df,timeframe,TF_WEIGHT)
    if df is None or len(df)<60:return None
    current=float(df["Close"].iloc[-1]);atr=_atr(df)
    swings=_confirmed_swings(df)
    structure=_structure_state(swings)
    events=_structure_events(df,swings)
    blocks=_order_blocks(df,events,atr)
    price_action=_price_action(df,atr)
    for block in blocks:
        distance=(0 if block["body_low"]<=current<=block["body_high"]
                  else min(abs(current-block["body_low"]),
                           abs(current-block["body_high"])))
        block["distance_from_price"]=distance
        block["distance_atr"]=distance/atr
        block["in_zone"]=block["body_low"]<=current<=block["body_high"]
    nearest=min((b for b in blocks if not b["invalidated"] or b["type"]=="BREAKER_BLOCK"),
                key=lambda b:b["distance_from_price"],default=None)
    latest_event=events[0] if events else None
    equal_levels=_equal_levels(swings,df,atr,current)
    dealing_range=_dealing_range(structure,current)
    liquidity_raids=_liquidity_raids(df,atr)
    session_levels=_session_levels(df,current)
    confluence=40
    if structure["trend"] in ("BULLISH","BEARISH"):confluence+=12
    if latest_event and latest_event["age_bars"]<=20:confluence+=15
    if nearest and nearest["distance_atr"]<=1:confluence+=15
    if price_action["direction"]==structure["trend"]:confluence+=12
    if price_action["regime"]=="EXPANSION":confluence+=6
    if liquidity_raids and liquidity_raids[0]["direction"]==structure["trend"]:
        confluence+=8
    if any(level["distance_atr"]<=0.75 for level in equal_levels):confluence+=5
    result = {
        "timeframe":timeframe,"current_price":current,"atr":atr,
        "confirmed_swings":swings,"structure":structure,
        "structure_events":events,"latest_structure_event":latest_event,
        "order_blocks":blocks,"nearest_actionable_block":nearest,
        "inducement_levels":_inducement_levels(swings,structure,current),
        "equal_highs_lows":equal_levels,
        "dealing_range":dealing_range,
        "liquidity_raids":liquidity_raids,
        "session_levels":session_levels,
        "price_action":price_action,
        "confluence_score":round(min(100,confluence),1),
    }
    try:json.dumps(result,allow_nan=False)
    except (ValueError,TypeError,OverflowError) as exc:raise ValueError("SMC result exceeds finite JSON arithmetic") from exc
    return result


def _mtf_structure(timeframes):
    votes={"BULLISH":0,"BEARISH":0,"TRANSITION":0,"INSUFFICIENT":0}
    rows=[]
    for tf,row in timeframes.items():
        trend=row["structure"]["trend"];weight=TF_WEIGHT.get(tf,1)
        votes[trend]=votes.get(trend,0)+weight
        rows.append({"timeframe":tf,"trend":trend,"weight":weight,
                     "event":(row["latest_structure_event"] or {}).get("type"),
                     "event_direction":(row["latest_structure_event"] or {}).get("direction"),
                     "price_action":row["price_action"]["direction"]})
    bullish=votes["BULLISH"];bearish=votes["BEARISH"]
    bias=("BULLISH" if bullish>bearish*1.25 else
          "BEARISH" if bearish>bullish*1.25 else "MIXED")
    total=max(1,bullish+bearish+votes["TRANSITION"])
    return {"bias":bias,"bullish_weight":bullish,"bearish_weight":bearish,
            "alignment_pct":round(max(bullish,bearish)/total*100,1),
            "timeframes":rows}


def build_smc_price_action(df_map):
    timeframes={}
    if df_map is None:df_map={}
    if not isinstance(df_map,Mapping):raise ValueError("SMC input batch must be a mapping")
    for timeframe,df in dict(df_map).items():
        row=analyze_timeframe(df,timeframe)
        if row:timeframes[timeframe]=row
    mtf=_mtf_structure(timeframes)
    summary={
        "timeframes_analyzed":len(timeframes),
        "bullish_structures":sum(r["structure"]["trend"]=="BULLISH" for r in timeframes.values()),
        "bearish_structures":sum(r["structure"]["trend"]=="BEARISH" for r in timeframes.values()),
        "recent_bos":sum(bool(r["latest_structure_event"]) and
                         r["latest_structure_event"]["type"]=="BOS" and
                         r["latest_structure_event"]["age_bars"]<=20
                         for r in timeframes.values()),
        "recent_choch":sum(bool(r["latest_structure_event"]) and
                           r["latest_structure_event"]["type"]=="CHOCH" and
                           r["latest_structure_event"]["age_bars"]<=20
                           for r in timeframes.values()),
        "active_order_blocks":sum(sum(not b["invalidated"] for b in r["order_blocks"])
                                  for r in timeframes.values()),
        "breaker_blocks":sum(sum(b["type"]=="BREAKER_BLOCK" for b in r["order_blocks"])
                             for r in timeframes.values()),
        "compression_timeframes":sum(r["price_action"]["regime"]=="COMPRESSION"
                                     for r in timeframes.values()),
        "equal_level_shelves":sum(len(r["equal_highs_lows"])
                                  for r in timeframes.values()),
        "recent_liquidity_raids":sum(len(r["liquidity_raids"])
                                     for r in timeframes.values()),
        "premium_timeframes":sum(r["dealing_range"].get("location")=="PREMIUM"
                                 for r in timeframes.values()),
        "discount_timeframes":sum(r["dealing_range"].get("location")=="DISCOUNT"
                                  for r in timeframes.values()),
    }
    return SMCPriceActionPacket(
        datetime.now(timezone.utc).isoformat(),timeframes,mtf,summary,
        "SMC and price-action labels are confirmed closed-candle research context, not trade approvals.",
    )


def save_smc_price_action(packet,path="data/latest_smc_price_action.json"):
    try:
        atomic_write_json(path, packet.to_dict())
    except OSError as exc:
        warn_rate_limited("save_smc", f"SMC persistence degraded: {exc}")