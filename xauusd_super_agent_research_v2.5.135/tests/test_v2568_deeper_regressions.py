"""Mirrors, peer-module regressions and positive contracts for corrective build."""
import math
import unittest
from decimal import Decimal
from unittest.mock import patch
import numpy as np
import pandas as pd
import candle_matrix as cm
import smc_price_action as smc
import fib_fvg_analysis as fib
import fib_fvg_research as research
from asian_studies import heikin_ashi
from playbook_strategies import _adx
from indicator_math import adx_components
from research_geometry import midpoint, range_position


def frame(n=80):
    idx=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC')
    return pd.DataFrame({'Open':99.,'High':99.5,'Low':98.5,'Close':99.,'Volume':100.},index=idx)


def swing(df,kind,price,pos,order=3):
    return dict(kind=kind,price=price,position=pos,time=str(df.index[pos]),confirmed_time=str(df.index[pos+order]))

class TemporalMirrors(unittest.TestCase):
    def test_bearish_break_not_above_real_swing_low(self):
        df=frame();df.loc[df.index[10],'Low']=97.999
        df.loc[df.index[20],['Low','Close']]=[97.9992,97.9995]
        point=next(x for x in smc._confirmed_swings(df,limit=1000) if x['kind']=='LOW' and x['position']==10)
        self.assertEqual(point['price'],97.999)
        self.assertEqual(smc._structure_events(df,[point]),[])

    def test_bearish_choch_follows_earlier_bullish_break(self):
        df=frame(24);idx=df.index
        df.loc[idx[3],'Low']=90.;df.loc[idx[10],'High']=100.
        df.loc[idx[16],['Open','High','Low','Close']]=[99,102,98,101]
        df.loc[idx[20],['Open','High','Low','Close']]=[91,92,88,89]
        points=[swing(df,'LOW',90.,3),swing(df,'HIGH',100.,10)]
        events=smc._structure_events(df,points)
        self.assertEqual([(r['direction'],r['type']) for r in events],[('BEARISH','CHOCH'),('BULLISH','BOS')])

    def test_same_close_multiple_levels_uses_same_prior_bias(self):
        df=frame(24);idx=df.index
        df.loc[idx[14],'Close']=89.;df.loc[idx[18],'Close']=103.
        points=[swing(df,'HIGH',100.,3),swing(df,'HIGH',102.,7),swing(df,'LOW',90.,9)]
        events=smc._structure_events(df,points)
        latest=[x for x in events if x['break_time']==str(idx[18])]
        self.assertEqual(len(latest),2)
        self.assertEqual({x['type'] for x in latest},{'CHOCH'})

    def test_event_input_permutation_does_not_change_labels(self):
        df=frame(24);idx=df.index;df.loc[idx[16],'Close']=89.;df.loc[idx[20],'Close']=101.
        points=[swing(df,'HIGH',100.,3),swing(df,'LOW',90.,10)]
        self.assertEqual(smc._structure_events(df,points),smc._structure_events(df,list(reversed(points))))

    def test_duplicate_same_level_break_is_one_event(self):
        df=frame(24);df.loc[df.index[20],'Close']=101.
        points=[swing(df,'HIGH',100.,3),swing(df,'HIGH',100.,10)]
        self.assertEqual(len(smc._structure_events(df,points)),1)

    def test_sell_shelf_latest_confirmation_and_metadata(self):
        df=frame(24);idx=df.index
        df.loc[idx[3],'Low']=97.;df.loc[idx[9],'Low']=96.;df.loc[idx[14],'Low']=97.02
        points=[swing(df,'LOW',97.,3),swing(df,'LOW',97.02,14)]
        row=smc._equal_levels(points,df,1.,99.)[0]
        self.assertEqual(row['state'],'RESTING')
        self.assertEqual(row['first_time'],str(idx[3]));self.assertEqual(row['last_time'],str(idx[14]))

    def test_shelf_price_order_does_not_change_timestamp_metadata(self):
        df=frame(24);idx=df.index
        points=[swing(df,'HIGH',100.02,3),swing(df,'HIGH',100.,14)]
        row=smc._equal_levels(points,df,1.,99.)[0]
        self.assertEqual(row['first_time'],str(idx[3]));self.assertEqual(row['last_time'],str(idx[14]))

    def test_equal_highs_lows_are_not_a_bearish_trend(self):
        df=frame();df.loc[:,['Open','High','Low','Close']]=100.
        row=smc.analyze_timeframe(df,'H1')
        self.assertEqual(row['structure']['trend'],'TRANSITION')
        self.assertEqual(row['structure']['high_sequence'],'EH')
        self.assertEqual(row['structure']['low_sequence'],'EL')

    def test_fib_liquidity_does_not_sweep_inside_confirmation_window(self):
        df=frame(40);idx=df.index
        # The oldest/smallest PRICE is the latest TIME. Iterative clusters
        # can span more than a tolerance from their first member to center.
        for pos,price in zip([3,8,13,18,23,30],[97.07,97.10,97.13,97.15,97.169,97.]):
            df.loc[idx[pos],'Low']=price
        df.loc[idx[31],'Low']=97.01
        pools=fib._liquidity_pools(df,99.,.5)
        target=next(r for r in pools if r['side']=='SELL_SIDE' and r['touches']==6 and r['price']<98.)
        self.assertEqual(target['state'],'RESTING')
        self.assertEqual(target['first_touch_time'],str(idx[3]))
        self.assertEqual(target['last_touch_time'],str(idx[30]))

