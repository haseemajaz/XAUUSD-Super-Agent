"""Finite matrix contracts and unrounded candle-gate thresholds."""
import copy,dataclasses,json,math,unittest
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
import candle_matrix as m

def frame(n=80):
    c=100.+np.arange(n)*.1
    return pd.DataFrame({'Open':c-.02,'High':c+.12,'Low':c-.12,'Close':c},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))
def matrix(scores,required=None):
    required=list(scores) if required is None else required
    def analyze(f,tf):
        if f is None:return None
        s=scores[tf];return {'timeframe':tf,'score':s,'bias':'BULLISH' if s>=15 else 'BEARISH' if s<=-15 else 'NEUTRAL'}
    with patch.object(m,'analyze_timeframe',side_effect=analyze):return m.build_candle_matrix({tf:frame() for tf in scores},required)
class GateTests(unittest.TestCase):
    def reject(self,value):
        with self.assertRaises(ValueError):m.candle_gate(value,'BUY','H1')
    def test_nan_coverage_cannot_allow(self):self.reject(dataclasses.replace(matrix({'H1':0}),coverage_pct=math.nan))
    def test_infinite_coverage_cannot_allow(self):self.reject(dataclasses.replace(matrix({'H1':0}),coverage_pct=math.inf))
    def test_nan_consensus_cannot_allow(self):self.reject(dataclasses.replace(matrix({'H1':0}),consensus_score=math.nan))
    def test_boolean_coverage_rejected(self):self.reject(dataclasses.replace(matrix({'H1':0}),coverage_pct=True))
    def test_array_coverage_rejected(self):self.reject(dataclasses.replace(matrix({'H1':0}),coverage_pct=np.array([100.])))
    def test_complex_frame_score_rejected(self):
        x=matrix({'H1':0});x.frames['H1']['score']=complex(0);self.reject(x)
    def test_out_of_range_coverage_rejected(self):self.reject(dataclasses.replace(matrix({'H1':0}),coverage_pct=101.))
    def test_inconsistent_coverage_rejected(self):self.reject(dataclasses.replace(matrix({'H1':0},['H1','H4']),coverage_pct=100.))
    def test_fabricated_consensus_rejected(self):self.reject(dataclasses.replace(matrix({'H1':-40}),consensus_score=0.))
    def test_wrong_consensus_bias_rejected(self):self.reject(dataclasses.replace(matrix({'H1':30}),consensus_bias='BEARISH'))
    def test_wrong_alignment_rejected(self):self.reject(dataclasses.replace(matrix({'H1':30}),alignment_pct=0.))
    def test_wrong_conflict_rejected(self):self.reject(dataclasses.replace(matrix({'H1':30}),conflict=True))
    def test_available_names_must_match_frames(self):self.reject(dataclasses.replace(matrix({'H1':0}),available_timeframes=[]))
    def test_frame_names_must_be_required(self):self.reject(dataclasses.replace(matrix({'H1':0}),required_timeframes=['H4']))
    def test_nan_frame_score_rejected(self):
        x=matrix({'H1':0});x.frames['H1']['score']=math.nan;self.reject(x)
    def test_out_of_range_frame_score_rejected(self):
        x=matrix({'H1':0});x.frames['H1']['score']=101;self.reject(x)
    def test_missing_score_explicit_error(self):
        x=matrix({'H1':0});del x.frames['H1']['score'];self.reject(x)
    def test_bad_frame_container_explicit_error(self):self.reject(dataclasses.replace(matrix({'H1':0}),frames=[]))
    def test_unknown_signal_timeframe_rejected(self):
        with self.assertRaises(ValueError):m.candle_gate(matrix({'H1':0}),'BUY','H2')
    def test_nonstring_side_rejected(self):
        class Side:
            def __str__(self):return 'BUY'
        with self.assertRaises(ValueError):m.candle_gate(matrix({'H1':0}),Side())
    def test_legacy_minimal_adapter_still_supported(self):self.assertTrue(m.candle_gate(SimpleNamespace(coverage_pct=100.,consensus_score=0.,frames={}),'BUY','H1')[0])
    def test_minimal_adapter_nan_also_rejected(self):self.reject(SimpleNamespace(coverage_pct=math.nan,consensus_score=0.,frames={}))
    def test_consensus_just_inside_threshold_not_rounded_to_block(self):self.assertTrue(m.candle_gate(matrix({'H1':-27.96}),'BUY','H1')[0])
    def test_exact_consensus_threshold_blocks(self):self.assertFalse(m.candle_gate(matrix({'H1':-28.}),'BUY','H1')[0])
    def test_sell_exact_consensus_threshold_blocks(self):self.assertFalse(m.candle_gate(matrix({'H1':28.}),'SELL','H1')[0])
    def test_scores_not_mutated_by_gate(self):
        x=matrix({'H1':0});before=copy.deepcopy(x);m.candle_gate(x,'BUY','H1');self.assertEqual(x,before)
