"""Volume-indicator neutrality/finite arithmetic and pre-score geometry guards."""
import copy,math,re,unittest
from decimal import Decimal,localcontext
from unittest.mock import patch
import numpy as np
import pandas as pd
import indicator_math as im
import patterns as p
import detectors

def frame(n=60,mode='flat',volume=100.):
    c=np.full(n,100.) if mode=='flat' else np.linspace(100.,110.,n) if mode=='up' else np.linspace(110.,100.,n)
    return pd.DataFrame({'Open':c,'High':c+1.,'Low':c-1.,'Close':c,'Volume':volume},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))

def mfi(f,period=14):
    fn=getattr(im,'money_flow_index',None)
    if fn is None:raise AssertionError('money_flow_index helper missing')
    return fn(f.High,f.Low,f.Close,f.Volume,period)

def names(f):return {x.name for x in p.detect_volume(f,'H1')}
def pattern(direction=p.Direction.BULLISH,**kw):
    v=dict(name='fixture',ptype=p.PatternType.CHART,direction=direction,confidence=90.,timeframe='H1',timestamp=pd.Timestamp('2026-01-03T12:00Z').to_pydatetime(),entry=100.,stop_loss=99.,take_profit=102.)
    if direction==p.Direction.BEARISH:v.update(stop_loss=101.,take_profit=98.)
    v.update(kw);return p.Pattern(**v)

def signature(rows):return [(x.name,x.direction,x.confidence,x.entry,x.stop_loss,x.take_profit) for x in rows]

class MoneyFlowContracts(unittest.TestCase):
    def test_flat_typical_price_is_neutral(self):self.assertEqual(mfi(frame()).iloc[-1],50.)
    def test_all_zero_flow_is_neutral(self):self.assertEqual(mfi(frame(mode='up',volume=0.)).iloc[-1],50.)
    def test_positive_only_flow_is_one_hundred(self):self.assertEqual(mfi(frame(mode='up')).iloc[-1],100.)
    def test_negative_only_flow_is_zero(self):self.assertEqual(mfi(frame(mode='down')).iloc[-1],0.)
    def test_tiny_volume_cannot_turn_rising_flow_oversold(self):self.assertEqual(mfi(frame(mode='up',volume=1e-30)).iloc[-1],100.)
    def test_overflowing_products_preserve_ratio(self):self.assertEqual(mfi(frame(mode='up',volume=1e308)).iloc[-1],100.)
    def test_mixed_flows_match_exact_operand_reference(self):
        f=frame();f['Close']=100+np.sin(np.arange(len(f)));f['High']=f.Close+1;f['Low']=f.Close-1;f['Volume']=np.arange(len(f))+1.
        with localcontext() as c:
            c.prec=3000;t=[sum((Decimal.from_float(float(f[k].iloc[i])) for k in ('High','Low','Close')),Decimal(0)) for i in range(len(f))];pos=neg=Decimal(0)
            for i in range(len(f)-14,len(f)):
                flow=t[i]*Decimal.from_float(float(f.Volume.iloc[i]));pos+=flow if t[i]>t[i-1] else 0;neg+=flow if t[i]<t[i-1] else 0
            expected=float(100*pos/(pos+neg))
        self.assertEqual(mfi(f).iloc[-1],expected)
    def test_positive_volume_scaling_preserves_mfi(self):
        f=frame();f['Close']=100+np.sin(np.arange(len(f)));f['High']=f.Close+1;f['Low']=f.Close-1
        a=mfi(f);f['Volume']*=1e-30;pd.testing.assert_series_equal(a,mfi(f))
    def test_zero_recent_flow_does_not_reuse_old_direction(self):
        f=frame(mode='up');f.loc[f.index[-14:],'Volume']=0.;self.assertEqual(mfi(f).iloc[-1],50.)
    def test_warmup_first_mature_row_is_period_minus_one(self):
        s=mfi(frame());self.assertTrue(s.iloc[:13].isna().all());self.assertEqual(s.first_valid_index(),s.index[13])
    def test_period_one_flat_is_immediately_neutral(self):self.assertTrue((mfi(frame(),1)==50.).all())
    def test_invalid_periods_rejected(self):
        for n in (0,True,1.5):
            with self.subTest(period=n),self.assertRaises(ValueError):mfi(frame(),n)
    def test_invalid_scalar_prices_and_volumes_rejected(self):
        for key,value in [('Close',True),('High',complex(101.)),('Volume',-1.),('Volume',math.inf)]:
            f=frame();f[key]=f[key].astype(object);f.loc[f.index[-1],key]=value
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):mfi(f)
    def test_invalid_geometry_rejected(self):
        f=frame();f.loc[f.index[-1],'High']=99.
        with self.assertRaises(ValueError):mfi(f)
    def test_indexes_must_align(self):
        f=frame()
        with self.assertRaises(ValueError):getattr(im,'money_flow_index',lambda *x:(_ for _ in ()).throw(AssertionError('helper missing')))(f.High,f.Low,f.Close,f.Volume.reset_index(drop=True))
    def test_output_owned_with_original_index(self):
        f=frame();before=f.copy();r=mfi(f);self.assertTrue(r.index.equals(f.index));pd.testing.assert_frame_equal(f,before)

