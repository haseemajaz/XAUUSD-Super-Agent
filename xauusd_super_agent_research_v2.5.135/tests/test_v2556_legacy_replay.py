"""Synthetic public legacy replay history and detector boundary checks."""
import copy
import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime,timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
import backtest
from patterns import Pattern,Direction,PatternType

def frame(n=8,tz='UTC'):
    return pd.DataFrame({'Open':[100.]*n,'High':[100.5]*n,'Low':[99.5]*n,'Close':[100.]*n,'Volume':[10.]*n},index=pd.date_range('2026-01-01',periods=n,freq='5min',tz=tz))
def pattern(history,tf='M5',**kw):
    p=Pattern('fixture',PatternType.CHART,Direction.BULLISH,80.,tf,history.index[-1].to_pydatetime(),100.,99.,102.)
    for k,v in kw.items():setattr(p,k,v)
    return p

class FrameBoundaryTests(unittest.TestCase):
    def setUp(self):self.output=io.StringIO()
    def run_frame(self,f,tf='M5',**kw):
        with redirect_stdout(self.output),patch.object(backtest,'scan_all',return_value=[]) as scan:
            result=backtest.Backtester(2,2).run(f,tf,**kw)
        return result,scan
    def refuse(self,f,tf='M5',**kw):
        with self.assertRaises(ValueError):self.run_frame(f,tf,**kw)
    def test_nonframe_not_silent_short_result(self):self.refuse([1])
    def test_empty_frame_not_successful_no_trade_evidence(self):self.refuse(frame(0))
    def test_missing_open_refused_before_scanning(self):self.refuse(frame().drop(columns='Open'))
    def test_naive_index_refused(self):
        f=frame();f.index=f.index.tz_localize(None);self.refuse(f)
    def test_range_index_refused(self):self.refuse(frame().reset_index(drop=True))
    def test_nat_index_refused(self):
        f=frame();f.index=pd.DatetimeIndex([*f.index[:-1],pd.NaT]);self.refuse(f)
    def test_reverse_time_not_silently_sorted(self):self.refuse(frame().iloc[::-1])
    def test_duplicate_time_refused(self):
        f=frame();f.index=pd.DatetimeIndex([f.index[0],*f.index[:-1]]);self.refuse(f)
    def test_duplicate_ohlc_alias_refused(self):
        f=frame();f['open']=f.Open;self.refuse(f)
    def test_unknown_timeframe_refused(self):self.refuse(frame(),'BAD')
    def test_mislabeled_timeframe_cadence_refused(self):self.refuse(frame(),'H1')
    def test_fractional_time_step_refused(self):
        f=frame();f.index=f.index+pd.to_timedelta([0,0,0,0,0,0,0,1],unit='s');self.refuse(f)
    def test_nan_forward_bar_refused_even_without_signals(self):
        f=frame();f.loc[f.index[-1],'High']=float('nan');self.refuse(f)
    def test_infinite_forward_close_refused(self):
        f=frame();f.loc[f.index[-1],'Close']=float('inf');self.refuse(f)
    def test_nonpositive_prices_refused(self):
        f=frame();f.loc[f.index[-1],['Open','High','Low','Close']]=0.;self.refuse(f)
    def test_invalid_open_geometry_refused(self):
        f=frame();f.loc[f.index[-1],'Open']=200.;self.refuse(f)
    def test_boolean_price_refused(self):
        f=frame();f['Open']=f.Open.astype(object);f.loc[f.index[-1],'Open']=True;self.refuse(f)
    def test_negative_volume_refused(self):
        f=frame();f.loc[f.index[-1],'Volume']=-1.;self.refuse(f)
    def test_boolean_volume_refused(self):
        f=frame();f['Volume']=f.Volume.astype(object);f.loc[f.index[-1],'Volume']=True;self.refuse(f)
    def test_complex_price_refused(self):
        f=frame();f['Open']=f.Open.astype(object);f.loc[f.index[-1],'Open']=np.complex128(100+1j);self.refuse(f)
    def test_array_volume_refused(self):
        f=frame();f['Volume']=f.Volume.astype(object);f.at[f.index[-1],'Volume']=np.array([1.]);self.refuse(f)
    def test_temporal_volume_refused(self):
        f=frame();f['Volume']=f.Volume.astype(object);f.at[f.index[-1],'Volume']=np.timedelta64(1,'ns');self.refuse(f)
    def test_negative_spread_refused(self):
        f=frame();f['Spread']=-1.;self.refuse(f)
    def test_boolean_spread_refused(self):
        f=frame();f['Spread']=True;self.refuse(f)
    def test_submicrosecond_index_refused(self):
        f=frame();f.index=f.index+pd.Timedelta(nanoseconds=1);self.refuse(f)
    def test_whole_slot_gaps_remain_allowed(self):self.assertEqual(self.run_frame(frame().drop(frame().index[3]))[0],[])
    def test_precancel_wins_over_invalid_frame(self):
        with self.assertRaises(backtest.BacktestCancelled):self.run_frame(None,cancel_check=lambda:True)
    def test_valid_short_frame_remains_insufficient(self):self.assertEqual(self.run_frame(frame(1))[0],[])
    def test_numeric_text_is_normalized_before_detector(self):
        f=frame().astype(str);observed=[]
        def check(history,tf):observed.append(history.Close.iloc[0]);return []
        with redirect_stdout(self.output),patch.object(backtest,'scan_all',side_effect=check):backtest.Backtester(2,2).run(f,'M5')
        self.assertTrue(observed);self.assertTrue(all(isinstance(value,float) for value in observed))
    def test_closed_cutoff_rejects_forming_last_bar(self):self.refuse(frame(),as_of=frame().index[-1])
    def test_exact_close_cutoff_allowed(self):
        f=frame();self.assertEqual(self.run_frame(f,as_of=f.index[-1]+pd.Timedelta(minutes=5))[0],[])
    def test_naive_cutoff_refused(self):self.refuse(frame(),as_of=datetime(2026,1,1))
    def test_utc_detached_detector_input(self):
        f=frame(tz='Asia/Karachi');before=f.copy();observed=[]
        def check(history,tf):
            observed.append(str(history.index.tz));history.loc[history.index[0],'Close']=999.;return []
        with redirect_stdout(self.output),patch.object(backtest,'scan_all',side_effect=check):backtest.Backtester(2,2).run(f,'M5')
        pd.testing.assert_frame_equal(f,before);self.assertTrue(observed);self.assertEqual(set(observed),{'UTC'})

