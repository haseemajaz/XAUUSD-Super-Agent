"""Finite regime evidence, truthful candle direction and shared RSI/DM edges."""
import copy
import json
import math
import unittest
from datetime import datetime,timezone
from unittest.mock import patch
import numpy as np
import pandas as pd
import signal_filter as filt
from patterns import detect_indicators,build_market_context
from backtest import detect_regime
NOW=datetime(2026,1,5,tzinfo=timezone.utc)
def frame(n=60,flat=False):
    c=np.full(n,100.) if flat else 100.+np.arange(n)
    return pd.DataFrame({'Open':c if flat else c-.2,'High':c if flat else c+.5,'Low':c if flat else c-.7,'Close':c},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))
def expand(n=60):
    return pd.DataFrame({'Open':np.full(n,100.),'High':110.+np.arange(n),'Low':90.-np.arange(n),'Close':np.full(n,100.)},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))
class HTFBiasTests(unittest.TestCase):
    def test_flat_doji_history_not_strong_bear(self):
        r=filt.compute_htf_bias(frame(flat=True));self.assertEqual((r['bias'],r['strength'],r['bear']),('NEUTRAL',0,0))
    def test_flat_valid_history_not_labelled_insufficient(self):self.assertIn('No directional evidence',filt.compute_htf_bias(frame(flat=True))['reasons'])
    def test_doji_in_last_three_not_three_bear_candles(self):
        f=frame();f.loc[f.index[-3:], 'Open']=f['Close'].iloc[-3:];f.loc[f.index[-2:],'Open']=f['Close'].iloc[-2:]+.1
        self.assertFalse(any('3 consecutive bear' in s for s in filt.compute_htf_bias(f)['reasons']))
    def test_real_three_bear_bodies_still_count(self):
        f=frame();f['Open']=f.Close+.1;self.assertTrue(any('3 consecutive bear' in s for s in filt.compute_htf_bias(f)['reasons']))
    def test_one_sided_up_rsi_is_100_not_neutral(self):self.assertTrue(any('RSI 100 bullish' in s for s in filt.compute_htf_bias(frame())['reasons']))
    def test_one_sided_down_rsi_still_0(self):
        f=frame();c=200.-np.arange(len(f));f['Close']=c;f['Open']=c+.2;f['High']=c+.7;f['Low']=c-.5
        self.assertTrue(any('RSI 0 bearish' in s for s in filt.compute_htf_bias(f)['reasons']))
    def test_extreme_price_swing_has_same_bias_points(self):
        a=filt.compute_htf_bias(frame());b=filt.compute_htf_bias(frame()*1e306);self.assertEqual((a['bull'],a['bear'],a['strength']),(b['bull'],b['bear'],b['strength']))
    def test_valid_short_history_remains_insufficient(self):
        r=filt.compute_htf_bias(frame(49));self.assertEqual((r['bias'],r['strength']),('NEUTRAL',0));self.assertEqual(r['reasons'],['Insufficient data'])
    def test_missing_history_policy_preserved(self):self.assertEqual(filt.compute_htf_bias(None),{'bias':'NEUTRAL','strength':0,'reasons':['Insufficient data'],'bull':0,'bear':0})
    def test_h4_weight_is_still_two(self):
        a=filt.compute_htf_bias(frame());b=filt.compute_htf_bias(None,frame());self.assertEqual(b['bull'],2*a['bull'])
