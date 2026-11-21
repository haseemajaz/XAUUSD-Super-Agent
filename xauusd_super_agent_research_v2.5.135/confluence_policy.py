"""Deterministic exclusive heuristic matching. Not independent evidence."""
import math

POLICY_VERSION = "exclusive-matching-v2"
CATEGORIES = ("strategy","trend_ema","momentum","structure","candle","sr_level",
              "volume","ote_fvg_ob","bill_williams","killzone","fibonacci","htf_bias","probability")

def _matches(cat, s):
    n=s["name"]; t=s.get("type")
    return {
      "strategy": lambda:any(x in n for x in ("Resistance-Flip","Support-Flip","Consolidation Breakout","EMA Trend Pullback","Stop-Hunt Reversal")),
      "trend_ema": lambda:any(x in n for x in ("EMA Stack","EMA Bullish","EMA Bearish","EMA 8/21","EMA Cross","Price Above EMA","Price Below EMA")),
      "momentum": lambda:any(x in n for x in ("RSI","MACD","Stoch","CCI","ADX","Parabolic")),
      "structure":lambda:any(x in n for x in ("CHoCH","BOS","Market Structure","Bullish Market","Bearish Market")),
      "candle":lambda:t=="CANDLE", "sr_level":lambda:t=="SR" or "Round Number" in n,
      "volume":lambda:any(x in n for x in ("OBV","VWAP","Volume Spike","MFI")),
      "ote_fvg_ob":lambda:any(x in n for x in ("OTE Zone","Order Block","FVG","Fair Value")),
      "bill_williams":lambda:any(x in n for x in ("Alligator EATING","AO Zero Line")),
      "killzone":lambda:t=="KILLZONE" or any(x in n for x in ("Killzone","KZ —","London KZ","NY KZ")),
      "fibonacci":lambda:t=="FIBONACCI" or any(x in n for x in ("Fib Golden","Fib 38","Fibonacci")),
      "htf_bias":lambda:t=="HTF_BIAS" or "HTF Bias" in n,
      "probability":lambda:t=="PROBABILITY" or "Win Probability" in n,
    }[cat]()

def _ratio(value):
    # Match the dashboard's full-decimal parser; reject booleans and prefixes.
    import re
    if isinstance(value,bool): return None
    if isinstance(value,(int,float)):
        try: v=float(value)
        except OverflowError:return None
    elif isinstance(value,str) and re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?",value.strip()):
        try:v=float(value.strip())
        except (ValueError,OverflowError):return None
    else:return None
    return v if math.isfinite(v) else None

def _text_key(value):
    # Python/JavaScript both order strings by UTF-16 code units.
    return value.encode("utf-16-be", "surrogatepass")

def confidence_value(value):
    """Full-decimal directional confidence or None, in the inclusive 0–100 range."""
    value = _ratio(value)
    return value if value is not None and 0 <= value <= 100 else None

def unique_directional_signals(signals):
    """One maximum-confidence observation per timeframe/direction/name.

    The maximum is a deterministic duplicate-resolution policy, not an
    assertion that confidence is calibrated or that observations are independent.
    """
    result={}
    for s in signals:
        if not isinstance(s,dict) or s.get("direction") not in ("BULLISH","BEARISH"): continue
        if not isinstance(s.get("name"),str) or not isinstance(s.get("timeframe"),str): continue
        conf=confidence_value(s.get("confidence"))
        if conf is None: continue
        key=(s["timeframe"],s["direction"],s["name"])
        if key not in result or conf>_ratio(result[key].get("confidence")):
            result[key]=s
    return list(result.values())

def score(signals,direction):
    if not isinstance(signals,list) or direction not in ("BUY","SELL"):
        raise ValueError("Invalid confluence input")
    target="BULLISH" if direction=="BUY" else "BEARISH"
    chosen={}
    for s in signals:
        if not isinstance(s,dict):raise ValueError("Invalid signal")
        if s.get("direction")!=target:continue
        if not isinstance(s.get("name"),str) or not isinstance(s.get("timeframe"),str):raise ValueError("Invalid signal identity")
        rr=_ratio(s.get("rr"))
        if rr is None or rr<1.5:continue
        key=(s["timeframe"],s["direction"],s["name"])
        typ=s.get("type") if isinstance(s.get("type"),str) else ""
        # The same identity with different types uses the lexicographically
        # smallest type, consistently across input order and implementations.
        if key not in chosen or _text_key(typ)<_text_key(chosen[key].get("type") if isinstance(chosen[key].get("type"),str) else ""):
            chosen[key]=s
    ordered=[chosen[key] for key in sorted(chosen,key=lambda key:tuple(_text_key(x) for x in key))]
    owners={}
    def assign(s,visited):
        for cat in CATEGORIES:
            if cat in visited or not _matches(cat,s):continue
            visited.add(cat)
            if cat not in owners or assign(owners[cat],visited):
                owners[cat]=s
                return True
        return False
    for row in ordered:assign(row,set())
    hits={cat:owners[cat]["name"] for cat in CATEGORIES if cat in owners}
    return {"score":len(hits),"max_score":len(CATEGORIES),"categories":hits,"policy_version":POLICY_VERSION}
