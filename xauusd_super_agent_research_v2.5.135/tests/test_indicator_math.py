"""Contracts for shared arithmetic; callers retain their smoothing policies."""
import unittest
import numpy as np
import pandas as pd
from indicator_math import rsi_from_averages,directional_movement,adx_components
class IndicatorMathTests(unittest.TestCase):
    def test_rsi_zero_cases(self):
        self.assertEqual(rsi_from_averages(pd.Series([0.,1.,0.,1.]),pd.Series([0.,0.,1.,1.])).tolist(),[50.,100.,0.,50.])
    def test_missing_averages_stay_missing(self):
        r=rsi_from_averages(pd.Series([np.nan,1.]),pd.Series([1.,np.nan]));self.assertTrue(r.isna().all())
    def test_huge_equal_averages_stay_finite(self):
        self.assertEqual(rsi_from_averages(pd.Series([1.7e308]),pd.Series([1.7e308])).iloc[0],50.)
    def test_negative_averages_rejected(self):
        with self.assertRaises(ValueError):rsi_from_averages(pd.Series([-1.]),pd.Series([1.]))
    def test_misaligned_indexes_rejected(self):
        with self.assertRaises(ValueError):rsi_from_averages(pd.Series([1.],index=[0]),pd.Series([1.],index=[1]))
    def test_equal_directional_moves_are_zero(self):
        plus,minus=directional_movement(pd.Series([10.,11.,12.]),pd.Series([5.,4.,3.]));self.assertTrue(np.isnan(plus.iloc[0]));self.assertTrue(np.isnan(minus.iloc[0]));self.assertEqual(plus.iloc[1:].tolist(),[0.,0.]);self.assertEqual(minus.iloc[1:].tolist(),[0.,0.])
    def test_only_strictly_dominant_movement_selected(self):
        plus,minus=directional_movement(pd.Series([10.,12.,13.]),pd.Series([5.,4.,2.]));self.assertEqual(plus.iloc[1:].tolist(),[2.,0.]);self.assertEqual(minus.iloc[1:].tolist(),[0.,2.])
    def test_adx_warmup_is_preserved(self):
        c=pd.Series(100.+np.arange(40));r=adx_components(c+.5,c-.5,c);self.assertTrue(r['adx'].iloc[:27].isna().all());self.assertEqual(r['adx'].iloc[27],100.)
    def test_bool_period_rejected(self):
        c=pd.Series([100.,101.]);
        with self.assertRaises(ValueError):adx_components(c+.5,c-.5,c,True)
    def test_inputs_and_outputs_are_detached(self):
        c=pd.Series(100.+np.arange(40));h=c+.5;l=c-.5;before=[s.copy(deep=True) for s in (h,l,c)];r=adx_components(h,l,c);r['tr'].iloc[-1]=999.
        for actual,original in zip((h,l,c),before):pd.testing.assert_series_equal(actual,original)