class FrameBoundaryTests(unittest.TestCase):
    def reject(self,f,fn=filt.compute_regime):
        with self.assertRaises(ValueError):fn(f)
    def test_nan_high_rejected_before_classification(self):
        f=frame();f.iloc[-1,f.columns.get_loc('High')]=math.nan;self.reject(f)
    def test_infinite_close_rejected(self):
        f=frame();f.iloc[-1,f.columns.get_loc('Close')]=math.inf;self.reject(f)
    def test_zero_prices_rejected(self):self.reject(frame()*0)
    def test_wrong_high_geometry_rejected(self):
        f=frame();f.iloc[5,f.columns.get_loc('High')]=1.;self.reject(f)
    def test_wrong_open_geometry_rejected(self):
        f=frame();f.iloc[5,f.columns.get_loc('Open')]=500.;self.reject(f)
    def test_boolean_price_rejected(self):
        f=frame().astype(object);f.iloc[5,f.columns.get_loc('High')]=True;self.reject(f)
    def test_temporal_price_rejected(self):
        f=frame().astype(object);f.iloc[5,f.columns.get_loc('High')]=np.timedelta64(200,'s');self.reject(f)
    def test_complex_price_rejected(self):
        f=frame().astype(object);f.iloc[5,f.columns.get_loc('High')]=np.complex128(200);self.reject(f)
    def test_array_price_rejected(self):
        f=frame().astype(object);f.iloc[5,f.columns.get_loc('High')]=np.array([200.]);self.reject(f)
    def test_naive_index_rejected(self):
        f=frame();f.index=f.index.tz_localize(None);self.reject(f)
    def test_duplicate_index_rejected(self):
        f=frame();f.index=pd.DatetimeIndex([f.index[0]]+list(f.index[:-1]));self.reject(f)
    def test_reverse_index_rejected(self):self.reject(frame().iloc[::-1])
    def test_nat_index_rejected(self):
        f=frame();f.index=pd.DatetimeIndex([pd.NaT]+list(f.index[1:]));self.reject(f)
    def test_missing_open_rejected(self):self.reject(frame().drop(columns='Open'))
    def test_duplicate_columns_rejected(self):self.reject(pd.concat([frame(),frame()[['Close']]],axis=1))
    def test_empty_frame_rejected(self):self.reject(frame().iloc[:0])
    def test_short_regime_cannot_publish_nan_adx(self):self.reject(frame(20))
    def test_non_dataframe_explicit_error(self):self.reject({'Close':[100.]})
    def test_invalid_htf_frame_rejected(self):
        f=frame();f.iloc[-1,f.columns.get_loc('High')]=math.nan;self.reject(f,filt.compute_htf_bias)
    def test_invalid_short_htf_not_hidden_by_length_guard(self):
        f=frame(20);f.iloc[-1,f.columns.get_loc('High')]=math.nan;self.reject(f,filt.compute_htf_bias)
    def test_invalid_h4_cannot_be_ignored(self):
        f=frame();f.iloc[-1,f.columns.get_loc('High')]=math.nan
        with self.assertRaises(ValueError):filt.compute_htf_bias(frame(),f)
    def test_numeric_text_normalized(self):self.assertEqual(filt.compute_regime(frame().astype(str)),filt.compute_regime(frame()))
    def test_offset_index_equivalent(self):
        f=frame();g=f.copy();g.index=g.index.tz_convert('Asia/Karachi');self.assertEqual(filt.compute_regime(f),filt.compute_regime(g))
    def test_input_values_attrs_and_index_unchanged(self):
        f=frame();f.attrs={'fixture':{'values':[1]}};before=f.copy(deep=True);filt.compute_regime(f);filt.compute_htf_bias(f);pd.testing.assert_frame_equal(f,before);self.assertEqual(f.attrs,before.attrs)
class RegimeAndRelatedTests(unittest.TestCase):
    def test_equal_outside_moves_give_zero_both_di(self):
        r=filt.compute_regime(expand());self.assertEqual((r['dip'],r['din']),(0.,0.))
    def test_flat_regime_is_finite_range(self):
        r=filt.compute_regime(frame(flat=True));self.assertEqual((r['name'],r['atr'],r['adx'],r['dip'],r['din']),('RANGING',0.,0.,0.,0.));json.dumps(r,allow_nan=False)
    def test_low_price_units_preserve_regime_and_di(self):
        a=filt.compute_regime(frame());b=filt.compute_regime(frame()*1e-22);self.assertEqual(a['name'],b['name']);self.assertAlmostEqual(a['dip'],b['dip']);self.assertAlmostEqual(a['adx'],b['adx'])
    def test_28_rows_have_finite_regime(self):json.dumps(filt.compute_regime(frame(28)),allow_nan=False)
    def test_extreme_valid_range_returns_finite_metrics(self):
        f=frame();f['Open']=f['Close']=1e308;f['High']=1.79e308;f['Low']=1e-300
        json.dumps(filt.compute_regime(f),allow_nan=False)
    def test_core_market_context_up_rsi_is_100(self):self.assertEqual(build_market_context(frame(160),'H1').rsi,100.)
    def test_indicator_rsi_zero_loss_not_silently_neutral(self):self.assertTrue(any(p.name=='RSI Overbought' for p in detect_indicators(frame(160),'H1')))
    def test_legacy_regime_flat_adx_not_nan(self):
        r=detect_regime(frame(flat=True));self.assertEqual(r['adx'],0.);json.dumps(r,allow_nan=False)
    def test_existing_sma_adx_matches_reference(self):
        f=frame();r=filt.compute_regime(f);self.assertAlmostEqual(r['adx'],100.);self.assertAlmostEqual(r['dip'],100/1.5)
    def test_process_owns_one_htf_snapshot_for_bias_and_regime(self):
        f=frame();sf=filt.SignalFilter()
        def bias(*args):
            for key in ('Open','High','Low','Close'):f[key]=100.
            return {'bias':'NEUTRAL','strength':0}
        with patch.object(filt,'compute_htf_bias',side_effect=bias):out=sf.process({}, {'H1':f},as_of=NOW)
        self.assertEqual(out[2]['name'],'TRENDING_UP')
    def test_invalid_frame_cannot_consume_dedup_state(self):
        f=frame();f.iloc[-1,f.columns.get_loc('High')]=math.nan;sf=filt.SignalFilter()
        with self.assertRaises(ValueError):sf.process({}, {'H1':f},as_of=NOW)
        self.assertEqual(sf.dedup._seen,{})
