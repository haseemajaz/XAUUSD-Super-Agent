"""Readiness scope, canonical candle identity and conservative cache reuse."""
import copy,math,unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
import numpy as np
import pandas as pd
import live_readiness as r
NOW=datetime(2026,10,7,12,tzinfo=timezone.utc)
def frame():
    idx=pd.date_range(end=pd.Timestamp(NOW)-pd.Timedelta(minutes=5),periods=60,freq='5min')
    return pd.DataFrame({'Open':100.,'High':101.,'Low':99.,'Close':100.2,'Volume':10.},index=idx)
class ReadinessTests(unittest.TestCase):
    def test_explicit_empty_requirements_rejected(self):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':frame()},as_of=NOW,required=[])
    def test_string_requirements_rejected(self):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':frame()},as_of=NOW,required='M5')
    def test_duplicate_requirements_rejected(self):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':frame()},as_of=NOW,required=['M5','M5'])
    def test_unknown_requirement_explicitly_rejected(self):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':frame()},as_of=NOW,required=['H2'])
    def test_fast_flag_must_be_boolean(self):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':frame()},as_of=NOW,validate_contents=0)
    def reject_fast(self,f):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':f},as_of=NOW,validate_contents=False)
    def test_fast_duplicate_index_rejected(self):
        f=frame();f.index=pd.DatetimeIndex(list(f.index[:-1])+[f.index[-2]]);self.reject_fast(f)
    def test_fast_reverse_index_rejected(self):
        f=frame().iloc[::-1];f.index=pd.date_range(end=NOW-timedelta(minutes=5),periods=60,freq='5min')[::-1];self.reject_fast(f)
    def test_fast_mislabelling_rejected(self):
        f=frame();f.index=pd.date_range(end=NOW-timedelta(minutes=5),periods=60,freq='1min');self.reject_fast(f)
    def test_fast_earlier_nat_rejected(self):
        f=frame();f.index=pd.DatetimeIndex([pd.NaT]+list(f.index[1:]));self.reject_fast(f)
    def test_fast_empty_frame_explicit_error(self):self.reject_fast(frame().iloc[:0])
    def test_fast_missing_columns_rejected(self):self.reject_fast(frame().drop(columns='High'))
    def test_fast_scope_does_not_claim_content_validation(self):self.assertFalse(r.require_live_frames({'M5':frame()},as_of=NOW,validate_contents=False)['contents_validated'])
    def test_full_scope_reports_content_validation(self):self.assertTrue(r.require_live_frames({'M5':frame()},as_of=NOW)['contents_validated'])
    def test_boolean_price_rejected(self):
        f=frame().astype(object);f.iloc[0,f.columns.get_loc('Open')]=True
        with self.assertRaises(ValueError):r.require_live_frames({'M5':f},as_of=NOW)
    def test_boolean_volume_rejected(self):
        f=frame().astype(object);f.iloc[0,f.columns.get_loc('Volume')]=False
        with self.assertRaises(ValueError):r.require_live_frames({'M5':f},as_of=NOW)
    def test_temporal_price_rejected(self):
        f=frame().astype(object);f.iloc[0,f.columns.get_loc('Close')]=np.timedelta64(100,'s')
        with self.assertRaises(ValueError):r.require_live_frames({'M5':f},as_of=NOW)
    def test_duplicate_columns_rejected(self):
        with self.assertRaises(ValueError):r.require_live_frames({'M5':pd.concat([frame(),frame()[['Open']]],axis=1)},as_of=NOW)
    def test_one_nanosecond_past_stale_boundary_rejected(self):
        opened=pd.Timestamp(NOW)-pd.Timedelta(seconds=930)-pd.Timedelta(1,unit='ns')
        with self.assertRaises(ValueError):r.candle_readiness('M5',opened,as_of=NOW)
    def test_one_nanosecond_forming_rejected(self):
        opened=pd.Timestamp(NOW)-pd.Timedelta(seconds=300)+pd.Timedelta(1,unit='ns')
        with self.assertRaises(ValueError):r.candle_readiness('M5',opened,as_of=NOW)
