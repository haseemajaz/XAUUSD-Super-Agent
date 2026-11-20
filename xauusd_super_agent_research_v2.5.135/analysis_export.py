"""Create a portable, AI-readable XAUUSD analysis text package."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import uuid
import json
import math
import os
import pandas as pd

from candle_logic import candle_features
from app_paths import atomic_write_json, atomic_write_text
from build_info import provenance
from runtime_identity import validate_identity_digest


AI_PROMPT = """AI ANALYSIS PROMPT
You are reviewing XAUUSD research data produced from CLOSED candles only.
Use only the values in this file. Do not invent missing prices, indicators,
news, volume, order flow, probabilities, or market events.

Tasks:
1. Summarize the M1, M5, M15, M30, H1, H4, D1, and W1 structure.
2. Identify agreement and conflict between minute, hourly, daily, and weekly candles.
3. Evaluate support/resistance, Fibonacci retracements, extensions and time
   windows, OTE and golden-pocket zones, multi-leg Fib clusters, FVG
   touches/reaction/decay/entry models, nested and stacked FVGs, liquidity
   pools and sweeps, displacement, liquidity voids, inverse FVGs, balanced
   ranges, multi-timeframe clusters, market structure, delivery state,
   volatility, and candles.
4. Evaluate confirmed SMC structure: HH/HL/LH/LL sequences, BOS and CHOCH,
   order blocks, breaker blocks, inducement levels, compression, expansion,
   engulfing, rejection, and close location. Do not treat an unconfirmed swing
   or a block touch as an entry.
5. Evaluate EMA 8/13/21/34/50/100/200 stacks, slopes, crosses, ribbon
   compression and pullbacks together with RSI 7/14/21 alignment, regime,
   centreline events, divergences, and failure swings. Do not use overbought or
   oversold RSI as a standalone reversal signal.
6. Review the radar candidates, but reject any candidate whose trigger is not
   confirmed or whose higher-timeframe structure conflicts.
7. If a research setup is justified, provide direction, timeframe, conditional
   trigger, invalidation, target 1, target 2, estimated holding horizon, and the
   evidence that would cancel the idea.
8. Clearly distinguish CURRENT SIGNAL, UPCOMING WATCHLIST, and NO-TRADE.
9. Prefer NO-TRADE when evidence is incomplete, stale, contradictory, or the
   reward-to-risk geometry is poor.
10. Use historical FVG research only when its minimum-sample gate is satisfied;
   never treat an insufficient sample as evidence of an edge.
11. State that the result is educational research, not financial advice and not
   a guarantee of profit.

