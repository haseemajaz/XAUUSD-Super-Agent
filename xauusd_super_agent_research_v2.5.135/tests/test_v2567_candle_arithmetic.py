import json
import math
import unittest
from decimal import Decimal
import numpy as np
import pandas as pd
from candle_logic import candle_features, evaluate_candle_logics


def row(o=10.,h=12.,l=9.,c=11.):
    return dict(Open=o,High=h,Low=l,Close=c)

def matches(rows):
    return {x.name:x.matched for x in evaluate_candle_logics(pd.DataFrame(rows))}

class CandleArithmeticTests(unittest.TestCase):
    def test_measured_tiny_range_not_floored(self):
        r=row(1e-14,2e-14,1e-14,2e-14)
        f=candle_features(r)
        self.assertEqual(f['range'],1e-14)
        self.assertEqual(f['body_pct'],1.)
    def test_zero_range_reported_as_zero(self):
        self.assertEqual(candle_features(row(10,10,10,10))['range'],0)
    def test_zero_range_features_are_finite(self):
        f=candle_features(row(10,10,10,10))
        self.assertEqual([f[x] for x in ('body_pct','upper_pct','lower_pct')],[0,0,0])
        json.dumps(f,allow_nan=False)
    def test_zero_range_has_no_directional_rejection(self):
        m=matches([row(12,12,12,12),row(11,11,11,11),row(10,10,10,10)])
        for name in ('Hammer','Hanging Man','Shooting Star','Inverted Hammer','Bullish Pin Bar','Bearish Pin Bar'):
            self.assertFalse(m[name],name)
    def test_tiny_bullish_marubozu_not_doji(self):
        m=matches([row(1e-14,2e-14,1e-14,2e-14)])
        self.assertTrue(m['Bullish Marubozu']);self.assertFalse(m['Doji'])
    def test_tiny_bearish_marubozu(self):
        self.assertTrue(matches([row(2e-14,2e-14,1e-14,1e-14)])['Bearish Marubozu'])
    def test_hammer_scale_invariance(self):
        rows=[row(12,13,11,12),row(11,12,10,11),row(10,10.1,8,10.1)]
        self.assertTrue(matches(rows)['Hammer'])
        small=[{k:v*1e-15 for k,v in r.items()} for r in rows]
        self.assertTrue(matches(small)['Hammer'])
    def test_zero_body_lower_rejection_at_tiny_scale(self):
        rows=[row(12,13,11,12),row(11,12,10,11),row(10,10,8,10)]
        small=[{k:v*1e-15 for k,v in r.items()} for r in rows]
        self.assertTrue(matches(small)['Hammer'])
    def test_all_rules_except_explicit_four_price_tolerance_scale(self):
        rows=[row(12,13,11,11.2),row(11,12,10,10.5),row(10,10.2,8,10.1)]
        a=matches(rows);b=matches([{k:v*1e-15 for k,v in r.items()} for r in rows])
        a.pop('Four-Price Doji');b.pop('Four-Price Doji');self.assertEqual(a,b)
    def test_bullish_pin_location_not_rounded_to_high(self):
        low=1e308;high=math.nextafter(low,math.inf)
        self.assertTrue(matches([row(high,high,low,high)])['Bullish Pin Bar'])
    def test_bearish_pin_location_not_rounded_to_low(self):
        low=1e308;high=math.nextafter(low,math.inf)
        self.assertTrue(matches([row(low,high,low,low)])['Bearish Pin Bar'])
    def test_four_price_legacy_tolerance_retained(self):
        self.assertTrue(matches([row(1e-14,2e-14,1e-14,2e-14)])['Four-Price Doji'])
    def test_piercing_midpoint_does_not_overflow(self):
        self.assertTrue(matches([row(1.6e308,1.7e308,1.1e308,1.2e308),row(1.2e308,1.6e308,1.1e308,1.5e308)])['Piercing Line'])
    def test_dark_cloud_midpoint_does_not_overflow(self):
        self.assertFalse(matches([row(1.2e308,1.7e308,1.1e308,1.6e308),row(1.6e308,1.7e308,1.1e308,1.5e308)])['Dark Cloud Cover'])
    def test_morning_star_midpoint_does_not_overflow(self):
        self.assertTrue(matches([row(1.6e308,1.7e308,1.1e308,1.2e308),row(1.2e308,1.3e308,1.1e308,1.2e308),row(1.2e308,1.7e308,1.1e308,1.5e308)])['Morning Star'])
    def test_evening_star_midpoint_does_not_overflow(self):
        self.assertFalse(matches([row(1.2e308,1.7e308,1.1e308,1.6e308),row(1.6e308,1.7e308,1.5e308,1.6e308),row(1.6e308,1.7e308,1.1e308,1.5e308)])['Evening Star'])
    def test_boolean_prices_rejected(self):
        for v in (True,np.bool_(True)):
            with self.subTest(value=type(v)),self.assertRaises(ValueError):candle_features(row(v,2,.5,1))
    def test_array_prices_rejected(self):
        with self.assertRaises(ValueError):candle_features(row(np.array([1.]),2,.5,1))
    def test_complex_prices_rejected(self):
        with self.assertRaises(ValueError):candle_features(row(np.complex128(1),2,.5,1))
    def test_temporal_prices_rejected(self):
        with self.assertRaises(ValueError):candle_features(row(np.timedelta64(1,'s'),2,.5,1))
    def test_overflow_input_is_value_error(self):
        with self.assertRaises(ValueError):candle_features(row(10**1000,2,.5,1))
    def test_string_history_normalized_before_trend(self):
        rows=[row(12,13,11,12),row(11,12,10,11),row(10,10.1,8,10.1)]
        self.assertEqual(matches(rows),matches([{k:str(v) for k,v in r.items()} for r in rows]))
    def test_invalid_oldest_consumed_trend_row_rejected(self):
        rows=[row() for _ in range(6)];rows[0]['Close']=float('nan')
        with self.assertRaises(ValueError):matches(rows)
    def test_invalid_geometry_in_consumed_trend_row_rejected(self):
        rows=[row() for _ in range(6)];rows[0]['High']=1
        with self.assertRaises(ValueError):matches(rows)
    def test_duplicate_ohlc_columns_rejected(self):
        df=pd.DataFrame([[1,1,2,.5,1]],columns=['Open','Open','High','Low','Close'])
        with self.assertRaises(ValueError):evaluate_candle_logics(df)
    def test_non_dataframe_rejected_cleanly(self):
        with self.assertRaises(ValueError):evaluate_candle_logics([row()])
    def test_unused_older_rows_do_not_change_local_rules(self):
        rows=[row() for _ in range(6)];a=matches(rows)
        self.assertEqual(a,matches([row(c=float('nan'))]+rows))
    def test_none_and_empty_keep_no_evidence(self):
        self.assertEqual(evaluate_candle_logics(None),[])
        self.assertEqual(evaluate_candle_logics(pd.DataFrame()),[])
    def test_numeric_decimal_scalars_supported(self):
        self.assertEqual(candle_features({k:Decimal(str(v)) for k,v in row().items()}),candle_features(row()))
    def test_evaluations_remain_finite_and_complete(self):
        results=evaluate_candle_logics(pd.DataFrame([row(10,10,10,10)]))
        self.assertEqual(len(results),40)
        self.assertEqual(len({x.name for x in results}),40)
        json.dumps([x.to_dict() for x in results],allow_nan=False)
