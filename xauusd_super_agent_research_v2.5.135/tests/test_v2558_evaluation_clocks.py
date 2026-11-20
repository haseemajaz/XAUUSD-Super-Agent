"""UTC evaluation snapshots, exact dedup buckets and in-process claims."""
import copy
import sqlite3
import threading
import unittest
from contextlib import nullcontext,ExitStack
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timedelta,timezone,date
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import signal_filter as filt
from signal_filter import SignalFilter,SignalDedup,in_killzone
from market_context import session_context
from portfolio_risk import session_name,PortfolioRiskGuard
from patterns import Pattern,PatternType,Direction
NOW=datetime(2026,1,5,8,tzinfo=timezone.utc)
def pattern(direction=Direction.BULLISH,tf='M5'):
    return Pattern('clock fixture',PatternType.CHART,direction,90.,tf,NOW,100.,99. if direction==Direction.BULLISH else 101.,102. if direction==Direction.BULLISH else 98.,notes='fixture')
def setup_filter(sf,case):
    stack=ExitStack();case.addCleanup(stack.close)
    stack.enter_context(patch.object(filt,'compute_htf_bias',return_value={'bias':'NEUTRAL','strength':0}))
    stack.enter_context(patch.object(filt,'recalibrate_confidence',return_value=(80.,'A','')))
    return sf

class ClockValidationTests(unittest.TestCase):
    def reject(self,fn,value):
        with self.assertRaises(ValueError):fn(value)
    def test_killzone_naive_not_guessed_utc(self):self.reject(in_killzone,NOW.replace(tzinfo=None))
    def test_context_naive_not_guessed_utc(self):self.reject(session_context,NOW.replace(tzinfo=None))
    def test_context_naive_iso_not_guessed_utc(self):self.reject(session_context,'2026-01-05T08:00:00')
    def test_context_epoch_integer_not_implicitly_date(self):self.reject(session_context,0)
    def test_context_date_only_not_implicitly_midnight(self):self.reject(session_context,date(2026,1,5))
    def test_context_submicro_not_truncated(self):self.reject(session_context,pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1))
    def test_context_iso_submicro_not_truncated(self):self.reject(session_context,'2026-01-05T08:00:00.1234567Z')
    def test_killzone_submicro_refused(self):self.reject(in_killzone,pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1))
    def test_portfolio_session_submicro_refused(self):self.reject(session_name,pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1))
    def test_dedup_naive_not_guessed_utc(self):self.reject(lambda v:SignalDedup()._bucket(v),NOW.replace(tzinfo=None))
    def test_dedup_false_not_wallclock_fallback(self):self.reject(lambda v:SignalDedup()._bucket(v),False)
    def test_dedup_submicro_refused(self):self.reject(lambda v:SignalDedup()._bucket(v),pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1))
    def test_aware_context_iso_compatibility(self):self.assertEqual(session_context(NOW),session_context(NOW.isoformat()))
    def test_offsets_normalize_to_identical_context(self):self.assertEqual(session_context(NOW),session_context(NOW.astimezone(ZoneInfo('Asia/Karachi'))))
    def test_context_exact_evaluation_time_disclosed(self):self.assertEqual(session_context(NOW)['evaluated_utc'],NOW.isoformat())
    def test_context_nat_refused(self):self.reject(session_context,pd.NaT)

