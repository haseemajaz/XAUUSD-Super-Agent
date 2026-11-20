"""Pre-enhancement audit acceptance regressions retained for v2.5.68.
"""
import unittest, math, json
import numpy as np
import pandas as pd
import candle_matrix as cm
import smc_price_action as smc
from asian_studies import heikin_ashi
from patterns import detect_candles
from indicator_math import adx_components
from playbook_strategies import _adx
from fib_fvg_analysis import _fvg_map, _range_fib


def frame(n=80):
    idx=pd.date_range('2026-01-01', periods=n, freq='h', tz='UTC')
    return pd.DataFrame({'Open':99.,'High':99.5,'Low':98.5,'Close':99.},index=idx)

class PreEnhancementAudit(unittest.TestCase):
    def test_matrix_tiny_measured_range_position(self):
        df=frame(); df[:]=[1.,1.+4e-14,1.,1.+4e-14]
        self.assertEqual(cm.analyze_timeframe(df,'H1')['range_position_pct'],100.)

    def test_smc_tiny_measured_close_location(self):
        df=frame(); df[:]=[1.,1.+4e-14,1.,1.+4e-14]
        self.assertEqual(smc._price_action(df,4e-14)['close_location_pct'],100.)

    def test_smc_retains_exact_swing_for_decisions(self):
        df=frame();df.iloc[10,df.columns.get_loc('High')]=100.001
        highs=[s for s in smc._confirmed_swings(df,limit=1000) if s['kind']=='HIGH' and s['position']==10]
        self.assertEqual(highs[0]['price'],100.001)

    def test_smc_no_break_below_real_swing(self):
        df=frame();df.iloc[10,df.columns.get_loc('High')]=100.001
        df.iloc[20,df.columns.get_loc('High')]=100.0008
        df.iloc[20,df.columns.get_loc('Close')]=100.0005
        swing=next(s for s in smc._confirmed_swings(df,limit=1000) if s['kind']=='HIGH' and s['position']==10)
        self.assertEqual(smc._structure_events(df,[swing]),[])

    def test_smc_event_labels_follow_break_chronology(self):
        df=frame(24);idx=df.index
        df.loc[idx[3],'High']=100.;df.loc[idx[10],'Low']=90.
        df.loc[idx[16],['Open','High','Low','Close']]=[91,92,88,89]
        df.loc[idx[20],['Open','High','Low','Close']]=[99,102,98,101]
        swings=[{'kind':'HIGH','price':100.,'time':str(idx[3]),'confirmed_time':str(idx[6]),'position':3},
                {'kind':'LOW','price':90.,'time':str(idx[10]),'confirmed_time':str(idx[13]),'position':10}]
        events=smc._structure_events(df,swings)
        observed={e['break_time']:e['type'] for e in events}
        self.assertEqual(observed,{str(idx[16]):'BOS',str(idx[20]):'CHOCH'})

    def test_equal_shelf_starts_after_latest_confirmation(self):
        df=frame(24);idx=df.index
        df.loc[idx[3],'High']=100.02;df.loc[idx[9],'High']=101.;df.loc[idx[14],'High']=100.
        swings=[{'kind':'HIGH','price':100.02,'time':str(idx[3]),'confirmed_time':str(idx[6]),'position':3},
                {'kind':'HIGH','price':100.,'time':str(idx[14]),'confirmed_time':str(idx[17]),'position':14}]
        self.assertEqual(smc._equal_levels(swings,df,1.,99.)[0]['state'],'RESTING')

    def test_session_levels_invariant_to_index_timezone(self):
        df=frame(24);df['High']=np.arange(24)+100.;df['Low']=np.arange(24)+98.
        df['Open']=df['Close']=np.arange(24)+99.
        self.assertEqual(smc._session_levels(df,122.),smc._session_levels(df.tz_convert('Asia/Karachi'),122.))

    def test_smc_rejects_invalid_consumed_old_ohlc(self):
        df=frame();df.iloc[20,df.columns.get_loc('High')]=90.
        with self.assertRaises(ValueError):smc.analyze_timeframe(df,'H1')

    def test_smc_rejects_nonfinite_consumed_old_price(self):
        df=frame();df.iloc[20,df.columns.get_loc('High')]=np.inf
        with self.assertRaises(ValueError):smc.analyze_timeframe(df,'H1')

    def test_smc_rejects_unknown_timeframe(self):
        with self.assertRaises(ValueError):smc.analyze_timeframe(frame(),'TYPO')

    def test_smc_dealing_midpoint_stays_finite(self):
        structure={'last_swing_high':{'price':1.4e308},'last_swing_low':{'price':1e308}}
        result=smc._dealing_range(structure,1.2e308)
        self.assertTrue(math.isfinite(result['equilibrium']))

    def test_heikin_ashi_finite_large_flat_prices(self):
        df=frame(5);df[:]=1e308
        result=heikin_ashi(df)
        self.assertTrue(np.isfinite(result.to_numpy()).all())
        self.assertTrue((result.to_numpy()==1e308).all())

    def test_legacy_morning_star_uses_finite_midpoint(self):
        df=frame(60);df[:]=[1.3e308,1.4e308,1.2e308,1.3e308]
        df.iloc[-3]=[1.5e308,1.6e308,1.1e308,1.2e308]
        df.iloc[-2]=[1.25e308,1.27e308,1.24e308,1.26e308]
        df.iloc[-1]=[1.25e308,1.41e308,1.24e308,1.4e308]
        self.assertIn('Morning Star',[p.name for p in detect_candles(df,'H1')])

    def test_playbook_adx_flat_agrees_with_shared_primitive(self):
        df=frame();df[:]=100.
        expected=adx_components(df.High,df.Low,df.Close)['adx'].iloc[-1]
        self.assertEqual(_adx(df),expected)