class GeometryPeers(unittest.TestCase):
    def test_flat_reference_position_has_explicit_neutral_policy(self):
        self.assertEqual(range_position(101.,100.,100.),.5)

    def test_real_breakout_is_not_clipped(self):
        self.assertEqual(range_position(102.,100.,101.),2.)

    def test_midpoint_large_positive(self):
        self.assertTrue(math.isfinite(midpoint(1e308,1.4e308)))

    def test_midpoint_preserves_smallest_positive_flat(self):
        tiny=np.nextafter(0.,1.)
        self.assertEqual(midpoint(tiny,tiny),tiny)

    def test_midpoint_invalid_endpoints_rejected(self):
        for a in (0.,-1.,float('inf'),True):
            with self.subTest(a=a),self.assertRaises(ValueError):midpoint(a,100.)

    def test_bearish_fvg_partial_measured_fill(self):
        df=frame(4)
        df.iloc[0,:4]=[1.01,1.02,1.+4e-14,1.01]
        df.iloc[1,:4]=[1.01,1.02,.99,1.]
        df.iloc[2,:4]=[.995,1.,.99,.995]
        df.iloc[3,:4]=[.995,1.+2e-14,.99,.995]
        row=next(r for r in fib._fvg_map(df,.995,.01) if r['type']=='BEARISH')
        self.assertEqual(row['fill_pct'],50.)
        self.assertTrue(row['low']<=row['quarter_25']<=row['quarter_75']<=row['high'])

    def test_research_tiny_middle_body_is_measured(self):
        df=frame(3);df.iloc[1,:4]=[1.,1.+4e-14,1.,1.+4e-14]
        self.assertEqual(research._quality(df,2,4e-14,4e-14)[1],100.)

    def test_research_quality_preserves_scale_of_positive_atr(self):
        df=frame(3);df.iloc[1,:4]=[1.,2.,1.,2.]
        normal=research._quality(df,2,1.,1.)[0]
        tiny=df.copy();tiny.loc[:,['Open','High','Low','Close']]*=1e-14
        self.assertAlmostEqual(research._quality(tiny,2,1e-14,1e-14)[0],normal)

    def test_smc_tiny_positive_atr_ratios_are_measured(self):
        df=frame();df.loc[:,['Open','High','Low','Close']]=[1.,1.+4e-14,1.,1.+4e-14]
        measured=float(df.High.iloc[-1]-df.Low.iloc[-1])
        row=smc._price_action(df,measured)
        self.assertEqual(row['body_atr'],1.);self.assertEqual(row['range_atr'],1.)

    def test_fib_midpoint_equilibrium_equality(self):
        df=frame();df.loc[:,['Open','High','Low','Close']]=[100.,101.,99.,100.]
        self.assertEqual(fib._range_fib(df,50,100.)['price_location'],'EQUILIBRIUM')

    def test_raw_fib_ote_is_used_by_reaction(self):
        df=frame();df.loc[:,['Open','High','Low','Close']]=[100.004,100.009,100.001,100.004]
        row=fib._fib_map(df,100.004,.001)
        self.assertGreater(row['ote_low'],100.)
        self.assertGreater(row['ote_high'],row['ote_low'])

    def test_flat_volume_profile_does_not_create_synthetic_prices(self):
        df=frame();df.loc[:,['Open','High','Low','Close']]=1e-12
        row=fib._volume_profile(df,1e-12)
        self.assertEqual(row['point_of_control'],1e-12)
        self.assertEqual(row['value_area_low'],1e-12)
        self.assertEqual(row['value_area_high'],1e-12)

