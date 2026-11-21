"""patterns.confluence — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .bill_williams import detect_bill_williams
from .candles import detect_candles
from .chart import detect_chart
from .context_detectors import detect_fibonacci, detect_htf_bias, detect_probability_score
from .core import Direction, Pattern, _atr, argrelextrema, ema_series, np, pd, rsi_from_averages, valid_pattern_geometry, warn_rate_limited
from .indicators import detect_indicators
from .session import detect_killzones, detect_session_and_gold
from .smc import detect_smc
from .sr import detect_sr
from .strategies import detect_asian_range_fade, detect_breakout_retest, detect_ema_pullback, detect_hh_hl_pullback, detect_inside_bar_breakout, detect_liquidity_sweep_reversal, detect_momentum_shift, detect_sr_flip, detect_swing_failure, detect_trendline_break_retest, detect_triple_confluence, detect_volume_reversal_bar
from .volume import detect_volume


def compute_confluence(all_results):
    buy_c=sell_c=hcb=hcs=0
    tf_votes={}
    for tf, pats in all_results.items():
        pats=[p for p in pats if valid_pattern_geometry(p)]
        tb=sum(p.confidence for p in pats if p.direction==Direction.BULLISH)
        ts=sum(p.confidence for p in pats if p.direction==Direction.BEARISH)
        tf_votes[tf]="BUY" if tb>ts else "SELL" if ts>tb else "NEUTRAL"
        buy_c  += sum(1 for p in pats if p.direction==Direction.BULLISH)
        sell_c += sum(1 for p in pats if p.direction==Direction.BEARISH)
        hcb    += sum(1 for p in pats if p.direction==Direction.BULLISH and p.confidence>=80)
        hcs    += sum(1 for p in pats if p.direction==Direction.BEARISH and p.confidence>=80)
    total=buy_c+sell_c
    if not total:
        return {"bias":"NEUTRAL","score":50,"buy":0,"sell":0,"hc_buy":0,"hc_sell":0,
                "guidance":"No patterns yet.","tf_votes":{}}
    bp=buy_c/total*100; sp=sell_c/total*100
    if bp>65:   bias,score,g="BULLISH",int(bp),f"Strong BUY bias ({bp:.0f}%). {hcb} high-conf buy signals. Trade LONG dips to OB/FVG/OTE."
    elif sp>65: bias,score,g="BEARISH",int(sp),f"Strong SELL bias ({sp:.0f}%). {hcs} high-conf sell signals. Trade SHORT rallies to OB/FVG/OTE."
    elif bp>55: bias,score,g="BULLISH",int(bp),f"Slight BUY lean ({bp:.0f}%). Proceed cautiously — only best setups."
    elif sp>55: bias,score,g="BEARISH",int(sp),f"Slight SELL lean ({sp:.0f}%). Proceed cautiously — only best setups."
    else:       bias,score,g="MIXED",50,f"Mixed signals — {buy_c} buy vs {sell_c} sell. No clear edge. WAIT for alignment."
    return {"bias":bias,"score":score,"buy":buy_c,"sell":sell_c,"hc_buy":hcb,"hc_sell":hcs,"guidance":g,"tf_votes":tf_votes}


# ================================================================
#  MASTER SCANNER
# ================================================================

# ================================================================
#  DEEP CANDLE ANALYSIS ENGINE  (v3.4.0)
#  Studies the last 15–20 candles in detail and builds a structured
#  MarketContext used to re-score every pattern and generate
#  precision trade guidance.
# ================================================================

STUDY_BARS = 20   # number of recent candles studied in depth


class MarketContext:
    """
    Full market read derived from the last STUDY_BARS candles.
    Attached to every pattern so notes are always context-aware.
    """
    def __init__(self):
        self.trend_dir      = "FLAT"       # "UP" / "DOWN" / "FLAT" / "CHOPPY"
        self.trend_strength = 0.0          # 0–100
        self.momentum       = "NEUTRAL"    # "STRONG_BULL" / "WEAK_BULL" / "NEUTRAL" / "WEAK_BEAR" / "STRONG_BEAR"
        self.structure      = "RANGING"    # "TRENDING_UP" / "TRENDING_DOWN" / "RANGING" / "REVERSING"
        self.volatility     = "NORMAL"     # "CONTRACTING" / "NORMAL" / "EXPANDING"
        self.volume_trend   = "FLAT"       # "RISING" / "FALLING" / "FLAT" / "SPIKE"
        self.candle_bias    = 0.0          # -1.0 (full bear) to +1.0 (full bull)
        self.recent_high    = 0.0
        self.recent_low     = 0.0
        self.recent_range   = 0.0
        self.avg_body_pct   = 0.0          # avg body as % of range — measures conviction
        self.wick_pressure  = "NONE"       # "BUY_PRESSURE" / "SELL_PRESSURE" / "NONE"
        self.last_3_bias    = "NEUTRAL"    # last 3 candle micro-trend
        self.atr            = 0.0
        self.rsi            = 50.0
        self.ema_alignment  = "MIXED"      # "BULL_STACK" / "BEAR_STACK" / "MIXED"
        self.sr_proximity   = ""           # describes nearest key level
        self.pullback_depth = 0.0          # 0–100% retracement of last swing
        self.grade          = "C"          # "A" / "B" / "C" — overall setup quality
        self.summary        = ""           # one-line human-readable read
        self.entry_advice   = ""           # specific entry instruction
        self.risk_note      = ""           # specific risk warning
        self.conf_bonus     = 0            # confidence adjustment to apply to matching patterns
        self.direction_lock = None         # None = no lock, Direction.BULLISH / BEARISH = only trade this way


def build_market_context(df: pd.DataFrame, tf: str) -> MarketContext:
    """
    Derives a full MarketContext from the last STUDY_BARS candles.
    This is the brain of the scanner — every signal passes through this.
    """
    ctx = MarketContext()
    n = len(df)
    if n < STUDY_BARS + 5:
        ctx.summary = "Insufficient bars for deep analysis."
        return ctx

    # ── Slice the study window ──────────────────────────────
    w  = df.iloc[-STUDY_BARS:]           # last 20 candles
    w3 = df.iloc[-3:]                    # last 3 candles (micro)
    H  = w["High"].values
    L  = w["Low"].values
    C  = w["Close"].values
    O  = w["Open"].values
    V  = w["Volume"].values if "Volume" in w.columns else np.ones(STUDY_BARS)

    C3 = w3["Close"].values; O3 = w3["Open"].values

    cur   = float(C[-1])
    atr   = _atr(df)
    ctx.atr = atr

    # ── 1. Recent range ─────────────────────────────────────
    ctx.recent_high  = float(np.max(H))
    ctx.recent_low   = float(np.min(L))
    ctx.recent_range = ctx.recent_high - ctx.recent_low

    # ── 2. Candle body analysis ─────────────────────────────
    bodies   = np.abs(C - O)
    ranges   = np.where(H - L > 0, H - L, 0.001)
    body_pct = bodies / ranges           # 0=doji, 1=marubozu
    ctx.avg_body_pct = float(np.mean(body_pct)) * 100

    bull_bodies = np.sum(C > O)
    bear_bodies = np.sum(C < O)
    bull_vol    = np.sum(bodies[C > O])
    bear_vol    = np.sum(bodies[C < O])
    total_vol   = bull_vol + bear_vol + 0.001

    ctx.candle_bias = float((bull_vol - bear_vol) / total_vol)  # -1 to +1

    # ── 3. Last-3 micro trend ───────────────────────────────
    last3_bull = sum(1 for i in range(3) if C3[i] > O3[i])
    last3_bear = sum(1 for i in range(3) if C3[i] < O3[i])
    if last3_bull >= 3:   ctx.last_3_bias = "STRONG_BULL"
    elif last3_bull == 2: ctx.last_3_bias = "WEAK_BULL"
    elif last3_bear >= 3: ctx.last_3_bias = "STRONG_BEAR"
    elif last3_bear == 2: ctx.last_3_bias = "WEAK_BEAR"
    else:                 ctx.last_3_bias = "NEUTRAL"

    # ── 4. Trend direction (linear regression slope) ────────
    x    = np.arange(STUDY_BARS, dtype=float)
    slope, intercept = np.polyfit(x, C, 1)
    slope_per_atr = slope / (atr + 0.001)   # normalise by ATR
    if   slope_per_atr >  0.15: ctx.trend_dir = "UP";   ctx.trend_strength = min(100, slope_per_atr * 200)
    elif slope_per_atr < -0.15: ctx.trend_dir = "DOWN"; ctx.trend_strength = min(100, abs(slope_per_atr) * 200)
    else:
        # Check if it's choppy (high range / net move)
        net_move = abs(C[-1] - C[0])
        if net_move < ctx.recent_range * 0.25:
            ctx.trend_dir = "CHOPPY"
        else:
            ctx.trend_dir = "FLAT"
        ctx.trend_strength = 0.0

    # ── 5. Momentum (slope of last 5 bars vs prior 5 bars) ──
    if STUDY_BARS >= 10:
        slope_r = np.polyfit(np.arange(5, dtype=float), C[-5:], 1)[0]
        slope_p = np.polyfit(np.arange(5, dtype=float), C[-10:-5], 1)[0]
        mom = slope_r / (atr + 0.001)
        if   mom >  0.25 and slope_r > slope_p: ctx.momentum = "STRONG_BULL"
        elif mom >  0.08:                        ctx.momentum = "WEAK_BULL"
        elif mom < -0.25 and slope_r < slope_p: ctx.momentum = "STRONG_BEAR"
        elif mom < -0.08:                        ctx.momentum = "WEAK_BEAR"
        else:                                    ctx.momentum = "NEUTRAL"

    # ── 6. Market structure ─────────────────────────────────
    _are = argrelextrema
    hh = _are(H, np.greater, order=2)[0]
    ll = _are(L, np.less,    order=2)[0]
    if len(hh) >= 2 and len(ll) >= 2:
        hh_up = H[hh[-1]] > H[hh[-2]]
        ll_up = L[ll[-1]] > L[ll[-2]]
        hh_dn = H[hh[-1]] < H[hh[-2]]
        ll_dn = L[ll[-1]] < L[ll[-2]]
        if hh_up and ll_up:
            ctx.structure = "TRENDING_UP"
        elif hh_dn and ll_dn:
            ctx.structure = "TRENDING_DOWN"
        elif (hh_dn and ll_up) or (hh_up and ll_dn):
            ctx.structure = "REVERSING"
        else:
            ctx.structure = "RANGING"
    else:
        ctx.structure = "RANGING"

    # ── 7. Volatility (ATR trend over 20 bars) ──────────────
    bar_ranges  = H - L
    rng_first10 = float(np.mean(bar_ranges[:10]))
    rng_last10  = float(np.mean(bar_ranges[10:]))
    if   rng_last10 > rng_first10 * 1.25: ctx.volatility = "EXPANDING"
    elif rng_last10 < rng_first10 * 0.80: ctx.volatility = "CONTRACTING"
    else:                                   ctx.volatility = "NORMAL"

    # ── 8. Volume trend ─────────────────────────────────────
    if "Volume" in df.columns and float(np.mean(V)) > 0:
        vol_first = float(np.mean(V[:10]))
        vol_last  = float(np.mean(V[10:]))
        last_vol  = float(V[-1])
        avg_vol   = float(np.mean(V))
        if   last_vol > avg_vol * 2.5:        ctx.volume_trend = "SPIKE"
        elif vol_last > vol_first * 1.15:     ctx.volume_trend = "RISING"
        elif vol_last < vol_first * 0.85:     ctx.volume_trend = "FALLING"
        else:                                  ctx.volume_trend = "FLAT"

    # ── 9. Wick pressure (institutional footprints) ─────────
    upper_wicks = np.array([H[i] - max(C[i], O[i]) for i in range(STUDY_BARS)])
    lower_wicks = np.array([min(C[i], O[i]) - L[i] for i in range(STUDY_BARS)])
    avg_uw = float(np.mean(upper_wicks[-10:]))
    avg_lw = float(np.mean(lower_wicks[-10:]))
    if   avg_lw > avg_uw * 1.6: ctx.wick_pressure = "BUY_PRESSURE"   # rejecting lows = buyers
    elif avg_uw > avg_lw * 1.6: ctx.wick_pressure = "SELL_PRESSURE"  # rejecting highs = sellers
    else:                        ctx.wick_pressure = "NONE"

    # ── 10. RSI ─────────────────────────────────────────────
    delta = df["Close"].diff()
    gain  = delta.clip(lower=0).rolling(14).mean()
    loss  = (-delta.clip(upper=0)).rolling(14).mean()
    rsi_s = rsi_from_averages(gain, loss)
    ctx.rsi = float(rsi_s.iloc[-1]) if not np.isnan(rsi_s.iloc[-1]) else 50.0

    # ── 11. EMA alignment ───────────────────────────────────
    e21 = float(ema_series(df["Close"],21).iloc[-1])
    e50 = float(ema_series(df["Close"],50).iloc[-1])
    e200= float(ema_series(df["Close"],200).iloc[-1])
    if   cur > e21 > e50 > e200: ctx.ema_alignment = "BULL_STACK"
    elif cur < e21 < e50 < e200: ctx.ema_alignment = "BEAR_STACK"
    elif cur > e21 and cur > e50: ctx.ema_alignment = "ABOVE_KEY_EMAS"
    elif cur < e21 and cur < e50: ctx.ema_alignment = "BELOW_KEY_EMAS"
    else:                          ctx.ema_alignment = "MIXED"

    # ── 12. Pullback depth (of last swing) ──────────────────
    if len(hh) >= 1 and len(ll) >= 1:
        swing_h = float(H[hh[-1]])
        swing_l = float(L[ll[-1]])
        rng2    = swing_h - swing_l
        if rng2 > 0:
            if ctx.trend_dir == "UP":
                ctx.pullback_depth = (swing_h - cur) / rng2 * 100
            elif ctx.trend_dir == "DOWN":
                ctx.pullback_depth = (cur - swing_l) / rng2 * 100

    # ── 13. SR proximity ────────────────────────────────────
    dist_to_high = ctx.recent_high - cur
    dist_to_low  = cur - ctx.recent_low
    if dist_to_high < atr * 0.5:
        ctx.sr_proximity = f"Near 20-bar HIGH {ctx.recent_high:.2f} ({dist_to_high:.0f} pips away) — RESISTANCE"
    elif dist_to_low < atr * 0.5:
        ctx.sr_proximity = f"Near 20-bar LOW {ctx.recent_low:.2f} ({dist_to_low:.0f} pips away) — SUPPORT"
    else:
        mid = (ctx.recent_high + ctx.recent_low) / 2
        side = "upper half" if cur > mid else "lower half"
        ctx.sr_proximity = f"Mid-range ({side}), high={ctx.recent_high:.2f} low={ctx.recent_low:.2f}"

    # ── 14. Overall grade and direction lock ────────────────
    bull_factors = 0; bear_factors = 0
    if ctx.trend_dir == "UP":                   bull_factors += 2
    if ctx.trend_dir == "DOWN":                 bear_factors += 2
    if ctx.momentum in ("STRONG_BULL","WEAK_BULL"):  bull_factors += (2 if "STRONG" in ctx.momentum else 1)
    if ctx.momentum in ("STRONG_BEAR","WEAK_BEAR"):  bear_factors += (2 if "STRONG" in ctx.momentum else 1)
    if ctx.structure == "TRENDING_UP":          bull_factors += 2
    if ctx.structure == "TRENDING_DOWN":        bear_factors += 2
    if ctx.wick_pressure == "BUY_PRESSURE":     bull_factors += 1
    if ctx.wick_pressure == "SELL_PRESSURE":    bear_factors += 1
    if ctx.ema_alignment == "BULL_STACK":       bull_factors += 2
    if ctx.ema_alignment == "BEAR_STACK":       bear_factors += 2
    if ctx.ema_alignment == "ABOVE_KEY_EMAS":   bull_factors += 1
    if ctx.ema_alignment == "BELOW_KEY_EMAS":   bear_factors += 1
    if ctx.candle_bias > 0.3:                   bull_factors += 1
    if ctx.candle_bias < -0.3:                  bear_factors += 1
    if ctx.last_3_bias in ("STRONG_BULL","WEAK_BULL"):  bull_factors += 1
    if ctx.last_3_bias in ("STRONG_BEAR","WEAK_BEAR"):  bear_factors += 1
    if ctx.rsi < 35:                            bull_factors += 1
    if ctx.rsi > 65:                            bear_factors += 1
    if ctx.volume_trend in ("RISING","SPIKE"):
        bull_factors += 1 if ctx.candle_bias > 0 else 0
        bear_factors += 1 if ctx.candle_bias < 0 else 0

    edge = abs(bull_factors - bear_factors)
    total_f = bull_factors + bear_factors
    dominant = "BULL" if bull_factors > bear_factors else "BEAR" if bear_factors > bull_factors else "NEUTRAL"

    if edge >= 5 and total_f >= 7:
        ctx.grade = "A"
        ctx.conf_bonus = 8
        ctx.direction_lock = Direction.BULLISH if dominant == "BULL" else Direction.BEARISH
    elif edge >= 3 and total_f >= 5:
        ctx.grade = "B"
        ctx.conf_bonus = 4
        ctx.direction_lock = Direction.BULLISH if dominant == "BULL" else Direction.BEARISH
    elif edge >= 1:
        ctx.grade = "C"
        ctx.conf_bonus = 0
        ctx.direction_lock = None
    else:
        ctx.grade = "C"
        ctx.conf_bonus = -5   # mixed signals = slight confidence penalty
        ctx.direction_lock = None

    # ── 15. Human-readable summary ──────────────────────────
    rsi_word = "oversold" if ctx.rsi < 35 else "overbought" if ctx.rsi > 65 else f"neutral ({ctx.rsi:.0f})"
    vol_word  = {"SPIKE":"volume spike","RISING":"rising volume","FALLING":"falling volume","FLAT":"flat volume"}[ctx.volume_trend]

    ctx.summary = (
        f"{ctx.trend_dir} trend ({ctx.structure}) | "
        f"Momentum: {ctx.momentum} | "
        f"Candle bias: {ctx.candle_bias:+.2f} ({bull_bodies}↑{bear_bodies}↓ in last 20) | "
        f"RSI {rsi_word} | {vol_word} | "
        f"EMA: {ctx.ema_alignment} | "
        f"Wick: {ctx.wick_pressure} | "
        f"Grade {ctx.grade} ({dominant} edge {edge}/{total_f})"
    )

    # ── 16. Entry and risk advice ────────────────────────────
    if ctx.grade == "A":
        if dominant == "BULL":
            ctx.entry_advice = (
                f"HIGH CONVICTION BUY. {bull_factors} bullish factors vs {bear_factors} bearish. "
                f"Last 3 candles: {ctx.last_3_bias}. Pullback depth: {ctx.pullback_depth:.0f}%. "
                f"Enter LONG on next bullish confirmation candle. "
                f"{'SL below 20-bar low ' + str(round(ctx.recent_low,2)) + '.' if dist_to_low < atr*3 else 'SL below nearest swing low.'}"
            )
        else:
            ctx.entry_advice = (
                f"HIGH CONVICTION SELL. {bear_factors} bearish factors vs {bull_factors} bullish. "
                f"Last 3 candles: {ctx.last_3_bias}. Pullback depth: {ctx.pullback_depth:.0f}%. "
                f"Enter SHORT on next bearish confirmation candle. "
                f"{'SL above 20-bar high ' + str(round(ctx.recent_high,2)) + '.' if dist_to_high < atr*3 else 'SL above nearest swing high.'}"
            )
    elif ctx.grade == "B":
        ctx.entry_advice = (
            f"GOOD SETUP — {dominant} bias. {edge} factor edge. "
            f"Wait for 1 more confirmation: {'pullback to EMA or OB zone.' if ctx.trend_dir in ('UP','DOWN') else 'S/R level rejection candle.'} "
            f"{'RSI supports entry.' if (dominant=='BULL' and ctx.rsi<50) or (dominant=='BEAR' and ctx.rsi>50) else 'RSI neutral — not ideal but acceptable.'}"
        )
    else:
        if ctx.trend_dir == "CHOPPY":
            ctx.entry_advice = "CHOPPY market — range trade only. Buy 20-bar low, sell 20-bar high. Tight stops."
        else:
            ctx.entry_advice = "MIXED signals — wait for clearer alignment. Only A/B grade setups should be taken."

    # Risk note
    if ctx.volatility == "EXPANDING":
        ctx.risk_note = "⚠ Expanding volatility — widen SL by 20% or reduce position size."
    elif ctx.volatility == "CONTRACTING":
        ctx.risk_note = "⚡ Contracting volatility — breakout imminent. Watch for volume spike direction."
    elif ctx.trend_dir == "CHOPPY":
        ctx.risk_note = "⚠ Choppy price action — avoid breakout trades, use range boundaries only."
    else:
        ctx.risk_note = f"Normal volatility (ATR={atr:.1f}). Standard position sizing."

    return ctx


def _apply_context_to_patterns(patterns: list, ctx: MarketContext) -> list:
    """
    Re-scores every pattern using the deep market context:
    - Patterns aligned with direction_lock get conf_bonus added
    - Patterns against direction_lock get confidence penalised
    - Pattern notes are prepended with the context summary
    - Patterns below 68% after adjustment are removed
    """
    upgraded = []
    for p in patterns:
        new_conf = p.confidence

        # Apply directional bonus/penalty
        if ctx.direction_lock is not None:
            if p.direction == ctx.direction_lock:
                new_conf = min(95, new_conf + ctx.conf_bonus)
            elif p.direction != Direction.NEUTRAL:
                # Against the context — penalise
                new_conf = max(0, new_conf - abs(ctx.conf_bonus) - 5)
        else:
            # No lock: mild bonus for aligned, no penalty for counter
            if ctx.candle_bias > 0.2 and p.direction == Direction.BULLISH:
                new_conf = min(95, new_conf + 2)
            elif ctx.candle_bias < -0.2 and p.direction == Direction.BEARISH:
                new_conf = min(95, new_conf + 2)

        # Boost for volume confirmation
        if ctx.volume_trend in ("RISING", "SPIKE"):
            if (ctx.candle_bias > 0 and p.direction == Direction.BULLISH) or \
               (ctx.candle_bias < 0 and p.direction == Direction.BEARISH):
                new_conf = min(95, new_conf + 3)

        # Grade A bonus for top-category patterns
        if ctx.grade == "A" and p.direction == ctx.direction_lock and p.confidence >= 75:
            new_conf = min(95, new_conf + 3)

        # Build enhanced notes: context summary first, then original notes
        context_header = (
            f"[20-BAR CONTEXT | Grade {ctx.grade}] {ctx.summary} | "
            f"{ctx.entry_advice} | {ctx.risk_note} || "
        )
        enhanced_notes = context_header + p.notes

        # Rebuild the pattern with updated confidence and notes
        upgraded.append(Pattern(
            name        = p.name,
            ptype       = p.ptype,
            direction   = p.direction,
            confidence  = round(new_conf, 1),
            timeframe   = p.timeframe,
            timestamp   = p.timestamp,
            entry       = p.entry,
            stop_loss   = p.stop_loss,
            take_profit = p.take_profit,
            notes       = enhanced_notes,
            key_levels  = p.key_levels,
        ))

    # Only keep patterns that pass the minimum threshold after context scoring
    upgraded = [p for p in upgraded if p.confidence >= 68.0]
    return sorted(upgraded, key=lambda p: p.confidence, reverse=True)


def scan_all(df, tf):
    """
    Master scanner — runs all detectors then applies deep 20-bar
    context analysis to re-score and filter every signal.
    Returns signals sorted by context-adjusted confidence.
    """
    all_patterns = []
    all_patterns += detect_candles(df, tf)
    all_patterns += detect_chart(df, tf)
    all_patterns += detect_sr(df, tf)
    all_patterns += detect_smc(df, tf)
    all_patterns += detect_bill_williams(df, tf)
    all_patterns += detect_indicators(df, tf)
    all_patterns += detect_volume(df, tf)
    if tf in ("M15", "M30", "H1", "H4", "D1"):
        all_patterns += detect_session_and_gold(df, tf)
    # Original playbook strategies
    all_patterns += detect_sr_flip(df, tf)
    all_patterns += detect_breakout_retest(df, tf)
    all_patterns += detect_ema_pullback(df, tf)
    all_patterns += detect_liquidity_sweep_reversal(df, tf)
    # Killzones, HTF Bias, Fibonacci
    all_patterns += detect_killzones(df, tf)
    if tf in ("H1", "H4", "D1"):
        all_patterns += detect_htf_bias(df, tf)
    all_patterns += detect_fibonacci(df, tf)
    # 10-bar validated strategies (v3.3.0)
    all_patterns += detect_momentum_shift(df, tf)
    all_patterns += detect_swing_failure(df, tf)
    all_patterns += detect_inside_bar_breakout(df, tf)
    all_patterns += detect_trendline_break_retest(df, tf)
    all_patterns += detect_volume_reversal_bar(df, tf)
    all_patterns += detect_triple_confluence(df, tf)
    if tf in ("M5", "M15", "M30", "H1"):
        all_patterns += detect_asian_range_fade(df, tf)
    all_patterns += detect_hh_hl_pullback(df, tf)
    # Invalid setups must not contribute to the directional arithmetic score.
    valid = [p for p in all_patterns if valid_pattern_geometry(p)]
    if len(valid) != len(all_patterns):
        warn_rate_limited(f"invalid_pattern_geometry:{tf}",
                          f"{tf}: dropped {len(all_patterns)-len(valid)} invalid detector setups")
    all_patterns = valid
    # Directional score uses only validated context/setup rows.
    all_patterns += detect_probability_score(df, tf, all_patterns)

    # ── DEEP CONTEXT ENGINE (v3.4.0) ──────────────────────────
    # Build 20-bar market context and re-score every pattern
    ctx = build_market_context(df, tf)
    all_patterns = _apply_context_to_patterns(all_patterns, ctx)

    return [p for p in all_patterns if valid_pattern_geometry(p)]


# ================================================================
#  9. PDF PLAYBOOK STRATEGIES (4 strategies from the playbook)
# ================================================================
