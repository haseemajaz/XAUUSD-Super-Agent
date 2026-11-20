"""Fail-closed scoring inputs, routing and pre-claim batch staging."""
import copy
import math
import unittest
from contextlib import ExitStack
from datetime import datetime,timezone
from unittest.mock import patch
import numpy as np
import pandas as pd
import signal_filter as filt
from patterns import Pattern,PatternType,Direction
NOW=datetime(2026,1,5,8,tzinfo=timezone.utc)
BIAS={'bias':'NEUTRAL','strength':0}
REGIME={'name':'NEUTRAL'}
def pattern(tf='M5',side=Direction.BULLISH):
    return Pattern('fixture',PatternType.CHART,side,90.,tf,NOW,100.,99. if side==Direction.BULLISH else 101.,102. if side==Direction.BULLISH else 98.,notes='fixture',key_levels=[100.125])
def score(p=None,bias=None,regime=None,active=True):
    return filt.recalibrate_confidence(pattern() if p is None else p,BIAS if bias is None else bias,REGIME if regime is None else regime,active,'fixture')
class ScoreTests(unittest.TestCase):
    def reject_field(self,field,value):
        p=pattern();setattr(p,field,value)
        with self.assertRaises(ValueError):score(p)
    def test_nan_confidence_not_promoted_to_97(self):self.reject_field('confidence',math.nan)
    def test_infinite_confidence_not_clamped(self):self.reject_field('confidence',math.inf)
    def test_out_of_range_confidence_not_clamped(self):self.reject_field('confidence',101.)
    def test_boolean_confidence_not_numeric(self):self.reject_field('confidence',True)
    def test_array_confidence_not_scalar(self):self.reject_field('confidence',np.array([90.]))
    def test_complex_confidence_not_real(self):self.reject_field('confidence',np.complex128(90))
    def test_temporal_confidence_not_numeric(self):self.reject_field('confidence',np.timedelta64(90,'s'))
    def test_unknown_direction_rejected(self):self.reject_field('direction','BUY')
    def test_wrong_side_geometry_rejected(self):self.reject_field('stop_loss',101.)
    def test_nonfinite_rr_rejected(self):
        p=pattern();p.entry=1e-300;p.stop_loss=np.nextafter(1e-300,0);p.take_profit=1e308
        with self.assertRaises(ValueError):score(p)
    def test_nan_htf_strength_rejected(self):
        with self.assertRaises(ValueError):score(bias={'bias':'BULL','strength':math.nan})
    def test_negative_htf_strength_rejected(self):
        with self.assertRaises(ValueError):score(bias={'bias':'BULL','strength':-1})
    def test_excessive_htf_strength_rejected(self):
        with self.assertRaises(ValueError):score(bias={'bias':'BULL','strength':11})
    def test_unknown_bias_rejected(self):
        with self.assertRaises(ValueError):score(bias={'bias':'SIDEWAYS','strength':0})
    def test_unknown_regime_rejected(self):
        with self.assertRaises(ValueError):score(regime={'name':'surprise'})
    def test_text_false_killzone_rejected(self):
        with self.assertRaises(ValueError):score(active='False')
    def test_valid_weights_and_grades_unchanged(self):
        self.assertEqual(score(),(97.,'B',''))
        self.assertEqual(score(bias={'bias':'BULL','strength':6},regime={'name':'TRENDING_UP'}),(97.,'A',''))
    def test_valid_opposing_htf_still_blocks(self):
        value,grade,reason=score(bias={'bias':'BEAR','strength':4});self.assertEqual((value,grade),(0.,'X'));self.assertTrue(reason.startswith('BLOCKED:'))
    def test_numeric_text_normalized_without_input_mutation(self):
        p=pattern();p.confidence='90';p.entry='100';p.stop_loss='99';p.take_profit='102'
        self.assertEqual(score(p),score());self.assertEqual(p.confidence,'90')
class AdjustmentTests(unittest.TestCase):
    def reject(self,**values):
        regime={'atr':1.,'sl_mult':1.5,'tp_mult':3.};regime.update(values)
        with self.assertRaises(ValueError):filt.adjust_sl_tp(pattern(),regime)
    def test_negative_atr_rejected(self):self.reject(atr=-1)
    def test_zero_atr_rejected(self):self.reject(atr=0)
    def test_nan_atr_rejected(self):self.reject(atr=math.nan)
    def test_boolean_atr_rejected(self):self.reject(atr=True)
    def test_negative_stop_multiple_rejected(self):self.reject(sl_mult=-1)
    def test_zero_target_multiple_rejected(self):self.reject(tp_mult=0)
    def test_infinite_multiple_rejected(self):self.reject(tp_mult=math.inf)
    def test_nonpositive_generated_prices_rejected(self):self.reject(atr=100.)
    def test_overflowing_generated_levels_rejected(self):self.reject(atr=1e308)
    def test_precision_and_side_preserved(self):
        self.assertEqual(filt.adjust_sl_tp(pattern(),{'atr':.12345,'sl_mult':1.5,'tp_mult':3}),(99.814825,100.37035))
        self.assertEqual(filt.adjust_sl_tp(pattern(side=Direction.BEARISH),{'atr':1.}),(101.5,97.))
    def test_default_uses_structural_risk(self):self.assertEqual(filt.adjust_sl_tp(pattern(),{}),(98.5,103.))
