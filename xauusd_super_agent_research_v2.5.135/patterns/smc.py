"""patterns.smc — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _atr, _make, _ts


def detect_smc(df, tf):
    results = []
    if len(df) < 20: return results
    a   = _atr(df); cur = float(df["Close"].iloc[-1]); ts = _ts(df)
    H   = df["High"].values; L  = df["Low"].values
    C   = df["Close"].values; O  = df["Open"].values
    n   = len(df)

    def mk(name, d, conf, notes="", levels=None, sl_m=1.5, tp_m=3.0):
        return _make(cur, a, d, conf, tf, ts, PatternType.SMC, name, notes, sl_m, tp_m, levels)

    # Swing highs/lows
    lb = 5
    swing_h = [(i, H[i]) for i in range(lb, n-lb) if H[i] == max(H[i-lb:i+lb+1])]
    swing_l = [(i, L[i]) for i in range(lb, n-lb) if L[i] == min(L[i-lb:i+lb+1])]

    # Market Structure
    if len(swing_h) >= 2 and len(swing_l) >= 2:
        hh_hl = swing_h[-1][1]>swing_h[-2][1] and swing_l[-1][1]>swing_l[-2][1]
        lh_ll = swing_h[-1][1]<swing_h[-2][1] and swing_l[-1][1]<swing_l[-2][1]
        if hh_hl:
            results.append(mk("Bullish Market Structure (HH/HL)", Direction.BULLISH, 72,
                "Higher Highs + Higher Lows. BUY dips to OB/FVG/OTE zones only."))
        elif lh_ll:
            results.append(mk("Bearish Market Structure (LH/LL)", Direction.BEARISH, 72,
                "Lower Highs + Lower Lows. SELL rallies to OB/FVG/OTE zones only."))
        else:
            results.append(mk("Ranging / Consolidation Structure", Direction.NEUTRAL, 52,
                "No clear trend structure. Trade range extremes or wait for BOS."))

    # BOS: Break of Structure
    if swing_h and swing_l:
        lh = swing_h[-1][1]; ll = swing_l[-1][1]
        if cur > lh:
            results.append(mk("BOS Bullish", Direction.BULLISH, 78,
                f"Price broke swing high {lh:.2f}. Bullish BOS confirmed. Watch for OTE pullback (61.8-79%) to enter LONG.",
                levels=[lh]))
        elif cur < ll:
            results.append(mk("BOS Bearish", Direction.BEARISH, 78,
                f"Price broke swing low {ll:.2f}. Bearish BOS confirmed. Watch for OTE pullback (61.8-79%) to enter SHORT.",
                levels=[ll]))

    # CHoCH: Change of Character
    if len(swing_h) >= 3 and len(swing_l) >= 3:
        ph_bull = swing_h[-2][1]>swing_h[-3][1] and swing_l[-2][1]>swing_l[-3][1]
        ph_bear = swing_h[-2][1]<swing_h[-3][1] and swing_l[-2][1]<swing_l[-3][1]
        ch_bull = swing_h[-1][1]>swing_h[-2][1] and swing_l[-1][1]>swing_l[-2][1]
        ch_bear = swing_h[-1][1]<swing_h[-2][1] and swing_l[-1][1]<swing_l[-2][1]
        if ph_bear and ch_bull:
            results.append(mk("CHoCH Bullish (Strongest Reversal)", Direction.BULLISH, 87,
                "Bearish structure BROKEN → bullish reversal. H4 CHoCH after liquidity sweep = MAXIMUM conviction. Await OB/FVG retest."))
        elif ph_bull and ch_bear:
            results.append(mk("CHoCH Bearish (Strongest Reversal)", Direction.BEARISH, 87,
                "Bullish structure BROKEN → bearish reversal. H4 CHoCH after liquidity sweep = MAXIMUM conviction. Await OB/FVG retest."))

    # Order Blocks with mitigation
    def ob_status(ob_lo, ob_hi, ob_idx):
        wicks = 0
        for j in range(ob_idx+2, n):
            if C[j]>=ob_hi and O[j]>=ob_hi: return "MITIGATED—skip", "dead"
            if C[j]<=ob_lo and O[j]<=ob_lo: return "MITIGATED—skip", "dead"
            if L[j]<=ob_hi and H[j]>=ob_lo:
                wicks += 1
                if wicks >= 2: return "TESTED x2—weaker", "weak"
        if wicks == 1: return "TESTED x1—valid", "medium"
        return "FRESH—highest probability", "strong"

    ob_bull = ob_bear = None; obi_b = obi_r = 0
    for i in range(n-2, max(0, n-50), -1):
        if C[i]<O[i] and C[i+1]>O[i+1] and ob_bull is None:
            ob_bull = (L[i], H[i]); obi_b = i
        if C[i]>O[i] and C[i+1]<O[i+1] and ob_bear is None:
            ob_bear = (L[i], H[i]); obi_r = i

    if ob_bull:
        st, pr = ob_status(ob_bull[0], ob_bull[1], obi_b)
        if pr != "dead":
            conf = {"strong": 83, "medium": 71, "weak": 59}[pr]
            results.append(mk("Bullish Order Block", Direction.BULLISH, conf,
                f"OB zone {ob_bull[0]:.2f}–{ob_bull[1]:.2f} | {st}. Last bearish candle before bull displacement. BUY zone on retest.",
                levels=[ob_bull[0], ob_bull[1]], sl_m=2.0, tp_m=4.0))

    if ob_bear:
        st, pr = ob_status(ob_bear[0], ob_bear[1], obi_r)
        if pr != "dead":
            conf = {"strong": 83, "medium": 71, "weak": 59}[pr]
            results.append(mk("Bearish Order Block", Direction.BEARISH, conf,
                f"OB zone {ob_bear[0]:.2f}–{ob_bear[1]:.2f} | {st}. Last bullish candle before bear displacement. SELL zone on retest.",
                levels=[ob_bear[0], ob_bear[1]], sl_m=2.0, tp_m=4.0))

    # FVG: Fair Value Gap
    def fvg_fill(kind, lo, hi, fvg_i):
        filled = 0.0; gap = max(hi-lo, 0.01)
        for j in range(fvg_i+2, n):
            ol = max(L[j], lo); oh = min(H[j], hi)
            if oh > ol: filled = max(filled, oh-ol)
            if kind=="Bull FVG" and C[j]<lo: return "FILLED"
            if kind=="Bear FVG" and C[j]>hi: return "FILLED"
        pct = filled/gap*100
        if pct < 5: return "UNFILLED—fresh magnet"
        if pct < 60: return f"PARTIAL ({pct:.0f}%)"
        return "MOSTLY FILLED"

    fvgs = []
    for i in range(1, min(n-1, 60)):
        c1 = df.iloc[i-1]; c3 = df.iloc[i+1]
        if c1["High"] < c3["Low"]: fvgs.append(("Bull FVG", c1["High"], c3["Low"], i))
        elif c1["Low"] > c3["High"]: fvgs.append(("Bear FVG", c3["High"], c1["Low"], i))

    if fvgs:
        nearest = min(fvgs, key=lambda x: abs((x[1]+x[2])/2 - cur))
        fill_st = fvg_fill(*nearest)
        if "FILLED" not in fill_st or "PARTIAL" in fill_st:
            d = Direction.BULLISH if nearest[0]=="Bull FVG" else Direction.BEARISH
            conf = 81 if "UNFILLED" in fill_st else 66
            results.append(mk(f"{nearest[0]} ({fill_st.split('—')[0]})", d, conf,
                f"FVG {nearest[1]:.2f}–{nearest[2]:.2f} | {fill_st}. Price acts as magnet to fill gap.",
                levels=[nearest[1], nearest[2]]))

    # Premium / Discount
    if swing_h and swing_l:
        sh = swing_h[-1][1]; sl2 = swing_l[-1][1]; eq = (sh+sl2)/2
        if cur > eq:
            results.append(mk("Premium Zone (Bearish Bias)", Direction.BEARISH, 68,
                f"Price in PREMIUM above 50% eq {eq:.2f}. Institutional sell bias. Look for SHORT from OB/FVG."))
        else:
            results.append(mk("Discount Zone (Bullish Bias)", Direction.BULLISH, 68,
                f"Price in DISCOUNT below 50% eq {eq:.2f}. Institutional buy bias. Look for LONG from OB/FVG."))

    # OTE: Optimal Trade Entry (61.8–79% Fib — gold's prime entry zone)
    if swing_h and swing_l:
        sh = swing_h[-1][1]; sl2 = swing_l[-1][1]; rng2 = sh-sl2
        if rng2 > 0:
            blo = round(sl2+0.618*rng2, 2); bhi = round(sl2+0.79*rng2, 2)
            rlo = round(sh -0.79 *rng2, 2); rhi = round(sh -0.618*rng2, 2)
            if blo <= cur <= bhi:
                results.append(mk("In Bull OTE Zone (61.8–79%)", Direction.BULLISH, 84,
                    f"Price in OTE {blo}–{bhi}. PRIME LONG entry after BOS. Combine with OB/FVG = MAXIMUM confluence.",
                    levels=[blo, bhi], sl_m=2.0, tp_m=5.0))
            elif rlo <= cur <= rhi:
                results.append(mk("In Bear OTE Zone (61.8–79%)", Direction.BEARISH, 84,
                    f"Price in OTE {rlo}–{rhi}. PRIME SHORT entry after BOS. Combine with OB/FVG = MAXIMUM confluence.",
                    levels=[rlo, rhi], sl_m=2.0, tp_m=5.0))

    # Liquidity Pools: Equal Highs/Lows (Buy/Sell Side Liquidity)
    LIQ_TOL = 5.0
    if len(swing_h) >= 2:
        ref = swing_h[-1][1]
        eq_h = [x for x in swing_h[-10:] if abs(x[1]-ref) <= LIQ_TOL]
        if len(eq_h) >= 2:
            zone_hi = max(x[1] for x in eq_h); zone_lo = min(x[1] for x in eq_h)
            zone_s  = f"{zone_lo:.2f}–{zone_hi:.2f}" if zone_hi-zone_lo>0.5 else f"{ref:.2f}"
            last    = df.iloc[-1]
            if last["High"]>zone_hi and last["Close"]<zone_hi:
                results.append(mk("BSL Sweep Confirmed", Direction.BEARISH, 89,
                    f"Wick above BSL {zone_s}, body closed below. Reversal DOWN. Enter SHORT on next bear candle."))
            else:
                results.append(mk(f"BSL @ {zone_s} ({len(eq_h)} touches)", Direction.NEUTRAL, 66,
                    f"Equal highs = buy-side liquidity. Price WILL sweep above {zone_s}. Watch for sweep+reversal SHORT."))

    if len(swing_l) >= 2:
        ref = swing_l[-1][1]
        eq_l = [x for x in swing_l[-10:] if abs(x[1]-ref) <= LIQ_TOL]
        if len(eq_l) >= 2:
            zone_hi = max(x[1] for x in eq_l); zone_lo = min(x[1] for x in eq_l)
            zone_s  = f"{zone_lo:.2f}–{zone_hi:.2f}" if zone_hi-zone_lo>0.5 else f"{ref:.2f}"
            last    = df.iloc[-1]
            if last["Low"]<zone_lo and last["Close"]>zone_lo:
                results.append(mk("SSL Sweep Confirmed", Direction.BULLISH, 89,
                    f"Wick below SSL {zone_s}, body closed above. Reversal UP. Enter LONG on next bull candle."))
            else:
                results.append(mk(f"SSL @ {zone_s} ({len(eq_l)} touches)", Direction.NEUTRAL, 66,
                    f"Equal lows = sell-side liquidity. Price WILL sweep below {zone_s}. Watch for sweep+reversal LONG."))

    return results


# ================================================================
#  3. CHART PATTERNS
# ================================================================
