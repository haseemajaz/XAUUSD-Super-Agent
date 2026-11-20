import json
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from fib_fvg_research import backtest_fvg_timeframe,build_fib_fvg_research
from fib_fvg_tracker import update_zone_tracker
import test_fib_fvg_research as legacy
import test_v2518_integration_integrity as integration

UTC=timezone.utc

def report_row(report,stamp):
    return next(row for row in report['trades'] if pd.Timestamp(row['formed'])==stamp)

def base_frame():
    df=legacy.research_frame()
    df.iloc[31:]=[105.,107.,103.,105.,1000.]
    return df

class ResearchValidationTests(unittest.TestCase):
    def test_horizon_requires_genuine_positive_integer(self):
        for value in (True,False,0,-1,2.5,float('nan'),float('inf')):
            with self.subTest(value=value),self.assertRaises(ValueError):backtest_fvg_timeframe(None,'H1',horizon=value)

    def test_sample_gate_requires_positive_integer_even_empty_map(self):
        for value in (True,0,-1,1.5,float('nan')):
            with self.subTest(value=value),self.assertRaises(ValueError):build_fib_fvg_research({},min_samples=value)

    def test_unknown_timeframe_rejected_before_data_shortcut(self):
        with self.assertRaises(ValueError):backtest_fvg_timeframe(None,'H9')

    def test_naive_duplicate_and_reverse_indices_rejected(self):
        df=base_frame()
        cases=[df.set_axis(df.index.tz_localize(None)),df.iloc[::-1],df.set_axis([df.index[0]]*len(df))]
        for case in cases:
            with self.subTest(case=str(type(case.index))),self.assertRaises(ValueError):backtest_fvg_timeframe(case,'H1')

    def test_invalid_ohlc_and_volume_rejected(self):
        for column,value in [('Close',np.nan),('High',np.inf),('Low',0.),('Volume',-1.),('Volume',np.nan),('High',90.)]:
            df=base_frame();df.at[df.index[25],column]=value
            with self.subTest(column=column,value=value),self.assertRaises(ValueError):backtest_fvg_timeframe(df,'H1')

    def test_boolean_prices_rejected(self):
        df=base_frame();df['Open']=df['Open'].astype(object);df.at[df.index[25],'Open']=True
        with self.assertRaises(ValueError):backtest_fvg_timeframe(df,'H1')

    def test_missing_volume_is_explicit_validation_error(self):
        with self.assertRaises(ValueError):backtest_fvg_timeframe(base_frame().drop(columns='Volume'),'H1')

    def test_short_malformed_frames_do_not_hide_behind_insufficient_data(self):
        df=base_frame().iloc[:30];df=df.set_axis(df.index.tz_localize(None))
        with self.assertRaises(ValueError):backtest_fvg_timeframe(df,'H1')

class ResearchAccountingTests(unittest.TestCase):
    def test_expectancy_uses_resolved_outcomes_not_censored_zeros(self):
        df=legacy.research_frame()
        df.iloc[58]=[118.,120.,116.,119.,1000.]
        df.iloc[59]=[121.,131.,120.,130.,1000.]
        df.iloc[60]=[132.,134.,130.,133.,1000.]
        report=backtest_fvg_timeframe(df,'H1',horizon=20,min_samples=1)
        resolved=[r['r'] for r in report['trades'] if r['outcome'] in {'WIN','LOSS'}]
        self.assertTrue(resolved)
        self.assertGreater(len(report['trades']),len(resolved))
        self.assertEqual(report['metrics']['expectancy_r'],round(sum(resolved)/len(resolved),3))

    def test_censored_and_untouched_trades_do_not_fabricate_zero_return(self):
        report=backtest_fvg_timeframe(base_frame(),'H1',horizon=20,min_samples=1)
        rows=[r for r in report['trades'] if r['outcome'] in {'NO_TOUCH','EXPIRED'}]
        self.assertTrue(rows);self.assertTrue(all(row['r'] is None for row in rows))

    def test_last_full_horizon_formation_is_not_skipped(self):
        df=base_frame();idx=len(df)-20-1
        df.iloc[idx-2]=[98.,100.,96.,99.,1000.]
        df.iloc[idx-1]=[101.,111.,100.,110.,1000.]
        df.iloc[idx]=[112.,114.,110.,113.,1000.]
        report=backtest_fvg_timeframe(df,'H1',horizon=20)
        self.assertTrue(any(pd.Timestamp(r['formed'])==df.index[idx] for r in report['trades']))

    def test_entry_bar_prior_high_cannot_claim_target_win(self):
        df=base_frame();df.iloc[31]=[110.,118.,104.,110.,1000.]
        with patch('fib_fvg_research._atr_at',return_value=4.):report=backtest_fvg_timeframe(df,'H1',horizon=20)
        row=report_row(report,df.index[30]);self.assertEqual(row['outcome'],'EXPIRED')
        self.assertTrue(row['entry_bar_target_ambiguous'])

    def test_entry_bar_target_is_allowed_when_entry_available_at_open(self):
        df=base_frame();df.iloc[31]=[105.,118.,104.,110.,1000.]
        with patch('fib_fvg_research._atr_at',return_value=4.):report=backtest_fvg_timeframe(df,'H1',horizon=20)
        self.assertEqual(report_row(report,df.index[30])['outcome'],'WIN')

    def test_ambiguous_entry_target_can_resolve_on_later_bar(self):
        df=base_frame();df.iloc[31]=[110.,118.,104.,110.,1000.];df.iloc[32]=[106.,118.,104.,110.,1000.]
        with patch('fib_fvg_research._atr_at',return_value=4.):report=backtest_fvg_timeframe(df,'H1',horizon=20)
        row=report_row(report,df.index[30]);self.assertEqual(row['outcome'],'WIN');self.assertEqual(row['bars_to_exit'],1)

    def test_sessions_use_utc_not_display_timezone(self):
        df=base_frame();df.index=df.index.tz_convert('Asia/Karachi')
        report=backtest_fvg_timeframe(df,'H1',horizon=20)
        self.assertEqual(report_row(report,df.index[30])['session'],'ASIA')

    def test_precision_is_preserved_in_report_trade_levels(self):
        df=base_frame();df.iloc[28]=[100.,100.001,99.999,100.,1000.]
        df.iloc[29]=[100.001,100.004,100.,100.003,1000.]
        df.iloc[30]=[100.004,100.005,100.004,100.0045,1000.]
        df.iloc[31]=[100.0025,100.0035,100.002,100.003,1000.]
        with patch('fib_fvg_research._atr_at',return_value=.001):report=backtest_fvg_timeframe(df,'H1',horizon=20)
        row=report_row(report,df.index[30]);self.assertLess(row['stop'],row['entry']);self.assertLess(row['entry'],row['target'])
        self.assertAlmostEqual(row['entry'],100.0025)

    def test_report_discloses_horizon_and_censoring_policy(self):
        report=build_fib_fvg_research({'H1':base_frame()},horizon=20)
        self.assertEqual(report['horizon_bars'],20)
        self.assertEqual(report['horizon_origin'],'FORMATION_BAR')
        self.assertEqual(report['return_basis'],'RESOLVED_OUTCOMES_ONLY')

