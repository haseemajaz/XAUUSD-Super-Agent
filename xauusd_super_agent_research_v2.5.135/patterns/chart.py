"""patterns.chart — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _atr, _make, _ts, argrelextrema, np


def detect_chart(df, tf):
    results = []
    hi_idx, lo_idx = argrelextrema(df["High"].values, np.greater, order=5)[0], \
                     argrelextrema(df["Low"].values,  np.less,    order=5)[0]
    H = df["High"].values; L = df["Low"].values; C = df["Close"].values
    a = _atr(df); cur = float(C[-1]); n = len(df); ts = _ts(df)

    def mk(name, d, conf, notes="", levels=None, sl_m=1.5, tp_m=3.0):
        return _make(cur, a, d, conf, tf, ts, PatternType.CHART, name, notes, sl_m, tp_m, levels)

    if len(hi_idx) >= 3:
        for i in range(len(hi_idx)-2):
            ls, hd, rs = hi_idx[i], hi_idx[i+1], hi_idx[i+2]
            if H[hd] > H[ls] and H[hd] > H[rs] and abs(H[ls]-H[rs])/H[hd] < 0.025:
                nk = (L[ls:hd+1].min()+L[hd:rs+1].min())/2
                results.append(mk("Head & Shoulders", Direction.BEARISH,
                    min(87, 82 - abs(H[ls]-H[rs])/H[hd]*800),
                    f"Neckline ${nk:.2f}. SL above right shoulder ${H[rs]:.2f}. Target = neckline - head height.",
                    levels=[H[hd], nk]))

    if len(lo_idx) >= 3:
        for i in range(len(lo_idx)-2):
            ls, hd, rs = lo_idx[i], lo_idx[i+1], lo_idx[i+2]
            if L[hd] < L[ls] and L[hd] < L[rs] and abs(L[ls]-L[rs])/abs(L[hd]) < 0.025:
                nk = (H[ls:hd+1].max()+H[hd:rs+1].max())/2
                results.append(mk("Inverse H&S", Direction.BULLISH,
                    min(87, 82 - abs(L[ls]-L[rs])/abs(L[hd])*800),
                    f"Neckline ${nk:.2f}. Strong bullish reversal. Target = neckline + head distance.",
                    levels=[L[hd], nk]))

    if len(hi_idx) >= 2:
        p1, p2 = hi_idx[-2], hi_idx[-1]
        if abs(H[p1]-H[p2])/H[p1] < 0.005:
            nk = L[p1:p2+1].min()
            results.append(mk("Double Top", Direction.BEARISH, 83,
                f"Twin peaks ${H[p1]:.2f}. Neckline ${nk:.2f}. Bearish reversal confirmed on break below neckline.",
                levels=[H[p1], nk]))

    if len(lo_idx) >= 2:
        p1, p2 = lo_idx[-2], lo_idx[-1]
        if abs(L[p1]-L[p2])/L[p1] < 0.005:
            nk = H[p1:p2+1].max()
            results.append(mk("Double Bottom", Direction.BULLISH, 83,
                f"Twin lows ${L[p1]:.2f}. Neckline ${nk:.2f}. Bullish reversal confirmed on break above neckline.",
                levels=[L[p1], nk]))

    if len(hi_idx) >= 3:
        p1,p2,p3 = hi_idx[-3],hi_idx[-2],hi_idx[-1]
        if max(abs(H[p1]-H[p2]),abs(H[p2]-H[p3]),abs(H[p1]-H[p3]))/H[p2] < 0.005:
            results.append(mk("Triple Top", Direction.BEARISH, 86,
                f"Three equal peaks ~${H[p2]:.2f}. Very strong resistance. Breakdown imminent."))

    if len(lo_idx) >= 3:
        p1,p2,p3 = lo_idx[-3],lo_idx[-2],lo_idx[-1]
        if max(abs(L[p1]-L[p2]),abs(L[p2]-L[p3]),abs(L[p1]-L[p3]))/abs(L[p2]) < 0.005:
            results.append(mk("Triple Bottom", Direction.BULLISH, 86,
                f"Three equal lows ~${L[p2]:.2f}. Very strong support. Breakout imminent."))

    if len(hi_idx) >= 3 and len(lo_idx) >= 3:
        rhi = hi_idx[-3:]; rlo = lo_idx[-3:]
        hs = np.polyfit(rhi, H[rhi], 1)[0]; ls = np.polyfit(rlo, L[rlo], 1)[0]
        if hs < -0.02 and ls > 0.02:
            results.append(mk("Symmetrical Triangle", Direction.NEUTRAL, 70,
                "Converging trendlines. Big breakout imminent — watch volume for direction."))
        elif abs(hs) < 0.005 and ls > 0.02:
            results.append(mk("Ascending Triangle", Direction.BULLISH, 77,
                "Flat resistance + rising support. Bullish breakout probable."))
        elif hs < -0.02 and abs(ls) < 0.005:
            results.append(mk("Descending Triangle", Direction.BEARISH, 77,
                "Falling resistance + flat support. Bearish breakdown probable."))
        if hs > 0.01 and ls > hs*1.5:
            results.append(mk("Rising Wedge", Direction.BEARISH, 74,
                "Both lines rising but converging. Bearish reversal — sell break below lower line."))
        if hs < -0.01 and ls < hs*1.5:
            results.append(mk("Falling Wedge", Direction.BULLISH, 74,
                "Both lines falling but converging. Bullish reversal — buy break above upper line."))

    if n >= 30:
        pole_c = C[n-25:n-12]; flag_c = C[n-12:]
        pv = (pole_c[-1]-pole_c[0])/pole_c[0]
        fr = (flag_c.max()-flag_c.min())/flag_c.mean() if flag_c.mean() else 1
        if pv > 0.004 and fr < 0.003:
            results.append(mk("Bull Flag", Direction.BULLISH, 77,
                "Strong bull pole + tight consolidation. Continuation expected."))
        elif pv < -0.004 and fr < 0.003:
            results.append(mk("Bear Flag", Direction.BEARISH, 77,
                "Strong bear pole + tight consolidation. Continuation expected."))

    if n >= 50:
        left=C[n-50:n-30]; cup=C[n-30:n-10]; handle=C[n-10:]
        if left[0]>cup.min() and handle.min()>cup.min() and abs(left[0]-handle.mean())/left[0]<0.02:
            results.append(mk("Cup & Handle", Direction.BULLISH, 80,
                "Rounded base + handle pullback. High win rate bullish continuation."))

    return results


# ================================================================
#  4. SUPPORT & RESISTANCE (including round numbers)
# ================================================================