class BuilderTests(unittest.TestCase):
    def test_explicit_empty_requirements_rejected(self):
        with self.assertRaises(ValueError):m.build_candle_matrix({},[])
    def test_string_requirements_rejected(self):
        with self.assertRaises(ValueError):m.build_candle_matrix({},'H1')
    def test_unknown_requirement_rejected(self):
        with self.assertRaises(ValueError):m.build_candle_matrix({'H2':frame()},['H2'])
    def test_unknown_extra_mapping_label_rejected(self):
        with self.assertRaises(ValueError):m.build_candle_matrix({'H2':None},['H1'])
    def test_nonmapping_batch_rejected(self):
        with self.assertRaises(ValueError):m.build_candle_matrix([],['H1'])
    def test_tuple_requirements_supported(self):self.assertEqual(m.build_candle_matrix({'H1':frame()},('H1',)).coverage_pct,100.)
    def test_consensus_precision_preserved(self):self.assertEqual(matrix({'H1':-27.96}).consensus_score,-27.96)
    def test_numeric_text_frames_normalized(self):self.assertEqual(m.analyze_timeframe(frame().astype(str),'H1'),m.analyze_timeframe(frame(),'H1'))
    def test_invalid_short_data_not_hidden(self):
        f=frame(10);f['High']=math.nan
        with self.assertRaises(ValueError):m.analyze_timeframe(f,'H1')
    def test_boolean_price_rejected(self):
        f=frame().astype(object);f.iloc[2,f.columns.get_loc('Open')]=True
        with self.assertRaises(ValueError):m.analyze_timeframe(f,'H1')
    def test_temporal_price_rejected(self):
        f=frame().astype(object);f.iloc[2,f.columns.get_loc('Close')]=np.timedelta64(100,'s')
        with self.assertRaises(ValueError):m.analyze_timeframe(f,'H1')
    def test_duplicate_columns_rejected_explicitly(self):
        with self.assertRaises(ValueError):m.analyze_timeframe(pd.concat([frame(),frame()[['Open']]],axis=1),'H1')
    def test_offset_indexes_canonicalized(self):
        f=frame();g=f.copy();g.index=g.index.tz_convert('Asia/Karachi');self.assertEqual(m.analyze_timeframe(f,'H1'),m.analyze_timeframe(g,'H1'))
    def test_price_precision_preserved(self):
        f=frame();f[['Open','High','Low','Close']]+=.00123;self.assertEqual(m.analyze_timeframe(f,'H1')['close'],float(f.Close.iloc[-1]))
    def test_atr_precision_preserved(self):
        f=frame()*1e-6;self.assertGreater(m.analyze_timeframe(f,'H1')['atr'],0.)
    def test_htf_threshold_uses_unrounded_local_score(self):
        f=frame();f[['Open','High','Low','Close']]=100.;f.iloc[-1,f.columns.get_loc('High')]=100.90818181818182;f.iloc[-1,f.columns.get_loc('Low')]=99.90818181818182
        with patch.object(m,'evaluate_candle_logics',return_value=[]):x=m.build_candle_matrix({'H4':f},['H4'])
        self.assertAlmostEqual(x.frames['H4']['score'],-17.96);self.assertTrue(m.candle_gate(x,'BUY','H4')[0])
    def test_batch_owns_required_inputs_before_evaluation(self):
        first,second=frame(),frame();expected=m.analyze_timeframe(second,'H4');original=m.analyze_timeframe
        def analyze(f,tf):
            if tf=='H1':second[['Open','High','Low','Close']]=100.
            return original(f,tf)
        with patch.object(m,'analyze_timeframe',side_effect=analyze):x=m.build_candle_matrix({'H1':first,'H4':second},['H1','H4'])
        self.assertEqual(x.frames['H4'],expected)
    def test_valid_short_and_missing_frames_remain_unready(self):
        self.assertIsNone(m.analyze_timeframe(frame(54),'H1'));self.assertIsNone(m.analyze_timeframe(None,'H1'))
    def test_extreme_derived_outputs_do_not_publish_nan(self):
        f=frame()*1e305
        try:x=m.analyze_timeframe(f,'H1')
        except ValueError:return
        json.dumps(x,allow_nan=False)
