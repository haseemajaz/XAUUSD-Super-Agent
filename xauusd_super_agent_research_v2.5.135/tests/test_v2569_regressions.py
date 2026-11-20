"""Pre-enhancement numerical precision and tracker prevalidation regressions."""
import copy,json,math,tempfile,unittest
from datetime import datetime,timezone
from decimal import Decimal,localcontext
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
import fib_fvg_tracker as tracker
from audit_log import AuditLogger
from research_geometry import midpoint,price_std
from signal_filter import compute_htf_bias
NOW=datetime(2026,6,1,tzinfo=timezone.utc)


def zone(**updates):
    row={'type':'BULLISH','low':100.,'high':110.,'formed_time':'2026-01-01T00:00:00+00:00','status':'OPEN','inverted':False,'fill_pct':0.,'quality_score':80.,'touch_count':1,'freshness':'FRESH'}
    row.update(updates);return row

def packet(*rows):return {'timeframes':{'H1':{'fair_value_gaps':list(rows or [zone()])}}}

def exact_std(values):
    with localcontext() as c:
        c.prec=2100;v=[Decimal.from_float(float(x)) for x in values];mean=sum(v)/len(v)
        return float((sum((x-mean)**2 for x in v)/len(v)).sqrt())

class NumericalPrecision(unittest.TestCase):
    def test_std_adjacent_ordinary_prices(self):
        x=100.;y=math.nextafter(x,math.inf)
        self.assertEqual(price_std([x,y]),(y-x)/2)
    def test_std_nonrepresentable_three_sample_mean(self):
        x=100.;y=math.nextafter(x,math.inf);v=[x,x,y]
        self.assertEqual(price_std(v),exact_std(v))
    def test_std_adjacent_huge_prices(self):
        x=1e308;y=math.nextafter(x,math.inf)
        self.assertEqual(price_std([x,y]),(y-x)/2)
    def test_std_subnormal_half_ulp_rounds_to_zero(self):
        x=float(np.nextafter(0.,1.));self.assertEqual(price_std([x,2*x]),0.)
    def test_std_representable_subnormal_kept(self):
        x=float(np.nextafter(0.,1.));self.assertEqual(price_std([x,3*x]),x)
    def test_std_flat_huge_remains_zero(self):self.assertEqual(price_std([1e308]*10),0.)
    def test_std_seeded_values_match_exact_operand_reference(self):
        v=(3000+np.random.default_rng(2569).normal(0,1e-10,200)).tolist()
        self.assertEqual(price_std(v),exact_std(v))
    def test_midpoint_subnormal_even_rounding(self):
        x=float(np.nextafter(0.,1.));self.assertEqual(midpoint(x,2*x),2*x)
    def test_midpoint_subnormal_higher_even_rounding(self):
        x=float(np.nextafter(0.,1.));self.assertEqual(midpoint(3*x,4*x),4*x)
    def test_midpoint_ordinary_reference(self):self.assertEqual(midpoint(100.,102.),101.)
    def test_midpoint_large_finite(self):self.assertEqual(midpoint(1e308,1e308),1e308)
    def test_midpoint_decimal_and_numeric_text(self):self.assertEqual(midpoint(Decimal('100'),'102'),101.)

class HigherTimeframePosition(unittest.TestCase):
    def frame(self,bull):
        n=60;l=1e16;h=math.nextafter(l,math.inf);c=np.full(n,l if bull else h);c[-1]=h if bull else l
        return pd.DataFrame({'Open':np.full(n,l if bull else h),'High':h,'Low':l,'Close':c},index=pd.date_range('2026-01-01',periods=n,freq='h',tz='UTC'))
    def test_one_ulp_top_gets_structure_point(self):self.assertEqual(compute_htf_bias(self.frame(True))['bull'],2)
    def test_one_ulp_bottom_gets_structure_point(self):self.assertEqual(compute_htf_bias(self.frame(False))['bear'],2)
    def test_h4_position_point_retains_double_weight(self):self.assertEqual(compute_htf_bias(None,self.frame(True))['bull'],4)
    def test_flat_range_has_no_structure_point(self):
        f=self.frame(True);f[:]=1e16;r=compute_htf_bias(f);self.assertEqual((r['bull'],r['bear']),(0,0))

