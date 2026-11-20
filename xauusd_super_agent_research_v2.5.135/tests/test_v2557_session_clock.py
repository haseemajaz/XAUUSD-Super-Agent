"""Synthetic decision-close session and fully-contained range regressions."""
import inspect
import io
from contextlib import redirect_stdout
import backtest
import unittest
from unittest.mock import patch
import pandas as pd
import patterns
from patterns import Direction,Pattern,PatternType

def frame(last='2026-01-05T06:45Z',tf='M15',n=100):
    m={'M1':1,'M5':5,'M15':15,'M30':30,'H1':60,'H4':240,'D1':1440,'W1':10080}[tf]
    return pd.DataFrame(dict(Open=100.,High=101.,Low=99.,Close=100.,Volume=10.),index=pd.date_range(end=pd.Timestamp(last),periods=n,freq=f'{m}min'))
def names(fn,f,tf='M15'):return {p.name for p in fn(f,tf)}
def call(fn,*args,tf):
    # Baseline helper accepts no timeframe; compare its actual old semantics,
    # not an artificially unsupported new keyword.
    return fn(*args,**({'tf':tf} if 'tf' in inspect.signature(fn).parameters else {}))

class SessionDecisionTests(unittest.TestCase):
    def test_timezone_equivalence(self):
        f=frame();other=f.copy();other.index=other.index.tz_convert('Asia/Karachi');self.assertEqual(names(patterns.detect_session_and_gold,f),names(patterns.detect_session_and_gold,other))
    def test_tags_remain_source_open(self):
        f=frame();self.assertTrue(all(p.timestamp==f.index[-1] for p in patterns.detect_session_and_gold(f,'M15')))
    def test_metadata_cannot_override_clock(self):
        f=frame();f.attrs={'decision_time':'2040-01-01T00:00Z'};self.assertIn('London Open Session',names(patterns.detect_session_and_gold,f))
    def test_unknown_tf_refused(self):
        with self.assertRaises(ValueError):patterns.detect_session_and_gold(frame(),'BAD')
    def test_naive_index_refused(self):
        f=frame();f.index=f.index.tz_localize(None)
        with self.assertRaises(ValueError):patterns.detect_session_and_gold(f,'M15')
    def test_duplicate_index_refused(self):
        f=frame();f.index=pd.DatetimeIndex([f.index[0],*f.index[:-1]])
        with self.assertRaises(ValueError):patterns.detect_session_and_gold(f,'M15')
    def test_reverse_index_refused(self):
        with self.assertRaises(ValueError):patterns.detect_session_and_gold(frame().iloc[::-1],'M15')
    def test_nat_index_refused(self):
        f=frame();f.index=pd.DatetimeIndex([*f.index[:-1],pd.NaT])
        with self.assertRaises(ValueError):patterns.detect_session_and_gold(f,'M15')
    def test_submicrosecond_refused(self):
        f=frame();f.index=f.index+pd.Timedelta(nanoseconds=1)
        with self.assertRaises(ValueError):patterns.detect_session_and_gold(f,'M15')

CASES=[('london_start','2026-01-05T06:45Z','M15','London Open Session',True),
 ('london_end','2026-01-05T08:45Z','M15','London Open Session',False),
 ('london_midmorning','2026-01-05T09:00Z','M15','London Session (Outside Opening Window)',True),
 ('midmorning_not_dead','2026-01-05T09:00Z','M15','Dead Zone (Avoid Trading)',False),
 ('overlap_start','2026-01-05T11:45Z','M15','London/NY Overlap (Peak Liquidity)',True),
 ('ny_start','2026-01-05T16:45Z','M15','NY Session',True),
 ('deadzone_start','2026-01-05T20:45Z','M15','Dead Zone (Avoid Trading)',True),
 ('asia_start','2026-01-05T21:45Z','M15','Asian Session (Consolidation)',True),
 ('weekday_midnight','2026-01-05T23:45Z','M15','Day Profile: Tuesday',True),
 ('weekly_midnight','2026-01-05T23:45Z','M15','ICT Weekly Template: Tuesday',True),
 ('h1_duration','2026-01-05T06:00Z','H1','London Open Session',True),
 ('h4_duration','2026-01-05T08:00Z','H4','London/NY Overlap (Peak Liquidity)',True),
 ('d1_day','2026-01-05T00:00Z','D1','Day Profile: Tuesday',True),
 ('w1_day','2026-01-05T00:00Z','W1','Day Profile: Monday',True)]
for label,last,tf,name,present in CASES:
    def test(self,last=last,tf=tf,name=name,present=present):self.assertEqual(name in names(patterns.detect_session_and_gold,frame(last,tf),tf),present)
    setattr(SessionDecisionTests,'test_'+label,test)

