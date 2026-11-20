"""Pre-confirmation XAUUSD setup radar.

Radar candidates are watch-list hypotheses, never trade approvals. They become
normal signals only after the existing filters, candle gate, risk, and portfolio
controls pass.
"""
from __future__ import annotations
from indicator_math import ema_series

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import math

import pandas as pd
from app_paths import atomic_write_json
from candle_matrix import analyze_timeframe
from operational_log import warn_rate_limited


WINDOWS = {
    "M1": "next 1–10 minutes", "M5": "next 5–45 minutes",
    "M15": "next 15–120 minutes", "M30": "next 30 minutes–4 hours",
    "H1": "next 1–8 hours", "H4": "next 4–24 hours",
    "D1": "next 1–5 days", "W1": "next 1–6 weeks",
}


@dataclass(frozen=True)
class RadarPacket:
    generated_utc: str
    market_bias: str
    candle_coverage_pct: float
    total_candidates: int
    candidates: list[dict]
    opportunity_clusters: list[dict]
    timeframe_heatmap: dict
    note: str

    def to_dict(self):
        return asdict(self)


def _clamp(value, low, high):
    return max(low, min(high, value))


def _positive_number(value, name):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(parsed) or parsed <= 0:
        raise ValueError(f"{name} must be finite and positive")
    return parsed


def _finite_number(value, name):
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"{name} must be finite")
    return parsed


def _validate_finite_tree(value, name):
    if isinstance(value, dict):
        for key, item in value.items():
            _validate_finite_tree(item, f"{name}.{key}")
    elif isinstance(value, (list, tuple)):
        for index, item in enumerate(value):
            _validate_finite_tree(item, f"{name}[{index}]")
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


def _packet(value, name):
    packet = value.to_dict() if hasattr(value, "to_dict") else (value or {})
    if not isinstance(packet, dict):
        raise ValueError(f"{name} packet must be a dictionary")
    _validate_finite_tree(packet, name)
    timeframes = packet.get("timeframes", {})
    if not isinstance(timeframes, dict):
        raise ValueError(f"{name}.timeframes must be a dictionary")
    if any(not isinstance(row, dict) for row in timeframes.values()):
        raise ValueError(f"{name} timeframe rows must be dictionaries")
    return packet


def _direction(value, name, positive, negative):
    if value == positive:
        return "BUY"
    if value == negative:
        return "SELL"
    raise ValueError(f"{name} must be {positive} or {negative}")


def _atr(df):
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    tr = pd.concat([high-low, (high-close.shift()).abs(), (low-close.shift()).abs()], axis=1).max(axis=1)
    return float(tr.rolling(14).mean().iloc[-1])


def _candidate(tf, setup, side, readiness, trigger, stop, target, price,
               matrix_row, reasons, blockers):
    side = str(side).upper()
    if side not in {"BUY", "SELL"}:
        raise ValueError("candidate side must be BUY or SELL")
    trigger = _positive_number(trigger, "trigger")
    stop = _positive_number(stop, "stop")
    target = _positive_number(target, "target")
    price = _positive_number(price, "price")
    readiness = float(readiness)
    if not math.isfinite(readiness) or not 0 <= readiness <= 100:
        raise ValueError("readiness must be finite and between 0 and 100")
    candidate_blockers = list(blockers or [])
    valid_stop = stop < trigger if side == "BUY" else stop > trigger
    valid_target = target > trigger if side == "BUY" else target < trigger
    if not valid_stop:
        candidate_blockers.append("Invalid stop geometry for candidate direction")
    if not valid_target:
        candidate_blockers.append(
            "Structural target is not beyond the activation trigger"
        )
    risk = abs(trigger-stop)
    target2 = trigger + (risk*3 if side == "BUY" else -risk*3)
    stage = "ARMED" if readiness >= 82 else "FORMING" if readiness >= 68 else "WATCH"
    raw = f"{tf}:{setup}:{side}:{trigger!r}"
    return {
        "id": hashlib.sha1(raw.encode()).hexdigest()[:12],
        "timeframe": tf, "setup": setup, "direction": side, "stage": stage,
        "readiness": round(readiness, 1),
        "market_price": price, "trigger": trigger,
        "invalidation": stop, "target1": target,
        "target2": target2,
        "estimated_window": WINDOWS.get(tf, "next session"),
        "candle_bias": (matrix_row or {}).get("bias", "UNKNOWN"),
        "candle_score": (matrix_row or {}).get("score"),
        "reasons": list(reasons or [])[:5],
        "blockers": candidate_blockers[:4],
        "status": "WATCHLIST_ONLY",
    }


