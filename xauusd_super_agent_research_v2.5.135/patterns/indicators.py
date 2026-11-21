"""patterns.indicators — split from patterns.py in v2.5.137 (Step 5a).
Behaviour is unchanged; patterns/__init__ re-exports the full
public surface so `import patterns` keeps working."""
from .core import Direction, PatternType, _atr, _make, _ts, adx_components, ema_series, nested_failure, np, rsi_from_averages, signed_ema_series


def detect_indicators(df, tf):
    results = []
    c=df["Close"]; a=_atr(df); cur=float(c.iloc[-1]); ts=_ts(df)

    def mk(name, d, conf, notes="", sl_m=1.5, tp_m=3.0):
        return _make(cur, a, d, conf, tf, ts, PatternType.INDICATOR, name, notes, sl_m, tp_m)

    # EMAs
    ema8  = ema_series(c,8)
    ema21 = ema_series(c,21)
    ema50 = ema_series(c,50)
    ema200= ema_series(c,200)
    e8,e21,e50,e200 = float(ema8.iloc[-1]),float(ema21.iloc[-1]),float(ema50.iloc[-1]),float(ema200.iloc[-1])
    e8p,e21p = float(ema8.iloc[-2]),float(ema21.iloc[-2])

    if e8>e21>e50>e200:
        results.append(mk("EMA Bullish Stack (8>21>50>200)", Direction.BULLISH, 77,
            f"Perfect uptrend: EMA8={e8:.0f}>EMA21={e21:.0f}>EMA50={e50:.0f}>EMA200={e200:.0f}. Trade LONG dips only."))
    elif e8<e21<e50<e200:
        results.append(mk("EMA Bearish Stack (8<21<50<200)", Direction.BEARISH, 77,
            f"Perfect downtrend: EMA8={e8:.0f}<EMA21={e21:.0f}<EMA50={e50:.0f}<EMA200={e200:.0f}. Trade SHORT rallies only."))

    if e8p<e21p and e8>e21:
        results.append(mk("EMA 8/21 Golden Cross", Direction.BULLISH, 78,
            f"EMA8 crossed ABOVE EMA21. Short-term bullish momentum. Stronger if above EMA50={e50:.0f}."))
    elif e8p>e21p and e8<e21:
        results.append(mk("EMA 8/21 Death Cross", Direction.BEARISH, 78,
            f"EMA8 crossed BELOW EMA21. Short-term bearish momentum. Stronger if below EMA50={e50:.0f}."))

    if cur > e200*1.005:
        results.append(mk("Price Above EMA200", Direction.BULLISH, 65,
            f"Above long-term EMA200={e200:.0f}. HTF bullish bias confirmed."))
    elif cur < e200*0.995:
        results.append(mk("Price Below EMA200", Direction.BEARISH, 65,
            f"Below long-term EMA200={e200:.0f}. HTF bearish bias confirmed."))

    # RSI
    delta = c.diff()
    gain  = delta.clip(lower=0).rolling(14).mean()
    loss  = (-delta.clip(upper=0)).rolling(14).mean()
    rsi_s = rsi_from_averages(gain, loss)
    rsi   = float(rsi_s.iloc[-1]) if not np.isnan(rsi_s.iloc[-1]) else 50
    rsip  = float(rsi_s.iloc[-2]) if not np.isnan(rsi_s.iloc[-2]) else rsi

    if rsi < 30:
        results.append(mk("RSI Oversold", Direction.BULLISH, 72, f"RSI={rsi:.1f}<30. Oversold — bounce likely. Check for price divergence."))
    elif rsi > 70:
        results.append(mk("RSI Overbought", Direction.BEARISH, 72, f"RSI={rsi:.1f}>70. Overbought — pullback likely. Check for price divergence."))
    if rsip < 30 and rsi >= 30:
        results.append(mk("RSI Oversold Exit", Direction.BULLISH, 78, f"RSI crossed above 30 from {rsip:.1f}. Bullish momentum confirmed. Enter LONG."))
    elif rsip > 70 and rsi <= 70:
        results.append(mk("RSI Overbought Exit", Direction.BEARISH, 78, f"RSI crossed below 70 from {rsip:.1f}. Bearish momentum confirmed. Enter SHORT."))

    # RSI Divergence
    if len(c) >= 20:
        ph1=float(df["High"].iloc[-5:].max()); ph2=float(df["High"].iloc[-15:-5].max())
        rh1=float(rsi_s.iloc[-5:].max());     rh2=float(rsi_s.iloc[-15:-5].max())
        if ph1>ph2 and rh1<rh2:
            results.append(mk("RSI Bearish Divergence", Direction.BEARISH, 81,
                "Price higher high but RSI lower high. Hidden selling pressure — reversal likely."))
        pl1=float(df["Low"].iloc[-5:].min());  pl2=float(df["Low"].iloc[-15:-5].min())
        rl1=float(rsi_s.iloc[-5:].min());      rl2=float(rsi_s.iloc[-15:-5].min())
        if pl1<pl2 and rl1>rl2:
            results.append(mk("RSI Bullish Divergence", Direction.BULLISH, 81,
                "Price lower low but RSI higher low. Hidden buying pressure — reversal likely."))

    # MACD
    ema12 = ema_series(c,12)
    ema26 = ema_series(c,26)
    macd  = ema12-ema26; sig_l = signed_ema_series(macd,9); hist = macd-sig_l
    hv = float(hist.iloc[-1]); hp = float(hist.iloc[-2])
    if hv > 0 and hp <= 0:
        results.append(mk("MACD Bullish Crossover", Direction.BULLISH, 75, f"MACD crossed above signal. Hist={hv:.2f}. Upward momentum confirmed."))
    elif hv < 0 and hp >= 0:
        results.append(mk("MACD Bearish Crossover", Direction.BEARISH, 75, f"MACD crossed below signal. Hist={hv:.2f}. Downward momentum confirmed."))

    # Bollinger Bands
    sma20=c.rolling(20).mean(); std20=c.rolling(20).std()
    upper=float((sma20+2*std20).iloc[-1]); lower=float((sma20-2*std20).iloc[-1]); mid=float(sma20.iloc[-1])
    bw = (upper-lower)/mid if mid>0 else 0
    if cur < lower:
        results.append(mk("BB Lower Band Touch", Direction.BULLISH, 69, f"Price below lower BB {lower:.2f}. Statistically oversold. Mean reversion to {mid:.2f}."))
    elif cur > upper:
        results.append(mk("BB Upper Band Touch", Direction.BEARISH, 69, f"Price above upper BB {upper:.2f}. Statistically overbought. Mean reversion to {mid:.2f}."))
    if bw < 0.015:
        results.append(mk("BB Squeeze (Breakout Imminent)", Direction.NEUTRAL, 67, f"Bandwidth={bw:.3f}. Extreme compression — BIG MOVE coming. Watch volume direction."))

    # Stochastic
    lo14=df["Low"].rolling(14).min(); hi14=df["High"].rolling(14).max()
    k=(100*(c-lo14)/(hi14-lo14+1e-9))
    d=k.rolling(3).mean()
    kv,dv,kp,dp = float(k.iloc[-1]),float(d.iloc[-1]),float(k.iloc[-2]),float(d.iloc[-2])
    if kv<20 and dv<20 and kp<=dp and kv>dv:
        results.append(mk("Stoch Bullish Cross (Oversold)", Direction.BULLISH, 76, f"Stoch %K={kv:.1f} crossed above %D in oversold zone. Strong buy confirmation."))
    elif kv>80 and dv>80 and kp>=dp and kv<dv:
        results.append(mk("Stoch Bearish Cross (Overbought)", Direction.BEARISH, 76, f"Stoch %K={kv:.1f} crossed below %D in overbought zone. Strong sell confirmation."))

    # CCI
    tp_s=(df["High"]+df["Low"]+df["Close"])/3
    mad=tp_s.rolling(14).apply(lambda x: np.abs(x-x.mean()).mean())
    cci_s=(tp_s-tp_s.rolling(14).mean())/(0.015*mad.replace(0,np.nan))
    cci=float(cci_s.iloc[-1]) if not np.isnan(cci_s.iloc[-1]) else 0
    if cci<-100:
        results.append(mk("CCI Oversold", Direction.BULLISH, 68, f"CCI={cci:.0f}<-100. Oversold — reversal zone."))
    elif cci>100:
        results.append(mk("CCI Overbought", Direction.BEARISH, 68, f"CCI={cci:.0f}>100. Overbought — reversal zone."))

    # ADX
    try:
        parts=adx_components(df["High"],df["Low"],df["Close"],14)
        adx=float(parts['adx'].iloc[-1])
        dip_v=float(parts['dip'].iloc[-1]);din_v=float(parts['din'].iloc[-1])
        if adx>25:
            td=Direction.BULLISH if dip_v>din_v else Direction.BEARISH
            results.append(mk(f"ADX Strong Trend ({adx:.0f})", td, 73,
                f"ADX={adx:.0f}>25. {'BULL' if dip_v>din_v else 'BEAR'} trend confirmed. +DI={dip_v:.0f} -DI={din_v:.0f}. Trade WITH trend."))
        elif adx<20:
            results.append(mk("ADX Weak/Ranging", Direction.NEUTRAL, 55, f"ADX={adx:.0f}<20. No trend. Use S/R, avoid breakout trades."))
    except Exception as exc:
        nested_failure("ADX", exc)

    # Ichimoku
    if len(c)>=52:
        tenkan=(df["High"].rolling(9).max()+df["Low"].rolling(9).min())/2
        kijun=(df["High"].rolling(26).max()+df["Low"].rolling(26).min())/2
        tv,kv2=float(tenkan.iloc[-1]),float(kijun.iloc[-1])
        tp2,kp2=float(tenkan.iloc[-2]),float(kijun.iloc[-2])
        if tp2<kp2 and tv>kv2:
            results.append(mk("Ichimoku TK Cross Bullish", Direction.BULLISH, 79,
                f"Tenkan crossed above Kijun. T={tv:.0f} K={kv2:.0f}. Bullish. Confirm: price above cloud."))
        elif tp2>kp2 and tv<kv2:
            results.append(mk("Ichimoku TK Cross Bearish", Direction.BEARISH, 79,
                f"Tenkan crossed below Kijun. T={tv:.0f} K={kv2:.0f}. Bearish. Confirm: price below cloud."))

    # Parabolic SAR
    try:
        af=0.02; maf=0.2; afs=0.02; sar=float(df["Low"].iloc[0]); is_up=True; ep=float(df["High"].iloc[0])
        for i in range(1, len(df)):
            hi_i=float(df["High"].iloc[i]); lo_i=float(df["Low"].iloc[i])
            sar=sar+af*(ep-sar)
            if is_up:
                if lo_i<sar: is_up=False; sar=ep; ep=lo_i; af=afs
                elif hi_i>ep: ep=hi_i; af=min(af+afs,maf)
            else:
                if hi_i>sar: is_up=True; sar=ep; ep=hi_i; af=afs
                elif lo_i<ep: ep=lo_i; af=min(af+afs,maf)
        pd_dir=Direction.BULLISH if is_up else Direction.BEARISH
        results.append(mk("Parabolic SAR", pd_dir, 67,
            f"SAR {'below' if is_up else 'above'} price = {'UPTREND' if is_up else 'DOWNTREND'}. "
            f"Use SAR ${sar:.2f} as trailing stop reference."))
    except Exception as exc:
        nested_failure("Parabolic SAR", exc)

    return results


# ================================================================
#  6. BILL WILLIAMS INDICATORS
# ================================================================