class KillzoneDecisionTests(unittest.TestCase):
    def test_london_start(self):self.assertTrue(any(n.startswith('London KZ') for n in names(patterns.detect_killzones,frame())))
    def test_london_end(self):self.assertFalse(any(n.startswith('London KZ') for n in names(patterns.detect_killzones,frame('2026-01-05T08:45Z'))))
    def test_london_urgency(self):self.assertTrue(any('(ACTIVE)' in n for n in names(patterns.detect_killzones,frame('2026-01-05T07:05Z'))))
    def test_ny_start(self):self.assertTrue(any(n.startswith('NY KZ') for n in names(patterns.detect_killzones,frame('2026-01-05T11:45Z'))))
    def test_ny_end(self):self.assertFalse(any(n.startswith('NY KZ') for n in names(patterns.detect_killzones,frame('2026-01-05T13:45Z'))))
    def test_pre_london(self):self.assertIn('Pre-London Alert — KZ Opens in < 30min',names(patterns.detect_killzones,frame('2026-01-05T06:15Z')))
    def test_pre_ny(self):self.assertIn('Pre-NY Alert — KZ Opens in < 30min',names(patterns.detect_killzones,frame('2026-01-05T11:15Z')))
    def score(self,last):
        f=frame(last);p=Pattern('fixture',PatternType.CHART,Direction.BULLISH,90.,'M15',f.index[-1].to_pydatetime(),100.,99.,103.)
        return patterns.detect_probability_score(f,'M15',[p]*3)
    def test_score_killzone_clock(self):self.assertTrue(any('In killzone' in p.notes or 'In Killzone' in p.notes for p in self.score('2026-01-05T06:45Z')))
    def test_score_weekday_clock(self):self.assertTrue(any('Good day (Tue' in p.notes for p in self.score('2026-01-05T23:45Z')))

class RangeBoundaryTests(unittest.TestCase):
    def slice(self,f,start,end,tf='H4'):return call(patterns._utc_session,f,pd.Timestamp(start).to_pydatetime(),pd.Timestamp(end).to_pydatetime(),tf=tf)
    def asian(self,f,at,tf='M15'):return call(patterns._asian_session,f,pd.Timestamp(at).to_pydatetime(),tf=tf)
    def test_excludes_end_crossing_bar(self):
        out=self.slice(frame('2026-01-05T08:00Z','H4',3),'2026-01-05T00:00Z','2026-01-05T07:00Z');self.assertEqual(list(out.index),[pd.Timestamp('2026-01-05T00:00Z')])
    def test_excludes_start_crossing_bar(self):
        out=self.slice(frame('2026-01-05T08:00Z','H4',3),'2026-01-05T02:00Z','2026-01-05T08:00Z');self.assertEqual(list(out.index),[pd.Timestamp('2026-01-05T04:00Z')])
    def test_exact_close_included(self):
        f=frame();self.assertIn(f.index[-1],self.slice(f,'2026-01-04T22:00Z','2026-01-05T07:00Z','M15').index)
    def test_not_available_by_supplied_moment(self):
        f=frame();self.assertNotIn(f.index[-1],self.asian(f,'2026-01-05T06:50Z').index)
    def test_new_session_at_2200_has_no_future_bar(self):self.assertTrue(self.asian(frame('2026-01-05T22:00Z'),'2026-01-05T22:00Z').empty)
    def test_previous_night_only(self):
        out=self.asian(frame('2026-01-05T07:15Z'),'2026-01-05T07:30Z');self.assertTrue((out.index>=pd.Timestamp('2026-01-04T22:00Z')).all());self.assertTrue((out.index<pd.Timestamp('2026-01-05T07:00Z')).all())
    def test_aware_boundaries_required(self):
        with self.assertRaises(ValueError):self.slice(frame(),'2026-01-05T00:00','2026-01-05T07:00','M15')
    def test_reversed_range_refused(self):
        with self.assertRaises(ValueError):self.slice(frame(),'2026-01-05T07:00Z','2026-01-05T00:00Z','M15')
    def test_equal_range_empty(self):self.assertTrue(self.slice(frame(),'2026-01-05T07:00Z','2026-01-05T07:00Z','M15').empty)
    def test_does_not_mutate_source(self):
        f=frame();before=f.copy();out=self.asian(f,'2026-01-05T07:00Z');out.iloc[0,0]=1.;pd.testing.assert_frame_equal(f,before)

class FadeWindowTests(unittest.TestCase):
    def fade(self,last):
        f=frame(last,n=130);f[['Open','Close']]=105.;f.High=110.;f.Low=100.;f.iloc[-1,f.columns.get_loc('High')]=114.;f.iloc[-1,f.columns.get_loc('Open')]=108.;f.iloc[-1,f.columns.get_loc('Close')]=108.;f.iloc[-1,f.columns.get_loc('Low')]=107.
        return patterns.detect_asian_range_fade(f,'M15')
    def test_exact_0830_decision_remains_allowed(self):self.assertTrue(self.fade('2026-01-05T08:15Z'))
    def test_after_0830_decision_excluded(self):self.assertEqual(self.fade('2026-01-05T08:30Z'),[])
    def test_subminute_past_0830_excluded(self):self.assertEqual(self.fade('2026-01-05T08:15:00.000001Z'),[])
    def test_asian_final_bar_not_a_london_sweep(self):self.assertEqual(self.fade('2026-01-05T06:45Z'),[])

class ReplayIntegrationTests(unittest.TestCase):
    def replay(self,last):
        f=frame(last,n=22)
        with redirect_stdout(io.StringIO()),patch.object(backtest,'scan_all',side_effect=patterns.detect_killzones):
            return backtest.Backtester(20,2).run(f,'M15')
    def test_first_london_decision_admits_only_current_source_tag(self):
        trades=self.replay('2026-01-05T07:15Z');self.assertTrue(trades)
        self.assertEqual(trades[0].timestamp,pd.Timestamp('2026-01-05T06:45Z').isoformat())
        self.assertEqual(trades[0].decision_time_utc,pd.Timestamp('2026-01-05T07:00Z').isoformat())
    def test_closed_killzone_does_not_create_0900_entry(self):self.assertEqual(self.replay('2026-01-05T09:15Z'),[])

if __name__=='__main__':unittest.main()
