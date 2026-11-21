"""patterns.candles — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _atr, _make, _ts, midpoint


def detect_candles(df, tf):
    results = []
    if len(df) < 10:
        return results
    O = df["Open"].values; H = df["High"].values
    L = df["Low"].values;  C = df["Close"].values
    n = len(df)
    a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes="", sl_m=1.5, tp_m=3.0):
        return _make(cur, a, d, conf, tf, ts, PatternType.CANDLE, name, notes, sl_m, tp_m)

    def body(i):   return abs(C[i] - O[i])
    def rng(i):    return (H[i] - L[i]) or 0.0001
    def uw(i):     return H[i] - max(O[i], C[i])
    def lw(i):     return min(O[i], C[i]) - L[i]
    def bp(i):     return body(i) / rng(i)
    def cp(i):     return (C[i] - L[i]) / rng(i)
    def bull(i):   return C[i] > O[i]
    def bear(i):   return C[i] < O[i]

    # A live detector must emit only patterns completed by the latest closed
    # bar. Scanning the whole history and attaching old matches to today's
    # price/time manufactured stale "current" signals.
    for i in (n - 1,):
        b = body(i); r = rng(i)
        u = uw(i);   lw_v = lw(i)
        bpr = bp(i); cpr = cp(i)

        # Doji family
        if bpr < 0.10:
            if u/r > 0.60 and lw_v/r < 0.08:
                results.append(mk("Gravestone Doji", Direction.BEARISH, 74,
                    f"Upper wick {u/r*100:.0f}%. Bears rejected highs hard. Enter SHORT on next bear candle."))
            elif lw_v/r > 0.60 and u/r < 0.08:
                results.append(mk("Dragonfly Doji", Direction.BULLISH, 74,
                    f"Lower wick {lw_v/r*100:.0f}%. Bulls reclaimed price. Enter LONG on next bull candle."))
            else:
                results.append(mk("Doji", Direction.NEUTRAL, 58,
                    "Indecision. Watch next candle for direction break."))

        # Hammer / Hanging Man
        if lw_v > 2*b and u < b*0.4 and bpr > 0.05:
            if i > 0 and bear(i-1):
                results.append(mk("Hammer", Direction.BULLISH, 73,
                    f"Lower wick {lw_v/r*100:.0f}%. After downtrend — reversal. SL below wick low {L[i]:.2f}."))
            else:
                results.append(mk("Hanging Man", Direction.BEARISH, 65,
                    f"At top of uptrend. Lower wick {lw_v/r*100:.0f}%. Reversal warning."))

        # Shooting Star / Inverted Hammer
        if u > 2*b and lw_v < b*0.4 and bpr > 0.05:
            if i > 0 and bull(i-1):
                results.append(mk("Shooting Star", Direction.BEARISH, 71,
                    f"Upper wick {u/r*100:.0f}%. Rejection of highs confirmed. SL above {H[i]:.2f}."))
            else:
                results.append(mk("Inverted Hammer", Direction.BULLISH, 63,
                    f"After downtrend. Upper wick {u/r*100:.0f}%. Possible reversal."))

        # Pin Bars (ICT style — strong wick rejection)
        if u/r >= 0.45 and cpr <= 0.30:
            results.append(mk("Pin Bar Bearish", Direction.BEARISH, 77,
                f"Upper wick {u/r*100:.0f}%, close at {cpr*100:.0f}%. Rejection of highs. Enter SHORT next open. SL above {H[i]:.2f}."))
        if lw_v/r >= 0.45 and cpr >= 0.70:
            results.append(mk("Pin Bar Bullish", Direction.BULLISH, 77,
                f"Lower wick {lw_v/r*100:.0f}%, close at {cpr*100:.0f}%. Demand absorbed. Enter LONG next open. SL below {L[i]:.2f}."))

        # Engulfing
        if i >= 1:
            pb = body(i-1)
            if bear(i-1) and bull(i) and C[i] > O[i-1] and O[i] < C[i-1] and b > pb:
                q = "STRONG" if bpr >= 0.60 and cpr >= 0.70 else "MODERATE"
                results.append(mk("Bullish Engulfing", Direction.BULLISH, 82,
                    f"{q}. Body covers prior bear. Enter LONG now or next open. SL below {L[i]:.2f}."))
            if bull(i-1) and bear(i) and C[i] < O[i-1] and O[i] > C[i-1] and b > pb:
                q = "STRONG" if bpr >= 0.60 and cpr <= 0.30 else "MODERATE"
                results.append(mk("Bearish Engulfing", Direction.BEARISH, 82,
                    f"{q}. Body covers prior bull. Enter SHORT now or next open. SL above {H[i]:.2f}."))

        # Marubozu (wickless — institutional one-sided flow)
        if bull(i) and bpr >= 0.85 and u < b*0.05 and lw_v < b*0.05:
            results.append(mk("Bullish Marubozu", Direction.BULLISH, 76,
                f"No wicks. Body {bpr*100:.0f}%. Pure institutional buying. High continuation probability."))
        if bear(i) and bpr >= 0.85 and u < b*0.05 and lw_v < b*0.05:
            results.append(mk("Bearish Marubozu", Direction.BEARISH, 76,
                f"No wicks. Body {bpr*100:.0f}%. Pure institutional selling. High continuation probability."))

        # Inside Bar (compression → breakout)
        if i >= 1 and H[i] < H[i-1] and L[i] > L[i-1]:
            results.append(mk("Inside Bar (Compression)", Direction.NEUTRAL, 62,
                f"Compression inside prior candle. Breakout imminent. Trade break above {H[i-1]:.2f} or below {L[i-1]:.2f}."))

        # Morning Star
        if i >= 2:
            star_bpr = body(i-1) / rng(i-1) if rng(i-1) else 1
            if bear(i-2) and star_bpr < 0.35 and bull(i) and C[i] > midpoint(O[i-2], C[i-2]):
                results.append(mk("Morning Star", Direction.BULLISH, 84,
                    "3-candle bullish reversal. High reliability. Strong buy signal."))

        # Evening Star
        if i >= 2:
            star_bpr = body(i-1) / rng(i-1) if rng(i-1) else 1
            if bull(i-2) and star_bpr < 0.35 and bear(i) and C[i] < midpoint(O[i-2], C[i-2]):
                results.append(mk("Evening Star", Direction.BEARISH, 84,
                    "3-candle bearish reversal. High reliability. Strong sell signal."))

        # Piercing Line
        if i >= 1 and bear(i-1) and bull(i) and O[i] < L[i-1] and C[i] > midpoint(O[i-1], C[i-1]) and C[i] < O[i-1]:
            results.append(mk("Piercing Line", Direction.BULLISH, 73,
                "Opens below, closes above midpoint of prior bear. Bullish reversal."))

        # Dark Cloud Cover
        if i >= 1 and bull(i-1) and bear(i) and O[i] > H[i-1] and C[i] < midpoint(O[i-1], C[i-1]) and C[i] > O[i-1]:
            results.append(mk("Dark Cloud Cover", Direction.BEARISH, 73,
                "Opens above, closes below midpoint of prior bull. Bearish reversal."))

        # Three White Soldiers
        if i >= 2 and all(bull(j) for j in [i-2,i-1,i]) and C[i]>C[i-1]>C[i-2]:
            if all(body(j) > rng(j)*0.5 for j in [i-2,i-1,i]):
                results.append(mk("Three White Soldiers", Direction.BULLISH, 79,
                    "3 consecutive strong bull candles. Sustained institutional buying."))

        # Three Black Crows
        if i >= 2 and all(bear(j) for j in [i-2,i-1,i]) and C[i]<C[i-1]<C[i-2]:
            if all(body(j) > rng(j)*0.5 for j in [i-2,i-1,i]):
                results.append(mk("Three Black Crows", Direction.BEARISH, 79,
                    "3 consecutive strong bear candles. Sustained institutional selling."))

        # Body momentum (acceleration/exhaustion)
        if i >= 4:
            bods = [body(j) for j in [i-4, i-2, i]]
            if bull(i) and bods[2]>bods[1]>bods[0] and bpr>0.5:
                results.append(mk("Bullish Body Acceleration", Direction.BULLISH, 68,
                    "Bull candle bodies growing — momentum accelerating. Continuation likely."))
            if bear(i) and bods[2]>bods[1]>bods[0] and bpr>0.5:
                results.append(mk("Bearish Body Acceleration", Direction.BEARISH, 68,
                    "Bear candle bodies growing — momentum accelerating. Continuation likely."))
            if bull(i) and bods[2]<bods[1]<bods[0]:
                results.append(mk("Bullish Exhaustion", Direction.NEUTRAL, 59,
                    "Bull candle bodies shrinking. Momentum exhausting — reversal watch."))
            if bear(i) and bods[2]<bods[1]<bods[0]:
                results.append(mk("Bearish Exhaustion", Direction.NEUTRAL, 59,
                    "Bear candle bodies shrinking. Momentum exhausting — reversal watch."))

    # Deduplicate, return most recent unique
    seen = set(); unique = []
    for p in reversed(results):
        if p.name not in seen:
            seen.add(p.name); unique.append(p)
        if len(unique) >= 15: break
    return unique


# ================================================================
#  2. SMART MONEY CONCEPTS / ICT
# ================================================================
