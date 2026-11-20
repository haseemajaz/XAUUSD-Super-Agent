"""Reproduced peer numerical defects and fail-closed tracker recovery controls."""
import copy,json,math,tempfile,unittest
from datetime import datetime,timezone
from decimal import Decimal,localcontext
from pathlib import Path
from unittest.mock import patch
import numpy as np
import pandas as pd
import ma_rsi_analysis as ma
import candle_matrix as cm
import fib_fvg_tracker as tracker
from audit_log import AuditLogger
from research_geometry import weighted_price_mean
NOW=datetime(2026,6,1,tzinfo=timezone.utc)

def frame(prices):
    x=np.asarray(prices,dtype=float)
    f=pd.DataFrame({k:x.copy() for k in ('Open','High','Low','Close')},index=pd.date_range('2026-01-01',periods=len(x),freq='h',tz='UTC'))
    f['Volume']=1.;return f

def packet():return {'timeframes':{'H1':{'fair_value_gaps':[{'type':'BULLISH','low':100.,'high':110.,'formed_time':'2026-01-01T00:00:00Z','status':'OPEN'}]}}}

class PeerMovingAverageTests(unittest.TestCase):
    def test_ma_price_ema_stays_within_observed_endpoints(self):
        low=100.;high=math.nextafter(low,math.inf);r=ma.analyze_timeframe(frame([high]*239+[low]),'H1')
        for p in ma.EMA_PERIODS:self.assertTrue(low<=r['moving_averages']['values'][f'ema_{p}']<=high,p)
    def test_ma_ribbon_has_no_false_stack_for_single_down_tick(self):
        low=100.;high=math.nextafter(low,math.inf);r=ma.analyze_timeframe(frame([high]*239+[low]),'H1')
        self.assertEqual(r['moving_averages']['price_position'],'BELOW_RIBBON')
        self.assertTrue(all(v is None for v in r['moving_averages']['crosses'].values()))
    def test_matrix_single_down_tick_does_not_reverse_trend(self):
        low=8027.875534209195;high=math.nextafter(low,math.inf)
        r=cm.analyze_timeframe(frame([high]*59+[low]),'H1');self.assertEqual(r['trend'],'FLAT')
    def test_ma_flat_huge_history_returns_finite_context(self):
        r=ma.analyze_timeframe(frame([1e308]*240),'H1');json.dumps(r,allow_nan=False)
        for k in ('hma_21','hma_55','vwma_20','kama_10'):self.assertEqual(r['moving_averages']['adaptive'][k],1e308)
    def test_wma_constant_is_exactly_constant(self):
        c=pd.Series([1e16+2]*80)
        for n in (4,7,10,21,27,55):self.assertTrue((ma._wma(c,n).dropna()==c.iloc[0]).all(),n)
    def test_hma_constant_is_exactly_constant(self):
        c=pd.Series([1e16+2]*80)
        for n in (21,55):self.assertTrue((ma._hma(c,n).dropna()==c.iloc[0]).all(),n)
    def test_wma_signed_hma_intermediate_is_supported(self):
        c=pd.Series([-10.,0.,10.]);self.assertAlmostEqual(ma._wma(c,3).iloc[-1],10/3)
    def test_hma_genuinely_unrepresentable_intermediate_rejected(self):
        c=pd.Series([1.]*60+[1.7e308]*4)
        with self.assertRaises(ValueError):ma._hma(c,4)
    def test_hma_warmup_length_unchanged(self):
        c=pd.Series(np.arange(1.,100.));out=ma._hma(c,21)
        self.assertEqual(out.first_valid_index(),23)
    def test_vwma_opposite_scales_preserves_representable_result(self):
        c=pd.Series([1e308]*10+[1e-308]*10);v=pd.Series([1e-308]*10+[1e308]*10)
        self.assertEqual(ma._vwma(c,v).iloc[-1],weighted_price_mean(c,v))
    def test_vwma_zero_volume_fallback_still_sma(self):
        c=pd.Series(np.arange(1.,31.));v=pd.Series(np.zeros(30));self.assertEqual(ma._vwma(c,v).iloc[-1],20.5)
    def test_vwma_prefix_still_unweighted_sma(self):
        c=pd.Series([100.,110.,120.]);v=pd.Series([100.,1.,100.]);self.assertEqual(ma._vwma(c,v,3).iloc[1],105.)
    def test_vwma_full_window_reference(self):
        c=pd.Series([100.,110.,120.]);v=pd.Series([100.,1.,100.]);self.assertEqual(ma._vwma(c,v,3).iloc[-1],110.)
    def test_vwma_owns_result_and_preserves_index(self):
        f=frame(np.arange(100.,130.));a=f['Close'].copy();b=f['Volume'].copy();r=ma._vwma(a,b)
        pd.testing.assert_series_equal(a,f['Close']);pd.testing.assert_series_equal(b,f['Volume']);self.assertTrue(r.index.equals(a.index))
    def test_flat_ordinary_has_neutral_ma_ribbon(self):
        r=ma.analyze_timeframe(frame([3000.]*240),'H1');self.assertEqual(r['moving_averages']['state'],'COMPRESSED');self.assertEqual(r['moving_averages']['price_position'],'INSIDE_RIBBON')
    def test_ma_boundary_still_rejects_nonfinite_prices(self):
        f=frame([100.]*240);f.iloc[-1,f.columns.get_loc('Close')]=math.inf
        with self.assertRaises(ValueError):ma.analyze_timeframe(f,'H1')

class TrackerStoredEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name);self.state=self.root/'state.json';self.events=self.root/'events.json';self.audit=AuditLogger(self.root/'audit.jsonl')
    def create(self,audit=False,pending=False):
        def run():return tracker.update_zone_tracker(packet(),self.state,self.events,now=NOW,audit_logger=self.audit if audit else None)
        if pending:
            original=tracker._atomic_json
            def fail(p,d):
                if Path(p)==self.events:raise OSError('blocked mirror')
                return original(p,d)
            with patch.object(tracker,'_atomic_json',side_effect=fail),self.assertRaises(OSError):run()
        else:run()
    def mutate(self,fn):
        s=json.loads(self.state.read_text());fn(s);self.state.write_text(json.dumps(s))
    def bytes(self):return tuple(p.read_bytes() if p.exists() else None for p in (self.state,self.events,self.audit.path))
    def rejected(self,*,audit=False,update=False):
        # Use a visible sentinel to prove rejection precedes mirror rebuilding.
        self.events.write_text('mirror must remain unchanged\n');before=self.bytes()
        with self.assertRaises(ValueError):
            if update:tracker.update_zone_tracker({'timeframes':{}},self.state,self.events,now=NOW,audit_logger=self.audit if audit else None)
            else:tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit if audit else None)
        self.assertEqual(self.bytes(),before)
    def overflow(self,value='1e400'):
        self.state.write_text(self.state.read_text().replace('"quality_score": null','"quality_score": '+value,1))
    def test_overflow_literal_recovery_rejected_before_any_write(self):self.create();self.overflow();self.rejected()
    def test_negative_overflow_literal_rejected_before_any_write(self):self.create();self.overflow('-1e400');self.rejected()
    def test_overflow_unknown_metadata_rejected_before_publication(self):
        self.create();self.state.write_text(self.state.read_text()[:-1]+',"extra":1e400}');self.rejected()
    def test_overflow_does_not_drain_committed_audit_pending(self):self.create(audit=True,pending=True);self.overflow();self.rejected(audit=True,update=True)
    def test_overflow_in_history_rejected_before_mirror_write(self):
        self.create();s=json.loads(self.state.read_text());s['event_history'][0]['extra']='OVERFLOW_MARKER';self.state.write_text(json.dumps(s).replace('"OVERFLOW_MARKER"','1e400'));self.rejected()
    def test_nonfinite_constant_remains_rejected(self):self.create();self.overflow('NaN');self.rejected()
    def test_corrupt_generation_timestamp_blocks_recovery(self):self.create();self.mutate(lambda s:s.update(generated_utc='not a timestamp'));self.rejected()
    def test_mirror_invalid_zone_identity_blocks_recovery(self):self.create();self.mutate(lambda s:s['publication']['last_batch']['events'][0].update(low=99.));self.rejected()
    def test_mirror_invalid_event_timestamp_blocks_recovery(self):self.create();self.mutate(lambda s:s['publication']['last_batch']['events'][0].update(time_utc='invalid'));self.rejected()
    def test_mirror_invalid_event_state_blocks_recovery(self):self.create();self.mutate(lambda s:s['publication']['last_batch']['events'][0].update(state='UNKNOWN'));self.rejected()
    def test_mirror_transition_target_must_match_state(self):self.create();self.mutate(lambda s:s['publication']['last_batch']['events'][0].update(event='OPEN_TO_FILLED'));self.rejected()
    def test_mirror_bad_event_cannot_be_hidden_by_audit_promotion(self):self.create();self.mutate(lambda s:s['publication']['last_batch']['events'][0].update(low=99.));self.rejected(audit=True)
    def test_mirror_bad_count_cannot_be_hidden_by_audit_promotion(self):self.create();self.mutate(lambda s:s['publication']['last_batch'].update(event_count=999));self.rejected(audit=True)
    def test_bad_mirror_blocks_normal_update_before_republication(self):self.create();self.mutate(lambda s:s['publication']['last_batch']['events'][0].update(time_utc='invalid'));self.rejected(update=True)
    def test_valid_mirror_recovery_rebuilds_missing_projection(self):
        self.create();before=self.events.read_bytes();self.events.unlink();tracker.recover_zone_tracker(self.state,self.events);self.assertEqual(self.events.read_bytes(),before)
    def test_valid_mirror_audit_promotion_does_not_backfill_history(self):
        self.create();r=tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit);self.assertTrue(r['state']['publication_health']['audited']);self.assertEqual(len(self.audit.read_verified(self.audit.path)),0)
    def test_valid_pending_audit_recovers_exactly_once(self):
        self.create(audit=True,pending=True)
        for _ in range(2):tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit)
        self.assertEqual(len(self.audit.read_verified(self.audit.path)),1)
    def test_finite_unknown_metadata_does_not_break_compatibility(self):
        self.create();self.mutate(lambda s:s.update(extra={'finite':1e308}));tracker.recover_zone_tracker(self.state,self.events)
    def test_unverified_legacy_history_still_reported_not_rewritten(self):
        self.create(audit=True);self.mutate(lambda s:s['event_history'][0].update(low=99.));r=tracker.recover_zone_tracker(self.state,self.events,audit_logger=self.audit);self.assertEqual(r['state']['publication_health']['unverified_history_rows'],1)