class ContractMirrors(unittest.TestCase):
    def test_smc_unknown_timeframe_even_without_data(self):
        with self.assertRaises(ValueError):smc.analyze_timeframe(None,'INVALID')

    def test_smc_invalid_batch_rejected(self):
        for bad in ([],0,'H1'):
            with self.subTest(bad=bad),self.assertRaises(ValueError):smc.build_smc_price_action(bad)

    def test_smc_duplicate_columns_rejected(self):
        df=frame();df=pd.concat([df,df[['Open']]],axis=1)
        with self.assertRaises(ValueError):smc.analyze_timeframe(df,'H1')

    def test_smc_naive_index_rejected(self):
        with self.assertRaises(ValueError):smc.analyze_timeframe(frame().tz_localize(None),'H1')

    def test_smc_nonmonotonic_index_rejected(self):
        with self.assertRaises(ValueError):smc.analyze_timeframe(frame().iloc[::-1],'H1')

    def test_smc_bool_old_price_rejected(self):
        df=frame().astype(object);df.iloc[10,0]=True
        with self.assertRaises(ValueError):smc.analyze_timeframe(df,'H1')

    def test_smc_input_not_mutated(self):
        df=frame().tz_convert('Asia/Karachi');original=df.copy(deep=True)
        smc.analyze_timeframe(df,'H1');pd.testing.assert_frame_equal(df,original)

    def test_smc_none_and_short_valid_frames_keep_no_evidence(self):
        self.assertIsNone(smc.analyze_timeframe(None,'H1'))
        self.assertIsNone(smc.analyze_timeframe(frame(20),'H1'))

    def test_smc_short_invalid_frame_still_rejected(self):
        df=frame(20);df.iloc[1,0]=0.
        with self.assertRaises(ValueError):smc.analyze_timeframe(df,'H1')

    def test_session_naive_index_rejected(self):
        with self.assertRaises(ValueError):smc._session_levels(frame().tz_localize(None),99.)

    def test_ha_decimal_prices_supported(self):
        df=frame(3).astype(object)
        for name in ['Open','High','Low','Close']:df[name]=df[name].map(lambda x:Decimal(str(x)))
        self.assertTrue(np.isfinite(heikin_ashi(df).to_numpy(dtype=float)).all())

    def test_ha_empty_valid_frame(self):
        self.assertEqual(len(heikin_ashi(frame(0))),0)

    def test_ha_invalid_consumed_old_row_rejected(self):
        df=frame();df.iloc[1,1]=0.
        with self.assertRaises(ValueError):heikin_ashi(df)

    def test_playbook_adx_agrees_on_seeded_mature_series(self):
        df=frame(240);rng=np.random.default_rng(2568);close=3000+np.cumsum(rng.normal(size=len(df)))
        df['Close']=close;df['Open']=close-.1;df['High']=close+.5;df['Low']=close-.5
        expected=adx_components(df.High,df.Low,df.Close)['adx'].iloc[-1]
        self.assertAlmostEqual(_adx(df),expected)

    def test_playbook_adx_short_warmup_remains_20(self):
        self.assertEqual(_adx(frame(10)),20.)

if __name__=='__main__':unittest.main(verbosity=2)