class VolumeDetectorRegressions(unittest.TestCase):
    def test_flat_history_has_no_false_obv_direction(self):self.assertFalse(any(x.startswith('OBV ') for x in names(frame())))
    def test_flat_history_has_no_false_mfi_extreme(self):self.assertFalse(any(x.startswith('MFI ') for x in names(frame())))
    def test_exact_vwap_equality_is_watch(self):
        rows=[x for x in p.detect_volume(frame(),'H1') if x.name=='VWAP Position'];self.assertEqual(len(rows),1);self.assertEqual(rows[0].direction,p.Direction.NEUTRAL)
    def test_huge_volume_vwap_has_no_nan_text(self):
        rows=p.detect_volume(frame(volume=1e308),'H1');v=next(x for x in rows if x.name=='VWAP Position');self.assertNotRegex(v.notes.lower(),r'\b(?:nan|inf)\b');self.assertIn('$100.00',v.notes)
    def test_rising_tiny_volume_is_not_mfi_oversold(self):
        n=names(frame(mode='up',volume=1e-30));self.assertIn('MFI Overbought',n);self.assertNotIn('MFI Oversold',n)
    def test_obv_int64_cumulative_overflow_does_not_reverse_direction(self):
        f=frame(12,'up');f['Volume']=np.full(12,10**18,dtype=np.int64);n=names(f);self.assertIn('OBV Rising (Accumulation)',n);self.assertNotIn('OBV Bearish Divergence',n)
    def test_large_obv_prefix_cannot_hide_recent_small_flow(self):
        f=frame(mode='up',volume=1.);f.loc[f.index[1],'Volume']=1e20;n=names(f);self.assertIn('OBV Rising (Accumulation)',n);self.assertNotIn('OBV Bearish Divergence',n)
    def test_equal_price_with_positive_obv_is_not_price_divergence(self):
        f=frame();f.loc[f.index[-6:],'Close']=[100,101,100,101,100,100];f['Open']=f.Close;f['High']=f.Close+1;f['Low']=f.Close-1;f.loc[f.index[-5:],'Volume']=[10,1,10,1,1];n=names(f);self.assertIn('OBV Rising (Accumulation)',n);self.assertNotIn('OBV Bullish Divergence',n)
    def test_short_history_has_no_fabricated_obv_divergence(self):self.assertFalse(any(x.startswith('OBV ') for x in names(frame(2))))
    def test_zero_volume_retains_no_evidence(self):self.assertEqual(p.detect_volume(frame(volume=0.),'H1'),[])
    def test_missing_volume_remains_optional(self):self.assertEqual(p.detect_volume(frame().drop(columns='Volume'),'H1'),[])
    def test_empty_frame_retains_empty_result(self):self.assertEqual(p.detect_volume(frame(0),'H1'),[])
    def test_extreme_volume_spike_retains_finite_signal(self):
        f=frame(mode='up',volume=0.);f.loc[f.index[-1],'Volume']=1e308;rows=p.detect_volume(f,'H1');spikes=[x for x in rows if x.name.startswith('Volume Spike')];self.assertEqual(len(spikes),1);self.assertTrue(math.isfinite(spikes[0].confidence))
    def test_flat_close_volume_spike_is_watch_not_selling_evidence(self):
        f=frame(volume=100.);f.loc[f.index[-1],'Volume']=1e6
        rows=[x for x in p.detect_volume(f,'H1') if x.name.startswith('Volume Spike')];self.assertEqual(len(rows),1);self.assertEqual(rows[0].direction,p.Direction.NEUTRAL);self.assertNotIn('SELLING',rows[0].notes)
    def test_invalid_consumed_values_raise_instead_of_partial_evidence(self):
        for key,value in [('Volume',-1.),('Volume',math.inf),('Volume',True),('High',complex(101.)),('Close',np.array([100.]))]:
            f=frame();f[key]=f[key].astype(object);f.at[f.index[-1],key]=value
            with self.subTest(key=key,value=repr(value)),self.assertRaises(ValueError):p.detect_volume(f,'H1')
    def test_invalid_hlc_geometry_rejected(self):
        f=frame();f.loc[f.index[-1],'Low']=101.
        with self.assertRaises(ValueError):p.detect_volume(f,'H1')
    def test_duplicate_columns_rejected(self):
        f=frame();f=pd.concat([f,f[['Volume']]],axis=1)
        with self.assertRaises(ValueError):p.detect_volume(f,'H1')
    def test_numeric_text_is_normalized_without_mutating_caller(self):
        f=frame(mode='up').astype(str);before=f.copy(deep=True);r=p.detect_volume(f,'H1');self.assertIn('VWAP Position',{x.name for x in r});pd.testing.assert_frame_equal(f,before)
    def test_detector_does_not_mutate_normal_input(self):
        f=frame(mode='up');before=f.copy(deep=True);p.detect_volume(f,'H1');pd.testing.assert_frame_equal(f,before)

