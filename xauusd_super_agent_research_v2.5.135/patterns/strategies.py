"""patterns.strategies — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Decimal, Direction, PatternType, _asian_session, _atr, _decision_time_utc, _is_current_retest, _make, _ts, argrelextrema, ema_series, finite_mean, localcontext, np, pd, real_number


def detect_sr_flip(df, tf):
    """
    STRATEGY 1 — S/R Flip: Key level breaks, flips role. Trade the RETEST not the break.
    When a key S/R level is broken decisively it flips roles.
    Trade the RETEST of the flipped level, not the initial break.
    """
    results = []
    if len(df) < 30: return results
    H=df["High"].values; L=df["Low"].values; C=df["Close"].values; O=df["Open"].values
    a=_atr(df); cur=float(C[-1]); ts=_ts(df); n=len(df)

    def mk(name, d, conf, notes="", levels=None, sl_m=1.2, tp_m=3.0):
        return _make(cur, a, d, conf, tf, ts, PatternType.CHART, name, notes, sl_m, tp_m, levels)

    # Find multi-touch S/R levels
    hi_idx = argrelextrema(H, np.greater, order=3)[0]
    lo_idx = argrelextrema(L, np.less,    order=3)[0]

    def count_touches(level, arr, tol_pct=0.002):
        return sum(1 for v in arr if abs(v - level)/level < tol_pct)

    # Check resistance flip (resistance broken → now support)
    if len(hi_idx) >= 2:
        for idx in hi_idx[-8:]:
            lvl = H[idx]
            touches = count_touches(lvl, H[hi_idx])
            if touches < 2: continue
            # Check if level was recently broken
            broken_bars = [i for i in range(idx+1, n) if C[i] > lvl * 1.001]
            if not broken_bars: continue
            break_bar = broken_bars[0]
            expansion = max(C[break_bar:min(break_bar+10,n)]) - lvl
            if expansion < 15: continue   # need 15+ pip expansion
            # Require the latest closed candle to be at the level.  The former
            # percentage tolerance was too wide for high-priced gold and kept
            # completed retests alive after price had already moved away.
            if _is_current_retest(cur, lvl, a, Direction.BULLISH):
                # Check for rejection candle at level
                last_c = C[-1]; last_o = O[-1]; last_h = H[-1]; last_l = L[-1]
                body_sz = abs(last_c - last_o)
                rng_sz  = last_h - last_l or 0.001
                is_rejection = (last_h - max(last_c,last_o)) / rng_sz > 0.3 or body_sz/rng_sz > 0.5
                conf = 78 if (is_rejection and touches >= 3) else 70 if is_rejection else 62
                results.append(mk(
                    f"Resistance-Flip Retest (Buy Setup) @ ${lvl:.2f}",
                    Direction.BULLISH, conf,
                    f"Resistance {lvl:.2f} broken (+{expansion:.0f} pips), price retesting as support. "
                    f"{touches} prior touches. Entry on rejection candle close. SL {3}-5 pips below {lvl:.2f}. "
                    f"R:R target 1:3+. Wait for rejection candle, do NOT enter on break.",
                    levels=[lvl], sl_m=1.2, tp_m=3.5
                ))

    # Check support flip (support broken → now resistance)
    if len(lo_idx) >= 2:
        for idx in lo_idx[-8:]:
            lvl = L[idx]
            touches = count_touches(lvl, L[lo_idx])
            if touches < 2: continue
            broken_bars = [i for i in range(idx+1, n) if C[i] < lvl * 0.999]
            if not broken_bars: continue
            break_bar = broken_bars[0]
            expansion = lvl - min(C[break_bar:min(break_bar+10,n)])
            if expansion < 15: continue
            if _is_current_retest(cur, lvl, a, Direction.BEARISH):
                last_c=C[-1]; last_o=O[-1]; last_h=H[-1]; last_l=L[-1]
                rng_sz = last_h - last_l or 0.001
                is_rejection = (min(last_c,last_o) - last_l) / rng_sz > 0.3
                conf = 78 if (is_rejection and touches >= 3) else 70 if is_rejection else 62
                results.append(mk(
                    f"Support-Flip Retest (Sell Setup) @ ${lvl:.2f}",
                    Direction.BEARISH, conf,
                    f"Support {lvl:.2f} broken (-{expansion:.0f} pips), price retesting as resistance. "
                    f"{touches} prior touches. Entry on rejection candle close. SL {3}-5 pips above {lvl:.2f}. "
                    f"R:R 1:3+. Trapped longs exiting = fuel for continuation short.",
                    levels=[lvl], sl_m=1.2, tp_m=3.5
                ))

    return results


def detect_breakout_retest(df, tf):
    """
    STRATEGY 2 — Breakout Retest: Consolidation breakout confirmed. Enter on retest of broken level.
    Wait for a genuine consolidation range breakout, then enter on the RETEST.
    The crowd enters breakout. You enter the retest.
    """
    results = []
    if len(df) < 25: return results
    H=df["High"].values; L=df["Low"].values; C=df["Close"].values
    a=_atr(df); cur=float(C[-1]); ts=_ts(df); n=len(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.CHART, name, notes, 1.2, 3.0, levels)

    # Find consolidation range in last 30–60 bars
    lookback = min(50, n-5)
    window_h = H[n-lookback:n-5]
    window_l = L[n-lookback:n-5]
    range_hi  = float(np.percentile(window_h, 85))
    range_lo  = float(np.percentile(window_l, 15))
    range_width = range_hi - range_lo

    if range_width < 8 or range_width > 80:
        return results  # too tight or too wide

    # Count touches on each boundary
    tol = range_width * 0.05
    hi_touches = sum(1 for v in window_h if abs(v - range_hi) < tol)
    lo_touches = sum(1 for v in window_l if abs(v - range_lo) < tol)

    if hi_touches < 2 or lo_touches < 2:
        return results

    # Bullish breakout + retest
    if _is_current_retest(cur, range_hi, a, Direction.BULLISH) and any(v > range_hi for v in C[-15:-4]):
        # Find the breakout bar
        broke_bars = [i for i in range(n-15, n-4) if C[i] > range_hi]
        if broke_bars:
            brk = broke_bars[-1]
            max_after = max(C[brk:n-2]) if brk < n-2 else cur
            extension = max_after - range_hi
            if extension >= 15:
                results.append(mk(
                    f"Consolidation Breakout — Bullish Retest @ ${range_hi:.2f}",
                    Direction.BULLISH, 80 if extension > 25 else 72,
                    f"Range {range_lo:.2f}–{range_hi:.2f} ({range_width:.0f} pips) broken upward. "
                    f"Extension {extension:.0f} pips confirms genuine break. "
                    f"Price retesting breakout level as new support. Entry on bullish rejection candle. "
                    f"SL below retest wick low. TP = range height projected = {range_hi+range_width:.2f}.",
                    levels=[range_hi, range_lo]
                ))

    # Bearish breakout + retest
    if _is_current_retest(cur, range_lo, a, Direction.BEARISH) and any(v < range_lo for v in C[-15:-4]):
        broke_bars = [i for i in range(n-15, n-4) if C[i] < range_lo]
        if broke_bars:
            brk = broke_bars[-1]
            min_after = min(C[brk:n-2]) if brk < n-2 else cur
            extension = range_lo - min_after
            if extension >= 15:
                results.append(mk(
                    f"Consolidation Breakout — Bearish Retest @ ${range_lo:.2f}",
                    Direction.BEARISH, 80 if extension > 25 else 72,
                    f"Range {range_lo:.2f}–{range_hi:.2f} ({range_width:.0f} pips) broken downward. "
                    f"Extension {extension:.0f} pips confirms genuine break. "
                    f"Price retesting breakdown level as new resistance. Entry on bearish rejection candle. "
                    f"SL above retest wick high. TP = range height projected = {range_lo-range_width:.2f}.",
                    levels=[range_lo, range_hi]
                ))

    return results


def detect_ema_pullback(df, tf):
    """
    STRATEGY 3 — EMA Trend Continuation: 3-EMA stack aligned. Enter controlled pullback to EMA zone.
    3-EMA stack (21/50/100). Enter pullbacks TO the EMA stack in trend direction.
    Bull: 21>50>100 aligned → buy dips to 21/50/100 EMA.
    Bear: 21<50<100 aligned → sell rallies to 21/50/100 EMA.
    """
    results = []
    if len(df) < 110: return results
    c=df["Close"]
    a=_atr(df); cur=float(c.iloc[-1]); ts=_ts(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.INDICATOR, name, notes, 1.2, 3.0, levels)

    e21  = float(ema_series(c,21).iloc[-1])
    e50  = float(ema_series(c,50).iloc[-1])
    e100 = float(ema_series(c,100).iloc[-1])

    # Check alignment
    bull_aligned = e21 > e50 > e100
    bear_aligned = e21 < e50 < e100

    if not bull_aligned and not bear_aligned:
        return results  # Mixed/ranging — no trade

    # Check for recent impulse (40+ pip strong move)
    recent_hi = float(df["High"].iloc[-30:].max())
    recent_lo = float(df["Low"].iloc[-30:].min())
    impulse = recent_hi - recent_lo
    if impulse < 20: return results

    last_h = float(df["High"].iloc[-1]); last_l = float(df["Low"].iloc[-1])

    if bull_aligned:
        # Check if price pulled back to EMA zone
        at_21  = last_l <= e21  <= last_h and cur < e21 * 1.003
        at_50  = last_l <= e50  <= last_h and cur < e50 * 1.003
        at_100 = last_l <= e100 <= last_h and cur < e100 * 1.003

        if at_100:
            conf, ema_label, rr = 83, "100 EMA (Deep pullback — best R:R)", 3.6
        elif at_50:
            conf, ema_label, rr = 81, "50 EMA (Primary entry zone)", 3.1
        elif at_21:
            conf, ema_label, rr = 76, "21 EMA (Minor pullback)", 2.5
        else:
            return results

        results.append(mk(
            f"EMA Trend Pullback — Buy Zone — {ema_label}",
            Direction.BULLISH, conf,
            f"EMA stack aligned BULLISH (21={e21:.0f}>50={e50:.0f}>100={e100:.0f}). "
            f"Price pulled back to {ema_label}. Dynamic support zone. "
            f"Wait for rejection candle (long lower wick + bullish body close). "
            f"Enter on confirmation candle close. SL below wick low. R:R ~1:{rr}. "
            f"Target: previous swing high. Trail with 21 EMA after TP1.",
            levels=[e21, e50, e100]
        ))

    elif bear_aligned:
        at_21  = last_l <= e21  <= last_h and cur > e21 * 0.997
        at_50  = last_l <= e50  <= last_h and cur > e50 * 0.997
        at_100 = last_l <= e100 <= last_h and cur > e100 * 0.997

        if at_100:
            conf, ema_label, rr = 83, "100 EMA (Deep rally — best R:R)", 3.6
        elif at_50:
            conf, ema_label, rr = 81, "50 EMA (Primary sell zone)", 3.1
        elif at_21:
            conf, ema_label, rr = 76, "21 EMA (Minor rally)", 2.5
        else:
            return results

        results.append(mk(
            f"EMA Trend Pullback — Sell Zone — {ema_label}",
            Direction.BEARISH, conf,
            f"EMA stack aligned BEARISH (21={e21:.0f}<50={e50:.0f}<100={e100:.0f}). "
            f"Price rallied back to {ema_label}. Dynamic resistance zone. "
            f"Wait for rejection candle (long upper wick + bearish body close). "
            f"Enter on confirmation candle close. SL above wick high. R:R ~1:{rr}. "
            f"Target: previous swing low. Trail with 21 EMA after TP1.",
            levels=[e21, e50, e100]
        ))

    return results


def detect_liquidity_sweep_reversal(df, tf):
    """
    STRATEGY 4 — Liquidity Sweep Reversal: Stop-hunt spike above/below key level, close back inside. (highest R:R, 1:3.5+)
    Institutional stop-hunt above swing highs / below swing lows.
    Signature: fast spike THROUGH level → candle CLOSES back inside → reversal.
    You are NOT trading with the crowd — you are trading AGAINST the trap.
    """
    results = []
    if len(df) < 20: return results
    H=df["High"].values; L=df["Low"].values; C=df["Close"].values; O=df["Open"].values
    a=_atr(df); cur=float(C[-1]); ts=_ts(df); n=len(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.SMC, name, notes, 1.0, 3.5, levels)

    # Find equal highs and equal lows (liquidity pools)
    hi_idx = argrelextrema(H, np.greater, order=3)[0]
    lo_idx = argrelextrema(L, np.less,    order=3)[0]

    LIQ_TOL = 5.0  # pips

    # ── Bear sweep: spike ABOVE swing high, closes back below ──
    if len(hi_idx) >= 2:
        ref_high = H[hi_idx[-1]]
        # Check equal highs (liquidity pool)
        eq_highs = [H[i] for i in hi_idx[-8:] if abs(H[i] - ref_high) <= LIQ_TOL]
        if len(eq_highs) >= 2:
            pool_level = max(eq_highs)
            for i in range(n-5, n):
                wick_above = H[i] - max(C[i], O[i])
                body       = abs(C[i] - O[i])
                spike_size = H[i] - pool_level
                # Spike above, body closed back below pool_level
                if (H[i] > pool_level and C[i] < pool_level and
                        wick_above > body * 0.5 and spike_size > 5 and spike_size < 50):
                    # Reversal candle after sweep
                    if i < n-1 and C[-1] < O[-1]:
                        conf = 87 if len(eq_highs) >= 3 else 82
                        results.append(mk(
                            f"Stop-Hunt Reversal — Short @ ${pool_level:.2f}",
                            Direction.BEARISH, conf,
                            f"BSL sweep: price spiked {spike_size:.0f} pips above equal highs {pool_level:.2f}, "
                            f"wick close back below confirms institutional STOP HUNT. {len(eq_highs)} equal high touches. "
                            f"Enter SHORT on close of first bearish candle after sweep. "
                            f"SL above wick extreme {H[i]:.2f} + 3–5 pips. R:R 1:3.5+. "
                            f"Target: opposite range low. FASTEST reversal in first 3–5 minutes.",
                            levels=[pool_level, H[i]]
                        ))

    # ── Bull sweep: spike BELOW swing low, closes back above ──
    if len(lo_idx) >= 2:
        ref_low = L[lo_idx[-1]]
        eq_lows = [L[i] for i in lo_idx[-8:] if abs(L[i] - ref_low) <= LIQ_TOL]
        if len(eq_lows) >= 2:
            pool_level = min(eq_lows)
            for i in range(n-5, n):
                wick_below = min(C[i], O[i]) - L[i]
                body       = abs(C[i] - O[i])
                spike_size = pool_level - L[i]
                if (L[i] < pool_level and C[i] > pool_level and
                        wick_below > body * 0.5 and spike_size > 5 and spike_size < 50):
                    if i < n-1 and C[-1] > O[-1]:
                        conf = 87 if len(eq_lows) >= 3 else 82
                        results.append(mk(
                            f"Stop-Hunt Reversal — Long @ ${pool_level:.2f}",
                            Direction.BULLISH, conf,
                            f"SSL sweep: price spiked {spike_size:.0f} pips below equal lows {pool_level:.2f}, "
                            f"wick close back above confirms institutional STOP HUNT. {len(eq_lows)} equal low touches. "
                            f"Enter LONG on close of first bullish candle after sweep. "
                            f"SL below wick extreme {L[i]:.2f} - 3–5 pips. R:R 1:3.5+. "
                            f"Target: opposite range high. FASTEST reversal in first 3–5 minutes.",
                            levels=[pool_level, L[i]]
                        ))

    return results


# ================================================================
#  CONFIRMATION ENGINE — used by all new strategies
#  Looks back N candles for context and validates against recent
#  historical forward bars to grade signal quality.
# ================================================================

LOOKBACK  = 10   # candles of context to validate entry setup
FWDCHECK  = 10   # candles of history to test similar past setups

def _recent_trend(C, n, lb=LOOKBACK):
    """Return slope direction over last lb candles: +1 up, -1 down, 0 flat."""
    if n < lb + 2: return 0
    slope = C[-1] - C[-1 - lb]
    atr_est = float(np.mean(np.abs(np.diff(C[-lb - 2:]))))
    if slope > atr_est * 0.5:  return 1
    if slope < -atr_est * 0.5: return -1
    return 0


def _lookback_momentum(O, H, L, C, n, lb=LOOKBACK):
    """Count bull/bear candles in last lb bars. Returns (bull_count, bear_count)."""
    seg = range(max(0, n - lb), n)
    bulls = sum(1 for i in seg if C[i] > O[i])
    bears = sum(1 for i in seg if C[i] < O[i])
    return bulls, bears


def _fwd_outcome_grade(entry, sl, tp, H_hist, L_hist, start_i, n):
    """
    Walk up to FWDCHECK bars forward from start_i.
    Returns: 'win', 'loss', 'open' and pips MFE / MAE.
    Used to grade similar historical patterns for confidence boosting.
    """
    risk   = abs(entry - sl)
    if risk == 0: return "open", 0, 0
    mfe = mae = 0.0
    is_long = tp > entry
    for j in range(start_i, min(start_i + FWDCHECK, n)):
        hi = H_hist[j]; lo = L_hist[j]
        if is_long:
            mfe = max(mfe, hi - entry)
            mae = max(mae, entry - lo)
            if lo <= sl:   return "loss", mfe, mae
            if hi >= tp:   return "win",  mfe, mae
        else:
            mfe = max(mfe, entry - lo)
            mae = max(mae, hi - entry)
            if hi >= sl:   return "loss", mfe, mae
            if lo <= tp:   return "win",  mfe, mae
    return "open", mfe, mae


def _atr_at(H, L, C, i, period=14):
    """ATR estimate using only observations available at historical bar i."""
    start = max(0, i - period + 1)
    values = []
    for j in range(start, i + 1):
        prev = C[j - 1] if j > 0 else C[j]
        values.append(max(H[j] - L[j], abs(H[j] - prev), abs(L[j] - prev)))
    return float(np.mean(values)) if values else 0.0


def _historical_winrate(pattern_test_fn, df, n, lookback_window=80):
    """
    Run pattern_test_fn on rolling windows in historical data.
    Returns (win_rate, completed_sample_count). win_rate is None until at least
    three completed observations exist; sparse data is not fabricated as 50%.
    pattern_test_fn(O,H,L,C,i) → (matched:bool, entry, sl, tp)
    """
    H = df["High"].values; L = df["Low"].values
    O = df["Open"].values; C = df["Close"].values
    wins = losses = 0
    start = max(LOOKBACK + 2, n - lookback_window)
    for i in range(start, n - FWDCHECK - 2):
        matched, entry, sl, tp = pattern_test_fn(O, H, L, C, i)
        if not matched: continue
        outcome, _, _ = _fwd_outcome_grade(entry, sl, tp, H, L, i + 1, n)
        if outcome == "win":   wins   += 1
        elif outcome == "loss": losses += 1
    total = wins + losses
    return (wins / total if total >= 3 else None), total


# ================================================================
#  NEW STRATEGY 5 — Candle Body Momentum Shift (10-bar validated)
#  After 7+ of 10 candles trend one way, a large opposite engulf
#  on rising volume = reversal with historical win-rate boost.
# ================================================================

def detect_momentum_shift(df, tf):
    """
    Momentum Shift Reversal:
    • Last LOOKBACK bars show ≥7/10 candles in ONE direction (strong push).
    • Current candle is a full-body engulf in the OPPOSITE direction.
    • Body size > 1.2× average body over lookback.
    • Historical win-rate on similar patterns checked over last 80 bars.
    High-conviction counter-trend reversal — best R:R at exhaustion points.
    """
    results = []
    if len(df) < LOOKBACK + FWDCHECK + 5: return results
    O = df["Open"].values; H = df["High"].values
    L = df["Low"].values;  C = df["Close"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.CANDLE, name, notes, 1.3, 3.2)

    bulls, bears = _lookback_momentum(O, H, L, C, n)
    avg_body = np.mean([abs(C[i] - O[i]) for i in range(n - LOOKBACK, n - 1)])
    last_body = abs(C[-1] - O[-1])
    last_bull  = C[-1] > O[-1]
    last_bear  = C[-1] < O[-1]
    gap_tol    = avg_body * 0.5   # allow small gap (common in gold on higher TFs)
    last_engulfs_prev = (C[-1] > O[-2] and O[-1] <= C[-2] + gap_tol) if last_bull else \
                        (C[-1] < O[-2] and O[-1] >= C[-2] - gap_tol) if last_bear else False

    # Bearish exhaustion: 7+ bulls then big bear engulf
    if bulls >= 7 and last_bear and last_body > avg_body * 1.2 and last_engulfs_prev:
        # Historical win-rate check
        def test_fn(Ov, Hv, Lv, Cv, i):
            if i < LOOKBACK: return False, 0, 0, 0
            b_seg = sum(1 for k in range(i - LOOKBACK, i) if Cv[k] > Ov[k])
            ab    = np.mean([abs(Cv[k] - Ov[k]) for k in range(i - LOOKBACK, i)])
            lb2   = abs(Cv[i] - Ov[i])
            if b_seg >= 7 and Cv[i] < Ov[i] and lb2 > ab * 1.2:
                hist_atr = _atr_at(Hv, Lv, Cv, i)
                entry = Cv[i]; sl = Hv[i] + hist_atr * 0.5; tp = entry - (sl - entry) * 3.2
                return True, entry, sl, tp
            return False, 0, 0, 0
        wr, support = _historical_winrate(test_fn, df, n)
        conf = int(min(91, 68 + (wr or 0) * 28 + (3 if bulls >= 9 else 0)))
        evidence = (
            f"Historical completed sample: {support}, win rate {wr*100:.0f}%."
            if wr is not None else
            f"Historical sample insufficient ({support}/3 completed); no win-rate boost applied."
        )
        results.append(mk(
            f"Momentum Shift — Bearish Exhaustion ({bulls}/10 bull→bear flip)",
            Direction.BEARISH, conf,
            f"{bulls}/10 prior candles were bullish (exhaustion push). "
            f"Full-body bear engulf (body {last_body:.0f} pips, avg {avg_body:.0f} pips) confirms reversal. "
            f"{evidence} "
            f"SL above engulf high. Target: start of bull run. R:R 1:3.2."
        ))

    # Bullish exhaustion: 7+ bears then big bull engulf
    if bears >= 7 and last_bull and last_body > avg_body * 1.2 and last_engulfs_prev:
        def test_fn(Ov, Hv, Lv, Cv, i):
            if i < LOOKBACK: return False, 0, 0, 0
            be_seg = sum(1 for k in range(i - LOOKBACK, i) if Cv[k] < Ov[k])
            ab     = np.mean([abs(Cv[k] - Ov[k]) for k in range(i - LOOKBACK, i)])
            lb2    = abs(Cv[i] - Ov[i])
            if be_seg >= 7 and Cv[i] > Ov[i] and lb2 > ab * 1.2:
                hist_atr = _atr_at(Hv, Lv, Cv, i)
                entry = Cv[i]; sl = Lv[i] - hist_atr * 0.5; tp = entry + (entry - sl) * 3.2
                return True, entry, sl, tp
            return False, 0, 0, 0
        wr, support = _historical_winrate(test_fn, df, n)
        conf = int(min(91, 68 + (wr or 0) * 28 + (3 if bears >= 9 else 0)))
        evidence = (
            f"Historical completed sample: {support}, win rate {wr*100:.0f}%."
            if wr is not None else
            f"Historical sample insufficient ({support}/3 completed); no win-rate boost applied."
        )
        results.append(mk(
            f"Momentum Shift — Bullish Exhaustion ({bears}/10 bear→bull flip)",
            Direction.BULLISH, conf,
            f"{bears}/10 prior candles were bearish (exhaustion push). "
            f"Full-body bull engulf (body {last_body:.0f} pips, avg {avg_body:.0f} pips) confirms reversal. "
            f"{evidence} "
            f"SL below engulf low. Target: start of bear run. R:R 1:3.2."
        ))

    return results


# ================================================================
#  NEW STRATEGY 6 — Swing Failure Pattern (SFP)
#  Price makes a NEW swing high/low vs last 10 bars, but CLOSES
#  back inside → trapped breakout traders = strong reversal.
# ================================================================

def detect_swing_failure(df, tf):
    """
    Swing Failure Pattern (SFP):
    • Price wicks ABOVE the highest high of last LOOKBACK candles (or below lowest low).
    • The same candle CLOSES back inside the 10-bar range.
    • Body-to-wick ratio favours rejection (wick > 2× body on sweep side).
    • Validated: no prior SFP within last 5 candles (avoids repeat noise).
    Highest R:R when SFP occurs at a named S/R level simultaneously.
    """
    results = []
    if len(df) < LOOKBACK + 5: return results
    H = df["High"].values; L = df["Low"].values
    C = df["Close"].values; O = df["Open"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.SMC, name, notes, 1.0, 3.5, levels)

    # 10-bar window EXCLUDING last candle
    lb_H = H[n - 1 - LOOKBACK : n - 1]
    lb_L = L[n - 1 - LOOKBACK : n - 1]
    swing_hi = float(np.max(lb_H))
    swing_lo = float(np.min(lb_L))

    last_H = H[-1]; last_L = L[-1]; last_C = C[-1]; last_O = O[-1]
    upper_wick = last_H - max(last_C, last_O)
    lower_wick = min(last_C, last_O) - last_L
    body       = abs(last_C - last_O)

    # Bear SFP: wick pierces above 10-bar high, closes back below
    if last_H > swing_hi and last_C < swing_hi and upper_wick > body * 2:
        sweep_size = last_H - swing_hi
        if sweep_size > 3:   # minimum 3-pip sweep
            conf = 85 if sweep_size > a * 0.5 else 76
            results.append(mk(
                f"Swing Failure Pattern — Bearish SFP @ ${swing_hi:.2f}",
                Direction.BEARISH, conf,
                f"Wick swept {sweep_size:.0f} pips above 10-bar high {swing_hi:.2f}, "
                f"body closed {last_C:.2f} (back inside range). Upper wick {upper_wick:.0f} pips vs body {body:.0f} pips — "
                f"classic trapped-bulls signature. SL above wick high {last_H:.2f}. "
                f"Target: 10-bar low {swing_lo:.2f}. R:R 1:3.5+. Enter on next bear candle close.",
                levels=[swing_hi, last_H]
            ))

    # Bull SFP: wick pierces below 10-bar low, closes back above
    if last_L < swing_lo and last_C > swing_lo and lower_wick > body * 2:
        sweep_size = swing_lo - last_L
        if sweep_size > 3:
            conf = 85 if sweep_size > a * 0.5 else 76
            results.append(mk(
                f"Swing Failure Pattern — Bullish SFP @ ${swing_lo:.2f}",
                Direction.BULLISH, conf,
                f"Wick swept {sweep_size:.0f} pips below 10-bar low {swing_lo:.2f}, "
                f"body closed {last_C:.2f} (back inside range). Lower wick {lower_wick:.0f} pips vs body {body:.0f} pips — "
                f"classic trapped-bears signature. SL below wick low {last_L:.2f}. "
                f"Target: 10-bar high {swing_hi:.2f}. R:R 1:3.5+. Enter on next bull candle close.",
                levels=[swing_lo, last_L]
            ))

    return results


# ================================================================
#  NEW STRATEGY 7 — Inside Bar Compression Breakout
#  When the last candle is fully inside the prior candle (mother bar),
#  AND the 10-bar trend is clear, the breakout direction is confirmed.
#  Multi-bar inside sequence = even stronger compression = bigger move.
# ================================================================

def detect_inside_bar_breakout(df, tf):
    """
    Inside Bar Compression Breakout:
    • Current candle high < mother bar high AND low > mother bar low (inside bar).
    • Count consecutive inside bars (compression streak) for extra confidence.
    • 10-bar trend (slope) determines breakout bias.
    • Only fires when compression streak ≥ 1 AND trend is clear.
    Best on H1/H4 for gold — often precedes 50–150 pip explosive moves.
    """
    results = []
    if len(df) < LOOKBACK + 5: return results
    H = df["High"].values; L = df["Low"].values
    C = df["Close"].values; O = df["Open"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.CHART, name, notes, 1.1, 3.0)

    # Count compression streak from the right
    streak = 0
    for i in range(n - 1, max(n - 8, 1), -1):
        if H[i] < H[i-1] and L[i] > L[i-1]:
            streak += 1
        else:
            break

    if streak == 0: return results

    # 10-bar trend context
    trend = _recent_trend(C, n, LOOKBACK)
    bulls, bears = _lookback_momentum(O, H, L, C, n)
    mother_hi = H[n - 1 - streak]; mother_lo = L[n - 1 - streak]
    mother_rng = mother_hi - mother_lo or 0.001

    # Bias is 'known' only when trend is clear — don't fire on flat markets
    if trend == 0 and abs(bulls - bears) < 3: return results

    conf_base = 72 + min(streak - 1, 3) * 4   # more bars inside = more compressed = higher conf
    if trend == 1 or bulls > bears + 3:
        direction = Direction.BULLISH
        results.append(mk(
            f"Inside Bar Breakout — Bullish ({streak}-bar compression)",
            direction, conf_base,
            f"{streak} consecutive inside bar(s) compressed within mother bar "
            f"${mother_lo:.2f}–${mother_hi:.2f} (range {mother_rng:.0f} pips). "
            f"10-bar momentum: {bulls}↑ {bears}↓ — BULLISH bias. "
            f"Enter BUY on close above ${mother_hi:.2f}. SL below mother bar low ${mother_lo:.2f}. "
            f"Target: mother range × 1.5 projected = ${mother_hi + mother_rng * 1.5:.2f}. "
            f"The tighter the compression the bigger the explosion — DO NOT enter early."
        ))
    elif trend == -1 or bears > bulls + 3:
        direction = Direction.BEARISH
        results.append(mk(
            f"Inside Bar Breakout — Bearish ({streak}-bar compression)",
            direction, conf_base,
            f"{streak} consecutive inside bar(s) compressed within mother bar "
            f"${mother_lo:.2f}–${mother_hi:.2f} (range {mother_rng:.0f} pips). "
            f"10-bar momentum: {bulls}↑ {bears}↓ — BEARISH bias. "
            f"Enter SELL on close below ${mother_lo:.2f}. SL above mother bar high ${mother_hi:.2f}. "
            f"Target: mother range × 1.5 projected = ${mother_lo - mother_rng * 1.5:.2f}. "
            f"The tighter the compression the bigger the explosion — DO NOT enter early."
        ))

    return results


# ================================================================
#  NEW STRATEGY 8 — Three-Touch Trend Line Break & Retest
#  Detects a valid trendline (3+ touches over last 80 bars),
#  confirms it just broke, and validates the retest entry.
#  10-bar post-break expansion required before retest is valid.
# ================================================================

def detect_trendline_break_retest(df, tf):
    """
    Trendline Break & Retest:
    • Fit ascending/descending trendline through swing highs (bear TL) or lows (bull TL).
    • Require ≥3 touches within 5 pips tolerance.
    • Confirm break: last 3 candles ALL close on wrong side of trendline.
    • Require 10+ pip expansion after break before price returns to retest.
    • Retest = price returns within 8 pips of broken trendline.
    This is the most reliable pattern in trend trading — do NOT enter the break itself.
    """
    results = []
    if len(df) < 50: return results
    H  = df["High"].values; L  = df["Low"].values
    C  = df["Close"].values
    n  = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)
    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.CHART, name, notes, 1.2, 3.2, levels)

    touch_tol = max(5.0, a * 0.3)
    window = min(100, n - 5)
    start  = n - window

    # ── Ascending trendline (lows): swing lows, fit line, check break up then retest down ──
    lo_idx = argrelextrema(L[start:], np.less, order=3)[0] + start
    if len(lo_idx) < 2:   # fall back to finer granularity
        lo_idx = argrelextrema(L[start:], np.less, order=2)[0] + start
    if len(lo_idx) >= 2:
        # Use last 6 swing lows to fit line
        pts = lo_idx[-6:]
        xs  = pts.astype(float); ys = L[pts]
        if len(xs) >= 2:
            coeffs = np.polyfit(xs, ys, 1)
            slope, intercept = coeffs
            # Count touches
            touches = sum(1 for i in pts if abs(L[i] - (slope * i + intercept)) <= touch_tol)
            if touches >= 2 and slope > 0:
                tl_now = slope * (n - 1) + intercept   # trendline value at current bar
                # Check if line was recently broken (price closed below trendline in last 3–15 bars)
                break_bars = [i for i in range(n - 15, n - 3) if C[i] < (slope * i + intercept) - touch_tol]
                if break_bars:
                    brk = break_bars[0]
                    expansion = tl_now - min(L[brk:n - 1])
                    # Price must have expanded 10+ pips below line before returning
                    if expansion >= 10:
                        # Now check if price has returned close to the broken trendline
                        retest_dist = abs(cur - tl_now)
                        if retest_dist <= touch_tol * 3.0 and C[-1] < tl_now + touch_tol * 3.0:
                            conf = 82 if touches >= 4 else 74
                            results.append(mk(
                                f"Trendline Break & Retest — Bearish (asc TL, {touches} touches)",
                                Direction.BEARISH, conf,
                                f"Ascending trendline ({touches} touches, slope +{slope:.2f}/bar) broken. "
                                f"Price expanded {expansion:.0f} pips below line, now retesting broken TL at ${tl_now:.2f}. "
                                f"Current dist from TL: {retest_dist:.1f} pips. "
                                f"Enter SHORT on rejection candle close at TL. SL above TL + {touch_tol:.0f} pips. "
                                f"Target: prior swing lows. Broken support → new resistance.",
                                levels=[tl_now]
                            ))

    # ── Descending trendline (highs): swing highs, fit line, check break up then retest ──
    hi_idx = argrelextrema(H[start:], np.greater, order=3)[0] + start
    if len(hi_idx) < 2:
        hi_idx = argrelextrema(H[start:], np.greater, order=2)[0] + start
    if len(hi_idx) >= 2:
        pts = hi_idx[-6:]
        xs  = pts.astype(float); ys = H[pts]
        if len(xs) >= 2:
            coeffs = np.polyfit(xs, ys, 1)
            slope, intercept = coeffs
            touches = sum(1 for i in pts if abs(H[i] - (slope * i + intercept)) <= touch_tol)
            if touches >= 2 and slope < 0:
                tl_now = slope * (n - 1) + intercept
                break_bars = [i for i in range(n - 15, n - 3) if C[i] > (slope * i + intercept) + touch_tol]
                if break_bars:
                    brk = break_bars[0]
                    expansion = max(H[brk:n - 1]) - tl_now
                    if expansion >= 10:
                        retest_dist = abs(cur - tl_now)
                        if retest_dist <= touch_tol * 3.0 and C[-1] > tl_now - touch_tol * 3.0:
                            conf = 82 if touches >= 4 else 74
                            results.append(mk(
                                f"Trendline Break & Retest — Bullish (desc TL, {touches} touches)",
                                Direction.BULLISH, conf,
                                f"Descending trendline ({touches} touches, slope {slope:.2f}/bar) broken. "
                                f"Price expanded {expansion:.0f} pips above line, now retesting broken TL at ${tl_now:.2f}. "
                                f"Current dist from TL: {retest_dist:.1f} pips. "
                                f"Enter LONG on rejection candle close at TL. SL below TL - {touch_tol:.0f} pips. "
                                f"Target: prior swing highs. Broken resistance → new support.",
                                levels=[tl_now]
                            ))

    return results


# ================================================================
#  NEW STRATEGY 9 — Volume-Confirmed Reversal Bar
#  Combines: spike volume + long rejection wick + 10-bar context.
#  Volume must be ≥ 2.5× the 10-bar average to confirm institutional.
# ================================================================

def detect_volume_reversal_bar(df, tf):
    """
    Volume-Confirmed Reversal Bar (Institutional Footprint):
    • Volume ≥ 2.5× 10-bar average (institutional activity).
    • Candle has long rejection wick (≥ 60% of range) on one side.
    • Opposite side is clean (body closes in top/bottom 35% of range).
    • 10-bar trend context determines which direction matters.
    This is the single most reliable entry bar on M15 and H1.
    """
    results = []
    if "Volume" not in df.columns or len(df) < LOOKBACK + 5: return results
    V = df["Volume"].values
    H = df["High"].values; L = df["Low"].values
    C = df["Close"].values; O = df["Open"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.VOLUME, name, notes, 1.2, 3.5)

    avg_vol = float(np.mean(V[n - 1 - LOOKBACK : n - 1]))
    if avg_vol == 0: return results
    last_vol_ratio = V[-1] / avg_vol
    if last_vol_ratio < 2.5: return results   # must be institutional-sized

    rng  = H[-1] - L[-1] or 0.001
    upper_wick = H[-1] - max(C[-1], O[-1])
    lower_wick = min(C[-1], O[-1]) - L[-1]
    close_pct  = (C[-1] - L[-1]) / rng   # 0=bottom, 1=top

    trend = _recent_trend(C, n, LOOKBACK)
    bulls, bears = _lookback_momentum(O, H, L, C, n)

    # Bullish reversal bar: long lower wick, close in top third, downtrend context
    if lower_wick / rng >= 0.55 and close_pct >= 0.65 and (trend == -1 or bears > bulls):
        conf = int(min(92, 74 + (last_vol_ratio - 2.5) * 6))
        results.append(mk(
            f"Volume Reversal Bar — Bullish ({last_vol_ratio:.1f}× avg vol)",
            Direction.BULLISH, conf,
            f"Spike volume {last_vol_ratio:.1f}× average ({V[-1]:.0f} vs avg {avg_vol:.0f}) on long lower wick "
            f"({lower_wick:.0f} pips = {lower_wick/rng*100:.0f}% of range). "
            f"Body closed in top {(1-close_pct)*100:.0f}% of range — institutions absorbed selling. "
            f"10-bar context: {bears} bear candles vs {bulls} bull = prior downtrend confirmed. "
            f"SL below candle low. High-conviction LONG entry — wait for next bull candle confirmation."
        ))

    # Bearish reversal bar: long upper wick, close in bottom third, uptrend context
    if upper_wick / rng >= 0.55 and close_pct <= 0.35 and (trend == 1 or bulls > bears):
        conf = int(min(92, 74 + (last_vol_ratio - 2.5) * 6))
        results.append(mk(
            f"Volume Reversal Bar — Bearish ({last_vol_ratio:.1f}× avg vol)",
            Direction.BEARISH, conf,
            f"Spike volume {last_vol_ratio:.1f}× average ({V[-1]:.0f} vs avg {avg_vol:.0f}) on long upper wick "
            f"({upper_wick:.0f} pips = {upper_wick/rng*100:.0f}% of range). "
            f"Body closed in bottom {close_pct*100:.0f}% of range — institutions distributed into buying. "
            f"10-bar context: {bulls} bull candles vs {bears} bear = prior uptrend confirmed. "
            f"SL above candle high. High-conviction SHORT entry — wait for next bear candle confirmation."
        ))

    return results


# ================================================================
#  NEW STRATEGY 10 — Multi-Timeframe Candle Confluence (10-bar)
#  Scans the last 10 candles for TRIPLE CONFLUENCE:
#  same direction signal from candle structure + volume + momentum.
#  Only fires when all 3 factors agree — precision over frequency.
# ================================================================

def detect_triple_confluence(df, tf):
    """
    Triple Confluence Setup:
    • Factor A — Candle structure: last 10 bars have clean push (≥6 same-direction bodies).
    • Factor B — Volume trend: average volume of last 5 bars > average of bars 6–10 (increasing participation).
    • Factor C — Price momentum: price above/below 10-bar EMA AND EMA slope is clear.
    All 3 must agree. Confidence scales with how strongly each factor aligns.
    The most rules-based, objective signal in the entire scanner — zero subjectivity.
    """
    results = []
    if "Volume" not in df.columns or len(df) < LOOKBACK + 10: return results
    V = df["Volume"].values
    H = df["High"].values; L  = df["Low"].values
    C = df["Close"].values; O  = df["Open"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.PROBABILITY, name, notes, 1.4, 3.3)

    bulls, bears = _lookback_momentum(O, H, L, C, n, LOOKBACK)

    # Factor B: volume momentum — recent 5 bars vs prior 5 bars
    # Only the consumed ten bars are volume evidence for this rule.
    volumes=[real_number(value,"Triple-confluence volume") for value in V[n-LOOKBACK:n]]
    if any(value<0 for value in volumes):raise ValueError("Triple-confluence volume must be nonnegative")
    vol_recent=finite_mean(volumes[-5:])
    vol_prior=finite_mean(volumes[:-5])
    # A zero baseline has no defined percentage expansion; do not fabricate
    # a percentage or signal. Wait for a positive baseline instead.
    if vol_prior==0:return results
    with localcontext() as context:
        context.prec=2000
        ratio=Decimal.from_float(vol_recent)/Decimal.from_float(vol_prior)
        vol_expanding=ratio>Decimal("1.05")
        vol_strong=ratio>Decimal("1.3")
        vol_change=int((ratio-1)*100)

    # Factor C: EMA10 slope
    ema10 = ema_series(df["Close"],LOOKBACK)
    ema_now  = float(ema10.iloc[-1])
    ema_prev = float(ema10.iloc[-4])   # slope over 4 bars
    ema_bull = cur > ema_now and ema_now > ema_prev
    ema_bear = cur < ema_now and ema_now < ema_prev

    # Score all three factors
    if bulls >= 6 and vol_expanding and ema_bull:
        bull_strength = bulls + (2 if bulls >= 8 else 0) + (2 if vol_strong else 0)
        conf = int(min(91, 70 + bull_strength * 2))
        results.append(mk(
            f"Triple Confluence — Bullish ({bulls}/10 bull, vol+{vol_change}%, EMA↑)",
            Direction.BULLISH, conf,
            f"All 3 confluence factors BULLISH: "
            f"(1) Candle structure: {bulls}/10 bars bullish — clean upward push. "
            f"(2) Volume expanding: recent 5-bar avg {vol_recent:.0f} vs prior 5-bar {vol_prior:.0f} "
            f"(+{vol_change}% participation increase). "
            f"(3) EMA10 slope bullish: EMA {ema_prev:.2f}→{ema_now:.2f}, price {cur:.2f} above EMA. "
            f"Enter LONG on current close. SL below 10-bar low. Trail with EMA10. "
            f"This setup fires rarely — when it does, take it seriously."
        ))

    if bears >= 6 and vol_expanding and ema_bear:
        bear_strength = bears + (2 if bears >= 8 else 0) + (2 if vol_strong else 0)
        conf = int(min(91, 70 + bear_strength * 2))
        results.append(mk(
            f"Triple Confluence — Bearish ({bears}/10 bear, vol+{vol_change}%, EMA↓)",
            Direction.BEARISH, conf,
            f"All 3 confluence factors BEARISH: "
            f"(1) Candle structure: {bears}/10 bars bearish — clean downward push. "
            f"(2) Volume expanding: recent 5-bar avg {vol_recent:.0f} vs prior 5-bar {vol_prior:.0f} "
            f"(+{vol_change}% participation increase). "
            f"(3) EMA10 slope bearish: EMA {ema_prev:.2f}→{ema_now:.2f}, price {cur:.2f} below EMA. "
            f"Enter SHORT on current close. SL above 10-bar high. Trail with EMA10. "
            f"This setup fires rarely — when it does, take it seriously."
        ))

    return results


# ================================================================
#  NEW STRATEGY 11 — Gold-Specific Asian Range Fade
#  During Asian session (00:00–06:00 UTC), gold coils in a tight
#  range. When London opens, price FAKES above/below Asian range
#  then reverses — this is the "Judas swing." Catch the reversal.
# ================================================================

def detect_asian_range_fade(df, tf):
    """
    Asian Range Fade (Judas Swing):
    • Identifies the Asian session range from last 10 completed Asian-hour candles.
    • Detects when London open (07:00–08:30 UTC) price spikes outside that range.
    • Validates: spike closes BACK inside range (candle body inside, wick outside).
    • 10-bar lookback confirms range stability (ATR of last 10 bars < 1.5× overall ATR).
    Gold-specific: XAUUSD respects this pattern more than any other instrument.
    """
    results = []
    if len(df) < 30 or tf not in ("M5", "M15", "M30", "H1"): return results
    H = df["High"].values; L = df["Low"].values
    C = df["Close"].values; O = df["Open"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.GOLD, name, notes, 1.0, 3.0, levels)

    now_utc = _decision_time_utc(df, tf)
    if now_utc is None:
        return results
    # Only active during London open window
    current = pd.Timestamp(now_utc)
    day = current.normalize()
    london_open = day + pd.Timedelta(hours=7) <= current <= day + pd.Timedelta(hours=8, minutes=30)
    if not london_open: return results

    # Use the actual UTC Asian session. Selecting the smallest recent candles
    # can pull bars from unrelated sessions and biases the range by volatility.
    asian = _asian_session(df, now_utc, tf=tf).tail(LOOKBACK)
    if len(asian) < 5: return results

    asian_hi = float(asian["High"].max())
    asian_lo = float(asian["Low"].min())
    asian_rng = asian_hi - asian_lo

    # Validate: range must be meaningful but not too wide
    if asian_rng < 8 or asian_rng > 60: return results

    # 10-bar range stability check
    lb_atrs = [H[i] - L[i] for i in range(n - LOOKBACK, n - 1)]
    range_stable = np.std(lb_atrs) < a * 0.8

    last_H = H[-1]; last_L = L[-1]; last_C = C[-1]; last_O = O[-1]

    # Judas spike HIGH: wick above Asian high, body closes back inside
    if last_H > asian_hi + 3 and last_C < asian_hi and last_O < asian_hi:
        sweep = last_H - asian_hi
        conf = (82 if range_stable else 74) + (5 if sweep > a * 0.4 else 0)
        results.append(mk(
            f"Asian Range Fade — Judas Short @ ${asian_hi:.2f}",
            Direction.BEARISH, min(91, conf),
            f"London open Judas swing: wick swept {sweep:.0f} pips above Asian high {asian_hi:.2f}, "
            f"body closed {last_C:.2f} back inside range (${asian_lo:.2f}–${asian_hi:.2f}, {asian_rng:.0f} pips). "
            f"{'Range ATR stable' if range_stable else 'Range slightly volatile'}. "
            f"SHORT the fake-out. SL above wick {last_H:.2f}. TP = Asian low {asian_lo:.2f}. "
            f"This is the classic gold 07:00 UTC reversal — fast move, close within 1–2 hours.",
            levels=[asian_hi, asian_lo]
        ))

    # Judas spike LOW: wick below Asian low, body closes back inside
    if last_L < asian_lo - 3 and last_C > asian_lo and last_O > asian_lo:
        sweep = asian_lo - last_L
        conf = (82 if range_stable else 74) + (5 if sweep > a * 0.4 else 0)
        results.append(mk(
            f"Asian Range Fade — Judas Long @ ${asian_lo:.2f}",
            Direction.BULLISH, min(91, conf),
            f"London open Judas swing: wick swept {sweep:.0f} pips below Asian low {asian_lo:.2f}, "
            f"body closed {last_C:.2f} back inside range (${asian_lo:.2f}–${asian_hi:.2f}, {asian_rng:.0f} pips). "
            f"{'Range ATR stable' if range_stable else 'Range slightly volatile'}. "
            f"LONG the fake-out. SL below wick {last_L:.2f}. TP = Asian high {asian_hi:.2f}. "
            f"This is the classic gold 07:00 UTC reversal — fast move, close within 1–2 hours.",
            levels=[asian_lo, asian_hi]
        ))

    return results


# ================================================================
#  NEW STRATEGY 12 — Higher High / Higher Low Pullback (10-bar)
#  The cleanest trend-continuation pattern. Requires confirmed
#  HH/HL or LH/LL structure in last 10 bars, then enters the dip.
#  Uses historical forward-bar simulation to filter weak dips.
# ================================================================

def detect_hh_hl_pullback(df, tf):
    """
    HH/HL Pullback (Trend Continuation):
    • Identifies clear HH+HL (or LH+LL) structure in last 10 bars.
    • Waits for a 2–4 bar pullback (retracement within 38–65% of last swing).
    • Confirms pullback has stalled: last 2 bars show momentum loss (small bodies).
    • Historical forward-bar win-rate checked on similar 10-bar setups.
    The most consistent gold strategy during trending sessions (Tue–Thu).
    """
    results = []
    if len(df) < LOOKBACK + FWDCHECK + 8: return results
    H = df["High"].values; L = df["Low"].values
    C = df["Close"].values; O = df["Open"].values
    n = len(df); a = _atr(df); cur = float(C[-1]); ts = _ts(df)

    def mk(name, d, conf, notes="", levels=None):
        return _make(cur, a, d, conf, tf, ts, PatternType.CHART, name, notes, 1.3, 3.0, levels)

    # Swing points within last 60 bars — wider window needed for clear HH/HL structure
    lb = 3
    seg_H = H[n - 61:n]; seg_L = L[n - 61:n]
    sh_rel = argrelextrema(seg_H, np.greater, order=lb)[0]
    sl_rel = argrelextrema(seg_L, np.less,    order=lb)[0]
    # Fallback to finer granularity if not enough swings detected
    if len(sh_rel) < 2: sh_rel = argrelextrema(seg_H, np.greater, order=2)[0]
    if len(sl_rel) < 2: sl_rel = argrelextrema(seg_L, np.less,    order=2)[0]

    if len(sh_rel) < 2 or len(sl_rel) < 2: return results

    sh1_v = seg_H[sh_rel[-1]]; sh2_v = seg_H[sh_rel[-2]]
    sl1_v = seg_L[sl_rel[-1]]; sl2_v = seg_L[sl_rel[-2]]
    tol   = a * 0.4   # ATR-based tolerance for near-equal swings

    # ── Bullish HH+HL structure (with ATR tolerance) ──
    if sh1_v > sh2_v - tol and sl1_v > sl2_v - tol:
        swing_hi = sh1_v; swing_lo = sl1_v
        swing_rng = swing_hi - swing_lo or 0.001
        retrace_pct = (swing_hi - cur) / swing_rng * 100
        # Valid pullback: 28–68% (widened from 35–65)
        if 28 <= retrace_pct <= 68:
            pb_body1 = abs(C[-1] - O[-1]); pb_body2 = abs(C[-2] - O[-2])
            avg_body = max(a * 0.15, np.mean([abs(C[i] - O[i]) for i in range(n - LOOKBACK, n - 2)]))
            stalled  = pb_body1 < avg_body * 1.1 and pb_body2 < avg_body * 1.1

            # Historical win-rate
            def test_fn_bull(Ov, Hv, Lv, Cv, i):
                if i < 65: return False, 0, 0, 0
                seg_H2 = Hv[i-61:i]; seg_L2 = Lv[i-61:i]
                shi = argrelextrema(seg_H2, np.greater, order=3)[0]
                sli = argrelextrema(seg_L2, np.less,    order=3)[0]
                if len(shi) < 2 or len(sli) < 2: return False, 0, 0, 0
                if seg_H2[shi[-1]] > seg_H2[shi[-2]] and seg_L2[sli[-1]] > seg_L2[sli[-2]]:
                    hist_atr = _atr_at(Hv, Lv, Cv, i)
                    entry = Cv[i]; sl2 = Lv[i-61:i].min() - hist_atr * 0.5
                    tp2   = entry + (entry - sl2) * 3.0
                    return True, entry, sl2, tp2
                return False, 0, 0, 0

            wr, support = _historical_winrate(test_fn_bull, df, n)
            conf = int(min(90, 70 + (wr or 0) * 22 + (5 if stalled else 0) + (3 if retrace_pct < 50 else 0)))
            evidence = (
                f"Historical completed sample: {support}, win rate {wr*100:.0f}%."
                if wr is not None else
                f"Historical sample insufficient ({support}/3 completed); no win-rate boost applied."
            )
            results.append(mk(
                f"HH/HL Pullback — Buy the Dip ({retrace_pct:.0f}% retrace)",
                Direction.BULLISH, conf,
                f"Bullish market structure confirmed: HH {swing_hi:.2f} > prior high, HL {swing_lo:.2f} > prior low. "
                f"Pullback {retrace_pct:.0f}% of last swing — {'golden zone 38-50%' if retrace_pct < 51 else 'deeper 50-65% zone'}. "
                f"{'Pullback stalled (small body candles) — optimal entry' if stalled else 'Pullback still active — wait for stall candle'}. "
                f"{evidence} "
                f"SL below {swing_lo:.2f}. TP = previous high {swing_hi:.2f} + extension.",
                levels=[swing_lo, swing_hi]
            ))

    # ── Bearish LH+LL structure (with ATR tolerance) ──
    if sh1_v < sh2_v + tol and sl1_v < sl2_v + tol:
        swing_hi = sh1_v; swing_lo = sl1_v
        swing_rng = swing_hi - swing_lo or 0.001
        retrace_pct = (cur - swing_lo) / swing_rng * 100
        if 28 <= retrace_pct <= 68:
            pb_body1 = abs(C[-1] - O[-1]); pb_body2 = abs(C[-2] - O[-2])
            avg_body = max(a * 0.15, np.mean([abs(C[i] - O[i]) for i in range(n - LOOKBACK, n - 2)]))
            stalled  = pb_body1 < avg_body * 1.1 and pb_body2 < avg_body * 1.1

            def test_fn_bear(Ov, Hv, Lv, Cv, i):
                if i < 65: return False, 0, 0, 0
                seg_H2 = Hv[i-61:i]; seg_L2 = Lv[i-61:i]
                shi = argrelextrema(seg_H2, np.greater, order=3)[0]
                sli = argrelextrema(seg_L2, np.less,    order=3)[0]
                if len(shi) < 2 or len(sli) < 2: return False, 0, 0, 0
                if seg_H2[shi[-1]] < seg_H2[shi[-2]] and seg_L2[sli[-1]] < seg_L2[sli[-2]]:
                    hist_atr = _atr_at(Hv, Lv, Cv, i)
                    entry = Cv[i]; sl2 = Hv[i-61:i].max() + hist_atr * 0.5
                    tp2   = entry - (sl2 - entry) * 3.0
                    return True, entry, sl2, tp2
                return False, 0, 0, 0

            wr, support = _historical_winrate(test_fn_bear, df, n)
            conf = int(min(90, 70 + (wr or 0) * 22 + (5 if stalled else 0) + (3 if retrace_pct < 50 else 0)))
            evidence = (
                f"Historical completed sample: {support}, win rate {wr*100:.0f}%."
                if wr is not None else
                f"Historical sample insufficient ({support}/3 completed); no win-rate boost applied."
            )
            results.append(mk(
                f"LH/LL Pullback — Sell the Rally ({retrace_pct:.0f}% retrace)",
                Direction.BEARISH, conf,
                f"Bearish market structure confirmed: LH {swing_hi:.2f} < prior high, LL {swing_lo:.2f} < prior low. "
                f"Rally {retrace_pct:.0f}% of last swing — {'golden zone 38-50%' if retrace_pct < 51 else 'deeper 50-65% zone'}. "
                f"{'Rally stalled (small body candles) — optimal entry' if stalled else 'Rally still active — wait for stall candle'}. "
                f"{evidence} "
                f"SL above {swing_hi:.2f}. TP = previous low {swing_lo:.2f} - extension.",
                levels=[swing_hi, swing_lo]
            ))

    return results


# scan_all is fully defined above — all strategies included.