class DetectorBoundaryTests(unittest.TestCase):
    def run_patterns(self,fn,f=None):
        engine=backtest.Backtester(2,2)
        with redirect_stdout(io.StringIO()),patch.object(backtest,'scan_all',side_effect=fn):result=engine.run(frame() if f is None else f,'M5')
        return result
    def refuse(self,**kw):
        with self.assertRaises(ValueError):self.run_patterns(lambda history,tf:[pattern(history,**kw)])
    def test_nan_confidence_cannot_admit_trade(self):self.refuse(confidence=float('nan'))
    def test_boolean_confidence_refused(self):self.refuse(confidence=True)
    def test_wrong_side_geometry_refused_before_simulation(self):self.refuse(take_profit=98.)
    def test_unknown_direction_refused(self):self.refuse(direction='BUY')
    def test_wrong_timeframe_refused(self):self.refuse(timeframe='H1')
    def test_naive_signal_timestamp_refused(self):self.refuse(timestamp=datetime(2026,1,1))
    def test_old_signal_timestamp_not_reissued_as_current(self):self.refuse(timestamp=datetime(2025,1,1,tzinfo=timezone.utc))
    def test_future_signal_timestamp_refused(self):self.refuse(timestamp=datetime(2030,1,1,tzinfo=timezone.utc))
    def test_empty_name_refused(self):self.refuse(name='')
    def test_detector_failure_not_successful_partial_result(self):
        engine=backtest.Backtester(2,2);calls=[0]
        def fn(history,tf):
            calls[0]+=1
            if calls[0]>1:raise RuntimeError('fixture detector failure')
            return [pattern(history)]
        with redirect_stdout(io.StringIO()),patch.object(backtest,'scan_all',side_effect=fn),self.assertRaises(ValueError):engine.run(frame(12),'M5')
        self.assertEqual(engine.trades,[])
    def test_none_detector_result_refused_consistently(self):
        with self.assertRaises(ValueError):self.run_patterns(lambda h,tf:None)
    def test_detector_prefix_does_not_carry_future_tail_metadata(self):
        f=frame();f.attrs={'future_hint':'fixture future metadata'};observed=[]
        def check(history,tf):observed.append(copy.deepcopy(history.attrs));return []
        self.run_patterns(check,f);self.assertTrue(observed);self.assertTrue(all(item=={} for item in observed))
    def test_external_source_mutation_cannot_change_replay_future(self):
        f=frame()
        def fn(history,tf):f.loc[f.index[2],'High']=200.;return [pattern(history)]
        result=self.run_patterns(fn,f);self.assertEqual(result[0].outcome,'expired')
    def test_timestamp_retains_utc_offset_and_microseconds(self):
        f=frame(tz='Asia/Karachi');f.index=f.index+pd.Timedelta(microseconds=123456)
        result=self.run_patterns(lambda h,tf:[pattern(h)],f)
        self.assertEqual(result[0].timestamp,f.index[1].tz_convert('UTC').isoformat())
    def test_decision_and_entry_bar_times_are_explicit(self):
        result=self.run_patterns(lambda h,tf:[pattern(h)])
        self.assertEqual(result[0].decision_time_utc,(frame().index[1]+pd.Timedelta(minutes=5)).isoformat())
        self.assertEqual(result[0].entry_bar_open_utc,frame().index[2].isoformat())
    def test_repeated_engine_run_has_stable_ids(self):
        engine=backtest.Backtester(2,2)
        with redirect_stdout(io.StringIO()),patch.object(backtest,'scan_all',side_effect=lambda h,tf:[pattern(h)]):
            a=engine.run(frame(),'M5');b=engine.run(frame(),'M5')
        self.assertEqual([t.id for t in a],[t.id for t in b])
    def test_neutral_context_not_treated_as_trade(self):
        self.assertEqual(self.run_patterns(lambda h,tf:[pattern(h,direction=Direction.NEUTRAL)]),[])