class FibonacciAudit(unittest.TestCase):
    def test_fvg_measured_width_and_quarters(self):
        df=frame(3);df['Volume']=100.
        df.iloc[0,:4]=[.99,1.,.98,.99]
        df.iloc[1,:4]=[1.,1.01,.99,1.005]
        df.iloc[2,:4]=[1.+4e-14,1.01,1.+4e-14,1.005]
        gap=_fvg_map(df,1.005,.01)[0]
        self.assertEqual(gap['gap_size'],gap['high']-gap['low'])
        self.assertLessEqual(gap['quarter_75'],gap['high'])

    def test_fvg_partial_fill_uses_measured_gap(self):
        df=frame(4);df['Volume']=100.
        df.iloc[0,:4]=[.99,1.,.98,.99]
        df.iloc[1,:4]=[1.,1.01,.99,1.005]
        df.iloc[2,:4]=[1.+4e-14,1.01,1.+4e-14,1.005]
        df.iloc[3,:4]=[1.001,1.01,1.+2e-14,1.005]
        gap=_fvg_map(df,1.005,.01)[0]
        expected=round((gap['high']-float(df.Low.iloc[-1]))/(gap['high']-gap['low'])*100,1)
        self.assertEqual(gap['fill_pct'],expected)

    def test_fibonacci_location_does_not_use_rounded_midpoint(self):
        df=frame();df[:]=[100.004,100.009,100.001,100.004]
        self.assertEqual(_range_fib(df,50,100.004)['price_location'],'DISCOUNT')

class PositiveControls(unittest.TestCase):
    def test_ordinary_matrix_range_position(self):
        df=frame();df[:]=[99.,100.,98.,100.]
        self.assertEqual(cm.analyze_timeframe(df,'H1')['range_position_pct'],100.)

    def test_ordinary_smc_close_location(self):
        df=frame();df[:]=[99.,100.,98.,100.]
        self.assertEqual(smc._price_action(df,2.)['close_location_pct'],100.)

    def test_ordinary_fvg_width(self):
        df=frame(3);df['Volume']=100.
        df.iloc[0,:4]=[99.,100.,98.,99.]
        df.iloc[1,:4]=[100.,103.,99.,102.]
        df.iloc[2,:4]=[102.,104.,101.,103.]
        gap=_fvg_map(df,103.,2.)[0]
        self.assertEqual(gap['gap_size'],1.)
        self.assertTrue(gap['low']<=gap['quarter_75']<=gap['high'])

    def test_ordinary_heikin_ashi(self):
        df=frame(5);df[:]=100.
        self.assertTrue((heikin_ashi(df).to_numpy()==100.).all())

    def test_ordinary_dealing_range_midpoint(self):
        structure={'last_swing_high':{'price':110.},'last_swing_low':{'price':90.}}
        self.assertEqual(smc._dealing_range(structure,100.)['equilibrium'],100.)

    def test_local_candle_rule_large_midpoint_already_correct(self):
        from candle_logic import evaluate_candle_logics
        df=frame(60);df[:]=[1.3e308,1.4e308,1.2e308,1.3e308]
        df.iloc[-3]=[1.5e308,1.6e308,1.1e308,1.2e308]
        df.iloc[-2]=[1.25e308,1.27e308,1.24e308,1.26e308]
        df.iloc[-1]=[1.25e308,1.41e308,1.24e308,1.4e308]
        self.assertTrue(next(p for p in evaluate_candle_logics(df) if p.name=='Morning Star').matched)

    def test_matrix_boundary_rejects_invalid_old_ohlc(self):
        df=frame();df.iloc[20,df.columns.get_loc('High')]=90.
        with self.assertRaises(ValueError):cm.analyze_timeframe(df,'H1')

    def test_utc_session_control(self):
        df=frame(24);df['High']=np.arange(24)+100.;df['Low']=np.arange(24)+98.
        df['Open']=df['Close']=np.arange(24)+99.
        self.assertEqual(smc._session_levels(df,122.)['ASIA']['high'],106.)

if __name__=='__main__':unittest.main(verbosity=2)