class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.stack=ExitStack();self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(filt,'compute_htf_bias',return_value=BIAS))
        self.sf=filt.SignalFilter(min_confidence=0,min_grade='D')
    def process(self,rows,**kw):return self.sf.process(rows,{},as_of=NOW,**kw)[0]
    def test_group_timeframe_mismatch_rejected_before_claim(self):
        with self.assertRaises(ValueError):self.process({'M1':[pattern()]})
        self.assertEqual(self.sf.dedup._seen,{})
    def test_unknown_timeframe_group_rejected(self):
        with self.assertRaises(ValueError):self.process({'m5':[]})
    def test_late_group_error_does_not_consume_first_slot(self):
        with self.assertRaises(ValueError):self.process({'M5':[pattern()],'M15':[pattern('M1')]})
        self.assertEqual(self.sf.dedup._seen,{})
    def test_late_scoring_error_does_not_consume_first_slot(self):
        calls=0
        def recal(*a):
            nonlocal calls
            calls+=1
            if calls==2:raise ValueError('scoring failure')
            return (80.,'A','')
        with patch.object(filt,'recalibrate_confidence',side_effect=recal),self.assertRaises(ValueError):self.process({'M5':[pattern()],'M15':[pattern('M15')]})
        self.assertEqual(self.sf.dedup._seen,{})
    def test_numeric_text_signal_emits_native_floats(self):
        p=pattern();p.confidence='90';p.entry='100';p.stop_loss='99';p.take_profit='102'
        emitted=self.process({'M5':[p]})['M5'][0]
        for field in ('entry','stop_loss','take_profit','confidence'):self.assertIs(type(getattr(emitted,field)),float)
        self.assertEqual(p.entry,'100')
    def test_key_levels_detached_from_source(self):
        p=pattern();emitted=self.process({'M5':[p]})['M5'][0];p.key_levels[0]=500.;self.assertEqual(emitted.key_levels,[100.125])
    def test_key_levels_native_and_finite(self):
        p=pattern();p.key_levels=['100.125'];self.assertEqual(self.process({'M5':[p]})['M5'][0].key_levels,[100.125])
    def test_bad_key_levels_rejected_before_claim(self):
        p=pattern();p.key_levels=[math.nan]
        with self.assertRaises(ValueError):self.process({'M5':[p]})
        self.assertEqual(self.sf.dedup._seen,{})
    def test_naive_candidate_timestamp_rejected(self):
        p=pattern();p.timestamp=NOW.replace(tzinfo=None)
        with self.assertRaises(ValueError):self.process({'M5':[p]})
    def test_submicro_candidate_timestamp_rejected(self):
        p=pattern();p.timestamp=pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1)
        with self.assertRaises(ValueError):self.process({'M5':[p]})
    def test_offset_candidate_timestamp_normalized(self):
        from datetime import timedelta
        p=pattern();p.timestamp=NOW.astimezone(timezone(timedelta(hours=5)));self.assertEqual(self.process({'M5':[p]})['M5'][0].timestamp,NOW)
    def test_bad_notes_rejected_without_claim(self):
        p=pattern();p.notes=None
        with self.assertRaises(ValueError):self.process({'M5':[p]})
        self.assertEqual(self.sf.dedup._seen,{})
    def test_wrong_side_still_skipped(self):
        p=pattern();p.stop_loss=101.;self.assertEqual(self.process({'M5':[p]}),{'M5':[]})
    def test_neutral_watch_still_skipped(self):self.assertEqual(self.process({'M5':[pattern(side=Direction.NEUTRAL)]}),{'M5':[]})
    def test_valid_repeat_dedup_unchanged(self):
        self.assertEqual(len(self.process({'M5':[pattern()]})['M5']),1);self.assertEqual(self.process({'M5':[pattern()]}),{'M5':[]})
    def test_valid_batch_order_and_structural_levels_preserved(self):
        p=pattern();q=pattern('M15',Direction.BEARISH);rows=self.process({'M5':[p],'M15':[q]},apply_dedup=False)
        self.assertEqual(list(rows),['M5','M15']);self.assertEqual((rows['M5'][0].stop_loss,rows['M5'][0].take_profit),(99.,102.))
