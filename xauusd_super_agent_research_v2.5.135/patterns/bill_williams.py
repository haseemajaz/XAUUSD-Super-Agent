"""patterns.bill_williams — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _atr, _make, _ts, np


def detect_bill_williams(df, tf):
    results = []
    if len(df) < 35: return results
    c=df["Close"]; a=_atr(df); cur=float(c.iloc[-1]); ts=_ts(df)

    def mk(name, d, conf, notes=""):
        return _make(cur, a, d, conf, tf, ts, PatternType.BILLWILLIAMS, name, notes)

    # Alligator (Jaw 13/8, Teeth 8/5, Lips 5/3)
    jaw   = c.rolling(13).mean().shift(8)
    teeth = c.rolling(8).mean().shift(5)
    lips  = c.rolling(5).mean().shift(3)
    j_v=float(jaw.iloc[-1]) if not np.isnan(jaw.iloc[-1]) else 0
    t_v=float(teeth.iloc[-1]) if not np.isnan(teeth.iloc[-1]) else 0
    l_v=float(lips.iloc[-1]) if not np.isnan(lips.iloc[-1]) else 0

    if j_v and t_v and l_v:
        mx=max(j_v,t_v,l_v); spread=(mx-min(j_v,t_v,l_v))/mx
        if spread < 0.003:
            results.append(mk("Alligator SLEEPING — DO NOT TRADE", Direction.NEUTRAL, 60,
                "Lines intertwined. RANGING market — no edge. Wait for jaw/teeth/lips to separate before entering."))
        elif l_v>t_v>j_v and cur>l_v:
            results.append(mk("Alligator EATING UP (Strong Uptrend)", Direction.BULLISH, 82,
                f"Lips({l_v:.0f})>Teeth({t_v:.0f})>Jaw({j_v:.0f}). Strong uptrend. Enter LONG on pullbacks to Lips line."))
        elif l_v<t_v<j_v and cur<l_v:
            results.append(mk("Alligator EATING DOWN (Strong Downtrend)", Direction.BEARISH, 82,
                f"Lips({l_v:.0f})<Teeth({t_v:.0f})<Jaw({j_v:.0f}). Strong downtrend. Enter SHORT on rallies to Lips line."))
        else:
            d=Direction.BULLISH if l_v>j_v else Direction.BEARISH
            results.append(mk("Alligator AWAKENING", d, 71,
                "Lines separating. Trend just starting. Enter on first pullback after separation."))

    # Awesome Oscillator
    ao_base=(df["High"]+df["Low"])/2
    ao=ao_base.rolling(5).mean()-ao_base.rolling(34).mean()
    ao_v=float(ao.iloc[-1]) if not np.isnan(ao.iloc[-1]) else 0
    ao_p=float(ao.iloc[-2]) if not np.isnan(ao.iloc[-2]) else 0

    if ao_p<0 and ao_v>=0:
        results.append(mk("AO Zero Line Cross UP", Direction.BULLISH, 77,
            "Awesome Oscillator crossed zero line upward. Momentum confirmed BULLISH. High probability setup."))
    elif ao_p>0 and ao_v<=0:
        results.append(mk("AO Zero Line Cross DOWN", Direction.BEARISH, 77,
            "Awesome Oscillator crossed zero line downward. Momentum confirmed BEARISH. High probability setup."))

    # AO Twin Peaks
    if len(ao) >= 10:
        av = ao.dropna().values
        if len(av)>=10:
            if av[-1]<0 and av[-3]<av[-1]<0:
                results.append(mk("AO Twin Peaks Bullish", Direction.BULLISH, 73,
                    "Two AO troughs below zero, second higher. Bullish reversal building."))
            if av[-1]>0 and av[-3]>av[-1]>0:
                results.append(mk("AO Twin Peaks Bearish", Direction.BEARISH, 73,
                    "Two AO peaks above zero, second lower. Bearish reversal building."))

    # BW Market Facilitation Index
    if "Volume" in df.columns and df["Volume"].sum() > 0:
        vol=df["Volume"]
        mfi_bw=(df["High"]-df["Low"])/(vol+1e-9)
        mfiv=float(mfi_bw.iloc[-1]); mfip=float(mfi_bw.iloc[-2])
        vv=float(vol.iloc[-1]); vp=float(vol.iloc[-2])
        if mfiv>mfip and vv>vp:
            results.append(mk("BW MFI Green (Trend Accelerating)", Direction.NEUTRAL, 69,
                "Both BW and volume rising. Trend accelerating — institutional flow STRONG. Follow direction."))
        elif mfiv<mfip and vv<vp:
            results.append(mk("BW MFI Fade (Trend Dying)", Direction.NEUTRAL, 59,
                "Both BW and volume falling. Trend dying. Avoid new entries — wait for reset."))
        elif mfiv>mfip and vv<vp:
            results.append(mk("BW MFI Fake (Thin Move)", Direction.NEUTRAL, 54,
                "BW up but volume down. False thin move — no institutional conviction. Wait for real follow-through."))
        elif mfiv<mfip and vv>vp:
            sq_d=Direction.BULLISH if cur>float(c.iloc[-2]) else Direction.BEARISH
            results.append(mk("BW MFI Squat (Breakout Near!)", sq_d, 75,
                "Volume up but BW down. Battle at key level — BREAKOUT IMMINENT. Go on HIGH ALERT."))

    # Fractals (swing H/L)
    H=df["High"].values; L=df["Low"].values
    if len(H)>=5:
        if H[-3]==max(H[-5:]):
            results.append(mk(f"Bear Fractal @ ${H[-3]:.2f}", Direction.NEUTRAL, 63,
                f"Swing high fractal ${H[-3]:.2f}. Nearest resistance / BSL stop-hunt target above."))
        if L[-3]==min(L[-5:]):
            results.append(mk(f"Bull Fractal @ ${L[-3]:.2f}", Direction.NEUTRAL, 63,
                f"Swing low fractal ${L[-3]:.2f}. Nearest support / SSL stop-hunt target below."))

    return results


# ================================================================
#  7. VOLUME INTELLIGENCE (OBV, Volume Spike, VWAP, MFI)
# ================================================================