class BucketTests(unittest.TestCase):
    def test_pre_epoch_uses_floor_not_truncation(self):
        _,key=SignalDedup()._bucket(datetime(1969,12,31,23,59,59,900000,tzinfo=timezone.utc))
        self.assertEqual(key,'1969-12-31T23:45:00+00:00')
    def test_distant_future_microsecond_not_rounded_to_next_bucket(self):
        _,key=SignalDedup()._bucket(datetime(9999,1,1,0,14,59,999999,tzinfo=timezone.utc));self.assertEqual(key,'9999-01-01T00:00:00+00:00')
    def test_exact_bucket_boundary_changes(self):
        d=SignalDedup(15);p=pattern();d.register(p,NOW-timedelta(microseconds=1));self.assertFalse(d.is_duplicate(p,NOW))
    def test_configured_long_bucket_not_erased_by_two_hour_cleanup(self):
        d=SignalDedup(180);start=NOW.replace(hour=0,minute=1);d.register(pattern(),start)
        d.register(pattern(Direction.BEARISH,'M15'),start+timedelta(hours=2,minutes=30));self.assertTrue(d.is_duplicate(pattern(),start+timedelta(hours=2,minutes=31)))
    def test_daily_bucket_remains_live(self):
        d=SignalDedup(1440);start=NOW.replace(hour=0,minute=1);d.register(pattern(),start)
        d.register(pattern(Direction.BEARISH),start+timedelta(hours=4));self.assertTrue(d.is_duplicate(pattern(),start+timedelta(hours=5)))
    def test_expired_buckets_pruned_at_actual_bucket_end(self):
        d=SignalDedup(5);d.register(pattern(),NOW);d.register(pattern(Direction.BEARISH),NOW+timedelta(minutes=5));self.assertEqual(len(d._seen),1)
    def test_numpy_boolean_window_not_integer(self):
        with self.assertRaises(ValueError):SignalDedup(np.bool_(True))
    def test_float_window_not_genuine_integer(self):
        with self.assertRaises(ValueError):SignalDedup(15.)
    def test_overflowing_window_has_explicit_validation_error(self):
        with self.assertRaises(ValueError):SignalDedup(2**63)
    def test_offset_equivalent_dedup_key(self):
        d=SignalDedup();p=pattern();d.register(p,NOW);self.assertTrue(d.is_duplicate(p,NOW.astimezone(ZoneInfo('Asia/Karachi'))))
    def test_direction_and_timeframe_keys_remain_independent(self):
        d=SignalDedup();d.register(pattern(),NOW);self.assertFalse(d.is_duplicate(pattern(Direction.BEARISH),NOW));self.assertFalse(d.is_duplicate(pattern(tf='M15'),NOW))
    def test_invalid_register_does_not_mutate_state(self):
        d=SignalDedup();d.register(pattern(),NOW);before=copy.deepcopy(d._seen)
        with self.assertRaises(ValueError):d.register(pattern(Direction.BEARISH),NOW.replace(tzinfo=None))
        self.assertEqual(d._seen,before)

class FilterSnapshotTests(unittest.TestCase):
    def sf(self):return setup_filter(SignalFilter(min_confidence=0,min_grade='D'),self)
    def test_default_clock_sampled_once_for_status_and_claim(self):
        class Clock(datetime):
            calls=0
            @classmethod
            def now(cls,tz=None):
                times=[NOW.replace(hour=1,minute=59,second=59,microsecond=999999),NOW.replace(hour=2),NOW.replace(hour=2,minute=15)]
                result=times[min(cls.calls,2)];cls.calls+=1;return result
        sf=self.sf()
        with patch.object(filt,'datetime',Clock):result=sf.process({'M5':[pattern()]},{},apply_dedup=True)
        self.assertEqual(Clock.calls,1);self.assertTrue(result[3]);self.assertEqual(set(sf.dedup._seen.values()),{NOW.replace(hour=1,minute=59,second=59,microsecond=999999)})
    def test_invalid_time_rejected_before_bias_or_state(self):
        sf=self.sf();before=copy.deepcopy(sf.dedup._seen)
        with patch.object(filt,'compute_htf_bias') as bias,self.assertRaises(ValueError):sf.process({'M5':[pattern()]},{},as_of=NOW.replace(tzinfo=None))
        bias.assert_not_called();self.assertEqual(sf.dedup._seen,before)
    def test_text_false_dedup_flag_not_truthy(self):
        with self.assertRaises(ValueError):self.sf().process({}, {},as_of=NOW,apply_dedup='False')
    def test_filter_submicro_asof_not_used(self):
        with self.assertRaises(ValueError):self.sf().process({}, {},as_of=pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1))
    def test_false_asof_not_attribute_error_or_current_time(self):
        with self.assertRaises(ValueError):self.sf().process({}, {},as_of=False)
    def test_explicit_asof_never_uses_wall_clock(self):
        sf=self.sf()
        class Forbidden(datetime):
            @classmethod
            def now(cls,*a):raise AssertionError('host clock used')
        with patch.object(filt,'datetime',Forbidden):self.assertTrue(sf.process({'M5':[pattern()]},{},as_of=NOW)[0]['M5'])
    def test_concurrent_filter_claim_does_not_emit_twice(self):
        sf=self.sf();barrier=threading.Barrier(2);old_probe=sf.dedup.is_duplicate
        def synchronized(p,when=None):
            value=old_probe(p,when);barrier.wait(timeout=5);return value
        with patch.object(sf.dedup,'is_duplicate',side_effect=synchronized),ThreadPoolExecutor(max_workers=2) as pool:
            results=list(pool.map(lambda _:sf.process({'M5':[pattern()]},{},as_of=NOW),range(2)))
        self.assertEqual(sum(len(r[0]['M5']) for r in results),1)
    def test_disabled_dedup_still_emits_repeat_research_outputs(self):
        sf=self.sf();self.assertTrue(sf.process({'M5':[pattern()]},{},as_of=NOW,apply_dedup=False)[0]['M5']);self.assertTrue(sf.process({'M5':[pattern()]},{},as_of=NOW,apply_dedup=False)[0]['M5']);self.assertEqual(sf.dedup._seen,{})

