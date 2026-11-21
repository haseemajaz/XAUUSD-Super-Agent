"""patterns.sr — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, Pattern, PatternType, _atr, _ts, argrelextrema, np


def detect_sr(df, tf):
    results = []
    hi_idx = argrelextrema(df["High"].values, np.greater, order=5)[0]
    lo_idx = argrelextrema(df["Low"].values,  np.less,    order=5)[0]
    H=df["High"].values; L=df["Low"].values; C=df["Close"].values
    a=_atr(df); cur=float(C[-1]); ts=_ts(df)

    def merge(levels):
        if not levels: return []
        levels = sorted(set(float(x) for x in levels))
        merged = [levels[0]]
        for lvl in levels[1:]:
            if abs(lvl-merged[-1])/max(merged[-1],0.01) > 0.002:
                merged.append(lvl)
        return merged

    for lvl in [level for level in merge(list(H[hi_idx])) if level >= cur][:6]:
        dist = abs(cur-lvl)/cur
        if dist < 0.05 and lvl >= cur:
            conf = max(60, 85-dist*400)
            results.append(Pattern(
                name=f"Resistance ${lvl:,.2f}", ptype=PatternType.SR,
                direction=Direction.BEARISH, confidence=round(conf,1),
                timeframe=tf, timestamp=ts, entry=cur,
                stop_loss=float(lvl+1.5*a), take_profit=float(cur-3*a),
                notes=f"{'Active' if lvl>cur else 'Broken'} resistance — {dist*100:.1f}% from price. Watch for rejection or break.",
                key_levels=[lvl]))

    for lvl in [level for level in merge(list(L[lo_idx])) if level <= cur][-6:]:
        dist = abs(cur-lvl)/cur
        if dist < 0.05 and lvl <= cur:
            conf = max(60, 85-dist*400)
            results.append(Pattern(
                name=f"Support ${lvl:,.2f}", ptype=PatternType.SR,
                direction=Direction.BULLISH, confidence=round(conf,1),
                timeframe=tf, timestamp=ts, entry=cur,
                stop_loss=float(lvl-1.5*a), take_profit=float(cur+3*a),
                notes=f"{'Active' if lvl<cur else 'Broken'} support — {dist*100:.1f}% from price. Watch for bounce or break.",
                key_levels=[lvl]))

    # Gold psychological round numbers ($100, $50, $25 magnets)
    for mult in [100, 50, 25]:
        nr = round(cur/mult)*mult
        dist = abs(cur-nr)/cur
        if dist < 0.015:
            d = Direction.BEARISH if nr > cur else Direction.BULLISH
            results.append(Pattern(
                name=f"Round Number Magnet ${nr:,.0f}", ptype=PatternType.SR,
                direction=d, confidence=72, timeframe=tf, timestamp=ts, entry=cur,
                stop_loss=float(
                    cur+1.5*a if d==Direction.BEARISH else cur-1.5*a
                ),
                take_profit=float(
                    cur-3*a if d==Direction.BEARISH else cur+3*a
                ),
                notes=f"Gold psychological magnet ${nr:,.0f}. MASSIVE liquidity pool — hunted repeatedly. Expect reaction here.",
                key_levels=[nr]))
        if len(results) > 14: break

    return results


# ================================================================
#  5. TECHNICAL INDICATORS (EMA, RSI, MACD, BB, Stoch, ADX, Ichimoku, PSAR, CCI)
# ================================================================