def _enrich_candidate(row,df):
    price=float(row["market_price"])
    atr=max(_atr(df),price*1e-6)
    trigger=float(row["trigger"]);stop=float(row["invalidation"])
    target1=float(row["target1"]);target2=float(row["target2"])
    trigger_distance=abs(trigger-price)
    trigger_atr=trigger_distance/atr
    risk=max(abs(trigger-stop),price*1e-9)
    reward1=max(0.0, target1-trigger) if row["direction"]=="BUY" else max(0.0, trigger-target1)
    reward2=max(0.0, target2-trigger) if row["direction"]=="BUY" else max(0.0, trigger-target2)
    rr1=reward1/risk
    rr2=reward2/risk
    blockers=list(row.get("blockers") or [])
    if blockers:
        workflow="BLOCKED"
    elif trigger_atr<=0.12:
        workflow="AWAITING_CLOSED_CANDLE"
    elif trigger_atr<=0.45:
        workflow="APPROACHING_TRIGGER"
    else:
        workflow="MONITORING"
    confluence=_clamp(float(row["readiness"])-len(blockers)*9+
                      min(8,abs(float(row.get("candle_score") or 0))/12),0,100)
    grade=("A" if confluence>=84 and not blockers and rr1>=1.5 else
           "B" if confluence>=72 and len(blockers)<=1 and rr1>=1.25 else
           "C" if confluence>=58 else "D")
    row.update({
        "workflow_stage":workflow,
        "grade":grade,
        "confluence_score":round(confluence,1),
        "distance_to_trigger":round(trigger_distance,2),
        "distance_to_trigger_atr":round(trigger_atr,2),
        "risk_reward_target1":round(rr1,2),
        "risk_reward_target2":round(rr2,2),
        "activation_checklist":[
            {"label":"Price reached trigger zone",
             "state":"READY" if trigger_atr<=0.12 else "WAIT"},
            {"label":"Closed candle confirmed",
             "state":"WAIT"},
            {"label":"Candle matrix aligned",
             "state":"READY" if row.get("candle_bias") in (
                 "NEUTRAL","BULLISH" if row["direction"]=="BUY" else "BEARISH"
             ) else "BLOCKED"},
            {"label":"Safety gates clear",
             "state":"BLOCKED" if blockers else "PENDING_RUNTIME"},
        ],
        "next_action":(
            "Resolve blockers; do not act" if blockers else
            "Wait for completed-candle confirmation" if trigger_atr<=0.45 else
            "Monitor; price is not yet near activation"
        ),
    })
    return row


def _opportunity_clusters(rows):
    groups={}
    for row in rows:
        key=(row["direction"],row["setup"].split(" ")[0])
        groups.setdefault(key,[]).append(row)
    output=[]
    for (direction,family),items in groups.items():
        timeframes=sorted({x["timeframe"] for x in items},
                          key=lambda x:list(WINDOWS).index(x) if x in WINDOWS else 99)
        if len(timeframes)<2:continue
        best=max(items,key=lambda x:x["confluence_score"])
        output.append({
            "direction":direction,"family":family,
            "timeframes":timeframes,
            "candidate_ids":[x["id"] for x in items],
            "best_candidate_id":best["id"],
            "score":round(min(100,
                sum(x["confluence_score"] for x in items)/len(items)+
                min(10,(len(timeframes)-1)*3)),1),
            "state":"BLOCKED" if all(x["blockers"] for x in items)
                    else "DEVELOPING",
            "summary":f"{direction} {family.title()} evidence across {'/'.join(timeframes)}",
        })
    output.sort(key=lambda row:-row["score"])
    return output[:8]


def _heatmap(rows,candle_matrix):
    result={}
    for tf in candle_matrix.required_timeframes:
        candidates=[row for row in rows if row["timeframe"]==tf]
        best=max(candidates,key=lambda row:row["confluence_score"],default=None)
        frame=candle_matrix.frames.get(tf,{})
        result[tf]={
            "bias":frame.get("bias","UNAVAILABLE"),
            "candle_score":frame.get("score"),
            "candidate_count":len(candidates),
            "best_direction":best["direction"] if best else None,
            "best_grade":best["grade"] if best else None,
            "best_score":best["confluence_score"] if best else None,
            "state":best["workflow_stage"] if best else "NO_SETUP",
        }
    return result