class TrackerCoverageTests(unittest.TestCase):
    def test_missing_timeframe_does_not_expire_observed_zone(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);update_zone_tracker(integration.zone_packet(),p/'state.json',p/'events.json')
            for _ in range(3):result=update_zone_tracker({'timeframes':{}},p/'state.json',p/'events.json',expire_after_cycles=2)
            self.assertEqual(next(iter(result['state']['zones'].values()))['state'],'OPEN')
            self.assertEqual(next(iter(result['state']['zones'].values()))['missing_cycles'],0)
            self.assertEqual(result['state']['unobserved_timeframes'],['H1'])
            self.assertEqual(result['state']['current_observed_active_count'],0)

    def test_valid_empty_timeframe_does_expire_missing_zone(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);update_zone_tracker(integration.zone_packet(),p/'state.json',p/'events.json')
            for _ in range(2):result=update_zone_tracker({'timeframes':{'H1':{'fair_value_gaps':[]}}},p/'state.json',p/'events.json',expire_after_cycles=2)
            self.assertEqual(next(iter(result['state']['zones'].values()))['state'],'EXPIRED')

    def test_prior_clock_cannot_roll_tracker_backwards(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);update_zone_tracker(integration.zone_packet(),p/'state.json',p/'events.json',now=datetime(2026,2,1,tzinfo=UTC))
            before=(p/'state.json').read_bytes()
            with self.assertRaises(ValueError):update_zone_tracker(integration.zone_packet(),p/'state.json',p/'events.json',now=datetime(2026,1,1,tzinfo=UTC))
            self.assertEqual((p/'state.json').read_bytes(),before)


class ExtendedResearchTests(unittest.TestCase):
    def mirrored(self,df):
        result=df.copy()
        for col,source in [('Open','Open'),('High','Low'),('Low','High'),('Close','Close')]:result[col]=220.-df[source]
        return result

    def test_sell_entry_bar_prior_low_cannot_claim_target(self):
        df=base_frame();df.iloc[31]=[110.,118.,104.,110.,1000.];df=self.mirrored(df)
        with patch('fib_fvg_research._atr_at',return_value=4.):report=backtest_fvg_timeframe(df,'H1',horizon=20)
        row=report_row(report,df.index[30]);self.assertEqual(row['direction'],'SELL');self.assertEqual(row['outcome'],'EXPIRED')
        self.assertTrue(row['entry_bar_target_ambiguous'])

    def test_sell_entry_available_at_open_allows_target(self):
        df=base_frame();df.iloc[31]=[105.,118.,104.,110.,1000.];df=self.mirrored(df)
        with patch('fib_fvg_research._atr_at',return_value=4.):report=backtest_fvg_timeframe(df,'H1',horizon=20)
        self.assertEqual(report_row(report,df.index[30])['outcome'],'WIN')

    def test_source_frame_not_mutated_by_utc_normalization(self):
        df=base_frame();df.index=df.index.tz_convert('Asia/Karachi');before=df.copy(deep=True)
        backtest_fvg_timeframe(df,'H1',horizon=20)
        pd.testing.assert_frame_equal(df,before)

    def test_missing_data_cannot_produce_ready_report(self):
        result=build_fib_fvg_research({'H1':None},min_samples=1)
        self.assertEqual(result['ready_timeframes'],[])
        self.assertEqual(result['timeframes']['H1']['sample_size'],0)

    def test_future_tracker_formation_rejected_without_state_write(self):
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder);packet=integration.zone_packet()
            with self.assertRaisesRegex(ValueError,'future'):
                update_zone_tracker(packet,p/'state.json',p/'events.json',now=datetime(2026,1,1,tzinfo=UTC))
            self.assertFalse((p/'state.json').exists())


class DerivedGeometryTests(unittest.TestCase):
    def test_positive_ohlc_cannot_emit_negative_derived_stop(self):
        df=base_frame()
        with patch('fib_fvg_research._atr_at',return_value=1000.):
            with self.assertRaisesRegex(ValueError,'Derived.*geometry'):
                backtest_fvg_timeframe(df,'H1',horizon=20)

if __name__=='__main__':unittest.main()
