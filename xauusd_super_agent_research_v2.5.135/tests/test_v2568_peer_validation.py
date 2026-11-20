import json
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
import fib_fvg_analysis as fib
import fib_fvg_research as research
import smc_price_action as smc
from research_geometry import midpoint,weighted_price_mean,price_std


def frame(n=80):
    return pd.DataFrame({'Open':99.,'High':99.5,'Low':98.5,'Close':99.,'Volume':100.},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))

class PeerValidation(unittest.TestCase):
    def test_fib_rejects_old_invalid_geometry(self):
        f=frame();f.iloc[10,1]=1.
        with self.assertRaises(ValueError):fib.analyze_timeframe(f,'H1')
    def test_fib_rejects_negative_volume(self):
        f=frame();f.iloc[10,4]=-1.
        with self.assertRaises(ValueError):fib.analyze_timeframe(f,'H1')
    def test_fib_rejects_unsupported_frame_even_without_data(self):
        with self.assertRaises(ValueError):fib.analyze_timeframe(None,'H2')
    def test_fib_valid_numeric_strings_normalized(self):
        self.assertEqual(fib.analyze_timeframe(frame(),'H1'),fib.analyze_timeframe(frame().astype(str),'H1'))
    def test_fib_timezone_representation_invariant(self):
        f=frame();self.assertEqual(fib.analyze_timeframe(f,'H1'),fib.analyze_timeframe(f.tz_convert('Asia/Karachi'),'H1'))
    def test_fib_batch_requires_mapping(self):
        with self.assertRaises(ValueError):fib.build_fib_fvg_analysis([])
    def test_research_rejects_datetime_prices(self):
        f=frame()
        for col in ['Open','High','Low','Close']:f[col]=pd.Timestamp('2026-01-01')
        with self.assertRaises(ValueError):research._validated_frame(f,'H1')
    def test_research_rejects_complex_prices(self):
        f=frame();f['Open']=f.Open.astype(complex)
        with self.assertRaises(ValueError):research._validated_frame(f,'H1')
    def test_research_rejects_array_volume(self):
        f=frame().astype(object);f.iloc[2,4]=np.array([100.])
        with self.assertRaises(ValueError):research._validated_frame(f,'H1')
    def test_research_numeric_text_still_supported(self):
        pd.testing.assert_frame_equal(research._validated_frame(frame().astype(str),'H1'),research._validated_frame(frame(),'H1'))
    def test_research_empty_valid_frame_no_evidence(self):
        self.assertEqual(research.backtest_fvg_timeframe(frame(0),'H1')['status'],'INSUFFICIENT_DATA')
    def test_weighted_mean_large_products_finite(self):
        self.assertEqual(weighted_price_mean([1e308,1e308],[1e308,1e308]),1e308)
    def test_weighted_mean_zero_volume_fallback(self):
        self.assertEqual(weighted_price_mean([100.,102.],[0.,0.]),101.)
    def test_weighted_mean_matches_ordinary_reference(self):
        self.assertAlmostEqual(weighted_price_mean([100.,102.,105.],[1.,2.,3.]),float(np.average([100.,102.,105.],weights=[1.,2.,3.])))
    def test_large_flat_population_deviation_zero(self):
        self.assertEqual(price_std([1e308]*40),0.)
    def test_population_deviation_matches_ordinary_reference(self):
        self.assertAlmostEqual(price_std([100.,102.,105.]),float(np.std([100.,102.,105.])))
    def test_weighted_mean_rejects_invalid_volume(self):
        with self.assertRaises(ValueError):weighted_price_mean([100.],[-1.])
    def test_anchored_vwap_large_flat_prices_and_volume(self):
        f=frame(60);f.loc[:,['Open','High','Low','Close']]=1e308;f['Volume']=1e308
        row=fib._anchored_vwap(f,{},1e308,1e305)
        self.assertEqual(row['value'],1e308);json.dumps(row,allow_nan=False)
    def test_tiny_profile_preserves_nonflat_geometry(self):
        f=frame();f.loc[:,['Open','High','Low','Close']]*=1e-15
        row=fib._volume_profile(f,float(f.Close.iloc[-1]))
        self.assertGreater(row['point_of_control'],float(f.Low.min()))
        self.assertLess(row['point_of_control'],float(f.High.max()))
    def test_heikin_ashi_numeric_text_matches_owned_numbers(self):
        from asian_studies import heikin_ashi
        pd.testing.assert_frame_equal(heikin_ashi(frame().astype(str)),heikin_ashi(frame()))
    def test_legacy_atr_recovers_finite_large_window(self):
        from patterns import _atr
        f=frame();f.loc[:,['Open','High','Low','Close']]=[1.3e308,1.4e308,1.2e308,1.3e308]
        self.assertTrue(np.isfinite(_atr(f)))
        self.assertAlmostEqual(_atr(f)/(float(f.High.iloc[-1])-float(f.Low.iloc[-1])),1.)
    def test_geometry_rejects_nonscalar_and_complex(self):
        for value in (np.array([1.]),np.complex128(1.),pd.Timestamp('2026-01-01')):
            with self.subTest(value=type(value)),self.assertRaises(ValueError):midpoint(value,2.)
    def test_smc_trigger_prices_keep_precision(self):
        f=frame();f.loc[:,['Open','High','Low','Close']]+=0.00123
        row=smc.analyze_timeframe(f,'H1')
        self.assertEqual(row['price_action']['trigger_high'],float(f.High.iloc[-1]))
    def test_fib_does_not_emit_inverted_stop_geometry(self):
        # An old inverted gap can be back on the wrong side of current price.
        f=frame()
        gap=fib._fvg_map(f.assign(High=f.High+1),99.,1.)
        template={'type':'BULLISH','status':'FILLED','inverted':True,'inversion_direction':'BEARISH',
          'low':90.,'high':91.,'midpoint':90.5,'gap_size':1.,'quality_score':70.,'distance_from_price':8.,
          'freshness':'OLD','entry_models':{'aggressive':91.,'consequent_encroachment':90.5,'deep_mitigation':90.25}}
        with patch.object(fib,'_fvg_map',return_value=[template]):
            row=fib.analyze_timeframe(f,'H1')
        self.assertIsNone(row['conditional_execution_plan'])

if __name__=='__main__':unittest.main(verbosity=2)
