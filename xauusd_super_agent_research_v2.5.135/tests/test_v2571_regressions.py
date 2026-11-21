"""Remaining EMA consumers, signed smoothing and zero-baseline volume controls."""
import ast,math,unittest
from decimal import Decimal,localcontext
from pathlib import Path
from unittest.mock import patch
import pandas as pd
import numpy as np
import indicator_math as im
import patterns as patterns
import backtest,gold_intelligence,market_context,opportunity_radar,playbook_strategies,trade_radar,candle_matrix

def frame(n=260,bull=True):
    c=np.linspace(3000,3100,n) if bull else np.linspace(3100,3000,n);o=c-.5 if bull else c+.5
    return pd.DataFrame({'Open':o,'High':np.maximum(o,c)+1,'Low':np.minimum(o,c)-1,'Close':c,'Volume':np.ones(n)*100},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))

def tiny_step():
    low=8027.875534209195;high=math.nextafter(low,math.inf);f=frame(60);f['Close']=[high]*59+[low];f['Open']=f.Close;f['High']=f.Close+1;f['Low']=f.Close-1;return f

def signed(values,span):
    fn=getattr(im,'signed_ema_series',None)
    if fn is None:raise AssertionError('Signed finite EMA helper missing')
    return fn(values,span)

class SharedEMAContracts(unittest.TestCase):
    def test_price_span_one_handles_huge_to_small_jump(self):self.assertEqual(im.ema_series(pd.Series([1e308,1.]),1).tolist(),[1e308,1.])
    def test_price_span_one_handles_maximum_to_subnormal(self):
        x=pd.Series([float.fromhex('0x1.fffffffffffffp+1023'),math.ulp(0.)]);pd.testing.assert_series_equal(im.ema_series(x,1),x)
    def test_signed_zero_and_negative_seed_supported(self):self.assertEqual(signed(pd.Series([-1.,0.,1.]),3).tolist(),[-1.,-.5,.25])
    def test_signed_span_one_is_identity(self):
        x=pd.Series([1e308,-1e308,0.,1.]);pd.testing.assert_series_equal(signed(x,1),x)
    def test_signed_opposite_endpoints_do_not_overflow(self):self.assertEqual(signed(pd.Series([1e308,-1e308]),3).tolist(),[1e308,0.])
    def test_signed_extreme_transition_matches_decimal_reference(self):
        a=1e308;b=-1e308;alpha=2./4
        with localcontext() as c:c.prec=2000;expected=float(Decimal.from_float(a)+(Decimal.from_float(b)-Decimal.from_float(a))*Decimal.from_float(alpha))
        self.assertEqual(signed(pd.Series([a,b]),3).iloc[-1],expected)
    def test_signed_preserves_owned_name_and_index(self):
        x=pd.Series([-1.,2.],index=['a','b'],name='MACD');before=x.copy();y=signed(x,9);pd.testing.assert_series_equal(x,before);self.assertTrue(y.index.equals(x.index));self.assertEqual(y.name,x.name)
    def test_signed_rejects_nonfinite_and_nonreal(self):
        for value in [math.inf,math.nan,True,complex(1.),np.array([1.])]:
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):signed(pd.Series([value]),9)
    def test_signed_rejects_invalid_periods(self):
        for n in [0,True,1.5,10**1000]:
            with self.subTest(period=str(n)[:20]),self.assertRaises(ValueError):signed(pd.Series([1.]),n)
    def test_signed_normal_values_match_delta_reference(self):
        x=pd.Series(np.random.default_rng(2571).normal(0,100,260));v=float(x.iloc[0]);expected=[v]
        for item in x.iloc[1:]:v=v+(float(item)-v)*(2/10);expected.append(v)
        self.assertEqual(signed(x,9).tolist(),expected)
    def test_positive_price_helper_still_rejects_signed_input(self):
        with self.assertRaises(ValueError):im.ema_series(pd.Series([-1.,1.]),9)

