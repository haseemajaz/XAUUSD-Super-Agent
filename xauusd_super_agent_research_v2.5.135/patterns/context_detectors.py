"""patterns.context_detectors — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _atr, _decision_time_utc, _make, _ts, argrelextrema, ema_series, np, rsi_from_averages, valid_pattern_geometry


def detect_htf_bias(df, tf):
    """
    Higher Timeframe Bias: D1 and H4 direction determines trade bias.
    ICT Rule: ONLY trade M5/M15 entries that align with H4/D1 direction.
    Counter-trend trades = highest risk, worst R:R.
    """
    results = []
    if len(df) < 100: return results
    a = _atr(df); cur = float(df["Close"].iloc[-1]); ts = _ts(df)

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.HTF_BIAS, name, notes, 2.0, 4.0)

    h_arr = df["High"].values
    l_arr = df["Low"].values

    # ── EMA structure bias ────────────────────────────────────
    _ema20 = float(ema_series(df["Close"],20).iloc[-1])  # computed for parity with the shared-EMA contract (see test_v2571)
    ema50  = float(ema_series(df["Close"],50).iloc[-1])
    ema200 = float(ema_series(df["Close"],200).iloc[-1])

    # ── Swing structure ───────────────────────────────────────
    hi_idx = argrelextrema(h_arr, np.greater, order=8)[0]
    lo_idx = argrelextrema(l_arr, np.less,    order=8)[0]

    htf_bull = htf_bear = False
    swing_note = ""

    if len(hi_idx) >= 2 and len(lo_idx) >= 2:
        hh = h_arr[hi_idx[-1]] > h_arr[hi_idx[-2]]  # higher high
        hl = l_arr[lo_idx[-1]] > l_arr[lo_idx[-2]]  # higher low
        lh = h_arr[hi_idx[-1]] < h_arr[hi_idx[-2]]  # lower high
        ll = l_arr[lo_idx[-1]] < l_arr[lo_idx[-2]]  # lower low

        if hh and hl:
            htf_bull = True
            swing_note = f"HH({h_arr[hi_idx[-1]]:.0f}) + HL({l_arr[lo_idx[-1]]:.0f}) = BULLISH structure"
        elif lh and ll:
            htf_bear = True
            swing_note = f"LH({h_arr[hi_idx[-1]]:.0f}) + LL({l_arr[lo_idx[-1]]:.0f}) = BEARISH structure"

    # ── Combine EMA + swing for HTF bias ─────────────────────
    ema_bull = cur > ema50 > ema200
    ema_bear = cur < ema50 < ema200

    if (htf_bull or ema_bull) and not htf_bear and not ema_bear:
        conf = 85 if (htf_bull and ema_bull) else 74
        results.append(mk(
            f"HTF Bias: BULLISH [{tf}]",
            Direction.BULLISH, conf,
            f"{'STRONG' if conf>=85 else 'MODERATE'} BULLISH bias on {tf}. "
            f"EMA structure: {'aligned bull' if ema_bull else 'mixed'}. "
            f"{swing_note}. "
            f"ONLY take BUY setups on lower TFs. Sell setups have low probability — avoid."
        ))
    elif (htf_bear or ema_bear) and not htf_bull and not ema_bull:
        conf = 85 if (htf_bear and ema_bear) else 74
        results.append(mk(
            f"HTF Bias: BEARISH [{tf}]",
            Direction.BEARISH, conf,
            f"{'STRONG' if conf>=85 else 'MODERATE'} BEARISH bias on {tf}. "
            f"EMA structure: {'aligned bear' if ema_bear else 'mixed'}. "
            f"{swing_note}. "
            f"ONLY take SELL setups on lower TFs. Buy setups have low probability — avoid."
        ))
    else:
        results.append(mk(
            f"HTF Bias: MIXED/NEUTRAL [{tf}]",
            Direction.NEUTRAL, 50,
            f"No clear HTF direction on {tf}. "
            f"EMA50={ema50:.0f} EMA200={ema200:.0f}. {swing_note}. "
            f"Trade only with tight SL or wait for clearer bias."
        ))

    return results


# ================================================================
#  12. FIBONACCI GOLDEN ZONE (0.618–0.786 retracements)
# ================================================================

def detect_fibonacci(df, tf):
    """
    Fibonacci retracement entries at the 61.8%–78.6% 'golden zone'.
    Combined with OB/FVG/S/R = ICT OTE (Optimal Trade Entry).
    Most profitable entry on XAUUSD: 0.618–0.786 after a clear impulse.
    """
    results = []
    if len(df) < 30: return results
    a = _atr(df); cur = float(df["Close"].iloc[-1]); ts = _ts(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.FIBONACCI, name, notes, 1.2, 3.5, levels)

    H = df["High"].values; L = df["Low"].values
    n = len(df)

    # Find recent significant swing high and low (last 50 bars)
    lb = 8  # lookback for swing detection
    recent = min(50, n - lb * 2)

    hi_idx = argrelextrema(H[-recent:], np.greater, order=lb)[0]
    lo_idx = argrelextrema(L[-recent:], np.less,    order=lb)[0]

    if len(hi_idx) < 1 or len(lo_idx) < 1:
        return results

    # Adjust indices to full array
    hi_idx = hi_idx + (n - recent)
    lo_idx = lo_idx + (n - recent)

    last_hi_i = hi_idx[-1]; last_lo_i = lo_idx[-1]
    last_hi = H[last_hi_i]; last_lo = L[last_lo_i]
    rng = last_hi - last_lo

    if rng < 15:  # Need at least 15-pip swing for meaningful Fib
        return results

    # Fibonacci levels
    fib_382 = last_lo + 0.382 * rng
    fib_618 = last_lo + 0.618 * rng  # Golden ratio — most important
    fib_786 = last_lo + 0.786 * rng  # Deep retracement

    # ── Bullish Fib: swing was UP (lo before hi), price retracing down ──
    if last_lo_i < last_hi_i and cur < last_hi:
        retracement = (last_hi - cur) / rng if rng > 0 else 0

        if 0.618 <= retracement <= 0.786:
            conf = 87
            results.append(mk(
                f"Fib Golden Zone BUY ({retracement*100:.0f}% retrace)",
                Direction.BULLISH, conf,
                f"Price at {retracement*100:.1f}% Fibonacci retracement of {last_lo:.2f}→{last_hi:.2f} swing. "
                f"Golden zone {fib_618:.2f}–{fib_786:.2f}. "
                f"This is ICT's OTE (Optimal Trade Entry) — highest-probability buy zone. "
                f"Enter on bullish confirmation candle. SL below {last_lo:.2f} - 5 pips. "
                f"Target: retake swing high {last_hi:.2f} → extension {(last_hi + rng*0.618):.2f}.",
                levels=[fib_618, fib_786, last_lo, last_hi]
            ))
        elif 0.382 <= retracement < 0.618:
            results.append(mk(
                f"Fib 38.2–61.8% Zone BUY ({retracement*100:.0f}% retrace)",
                Direction.BULLISH, 74,
                f"Price at {retracement*100:.1f}% Fib retracement. Shallow pullback zone. "
                f"Strong trend = entries here work. Weaker trend = wait for 61.8% ({fib_618:.2f}). "
                f"SL below 61.8% level {fib_618:.2f}. Target: swing high {last_hi:.2f}.",
                levels=[fib_382, fib_618, last_hi]
            ))
        elif retracement > 0.786 and retracement < 1.0:
            results.append(mk(
                f"Fib Deep Retracement BUY ({retracement*100:.0f}%)",
                Direction.BULLISH, 65,
                f"Deep retracement {retracement*100:.1f}% of swing. Last-chance buy zone above swing low. "
                f"High R:R but lower probability. Must have strong confirmation (OB/CHoCH). "
                f"SL strictly below {last_lo:.2f}.",
                levels=[fib_786, last_lo, last_hi]
            ))

    # ── Bearish Fib: swing was DOWN (hi before lo), price retracing up ──
    elif last_hi_i < last_lo_i and cur > last_lo:
        retracement = (cur - last_lo) / rng if rng > 0 else 0

        if 0.618 <= retracement <= 0.786:
            conf = 87
            sell_618 = last_hi - 0.618 * rng
            sell_786 = last_hi - 0.786 * rng
            results.append(mk(
                f"Fib Golden Zone SELL ({retracement*100:.0f}% retrace)",
                Direction.BEARISH, conf,
                f"Price at {retracement*100:.1f}% Fibonacci retracement of {last_hi:.2f}→{last_lo:.2f} swing. "
                f"Golden zone {sell_786:.2f}–{sell_618:.2f}. "
                f"ICT OTE sell zone — highest-probability short entry. "
                f"Enter on bearish confirmation candle. SL above {last_hi:.2f} + 5 pips. "
                f"Target: retake swing low {last_lo:.2f} → extension {(last_lo - rng*0.618):.2f}.",
                levels=[sell_618, sell_786, last_hi, last_lo]
            ))
        elif 0.382 <= retracement < 0.618:
            sell_382 = last_hi - 0.382 * rng
            sell_618 = last_hi - 0.618 * rng
            results.append(mk(
                f"Fib 38.2–61.8% Zone SELL ({retracement*100:.0f}% retrace)",
                Direction.BEARISH, 74,
                f"Price at {retracement*100:.1f}% Fib retracement. Shallow pullback zone. "
                f"Enter short here if trend is strong. Wait for 61.8% ({sell_618:.2f}) if unsure. "
                f"Target: swing low {last_lo:.2f}.",
                levels=[sell_382, sell_618, last_lo]
            ))

    return results


# ================================================================
#  13. DIRECTIONAL EVIDENCE SCORE
#      Combines: confluence + killzone + HTF bias + Fib zone + session
# ================================================================

def detect_probability_score(df, tf, all_patterns: list):
    """
    Assigns a composite directional evidence score to the current context.
    This heuristic is not an empirically calibrated win probability.
    """
    results = []
    if len(df) < 20: return results
    a = _atr(df); cur = float(df["Close"].iloc[-1]); ts = _ts(df)
    now_utc = _decision_time_utc(df, tf)
    utch = now_utc.hour if now_utc is not None else None
    wd = now_utc.weekday() if now_utc is not None else None

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.PROBABILITY, name, notes, 1.5, 3.5)

    bull_score = bear_score = 0
    bull_reasons = []; bear_reasons = []

    # Factor 1: Killzone (worth 3 points)
    in_killzone = (
        utch is not None and ((7 <= utch < 9) or (12 <= utch < 14))
    )
    if in_killzone:
        bull_score += 2; bear_score += 2
        bull_reasons.append("In Killzone (+2)"); bear_reasons.append("In Killzone (+2)")

    # Factor 2: Day of week (worth 2 points)
    dow_scores = {1: 3, 3: 2, 2: 1, 0: -1, 4: -1, 5: -3, 6: -2}
    dw = dow_scores.get(wd, 0)
    if dw > 0:
        bull_score += dw; bear_score += dw
        bull_reasons.append(f"Good day ({['Mon','Tue','Wed','Thu','Fri'][wd if wd<5 else 0]}, +{dw})")
        bear_reasons.append(f"Good day (+{dw})")

    # Factor 3: Pattern signals from existing detectors
    for p in all_patterns:
        if not valid_pattern_geometry(p):continue
        if p.confidence < 75: continue
        if p.direction == Direction.BULLISH:
            pts = 2 if p.confidence >= 85 else 1
            bull_score += pts
            bull_reasons.append(f"{p.name[:22]} (+{pts})")
        elif p.direction == Direction.BEARISH:
            pts = 2 if p.confidence >= 85 else 1
            bear_score += pts
            bear_reasons.append(f"{p.name[:22]} (+{pts})")

    # Factor 4: EMA alignment
    ema21 = float(ema_series(df["Close"],21).iloc[-1])
    ema50 = float(ema_series(df["Close"],50).iloc[-1])
    if cur > ema21 > ema50:
        bull_score += 2; bull_reasons.append("EMA bullish alignment (+2)")
    elif cur < ema21 < ema50:
        bear_score += 2; bear_reasons.append("EMA bearish alignment (+2)")

    # Factor 5: RSI zone
    delta = df["Close"].diff()
    gain  = delta.clip(lower=0).rolling(14).mean()
    loss  = (-delta.clip(upper=0)).rolling(14).mean()
    rsi_s = rsi_from_averages(gain, loss)
    rsi   = float(rsi_s.iloc[-1]) if not np.isnan(rsi_s.iloc[-1]) else 50
    if rsi < 40:
        bull_score += 2; bull_reasons.append(f"RSI oversold {rsi:.0f} (+2)")
    elif rsi > 60:
        bear_score += 2; bear_reasons.append(f"RSI overbought {rsi:.0f} (+2)")

    # Generate probability recommendation
    total = bull_score + bear_score
    if total == 0: return results

    bull_pct = round(bull_score / total * 100)
    bear_pct = 100 - bull_pct

    if bull_score >= 6 and bull_score > bear_score + 3:
        prob_grade = "A" if bull_score >= 10 else "B"
        results.append(mk(
            f"Directional Score: LONG {bull_pct}% (Grade {prob_grade})",
            Direction.BULLISH,
            min(92, 65 + bull_score * 2),
            f"Heuristic directional score for LONG (grade {prob_grade}); not an estimated win probability. "
            f"Bull score: {bull_score} | Bear score: {bear_score}. "
            f"Key factors: {' · '.join(bull_reasons[:4])}. "
            f"{'Within a named killzone' if in_killzone else 'Outside a named killzone'}. "
            f"RSI={rsi:.0f}. These factors may be correlated; this is research context only."
        ))
    elif bear_score >= 6 and bear_score > bull_score + 3:
        prob_grade = "A" if bear_score >= 10 else "B"
        results.append(mk(
            f"Directional Score: SHORT {bear_pct}% (Grade {prob_grade})",
            Direction.BEARISH,
            min(92, 65 + bear_score * 2),
            f"Heuristic directional score for SHORT (grade {prob_grade}); not an estimated win probability. "
            f"Bear score: {bear_score} | Bull score: {bull_score}. "
            f"Key factors: {' · '.join(bear_reasons[:4])}. "
            f"{'Within a named killzone' if in_killzone else 'Outside a named killzone'}. "
            f"RSI={rsi:.0f}. These factors may be correlated; this is research context only."
        ))
    elif abs(bull_score - bear_score) <= 2:
        results.append(mk(
            f"Directional Score: NEUTRAL ({bull_pct}% Bull / {bear_pct}% Bear)",
            Direction.NEUTRAL, 45,
            f"No clear directional edge. Bull={bull_score} Bear={bear_score}. "
            f"{'Wait for Killzone (07:00 or 12:00 UTC)' if not in_killzone else 'In KZ but signals mixed — stand aside'}. "
            f"Best action: wait for more confluence."
        ))

    return results



# ================================================================
#  CONFLUENCE SCORER
# ================================================================
