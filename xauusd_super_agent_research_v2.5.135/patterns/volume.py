"""patterns.volume — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Decimal, Direction, PatternType, _atr, _make, _ts, finite_mean, localcontext, math, money_flow_index, np, pd, real_number, weighted_price_mean


def _volume_frame(df):
    """Owned consumed HLCV values, not timestamp/finality or broker attestation."""
    required=("High","Low","Close","Volume")
    if df.columns.has_duplicates or not set(required).issubset(df.columns):
        raise ValueError("Volume analysis requires unique HLCV columns")
    values={}
    for key in required:
        col=df[key]
        if col.dtype.kind in ('i','u','f'):array=col.to_numpy(dtype=float,copy=True)
        else:array=np.asarray([real_number(x,"Volume analysis "+key) for x in col],dtype=float)
        if not np.isfinite(array).all() or (array<0 if key=="Volume" else array<=0).any():
            raise ValueError("Volume analysis requires finite positive prices and nonnegative volumes")
        values[key]=array
    if ((values['High']<values['Low'])|(values['Close']>values['High'])|(values['Close']<values['Low'])).any():
        raise ValueError("Invalid volume-analysis HLC geometry")
    return pd.DataFrame(values,index=df.index.copy())


def detect_volume(df, tf):
    results=[]
    if not isinstance(df,pd.DataFrame):raise ValueError("Volume analysis requires a DataFrame")
    if "Volume" not in df.columns or df.empty:return results
    df=_volume_frame(df)
    c=df['Close'];v=df['Volume'];n=len(df)
    if not (v>0).any():return results
    a=_atr(df);cur=float(c.iloc[-1]);ts=_ts(df)

    def mk(name,d,conf,notes=""):
        return _make(cur,a,d,conf,tf,ts,PatternType.VOLUME,name,notes)

    # Only the last five signed increments determine this comparison. Avoid
    # integer cumulative overflow and loss of small moves against a huge prefix.
    if n>=6:
        with localcontext() as context:
            context.prec=2000
            change=Decimal(0)
            for i in range(n-5,n):
                direction=1 if c.iloc[i]>c.iloc[i-1] else -1 if c.iloc[i]<c.iloc[i-1] else 0
                change+=direction*Decimal.from_float(float(v.iloc[i]))
        price_up=cur>float(c.iloc[-6]);price_down=cur<float(c.iloc[-6])
        if price_up and change<0:
            results.append(mk("OBV Bearish Divergence",Direction.BEARISH,83,
                "Price rising but OBV falling. Institutional DISTRIBUTION — smart money SELLING into the rally. High-probability reversal."))
        elif price_down and change>0:
            results.append(mk("OBV Bullish Divergence",Direction.BULLISH,83,
                "Price falling but OBV rising. Institutional ACCUMULATION — smart money BUYING the dip. High-probability reversal."))
        elif change>0:
            results.append(mk("OBV Rising (Accumulation)",Direction.BULLISH,67,
                "OBV trending up. Smart money accumulating. Supports LONG bias."))
        elif change<0:
            results.append(mk("OBV Falling (Distribution)",Direction.BEARISH,67,
                "OBV trending down. Smart money distributing. Supports SHORT bias."))
        # Zero flow is neither accumulation nor distribution/divergence.

    if n>20:
        with localcontext() as context:
            context.prec=2000
            window=[Decimal.from_float(float(x)) for x in v.iloc[-20:]]
            mean=sum(window,Decimal(0))/len(window)
            variance=sum(((x-mean)**2 for x in window),Decimal(0))/(len(window)-1)
            deviation=variance.sqrt()
            vz=float((window[-1]-mean)/deviation) if deviation else 0.
        pmv=(cur-float(c.iloc[-2]))/float(c.iloc[-2])
        if vz>2.0:
            d=Direction.BULLISH if pmv>0 else Direction.BEARISH if pmv<0 else Direction.NEUTRAL
            activity=('INSTITUTIONAL BUYING' if d==Direction.BULLISH else
                      'INSTITUTIONAL SELLING' if d==Direction.BEARISH else
                      'Activity spike without a close-price change; no directional volume bias')
            results.append(mk(f"Volume Spike ({vz:.1f}σ)",d,min(int(60+vz*5),89),
                f"Volume {vz:.1f}× above avg. {activity} detected."))

    typical=[finite_mean(row) for row in zip(df['High'],df['Low'],c)]
    vwap=weighted_price_mean(typical,v)
    with localcontext() as context:
        context.prec=2000
        dpct=(Decimal.from_float(cur)-Decimal.from_float(vwap))/Decimal.from_float(vwap)*100
    d=Direction.BULLISH if cur>vwap else Direction.BEARISH if cur<vwap else Direction.NEUTRAL
    if d==Direction.NEUTRAL:
        note=f"Price at VWAP ${vwap:.2f} ({dpct:+.1f}%). No directional VWAP bias."
    else:
        note=(f"Price {'above' if cur>vwap else 'below'} VWAP ${vwap:.2f} ({dpct:+.1f}%). "
              f"Institutional {'LONG' if cur>vwap else 'SHORT'} bias. VWAP = {'support' if cur>vwap else 'resistance'}.")
    results.append(mk("VWAP Position",d,67,note))
    if abs(dpct)>1:
        results.append(mk("VWAP Extended — Mean Reversion Risk",Direction.BEARISH if cur>vwap else Direction.BULLISH,68,
            f"Price {abs(dpct):.1f}% from VWAP — extended. Do not chase. VWAP acts as magnet — mean reversion likely."))

    flow=money_flow_index(df['High'],df['Low'],c,v)
    if n>=14:
        mv=float(flow.iloc[-1]);mp=float(flow.iloc[-2]) if n>14 else math.nan
        if mv<20:
            results.append(mk("MFI Oversold",Direction.BULLISH,75,
                f"MFI={mv:.1f}<20. Volume-weighted oversold — stronger than RSI. High probability bounce."))
        elif mv>80:
            results.append(mk("MFI Overbought",Direction.BEARISH,75,
                f"MFI={mv:.1f}>80. Volume-weighted overbought — stronger than RSI. High probability pullback."))
        if n>=6 and math.isfinite(mp):
            if cur>float(c.iloc[-6]) and mv<mp:
                results.append(mk("MFI Bearish Divergence",Direction.BEARISH,80,
                    f"Price up but MFI falling ({mp:.1f}→{mv:.1f}). Volume not confirming rally — reversal signal."))
            elif cur<float(c.iloc[-6]) and mv>mp:
                results.append(mk("MFI Bullish Divergence",Direction.BULLISH,80,
                    f"Price down but MFI rising ({mp:.1f}→{mv:.1f}). Volume not confirming drop — reversal signal."))
    return results


# ================================================================
#  8. SESSION, GOLD-SPECIFIC & MARKET INTELLIGENCE
# ================================================================