class TrackerBoundary(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);self.state=self.root/'state.json';self.events=self.root/'events.json';self.audit=AuditLogger(self.root/'audit.jsonl')
    def update(self,p=None,**kw):return tracker.update_zone_tracker(packet() if p is None else p,self.state,self.events,now=NOW,audit_logger=self.audit,**kw)
    def reject(self,p):
        with self.assertRaises(ValueError):self.update(p)
        self.assertFalse(self.state.exists());self.assertFalse(self.events.exists())
    def pending(self):
        write=tracker._atomic_json
        def fail(p,data):
            if Path(p)==self.events:raise OSError('mirror blocked')
            return write(p,data)
        with patch.object(tracker,'_atomic_json',side_effect=fail),self.assertRaises(OSError):self.update()
        self.assertEqual(len(json.loads(self.state.read_text())['publication']['pending']),1)
    def unchanged_after_rejection(self,p):
        self.pending();state=self.state.read_bytes();audit=self.audit.path.read_bytes() if self.audit.path.exists() else None
        with self.assertRaises(ValueError):self.update(p)
        self.assertEqual(self.state.read_bytes(),state)
        self.assertFalse(self.events.exists())
        self.assertEqual(self.audit.path.read_bytes() if self.audit.path.exists() else None,audit)
    def test_array_price_rejected_as_scalar(self):
        with self.assertRaises(ValueError):tracker._geometry(zone(low=np.array([100.])))
    def test_complex_price_rejected_as_real(self):
        with self.assertRaises(ValueError):tracker._geometry(zone(low=np.complex128(100.)))
    def test_numpy_boolean_price_rejected(self):
        with self.assertRaises(ValueError):tracker._geometry(zone(low=np.bool_(True),high=2.))
    def test_numeric_strings_normalized_before_commit(self):
        result=self.update(packet(zone(low='100',high='110')))
        row=next(iter(result['state']['zones'].values()))
        self.assertIs(type(row['low']),float);self.assertIs(type(row['high']),float)
    def test_decimal_prices_are_supported(self):
        result=self.update(packet(zone(low=Decimal('100'),high=Decimal('110'))))
        self.assertEqual(next(iter(result['state']['zones'].values()))['low'],100.)
    def test_numpy_real_prices_are_supported(self):
        self.update(packet(zone(low=np.float64(100),high=np.float64(110))))
    def test_datetime_formation_is_normalized_before_commit(self):
        self.update(packet(zone(formed_time=datetime(2026,1,1,tzinfo=timezone.utc))))
    def test_submicrosecond_literal_is_rejected_not_collapsed(self):
        self.reject(packet(zone(formed_time='2026-01-01T00:00:00.000000001+00:00')))
    def test_submicrosecond_timestamp_object_rejected(self):
        self.reject(packet(zone(formed_time=pd.Timestamp('2026-01-01T00:00:00.000000001Z'))))
    def test_trailing_zero_fraction_remains_exact_microsecond(self):
        result=self.update(packet(zone(formed_time='2026-01-01T00:00:00.123456000+00:00')))
        self.assertIn('.123456',next(iter(result['state']['zones'].values()))['formed_time'])
    def test_distinct_microseconds_keep_distinct_ids(self):
        a=zone(formed_time='2026-01-01T00:00:00.000001Z');b=zone(formed_time='2026-01-01T00:00:00.000002Z')
        self.assertNotEqual(tracker._zone_id('H1',a),tracker._zone_id('H1',b))
    def test_timezone_alias_keeps_same_identity(self):
        self.assertEqual(tracker._zone_id('H1',zone()),tracker._zone_id('H1',zone(formed_time='2026-01-01T05:00:00+05:00')))
    def test_missing_gap_list_not_observed_absence(self):self.reject({'timeframes':{'H1':{}}})
    def test_missing_gap_list_cannot_expire_existing_zone(self):
        self.update();before=self.state.read_bytes()
        with self.assertRaises(ValueError):self.update({'timeframes':{'H1':{}}},expire_after_cycles=1)
        self.assertEqual(self.state.read_bytes(),before)
    def test_explicit_empty_list_still_expires(self):
        self.update();result=self.update({'timeframes':{'H1':{'fair_value_gaps':[]}}},expire_after_cycles=1)
        self.assertEqual(next(iter(result['state']['zones'].values()))['state'],'EXPIRED')
    def test_missing_timeframe_still_means_unobserved(self):
        self.update();result=self.update({'timeframes':{}},expire_after_cycles=1)
        self.assertEqual(next(iter(result['state']['zones'].values()))['state'],'OPEN')
    def test_invalid_geometry_does_not_publish_pending(self):self.unchanged_after_rejection(packet(zone(low=110.,high=100.)))
    def test_duplicate_zone_does_not_publish_pending(self):self.unchanged_after_rejection(packet(zone(),zone()))
    def test_future_formation_does_not_publish_pending(self):self.unchanged_after_rejection(packet(zone(formed_time='2027-01-01T00:00:00Z')))
    def test_invalid_state_does_not_publish_pending(self):self.unchanged_after_rejection(packet(zone(status='BAD')))
    def test_invalid_second_row_does_not_publish_pending(self):self.unchanged_after_rejection(packet(zone(),zone(low=5.,high=1.)))
    def test_nonserializable_consumed_metric_is_value_error_before_publication(self):self.unchanged_after_rejection(packet(zone(quality_score=object())))
    def test_explicit_recovery_still_delivers_once(self):
        self.pending();tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit)
        tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit)
        self.assertEqual(len(self.audit.read_verified(self.audit.path)),1)
    def test_valid_retry_still_recovers_once(self):
        self.pending();self.update();self.assertEqual(len(self.audit.read_verified(self.audit.path)),1)
    def test_valid_input_not_mutated(self):
        p=packet();before=copy.deepcopy(p);self.update(p);self.assertEqual(p,before)

    def test_invalid_type(self):self.unchanged_after_rejection(packet(zone(type=[])))

    def test_invalid_direction(self):self.unchanged_after_rejection(packet(zone(inversion_direction=[])))

    def test_invalid_status(self):self.unchanged_after_rejection(packet(zone(status={})))

    def test_negative_fill(self):self.unchanged_after_rejection(packet(zone(fill_pct=-1.)))

    def test_over_quality(self):self.unchanged_after_rejection(packet(zone(quality_score=101.)))

    def test_bool_touches(self):self.unchanged_after_rejection(packet(zone(touch_count=True)))

    def test_nontext_freshness(self):self.unchanged_after_rejection(packet(zone(freshness=object())))

    def test_normalized_metrics(self):
        r=self.update(packet(zone(quality_score=Decimal('80'),touch_count=np.int64(2))))
        x=next(iter(r['state']['zones'].values()));self.assertIs(type(x['quality_score']),float);self.assertIs(type(x['touch_count']),int)

    def test_stored_precision_refused(self):
        self.update();saved=json.loads(self.state.read_text())
        next(iter(saved['zones'].values()))['formed_time']='2026-01-01T00:00:00.000000001Z'
        self.state.write_text(json.dumps(saved));before=self.state.read_bytes();events=self.events.read_bytes();audit=self.audit.path.read_bytes()
        with self.assertRaises(ValueError):tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit)
        self.assertEqual(self.state.read_bytes(),before);self.assertEqual(self.events.read_bytes(),events);self.assertEqual(self.audit.path.read_bytes(),audit)

    def test_submicro_clock_refused(self):
        self.pending();before=self.state.read_bytes()
        with self.assertRaises(ValueError):tracker.update_zone_tracker(packet(),self.state,self.events,now=pd.Timestamp('2026-06-01T00:00:00.000000001Z'),audit_logger=self.audit)
        self.assertEqual(self.state.read_bytes(),before);self.assertFalse(self.events.exists())

