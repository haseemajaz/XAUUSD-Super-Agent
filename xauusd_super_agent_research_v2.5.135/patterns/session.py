"""patterns.session — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _asian_session, _atr, _decision_time_utc, _make, _ts, _utc_session, nested_failure, pd


def detect_session_and_gold(df, tf):
    results = []
    if len(df) < 20: return results
    a=_atr(df); cur=float(df["Close"].iloc[-1]); ts=_ts(df)
    now_utc = _decision_time_utc(df, tf)
    if now_utc is None:
        return results
    utch=now_utc.hour; wd=now_utc.weekday()

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.SESSION, name, notes)

    # Session
    if 7 <= utch < 9:
        results.append(mk("London Open Session", Direction.NEUTRAL, 76,
            "07-09 UTC: HIGHEST volume. Watch for Judas Swing first — sweep Asian H or L then REVERSE direction. Best entry of day."))
    elif 9 <= utch < 12:
        results.append(mk("London Session (Outside Opening Window)", Direction.NEUTRAL, 28,
            "09-12 UTC: London continues after the opening killzone. This context alone is not an entry; require normal confirmation and risk gates."))
    elif 12 <= utch < 17:
        results.append(mk("London/NY Overlap (Peak Liquidity)", Direction.NEUTRAL, 82,
            "12-17 UTC: Maximum liquidity. Institutional activity peak. Apply normal risk gates; liquidity alone is not an entry."))
    elif 17 <= utch < 21:
        results.append(mk("NY Session", Direction.NEUTRAL, 70,
            "17-21 UTC: Good volume. Watch for continuation from London direction."))
    elif utch >= 22 or utch < 7:
        results.append(mk("Asian Session (Consolidation)", Direction.NEUTRAL, 48,
            "22-07 UTC: Low volatility. Gold forming Asian range H/L = day's liquidity targets. Trade small or avoid."))
    else:
        results.append(mk("Dead Zone (Avoid Trading)", Direction.NEUTRAL, 28,
            "21-22 UTC: Minimum volume. Spreads widening. DO NOT take new trades."))

    # Day of Week profile
    day_profiles = {
        0: ("Monday", 35, "Accumulation/Range day. Low reliability. Wait for direction."),
        1: ("Tuesday", 78, "BEST DAY — Judas Swing: sweeps Monday range then real weekly move. London open = prime entry."),
        2: ("Wednesday", 55, "News risk. Often continues Tuesday direction OR reverses on FOMC. Reduce size."),
        3: ("Thursday", 72, "2nd best day. Delivery day — continuation of weekly direction."),
        4: ("Friday", 38, "Trap & Reverse. Often reverses earlier week move. Reduce size or skip."),
        5: ("Saturday", 10, "Weekend — market closed. DO NOT TRADE."),
        6: ("Sunday", 20, "Sunday open gaps. Wait for Monday to assess direction."),
    }
    dname, dconf, dnote = day_profiles.get(wd, ("Unknown", 50, ""))
    results.append(mk(f"Day Profile: {dname}", Direction.NEUTRAL, dconf, dnote))

    # ICT Weekly Template
    weekly_notes = {
        1: "TUESDAY DELIVERY — Watch for a Monday-range sweep, then require confirmation and normal risk gates.",
        2: "WEDNESDAY — Continue Tuesday direction unless major news overrides.",
        3: "THURSDAY DELIVERY — Second strongest setup day. Late corrective entries.",
        4: "FRIDAY TRAP — Weekly highs/lows being swept. Lock in profits, reduce new entries.",
    }
    if wd in weekly_notes:
        results.append(mk(f"ICT Weekly Template: {dname}", Direction.NEUTRAL, 68, weekly_notes[wd]))

    # Asian Range & Judas Swing
    try:
        asian_df = _asian_session(df, now_utc, tf=tf)
        if len(asian_df) >= 3:
            ah = float(asian_df["High"].max()); al = float(asian_df["Low"].min())
            if cur > ah:
                results.append(mk("Judas Swing: Above Asian High", Direction.BEARISH, 79,
                    f"Price swept Asian HIGH {ah:.2f}. Classic Judas Swing — expect REVERSAL DOWN. Enter SHORT on next bearish confirmation."))
            elif cur < al:
                results.append(mk("Judas Swing: Below Asian Low", Direction.BULLISH, 79,
                    f"Price swept Asian LOW {al:.2f}. Classic Judas Swing — expect REVERSAL UP. Enter LONG on next bullish confirmation."))
            else:
                results.append(mk(f"Inside Asian Range ({al:.0f}–{ah:.0f})", Direction.NEUTRAL, 58,
                    f"Price inside Asian range. Day's liquidity targets: HIGH {ah:.2f} | LOW {al:.2f}. Price will hunt one of these."))
    except Exception as exc:
        nested_failure("Asian session", exc)

    # Gold daily range context
    try:
        dr = float(df["High"].iloc[-50:].max() - df["Low"].iloc[-50:].min())
        if dr < 20:
            results.append(mk("Gold Compressed — Breakout Alert", Direction.NEUTRAL, 66,
                f"Range only ${dr:.0f} — well below normal $40-80. Volatility expansion imminent. Watch for volume spike + direction."))
        elif dr > 120:
            results.append(mk("Gold High Volatility — Widen SL", Direction.NEUTRAL, 53,
                f"Daily range ${dr:.0f} — above normal. Possible news catalyst. Widen SL to 100+ pips or sit out."))
    except Exception as exc:
        nested_failure("Gold range", exc)

    # Gold minimum SL reminder
    a_val = _atr(df)
    if a_val < 15:
        results.append(mk("Gold SL Warning: ATR Too Tight", Direction.NEUTRAL, 45,
            f"ATR={a_val:.1f} — below gold minimum 30-pip SL. Auto-SL may be too tight. Minimum SL for gold = 30 pips."))

    return results



# ================================================================
#  10. LONDON & NEW YORK KILLZONES (ICT — highest probability windows)
# ================================================================

def detect_killzones(df, tf):
    """
    ICT Killzones: specific time windows where institutional order flow
    is strongest. These are THE highest-probability entry windows for gold.
    London: 07:00-09:00 UTC  |  NY: 12:00-14:00 UTC
    """
    results = []
    if len(df) < 20: return results
    a = _atr(df); cur = float(df["Close"].iloc[-1]); ts = _ts(df)
    now_utc = _decision_time_utc(df, tf)
    if now_utc is None:
        return results
    utch = now_utc.hour; utcm = now_utc.minute

    def mk(name, d, conf, notes="", sl_m=1.5, tp_m=3.5):
        return _make(cur, a, d, conf, tf, ts, PatternType.KILLZONE, name, notes, sl_m, tp_m)

    # ── London Killzone (07:00–09:00 UTC) ─────────────────────
    if 7 <= utch < 9:
        mins_in = (utch - 7) * 60 + utcm
        urgency = "OPENING" if mins_in < 20 else "ACTIVE" if mins_in < 80 else "CLOSING"

        # Asian range sweep setup — most powerful London setup
        try:
            asian = _asian_session(df, now_utc, tf=tf)
            if len(asian) >= 5:
                ah = float(asian["High"].max())
                al = float(asian["Low"].min())
                ar = ah - al

                # Price just swept Asian high → expect reversal down
                if cur > ah and cur < ah + ar * 0.3:
                    results.append(mk(
                        f"London KZ — Swept Asian High ({urgency})",
                        Direction.BEARISH, 88,
                        f"PRIME ICT SETUP. Price swept Asian HIGH {ah:.2f} in London KZ. "
                        f"Institutional stop-hunt complete. Enter SHORT on first bearish M1/M5 candle. "
                        f"SL above sweep high. Target: Asian LOW {al:.2f} or lower. "
                        f"R:R typically 1:3–1:5. Time remaining in KZ: {120-mins_in}min.",
                        sl_m=1.2, tp_m=3.5
                    ))
                # Price just swept Asian low → expect reversal up
                elif cur < al and cur > al - ar * 0.3:
                    results.append(mk(
                        f"London KZ — Swept Asian Low ({urgency})",
                        Direction.BULLISH, 88,
                        f"PRIME ICT SETUP. Price swept Asian LOW {al:.2f} in London KZ. "
                        f"Institutional stop-hunt complete. Enter LONG on first bullish M1/M5 candle. "
                        f"SL below sweep low. Target: Asian HIGH {ah:.2f} or higher. "
                        f"R:R typically 1:3–1:5. Time remaining in KZ: {120-mins_in}min.",
                        sl_m=1.2, tp_m=3.5
                    ))
                # Price inside Asian range → watch for the sweep
                else:
                    bias_note = f"Asian range {al:.2f}–{ah:.2f} ({ar:.0f} pips). "
                    if cur > (ah + al) / 2:
                        results.append(mk(
                            f"London KZ — Watch for SSL Sweep ({urgency})",
                            Direction.BULLISH, 72,
                            bias_note + f"Price in upper half. London likely to SWEEP LOW {al:.2f} first, "
                            f"then reverse UP. Wait for the sweep — do NOT buy yet.",
                            sl_m=1.5, tp_m=3.0
                        ))
                    else:
                        results.append(mk(
                            f"London KZ — Watch for BSL Sweep ({urgency})",
                            Direction.BEARISH, 72,
                            bias_note + f"Price in lower half. London likely to SWEEP HIGH {ah:.2f} first, "
                            f"then reverse DOWN. Wait for the sweep — do NOT sell yet.",
                            sl_m=1.5, tp_m=3.0
                        ))
        except Exception as exc:
            nested_failure("London killzone", exc)
            results.append(mk(
                f"London Killzone Active ({urgency})",
                Direction.NEUTRAL, 70,
                f"07-09 UTC: Prime institutional window. {120-mins_in}min remaining. "
                f"Watch for Asian range sweep then reversal entry."
            ))

    # ── New York Killzone (12:00–14:00 UTC) ───────────────────
    elif 12 <= utch < 14:
        mins_in = (utch - 12) * 60 + utcm
        urgency = "OPENING" if mins_in < 15 else "ACTIVE" if mins_in < 90 else "CLOSING"

        # NY typically continues or reverses London direction
        # Look at London session candles for direction
        try:
            current = pd.Timestamp(now_utc)
            london_start = current.normalize() + pd.Timedelta(hours=7)
            london_end = min(
                current,
                current.normalize() + pd.Timedelta(hours=12),
            )
            london = _utc_session(
                df, london_start.to_pydatetime(), london_end.to_pydatetime(), tf=tf
            )

            if len(london) >= 5:
                lo = float(london["Low"].min())
                hi = float(london["High"].max())
                mid = (lo + hi) / 2
                london_bull = float(london["Close"].iloc[-1]) > float(london["Open"].iloc[0])

                if london_bull and cur > mid:
                    results.append(mk(
                        f"NY KZ — London Continuation Long ({urgency})",
                        Direction.BULLISH, 80,
                        f"London session was BULLISH ({lo:.2f}→{hi:.2f}). NY open continuing same direction. "
                        f"Buy dips to London midpoint {mid:.2f}. SL below London low {lo:.2f}. "
                        f"Target: London high + equal distance. {120-mins_in}min remaining in KZ.",
                        sl_m=1.5, tp_m=3.0
                    ))
                elif not london_bull and cur < mid:
                    results.append(mk(
                        f"NY KZ — London Continuation Short ({urgency})",
                        Direction.BEARISH, 80,
                        f"London session was BEARISH ({hi:.2f}→{lo:.2f}). NY open continuing same direction. "
                        f"Sell rallies to London midpoint {mid:.2f}. SL above London high {hi:.2f}. "
                        f"Target: London low - equal distance. {120-mins_in}min remaining in KZ.",
                        sl_m=1.5, tp_m=3.0
                    ))
                else:
                    # NY reversing London — classic NY reversal
                    results.append(mk(
                        f"NY KZ — Potential London Reversal ({urgency})",
                        Direction.NEUTRAL, 68,
                        "Price moving against London direction. Possible NY reversal setup. "
                        "Wait for strong confirmation candle before entry. High R:R if confirmed.",
                        sl_m=1.5, tp_m=3.5
                    ))
        except Exception as exc:
            nested_failure("New York killzone", exc)
            results.append(mk(
                f"New York Killzone Active ({urgency})",
                Direction.NEUTRAL, 73,
                f"12-14 UTC: NY power hour. {120-mins_in}min remaining. "
                f"Best continuation or reversal setups of NY session."
            ))

    # ── Pre-London setup warning (06:30–07:00 UTC) ───────────
    elif utch == 6 and utcm >= 30:
        results.append(mk(
            "Pre-London Alert — KZ Opens in < 30min",
            Direction.NEUTRAL, 65,
            "London Killzone opens in under 30 minutes. "
            "Note the Asian range high/low NOW — these are today's liquidity targets. "
            "Be ready to trade the sweep + reversal at 07:00 UTC."
        ))

    # ── Pre-NY setup warning (11:30–12:00 UTC) ───────────────
    elif utch == 11 and utcm >= 30:
        results.append(mk(
            "Pre-NY Alert — KZ Opens in < 30min",
            Direction.NEUTRAL, 62,
            "NY Killzone opens in under 30 minutes. "
            "Assess London direction now. Prepare for NY continuation or reversal trade."
        ))

    return results


# ================================================================
#  11. HTF DAILY BIAS (D1 + H4 direction before M15/M5 entries)
# ================================================================