class ConfigurationTests(unittest.TestCase):
    def reject(self,**kw):
        with self.assertRaises(ValueError):SignalFilter(**kw)
    def test_nonfinite_confidence(self):self.reject(min_confidence=float('nan'))
    def test_boolean_confidence(self):self.reject(min_confidence=True)
    def test_out_of_range_confidence(self):self.reject(min_confidence=101.)
    def test_unknown_grade(self):self.reject(min_grade='Z')
    def test_zero_side_limit(self):self.reject(max_per_tf_per_side=0)
    def test_negative_side_limit(self):self.reject(max_per_tf_per_side=-1)
    def test_boolean_side_limit(self):self.reject(max_per_tf_per_side=True)
    def test_fractional_side_limit(self):self.reject(max_per_tf_per_side=1.5)

class RiskEvaluationTests(unittest.TestCase):
    def test_submicro_evaluation_rejected_before_sql_read(self):
        db=sqlite3.connect(':memory:');self.addCleanup(db.close);db.row_factory=sqlite3.Row
        db.execute('CREATE TABLE trades(id,status,opened_utc,closed_utc,risk_pct,pnl_r)')
        guard=PortfolioRiskGuard(SimpleNamespace(db=db,_usable_scope=lambda:nullcontext()))
        with self.assertRaises(ValueError):guard.evaluate(SimpleNamespace(approved=True,risk_pct=.1),pd.Timestamp(NOW)+pd.Timedelta(nanoseconds=1))
    def test_fixed_utc_portfolio_policy_preserved(self):self.assertEqual(session_name(NOW),'LONDON');self.assertEqual(session_name(NOW.astimezone(ZoneInfo('Asia/Karachi'))),'LONDON')
    def test_dst_live_filter_policies_preserved(self):
        self.assertEqual(in_killzone(datetime(2026,1,5,8,tzinfo=timezone.utc)),(True,'London Open'))
        self.assertEqual(in_killzone(datetime(2026,7,6,7,tzinfo=timezone.utc)),(True,'London Open'))
        self.assertEqual(in_killzone(datetime(2026,3,20,12,tzinfo=timezone.utc)),(True,'NY Open'))

class RadarClockTests(unittest.TestCase):
    def setUp(self):
        import opportunity_radar as radar
        import test_opportunity_radar as fixture
        self.radar=radar;self.frame=fixture.sample_frame();self.price=float(self.frame.High.max()-.8)
    def test_default_uses_nominal_completion_not_source_open(self):
        with patch.object(self.radar,'session_context',wraps=session_context) as clock:
            self.radar.build_opportunity_radar({'M15':self.frame},self.price,timeframes=('M15',))
        self.assertEqual(clock.call_args.args[0],self.frame.index[-1]+timedelta(minutes=15))
    def test_explicit_asof_is_one_shared_context_across_frames(self):
        with patch.object(self.radar,'session_context',wraps=session_context) as clock:
            self.radar.build_opportunity_radar({'M15':self.frame,'M5':self.frame},self.price,timeframes=('M15','M5'),as_of=NOW)
        self.assertEqual(clock.call_count,1);self.assertEqual(clock.call_args.args[0],NOW)
    def test_invalid_explicit_time_not_hidden_by_empty_data(self):
        with self.assertRaises(ValueError):self.radar.build_opportunity_radar({},self.price,as_of=NOW.replace(tzinfo=None))
    def test_default_naive_history_not_inferred_utc(self):
        self.frame.index=self.frame.index.tz_localize(None)
        with self.assertRaises(ValueError):self.radar.build_opportunity_radar({'M15':self.frame},self.price,timeframes=('M15',))

if __name__=='__main__':unittest.main()