class IdentityTests(unittest.TestCase):
    def test_empty_identity_rejected(self):
        with self.assertRaises(ValueError):r.frame_identity({})
    def test_unknown_identity_timeframe_rejected(self):
        with self.assertRaises(ValueError):r.frame_identity({'H2':frame()})
    def test_timezone_equivalent_identity(self):
        f=frame();g=f.copy();g.index=g.index.tz_convert('Asia/Karachi');self.assertEqual(r.frame_identity({'M5':f}),r.frame_identity({'M5':g}))
    def test_numeric_text_identity_matches_numeric_builder_semantics(self):self.assertEqual(r.frame_identity({'M5':frame().astype(str)}),r.frame_identity({'M5':frame()}))
    def test_column_order_does_not_change_identity(self):self.assertEqual(r.frame_identity({'M5':frame()[['Volume','Close','Low','High','Open']]}),r.frame_identity({'M5':frame()}))
    def test_identity_not_reduced_to_pandas_row_hash(self):
        f=frame();g=f.copy();g.loc[g.index[0],'Close']=100.3
        with patch('pandas.util.hash_pandas_object',side_effect=lambda data,index=True:pd.Series(np.zeros(len(data),dtype=np.uint64))):
            self.assertNotEqual(r.frame_identity({'M5':f})['frame_set_sha256'],r.frame_identity({'M5':g})['frame_set_sha256'])
    def test_identity_does_not_mutate_input(self):
        f=frame();before=f.copy(deep=True);r.frame_identity({'M5':f});pd.testing.assert_frame_equal(f,before)
class CacheTests(unittest.TestCase):
    def test_different_builder_invalidates_same_frames(self):
        a=lambda _: {'answer':1};b=lambda _: {'answer':2};old=r.research_for_frames({'M5':frame()},{},a);self.assertEqual(r.research_for_frames({'M5':frame()},old,b)['answer'],2)
    def test_changed_payload_invalidates_cache(self):
        calls=[]
        def build(_):calls.append(1);return {'answer':len(calls)}
        old=r.research_for_frames({'M5':frame()},{},build);old['answer']=999;new=r.research_for_frames({'M5':frame()},old,build);self.assertEqual(new['answer'],2)
    def test_mutating_builder_rejected_and_caller_unchanged(self):
        f=frame();before=f.copy(deep=True)
        def build(rows):rows['M5'].loc[rows['M5'].index[0],'Close']=100.3;return {'answer':1}
        with self.assertRaises(ValueError):r.research_for_frames({'M5':f},{},build)
        pd.testing.assert_frame_equal(f,before)
    def test_original_mutation_during_build_does_not_change_supplied_snapshot(self):
        f=frame()
        def build(rows):
            self.assertIsNone(rows['M5'].index.name);self.assertIsNone(rows['M5'].index.freq)
            f.loc[f.index[0],'Close']=100.3;return {'first':float(rows['M5'].Close.iloc[0])}
        result=r.research_for_frames({'M5':f},{},build);self.assertEqual(result['first'],100.2)
    def test_builder_report_nested_values_detached(self):
        payload={'nested':{'answer':1}}
        result=r.research_for_frames({'M5':frame()},{},lambda _:payload);payload['nested']['answer']=9;self.assertEqual(result['nested']['answer'],1)
    def test_nonmapping_cache_rejected(self):
        with self.assertRaises(ValueError):r.research_for_frames({'M5':frame()},[],lambda _:{})
    def test_noncallable_builder_rejected_even_on_hit(self):
        old=r.research_for_frames({'M5':frame()},{},lambda _: {'answer':1})
        with self.assertRaises(ValueError):r.research_for_frames({'M5':frame()},old,None)
    def test_nonmapping_builder_result_rejected(self):
        with self.assertRaises(ValueError):r.research_for_frames({'M5':frame()},{},lambda _: [('answer',1)])
    def test_nonfinite_builder_payload_rejected(self):
        with self.assertRaises(ValueError):r.research_for_frames({'M5':frame()},{},lambda _:{'answer':math.nan})
    def test_reserved_lineage_rejected(self):
        with self.assertRaises(ValueError):r.research_for_frames({'M5':frame()},{},lambda _:{'source_frames':{'forged':True}})
    def test_context_change_invalidates_cache(self):
        calls=[]
        def build(rows):
            self.assertEqual(list(rows),sorted(rows));calls.append(1);return {'answer':len(calls)}
        frames={'M5':frame(),'H1':frame()}
        old=r.research_for_frames(frames,{},build,cache_context={'horizon':30})
        new=r.research_for_frames(frames,old,build,cache_context={'horizon':60});self.assertEqual(new['answer'],2)
    def test_same_context_reuses_original_report_object(self):
        build=lambda _:{'answer':1};old=r.research_for_frames({'M5':frame()},{},build,cache_context={'horizon':30});self.assertIs(r.research_for_frames({'M5':frame()},old,build,cache_context={'horizon':30}),old)
    def test_invalid_cache_protocol_rebuilds(self):
        for change in ({'report_sha256':'0'*64},{'schema_version':True},{'policy':'AUTHENTICATED'}):
            calls=[]
            def build(_):calls.append(1);return {'answer':len(calls)}
            old=r.research_for_frames({'M5':frame()},{},build);old['cache_binding'].update(change)
            new=r.research_for_frames({'M5':frame()},old,build);self.assertEqual(new['answer'],2)
    def test_invalid_context_rejected(self):
        with self.assertRaises(ValueError):r.research_for_frames({'M5':frame()},{},lambda _:{},cache_context={'bad':math.inf})