def scan_trade_radar(df_map, candle_matrix, intelligence=None, fib_fvg=None,
                     smc_price_action=None, ma_rsi=None, max_candidates=16):
    if isinstance(max_candidates, bool) or not isinstance(max_candidates, int):
        raise ValueError("max_candidates must be a positive integer")
    if max_candidates <= 0:
        raise ValueError("max_candidates must be a positive integer")
    output = []
    for tf, df in (df_map or {}).items():
        if df is None or len(df) < 60:
            continue
        analyze_timeframe(df, tf)
        close = df["Close"].astype(float)
        high = df["High"].astype(float)
        low = df["Low"].astype(float)
        price = float(close.iloc[-1])
        atr = max(_atr(df), price*1e-6)
        ema20 = float(ema_series(close,20).iloc[-1])
        ema50 = float(ema_series(close,50).iloc[-1])
        prior_high = float(high.iloc[-21:-1].max())
        prior_low = float(low.iloc[-21:-1].min())
        matrix_row = candle_matrix.frames.get(tf, {})
        candle_score = float(matrix_row.get("score", 0) or 0)
        candle_bias = matrix_row.get("bias", "NEUTRAL")
        base_blockers = []
        if candle_matrix.coverage_pct < 70:
            base_blockers.append("Incomplete all-timeframe candle coverage")
        if intelligence and getattr(intelligence, "risk_state", "") == "HIGH":
            base_blockers.append("Intelligence risk state is HIGH")

        # Trend pullback toward the 20 EMA.
        distance = abs(price-ema20)/atr
        if ema20 > ema50 and distance <= 0.8:
            readiness = 64 + max(0, 18-distance*18) + max(0, candle_score)/10
            blockers = list(base_blockers)
            if candle_bias == "BEARISH":
                blockers.append(f"{tf} candle structure is bearish")
            output.append(_candidate(
                tf, "EMA20 TREND PULLBACK", "BUY", _clamp(readiness, 0, 96),
                float(high.iloc[-1])+0.08*atr, min(float(low.iloc[-1]), ema50)-0.12*atr,
                prior_high, price, matrix_row,
                ["EMA20 is above EMA50", f"Price is {distance:.2f} ATR from EMA20",
                 "Trigger requires a closed-candle recovery above the current high"], blockers,
            ))
        elif ema20 < ema50 and distance <= 0.8:
            readiness = 64 + max(0, 18-distance*18) + max(0, -candle_score)/10
            blockers = list(base_blockers)
            if candle_bias == "BULLISH":
                blockers.append(f"{tf} candle structure is bullish")
            output.append(_candidate(
                tf, "EMA20 TREND PULLBACK", "SELL", _clamp(readiness, 0, 96),
                float(low.iloc[-1])-0.08*atr, max(float(high.iloc[-1]), ema50)+0.12*atr,
                prior_low, price, matrix_row,
                ["EMA20 is below EMA50", f"Price is {distance:.2f} ATR from EMA20",
                 "Trigger requires a closed-candle loss of the current low"], blockers,
            ))

        # Approaching a 20-bar breakout/breakdown.
        up_distance = max(0.0, prior_high-price)/atr
        down_distance = max(0.0, price-prior_low)/atr
        if up_distance <= 0.65:
            readiness = 67 + (0.65-up_distance)*25 + max(0, candle_score)/12
            local_blockers = list(base_blockers)
            if candle_matrix.consensus_score < -20:
                local_blockers.append("Higher-timeframe candle consensus is bearish")
            output.append(_candidate(
                tf, "20-BAR BREAKOUT WATCH", "BUY", _clamp(readiness, 0, 97),
                prior_high+0.08*atr, min(float(low.iloc[-3:].min()), ema20)-0.1*atr,
                prior_high+2*atr, price, matrix_row,
                [f"Price is {up_distance:.2f} ATR below the 20-bar high",
                 "Wait for closed-candle acceptance above the level",
                 "Volume expansion should confirm the break"], local_blockers,
            ))
        if down_distance <= 0.65:
            readiness = 67 + (0.65-down_distance)*25 + max(0, -candle_score)/12
            local_blockers = list(base_blockers)
            if candle_matrix.consensus_score > 20:
                local_blockers.append("Higher-timeframe candle consensus is bullish")
            output.append(_candidate(
                tf, "20-BAR BREAKDOWN WATCH", "SELL", _clamp(readiness, 0, 97),
                prior_low-0.08*atr, max(float(high.iloc[-3:].max()), ema20)+0.1*atr,
                prior_low-2*atr, price, matrix_row,
                [f"Price is {down_distance:.2f} ATR above the 20-bar low",
                 "Wait for closed-candle acceptance below the level",
                 "Volume expansion should confirm the break"], local_blockers,
            ))

        # Compression: only publish the side favored by the candle matrix.
        mid = close.rolling(20).mean()
        width = (4*close.rolling(20).std()/mid).dropna()
        history = width.iloc[-160:]
        if len(history) >= 40:
            percentile = float((history <= width.iloc[-1]).mean()*100)
            if percentile <= 25:
                side = "BUY" if candle_score > 8 else "SELL" if candle_score < -8 else None
                if side:
                    trigger = prior_high+0.1*atr if side == "BUY" else prior_low-0.1*atr
                    stop = ema20-0.8*atr if side == "BUY" else ema20+0.8*atr
                    target = trigger+2.2*abs(trigger-stop) if side == "BUY" else trigger-2.2*abs(trigger-stop)
                    output.append(_candidate(
                        tf, "VOLATILITY SQUEEZE RADAR", side,
                        _clamp(70+(25-percentile)*0.5+abs(candle_score)/12, 0, 96),
                        trigger, stop, target, price, matrix_row,
                        [f"20-bar volatility is in the {percentile:.0f}th percentile",
                         f"Candle matrix favors {side.lower()} expansion",
                         "No entry until a closed candle breaks and accepts"],
                        list(base_blockers),
                    ))

    fib_packet = _packet(fib_fvg, "fib_fvg")
    for tf,row in (fib_packet.get("timeframes") or {}).items():
        df=(df_map or {}).get(tf)
        if df is None or len(df)<3:
            continue
        current=_positive_number(row.get("current_price"), f"fib_fvg.{tf}.current_price")
        atr=_positive_number(row.get("atr"), f"fib_fvg.{tf}.atr")
        fib=row.get("fibonacci") or {}
        if not isinstance(fib, dict):
            raise ValueError(f"fib_fvg.{tf}.fibonacci must be a dictionary")
        direction = (
            _direction(
                fib.get("impulse_direction"),
                f"fib_fvg.{tf}.fibonacci.impulse_direction",
                "UP", "DOWN",
            )
            if fib else None
        )
        distance = _finite_number(
            fib.get("distance_to_ote", math.inf),
            f"fib_fvg.{tf}.fibonacci.distance_to_ote",
        )
        matrix_row=candle_matrix.frames.get(tf,{})
        anchored=row.get("anchored_vwap") or {}
        reaction=row.get("fib_reaction") or {}
        reaction_state=reaction.get("state")
        reaction_side=(
            "BUY" if reaction_state=="BULLISH_REJECTION"
            else "SELL" if reaction_state=="BEARISH_REJECTION" else None
        )
        if (reaction_side and
                abs(float(anchored.get("distance_atr") or 99))<=0.55):
            trigger=(float(df["High"].iloc[-1])+0.06*atr
                     if reaction_side=="BUY"
                     else float(df["Low"].iloc[-1])-0.06*atr)
            stop=(min(float(row["fibonacci"]["ote_low"]),
                      float(anchored["value"]))-0.22*atr
                  if reaction_side=="BUY"
                  else max(float(row["fibonacci"]["ote_high"]),
                           float(anchored["value"]))+0.22*atr)
            target=trigger+(2.6*abs(trigger-stop)
                            if reaction_side=="BUY"
                            else -2.6*abs(trigger-stop))
            output.append(_candidate(
                tf,"ANCHORED VWAP + OTE REACTION",reaction_side,
                _clamp(76+row.get("setup_quality_score",0)*.15,0,96),
                trigger,stop,target,current,matrix_row,
                [f"{reaction_state.replace('_',' ').title()}",
                 f"Swing-anchored VWAP {anchored.get('value'):,.2f}",
                 f"Price/VWAP distance {anchored.get('distance_atr')} ATR",
                 "Wait for the completed-candle trigger to hold"],
                [],
            ))
        if direction and distance<=1.2*atr:
            trigger=(float(df["High"].iloc[-1])+0.08*atr if direction=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(float(fib["ote_low"])-0.2*atr if direction=="BUY"
                  else float(fib["ote_high"])+0.2*atr)
            target=(float(fib["swing_high"]) if direction=="BUY"
                    else float(fib["swing_low"]))
            output.append(_candidate(
                tf,"FIBONACCI OTE RETRACEMENT",direction,
                _clamp(72+(1.2-distance/atr)*12,0,96),
                trigger,stop,target,current,matrix_row,
                [f"Price is {distance/atr:.2f} ATR from the 61.8%–78.6% OTE zone",
                 f"Last 100-candle impulse is {fib.get('impulse_direction')}",
                 "Closed-candle confirmation is still required"],
                [] if matrix_row.get("bias") in (direction=="BUY" and "BULLISH" or "BEARISH","NEUTRAL")
                else [f"{tf} candle matrix currently opposes the Fib direction"],
            ))
        for zone in row.get("confluence_zones") or []:
            zone_distance=(
                0 if zone["low"]<=current<=zone["high"]
                else min(abs(current-zone["low"]),abs(current-zone["high"]))
            )
            if zone_distance>1.5*atr:
                continue
            side=_direction(
                zone.get("direction"), "confluence zone direction",
                "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(float(zone["low"])-0.25*atr if side=="BUY"
                  else float(zone["high"])+0.25*atr)
            target=trigger+(2.5*abs(trigger-stop) if side=="BUY" else -2.5*abs(trigger-stop))
            output.append(_candidate(
                tf,"FIB + FVG CONFLUENCE",side,
                _clamp(78+(1.5-zone_distance/atr)*10,0,98),
                trigger,stop,target,current,matrix_row,
                ["Open fair-value gap overlaps the Fibonacci OTE zone",
                 f"Confluence zone {zone['low']:,.2f}–{zone['high']:,.2f}",
                 "Wait for rejection and a closed-candle trigger"],
                [],
            ))
        nearest=row.get("nearest_actionable_fvg")
        if nearest and nearest.get("inverted") and nearest["distance_from_price"]<=1.2*atr:
            side=_direction(
                nearest.get("inversion_direction"),
                "inverse FVG direction", "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(nearest["low"]-0.2*atr if side=="BUY"
                  else nearest["high"]+0.2*atr)
            target=trigger+(2.4*abs(trigger-stop) if side=="BUY"
                            else -2.4*abs(trigger-stop))
            output.append(_candidate(
                tf,"INVERSE FVG RECLAIM",side,
                _clamp(68+nearest["quality_score"]*0.25,0,95),
                trigger,stop,target,current,matrix_row,
                [f"Original {nearest['type'].lower()} FVG was closed through",
                 f"Inverse zone {nearest['low']:,.2f}–{nearest['high']:,.2f}",
                 "Wait for a closed-candle reclaim/rejection of the inverse gap"],
                [] if nearest["freshness"]!="OLD" else ["Inverse FVG is old"],
            ))
        for stack in row.get("stacked_fvgs") or []:
            distance=(0 if stack["low"]<=current<=stack["high"]
                      else min(abs(current-stack["low"]),abs(current-stack["high"])))
            if distance>1.5*atr:continue
            side=_direction(
                stack.get("direction"), "stacked FVG direction",
                "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(stack["low"]-0.25*atr if side=="BUY"
                  else stack["high"]+0.25*atr)
            target=trigger+(2.7*abs(trigger-stop) if side=="BUY"
                            else -2.7*abs(trigger-stop))
            output.append(_candidate(
                tf,"STACKED FVG CONTINUATION",side,
                _clamp(stack["score"],0,97),trigger,stop,target,current,matrix_row,
                [f"{stack['gap_count']} active same-direction FVGs overlap",
                 f"Stack {stack['low']:,.2f}–{stack['high']:,.2f}",
                 "Wait for rejection and renewed displacement"],
                [],
            ))
        for cluster in (row.get("fibonacci_ensemble") or {}).get("clusters") or []:
            if cluster["distance_from_price"]>1.0*atr:continue
            side=_direction(
                cluster.get("side"), "Fibonacci cluster side",
                "SUPPORT", "RESISTANCE",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(cluster["price"]-0.6*atr if side=="BUY"
                  else cluster["price"]+0.6*atr)
            target=trigger+(2.3*abs(trigger-stop) if side=="BUY"
                            else -2.3*abs(trigger-stop))
            output.append(_candidate(
                tf,"FIBONACCI LEVEL CLUSTER RETEST",side,
                _clamp(65+cluster["strength"]*7,0,94),
                trigger,stop,target,current,matrix_row,
                [f"{cluster['strength']} Fib levels cluster near {cluster['price']:,.2f}",
                 f"Sources: {', '.join(cluster['sources'])}",
                 "Cluster requires candle rejection; level alone is not an entry"],
                [],
            ))
        # A completed liquidity sweep followed by displacement and an active
        # imbalance creates a delivery-chain watchlist, never an instant entry.
        chain=row.get("delivery_chain") or {}
        latest_displacement=chain.get("latest_displacement") or {}
        pools=row.get("liquidity_pools") or []
        reclaimed=[pool for pool in pools if pool.get("state")=="SWEPT_RECLAIMED"]
        if reclaimed and latest_displacement:
            direction=_direction(
                latest_displacement.get("direction"),
                "displacement direction", "BULLISH", "BEARISH",
            )
            matching_gap=next((
                gap for gap in row.get("fair_value_gaps") or []
                if gap.get("status")!="FILLED" and not gap.get("inverted") and
                gap.get("type")==latest_displacement.get("direction")
            ),None)
            if matching_gap:
                trigger=(float(df["High"].iloc[-1])+0.08*atr if direction=="BUY"
                         else float(df["Low"].iloc[-1])-0.08*atr)
                stop=(matching_gap["low"]-0.25*atr if direction=="BUY"
                      else matching_gap["high"]+0.25*atr)
                target_pool=next((
                    pool for pool in pools
                    if pool["side"]==("BUY_SIDE" if direction=="BUY" else "SELL_SIDE")
                    and pool["state"]=="RESTING"
                ),None)
                target=(target_pool["price"] if target_pool else
                        trigger+(2.6*abs(trigger-stop) if direction=="BUY"
                                 else -2.6*abs(trigger-stop)))
                output.append(_candidate(
                    tf,"LIQUIDITY SWEEP + DISPLACEMENT",direction,
                    _clamp(76+latest_displacement.get("quality_score",0)*0.12+
                           matching_gap.get("quality_score",0)*0.1,0,98),
                    trigger,stop,target,current,matrix_row,
                    [f"{len(reclaimed)} liquidity pool(s) swept and reclaimed",
                     f"{latest_displacement['direction'].title()} displacement "
                     f"{latest_displacement.get('age_bars')} bars ago",
                     f"Active FVG {matching_gap['low']:,.2f}–{matching_gap['high']:,.2f}",
                     "Wait for a completed-candle continuation trigger"],
                    list(chain.get("conflicts") or []),
                ))
        for nested in row.get("nested_fvgs") or []:
            distance=(0 if nested["outer_low"]<=current<=nested["outer_high"]
                      else min(abs(current-nested["outer_low"]),
                               abs(current-nested["outer_high"])))
            if distance>1.25*atr:continue
            side=_direction(
                nested.get("direction"), "nested FVG direction",
                "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(nested["outer_low"]-0.25*atr if side=="BUY"
                  else nested["outer_high"]+0.25*atr)
            target=trigger+(2.5*abs(trigger-stop) if side=="BUY"
                            else -2.5*abs(trigger-stop))
            output.append(_candidate(
                tf,"NESTED FVG REACTION",side,
                _clamp(nested["score"],0,97),trigger,stop,target,current,matrix_row,
                [f"Nested gap {nested['inner_low']:,.2f}–{nested['inner_high']:,.2f}",
                 f"Outer imbalance {nested['outer_low']:,.2f}–{nested['outer_high']:,.2f}",
                 "Nested zones require rejection plus closed-candle displacement"],
                [],
            ))
        active_windows=[
            window for window in (row.get("fibonacci_time_windows") or {}).get("windows",[])
            if window.get("state")=="ACTIVE_WINDOW"
        ]
        if active_windows and float(fib.get("distance_to_ote") or 0)<=1.0*atr:
            side=_direction(
                fib.get("impulse_direction"),
                "Fibonacci time-window impulse direction", "UP", "DOWN",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(float(fib["ote_low"])-0.25*atr if side=="BUY"
                  else float(fib["ote_high"])+0.25*atr)
            target=(float(fib["swing_high"]) if side=="BUY" else float(fib["swing_low"]))
            output.append(_candidate(
                tf,"FIBONACCI PRICE + TIME WINDOW",side,
                _clamp(74+len(active_windows)*6,0,94),
                trigger,stop,target,current,matrix_row,
                [f"Price is near OTE during Fib time ratio "
                 f"{'/'.join(str(x['ratio']) for x in active_windows)}",
                 "Time symmetry is context, not a standalone signal",
                 "Activation still requires completed-candle confirmation"],
                [],
            ))

    smc_packet = _packet(smc_price_action, "smc_price_action")
    for tf,row in (smc_packet.get("timeframes") or {}).items():
        df=(df_map or {}).get(tf)
        if df is None or len(df)<3:continue
        current=_positive_number(row.get("current_price"), f"smc.{tf}.current_price")
        atr=_positive_number(row.get("atr"), f"smc.{tf}.atr")
        matrix_row=candle_matrix.frames.get(tf,{})
        event=row.get("latest_structure_event") or {}
        block=row.get("nearest_actionable_block")
        if block and block.get("distance_atr",99)<=1.15:
            side=_direction(
                block.get("direction"), "actionable block direction",
                "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(float(block["wick_low"])-0.15*atr if side=="BUY"
                  else float(block["wick_high"])+0.15*atr)
            structure=row.get("structure") or {}
            target_ref=((structure.get("last_swing_high") or {}).get("price")
                        if side=="BUY" else
                        (structure.get("last_swing_low") or {}).get("price"))
            target=(float(target_ref) if target_ref and (
                    (side=="BUY" and float(target_ref)>trigger) or
                    (side=="SELL" and float(target_ref)<trigger))
                    else trigger+(2.6*abs(trigger-stop) if side=="BUY"
                                  else -2.6*abs(trigger-stop)))
            family=("BREAKER BLOCK RETEST" if block["type"]=="BREAKER_BLOCK"
                    else f"{event.get('type','STRUCTURE')} ORDER BLOCK RETEST")
            blockers=[]
            if row["price_action"]["direction"] not in ("NEUTRAL",block["direction"]):
                blockers.append("Latest price-action candle opposes the block")
            output.append(_candidate(
                tf,family,side,
                _clamp(66+block["quality_score"]*0.22+
                       max(0,1.15-block["distance_atr"])*10+
                       (7 if event.get("type")=="CHOCH" else 0),0,98),
                trigger,stop,target,current,matrix_row,
                [f"{block['type'].replace('_',' ').title()} "
                 f"{block['body_low']:,.2f}–{block['body_high']:,.2f}",
                 f"{event.get('type','Structure')} {event.get('direction','')} "
                 f"at {event.get('broken_level','—')}",
                 f"Block is {block['distance_atr']:.2f} ATR from price",
                 "Wait for rejection and a completed-candle trigger"],
                blockers,
            ))
        pa=row.get("price_action") or {}
        structure=(row.get("structure") or {}).get("trend")
        if pa.get("regime")=="COMPRESSION" and (
                pa.get("inside_bar") or pa.get("nr7") or pa.get("inside_bar_run")):
            side=("BUY" if structure=="BULLISH" else
                  "SELL" if structure=="BEARISH" else None)
            if side:
                trigger=(float(pa["trigger_high"])+0.08*atr if side=="BUY"
                         else float(pa["trigger_low"])-0.08*atr)
                stop=(float(pa["trigger_low"])-0.15*atr if side=="BUY"
                      else float(pa["trigger_high"])+0.15*atr)
                target=trigger+(2.4*abs(trigger-stop) if side=="BUY"
                                else -2.4*abs(trigger-stop))
                output.append(_candidate(
                    tf,"PRICE ACTION COMPRESSION BREAK",side,
                    _clamp(70+(8 if pa.get("nr7") else 0)+
                           min(10,pa.get("inside_bar_run",0)*3),0,94),
                    trigger,stop,target,current,matrix_row,
                    [f"{'NR7' if pa.get('nr7') else 'Inside-bar'} compression",
                     f"Confirmed structure is {structure.lower()}",
                     "Require a completed close outside the mother-bar range"],
                    [],
                ))
        rejection=pa.get("rejection")
        if rejection in ("LOWER_WICK_REJECTION","UPPER_WICK_REJECTION"):
            side="BUY" if rejection=="LOWER_WICK_REJECTION" else "SELL"
            matching=(structure=="BULLISH" and side=="BUY") or (
                      structure=="BEARISH" and side=="SELL")
            if matching and pa.get("body_atr",0)>=0.15:
                trigger=(float(pa["trigger_high"])+0.06*atr if side=="BUY"
                         else float(pa["trigger_low"])-0.06*atr)
                stop=(float(pa["trigger_low"])-0.12*atr if side=="BUY"
                      else float(pa["trigger_high"])+0.12*atr)
                target=trigger+(2.2*abs(trigger-stop) if side=="BUY"
                                else -2.2*abs(trigger-stop))
                output.append(_candidate(
                    tf,"STRUCTURE-ALIGNED REJECTION",side,
                    _clamp(68+pa.get("body_atr",0)*8+
                           abs(float(matrix_row.get("score",0) or 0))/15,0,92),
                    trigger,stop,target,current,matrix_row,
                    [rejection.replace("_"," ").title(),
                     f"Confirmed swing structure is {structure.lower()}",
                     "Confirmation requires a completed break of the rejection candle"],
                    [],
                ))
        raid=(row.get("liquidity_raids") or [None])[0]
        if raid:
            side=_direction(
                raid.get("direction"), "liquidity raid direction",
                "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.06*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.06*atr)
            stop=(float(raid["extreme"])-0.12*atr if side=="BUY"
                  else float(raid["extreme"])+0.12*atr)
            target=trigger+(2.5*abs(trigger-stop) if side=="BUY"
                            else -2.5*abs(trigger-stop))
            blockers=[]
            if structure in ("BULLISH","BEARISH") and (
                (side=="BUY" and structure=="BEARISH") or
                (side=="SELL" and structure=="BULLISH")
            ):
                blockers.append("Liquidity raid opposes confirmed swing structure")
            output.append(_candidate(
                tf,"LIQUIDITY RAID RECLAIM",side,
                _clamp(74+min(12,float(raid.get("range_atr",0))*6),0,95),
                trigger,stop,target,current,matrix_row,
                [f"{raid['side'].replace('_',' ').title()} swept and reclaimed",
                 f"Raid level {raid['level']:,.2f}",
                 f"Dealing range location {(row.get('dealing_range') or {}).get('location','UNKNOWN')}",
                 "Require continuation beyond the reclaim candle"],
                blockers,
            ))

    ma_rsi_packet = _packet(ma_rsi, "ma_rsi")
    for tf,row in (ma_rsi_packet.get("timeframes") or {}).items():
        df=(df_map or {}).get(tf)
        if df is None or len(df)<3:continue
        current=_positive_number(row.get("current_price"), f"ma_rsi.{tf}.current_price")
        atr=_positive_number(row.get("atr"), f"ma_rsi.{tf}.atr")
        ma=row.get("moving_averages") or {};rsi=row.get("rsi") or {}
        adaptive=ma.get("adaptive") or {}
        matrix_row=candle_matrix.frames.get(tf,{})
        state=ma.get("state","MIXED")
        distance=abs(float(ma.get("ema_21_distance_atr") or 99))
        if state in ("BULLISH_STACK","BEARISH_STACK") and distance<=0.85:
            side="BUY" if state=="BULLISH_STACK" else "SELL"
            trigger=(float(df["High"].iloc[-1])+0.07*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.07*atr)
            ema50=float((ma.get("values") or {}).get("ema_50",current))
            stop=(min(float(df["Low"].iloc[-1]),ema50)-0.18*atr if side=="BUY"
                  else max(float(df["High"].iloc[-1]),ema50)+0.18*atr)
            target=trigger+(2.5*abs(trigger-stop) if side=="BUY"
                            else -2.5*abs(trigger-stop))
            blockers=[]
            if side=="BUY" and float(rsi.get("rsi_14",50))>=75:
                blockers.append("RSI is extended above 75")
            if side=="SELL" and float(rsi.get("rsi_14",50))<=25:
                blockers.append("RSI is extended below 25")
            if row.get("conflict"):blockers.append("Moving averages and RSI conflict")
            output.append(_candidate(
                tf,"MA RIBBON PULLBACK",side,
                _clamp(70+(0.85-distance)*15+
                       row.get("confluence_score",0)*0.15,0,97),
                trigger,stop,target,current,matrix_row,
                [f"{state.replace('_',' ').title()}",
                 f"Price is {distance:.2f} ATR from EMA21",
                 f"RSI14 {rsi.get('rsi_14')} · {rsi.get('regime')}",
                 "Wait for a completed-candle rejection from the ribbon"],
                blockers,
            ))
        if ma.get("compression") and rsi.get("alignment") in ("BULLISH","BEARISH"):
            side="BUY" if rsi["alignment"]=="BULLISH" else "SELL"
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(float(df["Low"].iloc[-3:].min())-0.15*atr if side=="BUY"
                  else float(df["High"].iloc[-3:].max())+0.15*atr)
            target=trigger+(2.6*abs(trigger-stop) if side=="BUY"
                            else -2.6*abs(trigger-stop))
            output.append(_candidate(
                tf,"MA COMPRESSION EXPANSION",side,
                _clamp(72+(0.35-float(ma.get("ribbon_width_atr",.35)))*30+
                       abs(float(rsi.get("rsi_14",50))-50)*0.35,0,95),
                trigger,stop,target,current,matrix_row,
                [f"EMA 8/13/21/34 ribbon width is "
                 f"{ma.get('ribbon_width_atr')} ATR",
                 f"RSI 7/14/21 alignment is {rsi.get('alignment').lower()}",
                 "Activation requires a completed range-expansion close"],
                [],
            ))
        if (adaptive.get("state") in ("BULLISH","BEARISH") and
                abs(float(adaptive.get("price_vwma_distance_atr") or 99))<=0.75 and
                float(adaptive.get("trend_efficiency") or 0)>=0.20):
            side="BUY" if adaptive["state"]=="BULLISH" else "SELL"
            trigger=(float(df["High"].iloc[-1])+0.06*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.06*atr)
            stop=(min(float(adaptive["hma_55"]),float(adaptive["vwma_20"]))-0.2*atr
                  if side=="BUY"
                  else max(float(adaptive["hma_55"]),float(adaptive["vwma_20"]))+0.2*atr)
            target=trigger+(2.45*abs(trigger-stop) if side=="BUY"
                            else -2.45*abs(trigger-stop))
            blockers=[]
            if rsi.get("momentum_phase")=="EXHAUSTION_RISK":
                blockers.append("RSI momentum phase shows exhaustion risk")
            output.append(_candidate(
                tf,"ADAPTIVE HMA/VWMA PULLBACK",side,
                _clamp(70+float(adaptive["trend_efficiency"])*18+
                       min(8,abs(float(adaptive.get("hma21_slope_atr") or 0))*20),
                       0,96),
                trigger,stop,target,current,matrix_row,
                [f"HMA/VWMA layer is {adaptive['state'].lower()}",
                 f"Trend efficiency {adaptive['trend_efficiency']}",
                 f"RSI phase {rsi.get('momentum_phase')}",
                 "Require a completed close away from HMA21/VWMA20"],
                blockers,
            ))
        if ma.get("squeeze_release") and rsi.get("momentum_phase") in (
                "IMPULSE_UP","IMPULSE_DOWN"):
            side="BUY" if rsi["momentum_phase"]=="IMPULSE_UP" else "SELL"
            trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.08*atr)
            stop=(float(df["Low"].iloc[-4:].min())-0.16*atr if side=="BUY"
                  else float(df["High"].iloc[-4:].max())+0.16*atr)
            target=trigger+(2.7*abs(trigger-stop) if side=="BUY"
                            else -2.7*abs(trigger-stop))
            output.append(_candidate(
                tf,"RIBBON SQUEEZE RELEASE",side,
                _clamp(78+abs(float(ma.get("ema21_slope_acceleration") or 0))*25,
                       0,97),
                trigger,stop,target,current,matrix_row,
                [f"EMA ribbon expanded from prior compression",
                 f"EMA21 slope acceleration {ma.get('ema21_slope_acceleration')}",
                 f"RSI phase {rsi.get('momentum_phase')}",
                 "Require range-expansion follow-through on a completed candle"],
                [],
            ))
        divergence=next((d for d in rsi.get("divergences") or []
                         if d.get("age_bars",99)<=15),None)
        if divergence:
            side=_direction(
                divergence.get("direction"), "RSI divergence direction",
                "BULLISH", "BEARISH",
            )
            trigger=(float(df["High"].iloc[-1])+0.06*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.06*atr)
            stop=(float(df["Low"].iloc[-5:].min())-0.16*atr if side=="BUY"
                  else float(df["High"].iloc[-5:].max())+0.16*atr)
            target=trigger+(2.3*abs(trigger-stop) if side=="BUY"
                            else -2.3*abs(trigger-stop))
            blockers=[]
            if (side=="BUY" and state=="BEARISH_STACK") or (
                    side=="SELL" and state=="BULLISH_STACK"):
                blockers.append("Divergence opposes the full EMA stack")
            output.append(_candidate(
                tf,f"RSI {divergence['type']} DIVERGENCE",side,
                _clamp(65+divergence["strength"]*0.25-
                       divergence["age_bars"]*0.8,0,93),
                trigger,stop,target,current,matrix_row,
                [f"Price {divergence['price_left']:,.2f} → "
                 f"{divergence['price_right']:,.2f}",
                 f"RSI {divergence['rsi_left']:.1f} → "
                 f"{divergence['rsi_right']:.1f}",
                 "Divergence requires price-structure confirmation"],
                blockers,
            ))
        centre=rsi.get("centreline_event")
        if centre and ((centre=="BULLISH_50_RECLAIM" and
                        float(ma.get("ema21_slope_atr_per_bar",0))>0) or
                       (centre=="BEARISH_50_LOSS" and
                        float(ma.get("ema21_slope_atr_per_bar",0))<0)):
            side="BUY" if centre=="BULLISH_50_RECLAIM" else "SELL"
            trigger=(float(df["High"].iloc[-1])+0.06*atr if side=="BUY"
                     else float(df["Low"].iloc[-1])-0.06*atr)
            stop=(float(df["Low"].iloc[-2:].min())-0.18*atr if side=="BUY"
                  else float(df["High"].iloc[-2:].max())+0.18*atr)
            target=trigger+(2.2*abs(trigger-stop) if side=="BUY"
                            else -2.2*abs(trigger-stop))
            output.append(_candidate(
                tf,"RSI 50 MOMENTUM SHIFT",side,
                _clamp(72+abs(float(rsi.get("slope_per_bar",0)))*2,0,92),
                trigger,stop,target,current,matrix_row,
                [centre.replace("_"," ").title(),
                 f"EMA21 slope confirms {side.lower()} momentum",
                 "Wait for completed-candle continuation beyond the trigger"],
                [],
            ))

    for zone in fib_packet.get("mtf_confluence_zones") or []:
        if zone.get("conflict") or zone.get("direction")=="MIXED":
            continue
        candidate_tfs=[tf for tf in zone.get("timeframes",[]) if tf in (df_map or {})]
        if not candidate_tfs:continue
        tf=max(candidate_tfs,key=lambda item:{
            "M1":1,"M5":2,"M15":3,"M30":4,"H1":5,"H4":6,"D1":7,"W1":8
        }.get(item,0))
        df=df_map[tf];current=float(df["Close"].iloc[-1])
        atr=max(float((fib_packet["timeframes"].get(tf) or {}).get("atr") or 0),
                current*1e-6)
        distance=(0 if zone["low"]<=current<=zone["high"]
                  else min(abs(current-zone["low"]),abs(current-zone["high"])))
        if distance>1.5*atr:continue
        side=_direction(
            zone.get("direction"), "multi-timeframe zone direction",
            "BULLISH", "BEARISH",
        )
        trigger=(float(df["High"].iloc[-1])+0.08*atr if side=="BUY"
                 else float(df["Low"].iloc[-1])-0.08*atr)
        stop=(zone["low"]-0.3*atr if side=="BUY" else zone["high"]+0.3*atr)
        target=trigger+(2.8*abs(trigger-stop) if side=="BUY"
                        else -2.8*abs(trigger-stop))
        output.append(_candidate(
            tf,"MULTI-TIMEFRAME FIB/FVG CLUSTER",side,
            _clamp(zone["score"],0,98),trigger,stop,target,current,
            candle_matrix.frames.get(tf,{}),
            [f"{' + '.join(zone['components'])} overlap across {'/'.join(zone['timeframes'])}",
             f"Cluster {zone['low']:,.2f}–{zone['high']:,.2f}",
             "Higher-timeframe cluster still requires a closed-candle trigger"],
            [],
        ))

    output=[_enrich_candidate(row,df_map[row["timeframe"]])
            for row in output if row["timeframe"] in (df_map or {})]
    deduplicated={}
    for row in output:
        prior=deduplicated.get(row["id"])
        if prior is None or row["confluence_score"]>prior["confluence_score"]:
            deduplicated[row["id"]]=row
    output=list(deduplicated.values())
    output.sort(key=lambda row: (
        bool(row["blockers"]), -row["confluence_score"], -row["readiness"],
        -abs(float(row.get("candle_score") or 0)),
    ))
    output = output[:max_candidates]
    clusters=_opportunity_clusters(output)
    heatmap=_heatmap(output,candle_matrix)
    return RadarPacket(
        datetime.now(timezone.utc).isoformat(), candle_matrix.consensus_bias,
        candle_matrix.coverage_pct, len(output), output, clusters, heatmap,
        "Radar items are pre-confirmation watchlist setups, not trade signals.",
    )


def save_radar(packet, path="data/latest_radar.json"):
    try:
        atomic_write_json(path, packet.to_dict())
    except OSError as exc:
        warn_rate_limited("save_radar", f"Radar persistence degraded: {exc}")