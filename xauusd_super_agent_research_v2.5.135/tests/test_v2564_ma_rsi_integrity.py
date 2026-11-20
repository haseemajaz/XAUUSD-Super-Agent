"""Precision, finite evidence and input ownership at the MA/RSI boundary."""
import json,math,unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
import ma_rsi_analysis as m

def frame(n=260,scale=1.):
    c=(100.+np.arange(n))*scale
    return pd.DataFrame({'Open':c-.2*scale,'High':c+.5*scale,'Low':c-.7*scale,'Close':c,'Volume':np.arange(n)+1.},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))

def reference_ema(close,span):
    # Independent first-seeded adjust=False delta recurrence. The production
    # correction intentionally no longer matches pandas' rounded weighted sum.
    result=[];previous=float(close.iloc[0]);alpha=2.0/(span+1)
    for i,current in enumerate(close):
        if i:previous=previous+(float(current)-previous)*alpha
        result.append(previous)
    return pd.Series(result,index=close.index,name=close.name)

class PrecisionTests(unittest.TestCase):
    def test_current_price_keeps_source_precision(self):
        f=frame();f[['Open','High','Low','Close']]+=.00123;self.assertEqual(m.analyze_timeframe(f,'H1')['current_price'],f.Close.iloc[-1])
    def test_atr_not_rounded_to_zero(self):self.assertGreater(m.analyze_timeframe(frame(scale=1e-15),'H1')['atr'],0.)
    def test_ema_values_keep_precision(self):
        f=frame(scale=1e-15);self.assertEqual(m.analyze_timeframe(f,'H1')['moving_averages']['values']['ema_21'],float(reference_ema(f.Close,21).iloc[-1]))
    def test_adaptive_classification_is_scale_invariant(self):
        a=m.analyze_timeframe(frame(),'H1');b=m.analyze_timeframe(frame(scale=1e-15),'H1');self.assertEqual(a['moving_averages']['adaptive']['state'],b['moving_averages']['adaptive']['state'])
    def test_bias_and_score_scale_invariant(self):
        a=m.analyze_timeframe(frame(),'H1');b=m.analyze_timeframe(frame(scale=1e-15),'H1');self.assertEqual((a['bias'],a['confluence_score']),(b['bias'],b['confluence_score']))
    def test_atr_normalized_slope_scale_invariant(self):
        a=m._slope_atr(frame().Close,1.);b=m._slope_atr(frame(scale=1e-15).Close,1e-15);self.assertAlmostEqual(a,b)
    def test_adaptive_efficiency_scale_invariant(self):
        a=m.analyze_timeframe(frame(),'H1')['moving_averages']['adaptive'];b=m.analyze_timeframe(frame(scale=1e-15),'H1')['moving_averages']['adaptive'];self.assertEqual(a['trend_efficiency'],b['trend_efficiency'])
    def test_adaptive_distance_scale_invariant(self):
        a=m.analyze_timeframe(frame(),'H1')['moving_averages']['adaptive'];b=m.analyze_timeframe(frame(scale=1e-15),'H1')['moving_averages']['adaptive'];self.assertAlmostEqual(a['price_vwma_distance_atr'],b['price_vwma_distance_atr'])
    def test_large_volumes_preserve_weighted_mean(self):
        f=frame();g=f.copy();g['Volume']=g.Volume/g.Volume.max()*1.7e308
        a=m.analyze_timeframe(f,'H1')['moving_averages']['adaptive']['vwma_20'];b=m.analyze_timeframe(g,'H1')['moving_averages']['adaptive']['vwma_20'];self.assertAlmostEqual(a,b)
    def test_vwma_matches_independent_weighted_reference(self):
        f=frame();r=m.analyze_timeframe(f,'H1');expected=np.average(f.Close.tail(20),weights=f.Volume.tail(20));self.assertAlmostEqual(r['moving_averages']['adaptive']['vwma_20'],expected)
    def test_wma_large_finite_prices_do_not_overflow_weights(self):
        result=m._wma(pd.Series([1e307]*30),20).iloc[-1];self.assertTrue(math.isfinite(result));self.assertAlmostEqual(result/1e307,1.)
    def test_zero_volume_fallback_retained(self):
        f=frame();f['Volume']=0.;self.assertAlmostEqual(m.analyze_timeframe(f,'H1')['moving_averages']['adaptive']['vwma_20'],f.Close.tail(20).mean())
    def test_zero_atr_fallback_retained(self):
        f=frame();f[['Open','High','Low','Close']]=100.;r=m.analyze_timeframe(f,'H1');self.assertEqual(r['atr'],.1);json.dumps(r,allow_nan=False)
    def test_ma_slope_not_quantized_before_scoring(self):
        f=frame();atr=m._atr(f);self.assertEqual(m.analyze_timeframe(f,'H1')['moving_averages']['ema21_slope_atr_per_bar'],m._slope_atr(reference_ema(f.Close,21),atr))
    def test_divergence_price_and_strength_scale_invariant(self):
        f=frame();rsi=pd.Series(np.linspace(40.,60.,len(f)),index=f.index)
        def pivots(series,kind,order=3):
            if kind=='HIGH':return []
            return [{'position':10,'time':'a','confirmed_time':'b','value':float(series.iloc[10])},{'position':30,'time':'c','confirmed_time':'d','value':float(series.iloc[30])}]
        f.loc[f.index[-220+30],'Low']=f.Low.iloc[-220+10]-1.234123
        with patch.object(m,'_confirmed_pivots',side_effect=pivots):
            a=m._rsi_divergence(f,rsi)[0];g=f.copy();g[['Open','High','Low','Close']]*=1e-5;b=m._rsi_divergence(g,rsi)[0]
        self.assertEqual(a['price_right'],float(f.Low.iloc[-220+30]));self.assertAlmostEqual(a['strength'],b['strength']);self.assertAlmostEqual(a['price_right']*1e-5,b['price_right'])