class WeightedMeanContracts(unittest.TestCase):
    def mean(self,v,w):
        from research_geometry import weighted_mean
        return weighted_mean(v,w)
    def test_signed_cancellation_retains_small_residual(self):self.assertEqual(self.mean([1e308,-1e308,3.],[1.,1.,1.]),1.)
    def test_convex_mean_does_not_overflow_at_maximum(self):
        value=float.fromhex('0x1.fffffffffffffp+1023');self.assertEqual(self.mean([value,value],[value,value]),value)
    def test_signed_zero_is_a_valid_mean(self):self.assertEqual(self.mean([-10.,10.],[1.,1.]),0.)
    def test_zero_weight_fallback_is_finite_arithmetic_mean(self):self.assertEqual(self.mean([-1e308,1e308,3.],[0.,0.,0.]),1.)
    def test_negative_weight_rejected(self):
        with self.assertRaises(ValueError):self.mean([100.,110.],[1.,-1.])
    def test_nonreal_and_boolean_scalars_rejected(self):
        for value in (True,np.bool_(True),np.array([1.]),complex(1.,0.)):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):self.mean([value],[1.])
    def test_unaligned_or_empty_operands_rejected(self):
        for values,weights in (([],[]),([1.,2.],[1.])):
            with self.subTest(values=values),self.assertRaises(ValueError):self.mean(values,weights)
    def test_seeded_windows_match_independent_exact_reference(self):
        rng=np.random.default_rng(2570)
        for _ in range(20):
            v=rng.normal(0,1e100,21).tolist();w=rng.uniform(0,1e200,21).tolist()
            with localcontext() as c:
                c.prec=3000;expected=float(sum((Decimal.from_float(x)*Decimal.from_float(y) for x,y in zip(v,w)),Decimal(0))/sum((Decimal.from_float(y) for y in w),Decimal(0)))
            self.assertEqual(self.mean(v,w),expected)

if __name__=='__main__':unittest.main()