class PreScoreGeometryRegressions(unittest.TestCase):
    def test_registry_drops_invalid_before_probability_score(self):
        bad=pattern(stop_loss=101.,take_profit=99.)
        with patch.dict(detectors.BASE_DETECTORS,{'bad':lambda f,t:[copy.copy(bad) for _ in range(5)]},clear=True):self.assertEqual(detectors.run_detectors(frame(),'H1'),[])
    def test_registry_probability_input_contains_only_valid(self):
        good=pattern();bad=pattern(stop_loss=101.)
        with patch.dict(detectors.BASE_DETECTORS,{'mix':lambda f,t:[good,bad]},clear=True),patch.object(detectors,'detect_probability_score',return_value=[]) as scorer:
            self.assertEqual(detectors.run_detectors(frame(),'H1'),[good]);self.assertEqual(scorer.call_args.args[2],[good])
    def test_registry_also_filters_invalid_derived_result(self):
        good=pattern();bad=pattern(stop_loss=101.)
        with patch.dict(detectors.BASE_DETECTORS,{'ok':lambda f,t:[good]},clear=True),patch.object(detectors,'detect_probability_score',return_value=[bad]):self.assertEqual(detectors.run_detectors(frame(),'H1'),[good])
    def test_direct_probability_score_ignores_invalid_geometry(self):
        f=frame();bad=pattern(stop_loss=101.,take_profit=99.);self.assertEqual(signature(p.detect_probability_score(f,'H1',[bad]*5)),signature(p.detect_probability_score(f,'H1',[])))
    def test_confluence_does_not_count_invalid_plans(self):
        r=p.compute_confluence({'H1':[pattern(stop_loss=101.)]});self.assertEqual(r['bias'],'NEUTRAL');self.assertEqual(r['buy'],0)
    def test_valid_confluence_still_counts_real_directional_evidence(self):
        r=p.compute_confluence({'H1':[pattern()]});self.assertEqual(r['bias'],'BULLISH');self.assertEqual(r['buy'],1)
    def test_geometry_rejects_coercible_nonscalar_or_nonreal(self):
        for value in (np.array([99.]),np.complex128(99.),True,'99'):
            with self.subTest(value=repr(value)):self.assertFalse(p.valid_pattern_geometry(pattern(stop_loss=value)))
    def test_geometry_rejects_nonfinite_confidence(self):self.assertFalse(p.valid_pattern_geometry(pattern(confidence=math.nan)))
    def test_geometry_rejects_unrepresentable_rr(self):
        q=pattern(entry=1.,stop_loss=math.nextafter(1.,0.),take_profit=1e308);self.assertFalse(p.valid_pattern_geometry(q))
    def test_geometry_still_accepts_numpy_real_prices(self):self.assertTrue(p.valid_pattern_geometry(pattern(stop_loss=np.float64(99.))))
    def test_scoring_snapshot_still_normalizes_numeric_text(self):
        from signal_filter import _scoring_snapshot
        q=pattern(entry='100',stop_loss='99',take_profit='102',confidence='90');r=_scoring_snapshot(q);self.assertEqual(r.entry,100.);self.assertEqual(q.entry,'100')
    def test_full_scoring_pipeline_preserves_numeric_text_adapter(self):
        from signal_filter import SignalFilter
        q=pattern(entry='100',stop_loss='99',take_profit='102',confidence='90');sf=SignalFilter(min_confidence=0,min_grade='D')
        r=sf.process({'H1':[q]},{},as_of=q.timestamp,apply_dedup=False)[0]['H1'];self.assertEqual(len(r),1);self.assertIs(type(r[0].entry),float);self.assertEqual(q.entry,'100')
    def test_full_scoring_pipeline_preserves_decimal_adapter(self):
        from signal_filter import SignalFilter
        q=pattern(entry=Decimal('100'),stop_loss=Decimal('99'),take_profit=Decimal('102'),confidence=Decimal('90'));sf=SignalFilter(min_confidence=0,min_grade='D')
        r=sf.process({'H1':[q]},{},as_of=q.timestamp,apply_dedup=False)[0]['H1'];self.assertEqual(len(r),1);self.assertIs(type(r[0].entry),float);self.assertIs(type(q.entry),Decimal)
    def test_neutral_context_remains_watch_not_directional(self):
        q=pattern(p.Direction.NEUTRAL);self.assertTrue(p.valid_pattern_geometry(q));self.assertEqual(q.signal,'WATCH')

if __name__=='__main__':unittest.main()