class BoundaryTests(unittest.TestCase):
    def reject(self,f):
        with self.assertRaises(ValueError):m.analyze_timeframe(f,'H1')
    def test_nan_high_rejected(self):
        f=frame();f['High']=math.nan;self.reject(f)
    def test_bad_open_geometry_rejected(self):
        f=frame();f['Open']=1.;self.reject(f)
    def test_negative_price_rejected(self):self.reject(frame(scale=-1.))
    def test_negative_volume_rejected(self):
        f=frame();f['Volume']=-1.;self.reject(f)
    def test_infinite_volume_rejected(self):
        f=frame();f['Volume']=math.inf;self.reject(f)
    def test_boolean_price_rejected(self):
        f=frame().astype(object);f.iloc[2,f.columns.get_loc('Open')]=True;self.reject(f)
    def test_temporal_price_rejected(self):
        f=frame().astype(object);f.iloc[2,f.columns.get_loc('Open')]=np.timedelta64(100,'s');self.reject(f)
    def test_array_price_rejected(self):
        f=frame().astype(object);f.iloc[2,f.columns.get_loc('Open')]=np.array([100.]);self.reject(f)
    def test_naive_index_rejected(self):
        f=frame();f.index=f.index.tz_localize(None);self.reject(f)
    def test_reverse_index_rejected(self):self.reject(frame().iloc[::-1])
    def test_duplicate_index_rejected(self):
        f=frame();f.index=pd.DatetimeIndex([f.index[0]]+list(f.index[:-1]));self.reject(f)
    def test_duplicate_columns_rejected(self):self.reject(pd.concat([frame(),frame()[['Open']]],axis=1))
    def test_missing_volume_rejected_explicitly(self):self.reject(frame().drop(columns='Volume'))
    def test_invalid_short_frame_not_hidden(self):
        f=frame(10);f['High']=math.nan;self.reject(f)
    def test_valid_short_history_stays_not_ready(self):self.assertIsNone(m.analyze_timeframe(frame(219),'H1'))
    def test_none_history_stays_not_ready(self):self.assertIsNone(m.analyze_timeframe(None,'H1'))
    def test_numeric_text_normalized(self):self.assertEqual(m.analyze_timeframe(frame().astype(str),'H1'),m.analyze_timeframe(frame(),'H1'))
    def test_offset_index_canonicalized(self):
        f=frame();g=f.copy();g.index=g.index.tz_convert('Asia/Karachi');self.assertEqual(m.analyze_timeframe(f,'H1'),m.analyze_timeframe(g,'H1'))
    def test_unknown_timeframe_rejected(self):
        with self.assertRaises(ValueError):m.analyze_timeframe(frame(),'H2')
    def test_nonmapping_batch_rejected(self):
        with self.assertRaises(ValueError):m.build_ma_rsi_analysis([])
    def test_original_frame_unchanged(self):
        f=frame();before=f.copy(deep=True);m.analyze_timeframe(f,'H1');pd.testing.assert_frame_equal(f,before)
    def test_batch_captures_inputs_before_evaluation(self):
        first,second=frame(),frame();expected=m.analyze_timeframe(second,'H4');original=m.analyze_timeframe
        def evaluate(f,tf):
            if tf=='H1':second[['Open','High','Low','Close']]=100.
            return original(f,tf)
        with patch.object(m,'analyze_timeframe',side_effect=evaluate):packet=m.build_ma_rsi_analysis({'H1':first,'H4':second})
        self.assertEqual(packet.timeframes['H4'],expected)
    def test_invalid_arithmetic_cannot_publish_nan(self):
        f=frame();f[['Open','High','Low','Close']]*=1e305
        try:r=m.analyze_timeframe(f,'H1')
        except ValueError:return
        json.dumps(r,allow_nan=False)