class StableEMATests(unittest.TestCase):
    def test_constant_large_series_does_not_drift(self):
        from indicator_math import ema_series
        x=pd.Series([1e16+2]*60)
        for p in (21,50,200):self.assertTrue((ema_series(x,p)==x).all())
    def test_each_ema_stays_in_its_two_endpoint_convex_hull(self):
        from indicator_math import ema_series
        values=pd.Series([1e308,1.,1e307,2.,1e308])
        out=ema_series(values,21)
        for i in range(1,len(values)):
            self.assertLessEqual(min(out.iloc[i-1],values.iloc[i]),out.iloc[i])
            self.assertGreaterEqual(max(out.iloc[i-1],values.iloc[i]),out.iloc[i])
    def test_span_one_is_identity(self):
        from indicator_math import ema_series
        x=pd.Series([100.,102.,101.]);pd.testing.assert_series_equal(ema_series(x,1),x)
    def test_ordinary_results_match_legacy_to_roundoff(self):
        from indicator_math import ema_series
        x=pd.Series(3000+np.random.default_rng(69).normal(0,1,240).cumsum())
        np.testing.assert_allclose(ema_series(x,50),x.ewm(span=50,adjust=False).mean(),rtol=1e-14,atol=0.)
    def test_invalid_prices_are_rejected(self):
        from indicator_math import ema_series
        for values in ([0.],[-1.],[float('inf')],[True],[]):
            with self.subTest(values=values),self.assertRaises(ValueError):ema_series(pd.Series(values),21)
    def test_invalid_spans_are_rejected(self):
        from indicator_math import ema_series
        for span in (True,0,1.5,10**1000):
            with self.subTest(span=repr(span)[:30]),self.assertRaises(ValueError):ema_series(pd.Series([100.]),span)
    def test_seed_index_name_preserved(self):
        from indicator_math import ema_series
        x=pd.Series([100.,101.],index=['a','b'],name='Close');out=ema_series(x,21)
        self.assertEqual(out.iloc[0],100.);self.assertEqual(out.name,x.name);self.assertTrue(out.index.equals(x.index))
    def test_input_series_is_not_mutated(self):
        from indicator_math import ema_series
        x=pd.Series([100.,101.]);before=x.copy(deep=True);ema_series(x,21);pd.testing.assert_series_equal(x,before)

if __name__=='__main__':unittest.main(verbosity=2)