class TimingEvidenceTests(unittest.TestCase):
    def result(self):
        with redirect_stdout(io.StringIO()),patch.object(backtest,'scan_all',side_effect=lambda h,tf:[pattern(h)]):
            trades=backtest.Backtester(2,2).run(frame(),'M5')
        return trades
    def test_new_timing_evidence_survives_analysis(self):
        report=backtest.analyze_results(self.result());self.assertIsNotNone(report['trades'][0]['decision_time_utc'])
    def test_entry_before_nominal_decision_refused(self):
        trades=self.result();trades[0].entry_bar_open_utc=trades[0].timestamp
        with self.assertRaises(ValueError):backtest.analyze_results(trades)
    def test_partial_timing_metadata_refused(self):
        trades=self.result();trades[0].decision_time_utc=None
        with self.assertRaises(ValueError):backtest.analyze_results(trades)
    def test_inconsistent_nominal_decision_refused(self):
        trades=self.result();trades[0].decision_time_utc='2026-01-01T01:00:00Z'
        with self.assertRaises(ValueError):backtest.analyze_results(trades)

class RunnerHistoryTests(unittest.TestCase):
    def setUp(self):
        import test_v2553_backtest_lifecycle as lifecycle
        self.fixture=lifecycle.RunnerTests();self.fixture.setUp();self.addCleanup(self.fixture.doCleanups)
    def test_runner_explicitly_requests_closed_candles(self):
        self.fixture.run_job();self.assertIs(self.fixture.feed.get_ohlcv.call_args.kwargs.get('closed_only'),True)
    def test_invalid_loaded_frame_does_not_publish(self):
        self.fixture.feed.get_ohlcv.return_value=frame(180).drop(columns='Open')
        with self.assertRaises(ValueError):self.fixture.run_job()
        self.fixture.old_artifact();self.fixture.feed.disconnect.assert_called_once();self.fixture.analyze.assert_not_called()
    def test_malformed_short_history_not_silent_skip(self):
        self.fixture.feed.get_ohlcv.return_value=frame(1).drop(columns='Open')
        with self.assertRaises(ValueError):self.fixture.run_job()
        self.fixture.old_artifact()
    def test_future_history_not_replayed(self):
        f=frame(180);f.index=f.index+pd.Timedelta(days=36500);self.fixture.feed.get_ohlcv.return_value=f
        with self.assertRaises(ValueError):self.fixture.run_job()
        self.fixture.old_artifact()
    def test_history_cutoff_is_recorded(self):
        result=self.fixture.run_job();evidence=result['history_evidence_by_timeframe']['M5']
        self.assertEqual(evidence['status'],'REPLAYED');self.assertIsNotNone(evidence['cutoff_utc']);self.assertEqual(evidence['rows'],180)
    def test_unavailable_timeframe_is_disclosed(self):
        good=self.fixture.feed.get_ohlcv.return_value;self.fixture.feed.get_ohlcv.side_effect=[None,good]
        result=self.fixture.run_job(timeframes=['H1','M5'])
        self.assertEqual(result['history_evidence_by_timeframe']['H1']['status'],'UNAVAILABLE')

if __name__=='__main__':unittest.main()