class PeerConsumerCoverage(unittest.TestCase):
    def check(self,module,fn,expected):
        calls=[]
        def wrapped(values,span):calls.append(span);return im.ema_series(values,span)
        with patch.object(module,'ema_series',side_effect=wrapped,create=True):fn()
        self.assertEqual(sorted(calls),sorted(expected))
    def test_backtest_regime_uses_shared_price_emas(self):self.check(backtest,lambda:backtest.detect_regime(frame()),[21,50,200])
    def test_gold_technical_uses_shared_price_emas(self):self.check(gold_intelligence,lambda:gold_intelligence._technical_score({'H1':frame()}),[20,50])
    def test_market_alignment_uses_shared_price_emas(self):self.check(market_context,lambda:market_context.multi_timeframe_context({'H1':frame()},'LONG'),[20,50])
    def test_opportunity_context_uses_shared_price_ema(self):self.check(opportunity_radar,lambda:opportunity_radar._ema_context(frame(),3100.,2.),[100])
    def test_playbook_uses_shared_price_emas(self):self.check(playbook_strategies,lambda:playbook_strategies.detect_trend_pullback(frame(),'H1'),[20,50,200])
    def test_trade_radar_uses_shared_price_emas(self):
        f=frame();matrix=candle_matrix.build_candle_matrix({'H1':f},['H1']);self.check(trade_radar,lambda:trade_radar.scan_trade_radar({'H1':f},matrix),[20,50])
    def test_pattern_indicators_use_shared_price_emas(self):self.check(patterns.indicators,lambda:patterns.detect_indicators(frame(),'H1'),[8,21,50,200,12,26])
    def test_pattern_htf_uses_shared_price_emas(self):self.check(patterns.context_detectors,lambda:patterns.detect_htf_bias(frame(),'H1'),[20,50,200])
    def test_probability_score_uses_shared_price_emas(self):self.check(patterns.context_detectors,lambda:patterns.detect_probability_score(frame(),'H1',[]),[21,50])
    def test_market_context_uses_shared_price_emas(self):self.check(patterns.confluence,lambda:patterns.build_market_context(frame(),'H1'),[21,50,200])
    def test_ema_pullback_uses_shared_price_emas(self):self.check(patterns.strategies,lambda:patterns.detect_ema_pullback(frame(),'H1'),[21,50,100])
    def test_triple_confluence_uses_shared_price_ema(self):self.check(patterns.strategies,lambda:patterns.detect_triple_confluence(frame(),'H1'),[10])
    def test_signed_macd_signal_uses_signed_helper(self):
        calls=[]
        def wrapped(values,span):calls.append((span,values.copy()));return signed(values,span)
        with patch.object(patterns.indicators,'signed_ema_series',side_effect=wrapped,create=True):patterns.detect_indicators(frame(bull=False),'H1')
        self.assertEqual(len(calls),1);self.assertEqual(calls[0][0],9);self.assertLess(calls[0][1].min(),0.)
    def test_no_direct_span_ewm_remains_in_production(self):
        for p in Path(im.__file__).parent.glob('*.py'):
            for n in ast.walk(ast.parse(p.read_text(encoding='utf-8-sig'))):
                if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr=='ewm':self.assertFalse(any(k.arg=='span' for k in n.keywords),(p.name,n.lineno))
    def test_gold_no_false_direction_on_single_down_tick(self):self.assertEqual(gold_intelligence._technical_score({'H1':tiny_step()}),0.)
    def test_radar_no_false_trend_pullback_on_single_tick(self):
        f=tiny_step();matrix=candle_matrix.build_candle_matrix({'H1':f},['H1']);r=trade_radar.scan_trade_radar({'H1':f},matrix)
        self.assertNotIn('EMA20 TREND PULLBACK',[x['setup'] for x in r.candidates])

class VolumeConfluenceRegressions(unittest.TestCase):
    def data(self,bull=True,prior=100.,recent=200.):
        f=frame(60,bull);f.loc[f.index[-10:-5],'Volume']=prior;f.loc[f.index[-5:],'Volume']=recent;return f
    def test_zero_baseline_bullish_returns_no_setup(self):self.assertEqual(patterns.detect_triple_confluence(self.data(prior=0,recent=100),'H1'),[])
    def test_zero_baseline_bearish_returns_no_setup(self):self.assertEqual(patterns.detect_triple_confluence(self.data(False,0,100),'H1'),[])
    def test_extreme_bullish_ratio_does_not_overflow_display(self):self.assertEqual(len(patterns.detect_triple_confluence(self.data(prior=1e-308,recent=1e308),'H1')),1)
    def test_extreme_bearish_ratio_does_not_overflow_display(self):self.assertEqual(len(patterns.detect_triple_confluence(self.data(False,1e-308,1e308),'H1')),1)
    def test_large_finite_means_do_not_drop_expansion(self):self.assertEqual(len(patterns.detect_triple_confluence(self.data(prior=5e307,recent=1e308),'H1')),1)
    def test_large_finite_means_bearish_expansion(self):self.assertEqual(len(patterns.detect_triple_confluence(self.data(False,5e307,1e308),'H1')),1)
    def test_normal_bullish_signal_and_percentage_preserved(self):
        r=patterns.detect_triple_confluence(self.data(),'H1');self.assertEqual(len(r),1);self.assertIn('vol+100%',r[0].name)
    def test_normal_bearish_signal_and_percentage_preserved(self):
        r=patterns.detect_triple_confluence(self.data(False),'H1');self.assertEqual(len(r),1);self.assertIn('vol+100%',r[0].name)
    def test_nonexpanding_volume_still_no_signal(self):self.assertEqual(patterns.detect_triple_confluence(self.data(prior=100,recent=100),'H1'),[])
    def test_all_zero_volume_still_no_signal(self):self.assertEqual(patterns.detect_triple_confluence(self.data(prior=0,recent=0),'H1'),[])
    def test_invalid_consumed_volume_rejected(self):
        for value in [-1.,math.inf,math.nan,True]:
            f=self.data();f['Volume']=f.Volume.astype(object);f.loc[f.index[-6],'Volume']=value
            with self.subTest(value=value),self.assertRaises(ValueError):patterns.detect_triple_confluence(f,'H1')
    def test_exact_five_percent_expansion_is_not_strictly_above_threshold(self):self.assertEqual(patterns.detect_triple_confluence(self.data(prior=100,recent=105),'H1'),[])
    def test_above_five_percent_expansion_still_qualifies(self):self.assertEqual(len(patterns.detect_triple_confluence(self.data(prior=100,recent=105.000001),'H1')),1)
    def test_exact_thirty_percent_does_not_receive_strong_volume_bonus(self):
        f=self.data(prior=100,recent=130);f.loc[f.index[-4:],'Open']=f.Close.iloc[-4:]
        r=patterns.detect_triple_confluence(f,'H1');self.assertEqual(len(r),1);self.assertEqual(r[0].confidence,82.)
    def test_above_thirty_percent_receives_strong_volume_bonus(self):
        f=self.data(prior=100,recent=130.000001);f.loc[f.index[-4:],'Open']=f.Close.iloc[-4:]
        r=patterns.detect_triple_confluence(f,'H1');self.assertEqual(len(r),1);self.assertEqual(r[0].confidence,86.)
    def test_volume_input_not_mutated(self):
        f=self.data();before=f.copy(deep=True);patterns.detect_triple_confluence(f,'H1');pd.testing.assert_frame_equal(f,before)

if __name__=='__main__':unittest.main()