Return a concise decision summary first, followed by detailed reasoning and a
timeframe-by-timeframe table.
"""


def _shape(row):
    feature=candle_features(row)
    labels=[]
    if feature["body_pct"]<=0.10: labels.append("DOJI")
    if feature["body_pct"]>=0.80: labels.append("MARUBOZU_STYLE")
    if feature["lower_pct"]>=0.55: labels.append("LOWER_WICK_REJECTION")
    if feature["upper_pct"]>=0.55: labels.append("UPPER_WICK_REJECTION")
    if not labels: labels.append("STANDARD_BODY")
    return {
        "direction":"BULLISH" if feature["bullish"] else "BEARISH" if feature["bearish"] else "NEUTRAL",
        "body_pct":round(feature["body_pct"]*100,2),
        "upper_wick_pct":round(feature["upper_pct"]*100,2),
        "lower_wick_pct":round(feature["lower_pct"]*100,2),
        "shape":"+".join(labels),
    }


def _validate_frame(df, timeframe):
    if not isinstance(df, pd.DataFrame) or df.empty:
        raise ValueError(f"{timeframe} export frame must be a non-empty DataFrame")
    if not isinstance(df.index, pd.DatetimeIndex) or df.index.tz is None:
        raise ValueError(f"{timeframe} export index must be timezone-aware")
    if not df.index.is_monotonic_increasing or df.index.has_duplicates:
        raise ValueError(
            f"{timeframe} export timestamps must be unique and chronological"
        )
    for _, row in df.iterrows():
        candle_features(row)
        volume = float(row.get("Volume", 0) or 0)
        if not math.isfinite(volume) or volume < 0:
            raise ValueError(
                f"{timeframe} export volume must be finite and nonnegative"
            )


def _candles(df, limit=100):
    rows=[]
    for timestamp,row in df.tail(limit).iterrows():
        item={
            "time":str(timestamp),"open":round(float(row["Open"]),8),
            "high":round(float(row["High"]),8),"low":round(float(row["Low"]),8),
            "close":round(float(row["Close"]),8),
            "volume":round(float(row.get("Volume",0)),8),
        }
        item.update(_shape(row))
        rows.append(item)
    return rows


def _signal_rows(filtered):
    rows=[]
    for timeframe,patterns in (filtered or {}).items():
        for pattern in patterns:
            if str(pattern.timeframe) != str(timeframe):
                raise ValueError("Signal timeframe does not match export group")
            if (
                not isinstance(pattern.timestamp, datetime)
                or pattern.timestamp.tzinfo is None
            ):
                raise ValueError("Signal timestamp must be timezone-aware")
            values = [
                float(pattern.confidence), float(pattern.entry),
                float(pattern.stop_loss), float(pattern.take_profit),
            ]
            if (
                not all(math.isfinite(value) for value in values)
                or not 0 <= values[0] <= 100
                or min(values[1:]) <= 0
            ):
                raise ValueError("Signal contains invalid numeric values")
            if pattern.signal == "BUY" and not (
                pattern.stop_loss < pattern.entry < pattern.take_profit
            ):
                raise ValueError("Signal contains invalid BUY geometry")
            if pattern.signal == "SELL" and not (
                pattern.take_profit < pattern.entry < pattern.stop_loss
            ):
                raise ValueError("Signal contains invalid SELL geometry")
            levels = [
                float(x) for x in getattr(pattern, "key_levels", [])
            ]
            if not all(math.isfinite(value) for value in levels):
                raise ValueError("Signal key levels must be finite")
            rows.append({
                "timeframe":timeframe,"name":pattern.name,"signal":pattern.signal,
                "confidence":round(float(pattern.confidence),1),
                "entry":round(float(pattern.entry),8),
                "stop_loss":round(float(pattern.stop_loss),8),
                "take_profit":round(float(pattern.take_profit),8),
                "rr":pattern.rr,"notes":pattern.notes,
                "key_levels":[round(x,8) for x in levels],
                "closed_candle_time":pattern.timestamp.isoformat(),
            })
    return rows


def build_export_snapshot(*,symbol,df_map,filtered,intelligence,radar,
                          candle_matrix,fib_fvg,public_snapshot=None,
                          fib_fvg_tracker=None,fib_fvg_research=None,
                          smc_price_action=None,ma_rsi=None,
                          source_metadata=None):
    if not isinstance(symbol, str) or not symbol.strip():
        raise ValueError("Export symbol must be a non-empty string")
    if source_metadata is not None and not isinstance(source_metadata, dict):
        raise ValueError("source_metadata must be a dictionary")
    frames = {}
    cutoffs = {}
    for tf, df in (df_map or {}).items():
        if df is None:
            continue
        _validate_frame(df, tf)
        frames[tf] = _candles(df, 100)
        cutoffs[str(tf)] = pd.Timestamp(df.index[-1]).tz_convert("UTC").isoformat()
    daily=frames.get("D1") or []
    configuration={
        "symbol":symbol.strip(),
        "closed_candles_only":True,
        "timeframes":list(frames),
        "candles_per_timeframe":100,
    }
    source = {
        str(key): value for key, value in (source_metadata or {}).items()
        if key in {"provider", "broker", "server", "terminal_build", "symbol"}
        and value is not None
    }
    identity = (source_metadata or {}).get("account_identity_sha256")
    if identity is not None:
        source["account_identity_sha256"] = validate_identity_digest(identity)
    return {
        "schema_version":"1.2.0-xau","generated_utc":datetime.now(timezone.utc).isoformat(),
        "symbol":symbol.strip(),"closed_candles_only":True,
        "data_cutoffs_utc":cutoffs,
        "oldest_data_cutoff_utc":min(cutoffs.values()) if cutoffs else None,
        "latest_data_cutoff_utc":max(cutoffs.values()) if cutoffs else None,
        "source":source,
        "provenance":provenance(configuration, source=source),
        "timeframes":list(frames),"last_closed_daily_candle":daily[-1] if daily else None,
        "candles":frames,"signals":_signal_rows(filtered),
        "intelligence":intelligence.to_dict() if hasattr(intelligence,"to_dict") else intelligence,
        "radar":radar.to_dict() if hasattr(radar,"to_dict") else radar,
        "candle_matrix":candle_matrix.to_dict() if hasattr(candle_matrix,"to_dict") else candle_matrix,
        "fib_fvg":fib_fvg.to_dict() if hasattr(fib_fvg,"to_dict") else fib_fvg,
        "fib_fvg_tracker":fib_fvg_tracker or {},
        "fib_fvg_research":fib_fvg_research or {},
        "smc_price_action":(
            smc_price_action.to_dict()
            if hasattr(smc_price_action,"to_dict") else (smc_price_action or {})
        ),
        "ma_rsi":ma_rsi.to_dict() if hasattr(ma_rsi,"to_dict") else (ma_rsi or {}),
        "public_data":public_snapshot or {},
    }


def save_export_snapshot(snapshot,path="data/latest_ai_export_source.json"):
    atomic_write_json(path, snapshot)


def render_text(snapshot):
    lines=[
        "XAUUSD SUPER AGENT — COMPLETE AI ANALYSIS EXPORT",
        "="*88,
        f"Generated UTC: {snapshot.get('generated_utc')}",
        f"Symbol: {snapshot.get('symbol')} | Closed candles only: {snapshot.get('closed_candles_only')}",
        f"Source: {json.dumps(snapshot.get('source') or {}, ensure_ascii=False)}",
        f"Per-timeframe data cutoffs UTC: {json.dumps(snapshot.get('data_cutoffs_utc') or {}, ensure_ascii=False)}",
        f"Publication context: {json.dumps(snapshot.get('publication') or {'source':'HISTORICAL_FILE_SOURCE_NOT_LIVE_VERIFIED'}, ensure_ascii=False)}",
        "Research/shadow mode only. This file does not authorize automatic or live orders.",
        "",AI_PROMPT,"","="*88,"EXECUTIVE ANALYSIS PACKETS","="*88,
    ]
    for name in ("intelligence","candle_matrix","radar","fib_fvg",
                 "fib_fvg_tracker","fib_fvg_research","smc_price_action",
                 "ma_rsi","signals","public_data"):
        lines.extend(["",name.upper(),"-"*88,json.dumps(snapshot.get(name),indent=2,ensure_ascii=False)])
    lines.extend(["","LAST CLOSED D1 CANDLE","-"*88,
                  json.dumps(snapshot.get("last_closed_daily_candle"),indent=2)])
    order=("M1","M5","M15","M30","H1","H4","D1","W1")
    for timeframe in order:
        rows=(snapshot.get("candles") or {}).get(timeframe)
        if not rows: continue
        lines.extend(["",f"{timeframe} — {len(rows)} MOST RECENT CLOSED CANDLES",
                      "-"*88,
                      "time | open | high | low | close | volume | direction | body% | upper_wick% | lower_wick% | shape"])
        for row in rows:
            lines.append(
                f"{row['time']} | {row['open']} | {row['high']} | {row['low']} | "
                f"{row['close']} | {row['volume']} | {row['direction']} | "
                f"{row['body_pct']} | {row['upper_wick_pct']} | "
                f"{row['lower_wick_pct']} | {row['shape']}"
            )
    lines.extend(["","END OF EXPORT","Do not treat AI output as a guaranteed trade or financial advice."])
    return "\n".join(lines)+"\n"


def desktop_directory():
    home=Path.home()
    candidates=[]
    user_profile=os.environ.get("USERPROFILE")
    one_drive=os.environ.get("OneDrive")
    if user_profile: candidates.append(Path(user_profile)/"Desktop")
    if one_drive: candidates.append(Path(one_drive)/"Desktop")
    candidates.append(home/"Desktop")
    for candidate in candidates:
        if candidate.exists() and candidate.is_dir():
            return candidate
    candidates[0].mkdir(parents=True,exist_ok=True)
    return candidates[0]


def _unique_source_object(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError('Duplicate AI snapshot JSON key')
        result[key]=value
    return result


def export_latest_to_desktop(source_path="data/latest_ai_export_source.json",
                             output_directory=None, *, snapshot=None):
    """Export a supplied completed-cycle snapshot or an explicitly historical file.

    The web endpoint passes memory, never a possibly partial prior-cycle file.
    Standalone file usage remains available but is not live-verified.
    """
    if snapshot is None:
        source=Path(source_path)
        if not source.exists():
            raise FileNotFoundError("No export snapshot yet. Start the scanner and wait for a complete cycle.")
        try:
            snapshot=json.loads(source.read_text(encoding='utf-8'),object_pairs_hook=_unique_source_object)
        except RecursionError as exc:
            raise ValueError('AI snapshot JSON nesting exceeds supported depth') from exc
        # File-based publication is historical even if the file claims otherwise.
        if isinstance(snapshot,dict):
            snapshot={**snapshot,'publication':{'source':'HISTORICAL_FILE_SOURCE_NOT_LIVE_VERIFIED'}}
    if not isinstance(snapshot,dict):
        raise ValueError('AI snapshot must be a mapping')
    try:
        json.dumps(snapshot,allow_nan=False)  # Reject permissive NaN/Infinity source values.
        text=render_text(snapshot)
    except RecursionError as exc:
        raise ValueError('AI snapshot nesting exceeds supported depth') from exc
    destination=Path(output_directory) if output_directory else desktop_directory()
    destination.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path=destination/f'XAUUSD_AI_Complete_Analysis_{stamp}_{uuid.uuid4().hex}.txt'
    return atomic_write_text(path,text)
