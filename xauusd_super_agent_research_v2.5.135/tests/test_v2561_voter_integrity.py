"""Positive evidence quorums, finite vote margins and early config rejection."""
import copy
import json
import math
import tempfile
import unittest
from datetime import datetime,timezone
from pathlib import Path
from unittest.mock import patch
import strategy_voter as voter
from types import SimpleNamespace as S
import numpy as np
from patterns import Pattern,PatternType,Direction
from strategy_voter import vote
from test_v2529_resource_failures import scanner_class as _scanner_class
def scanner_class(folder):
    # Match the AST source to the imported voter in baseline/stage/archive runs.
    with patch.dict(_scanner_class.__globals__, {"ROOT": Path(voter.__file__).resolve().parent}):
        return _scanner_class(folder)
NOW=datetime(2026,1,5,8,tzinfo=timezone.utc)
def p(conf=80.,kind='SMC',side='BUY',**kw):return S(signal=side,ptype=S(value=kind),confidence=conf,**kw)
def rich(side=Direction.BULLISH):return Pattern('fixture',PatternType.SMC,side,80.,'M15',NOW,100.,99. if side==Direction.BULLISH else 101.,102. if side==Direction.BULLISH else 98.,notes='fixture')
def result(rows=None,minimum=2):return vote({'M15':[] if rows is None else rows},min_groups=minimum)
class PositiveQuorumTests(unittest.TestCase):
    def test_zero_confidence_cannot_satisfy_second_group(self):
        r=result([p(90),p(0,'VOLUME')]);self.assertEqual(r.side,'WAIT');self.assertEqual(r.agreeing_groups,1)
    def test_zero_groups_not_stored_as_evidence(self):self.assertNotIn('VOLUME',result([p(90),p(0,'VOLUME')]).groups['BUY'])
    def test_all_zero_is_no_evidence(self):
        r=result([p(0),p(0,'VOLUME')]);self.assertEqual((r.side,r.agreeing_groups,r.score),('WAIT',0,0));self.assertEqual(r.groups,{'BUY':{},'SELL':{}})
    def test_negative_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(90),p(-1,'VOLUME')])
    def test_nan_does_not_become_false_second_group(self):
        with self.assertRaises(ValueError):result([p(90),p(math.nan,'VOLUME')])
    def test_infinity_rejected(self):
        with self.assertRaises(ValueError):result([p(math.inf)])
    def test_above_100_rejected(self):
        with self.assertRaises(ValueError):result([p(101)])
    def test_huge_finite_percentage_rejected(self):
        with self.assertRaises(ValueError):result([p(1e308),p(1e308,'PROBABILITY')])
    def test_boolean_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(True)])
    def test_numpy_boolean_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(np.bool_(True))])
    def test_array_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(np.array([80.]))])
    def test_zero_dim_array_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(np.array(80.))])
    def test_complex_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(np.complex128(80))])
    def test_temporal_confidence_rejected(self):
        with self.assertRaises(ValueError):result([p(np.timedelta64(80,'s'))])
    def test_unknown_category_cannot_supply_other_group(self):
        with self.assertRaises(ValueError):result([p(90),p(90,'FAKE')])
    def test_unknown_signal_side_rejected(self):
        with self.assertRaises(ValueError):result([p(side='LONG')])
    def test_missing_directional_confidence_is_explicit_error(self):
        q=p();del q.confidence
        with self.assertRaises(ValueError):result([q])
    def test_watch_remains_ignored_without_executable_fields(self):self.assertEqual(result([S(signal='WATCH')]).side,'WAIT')
    def test_numeric_text_normalizes_without_mutation(self):
        q=p('80');r=result([q,p(80,'VOLUME')]);self.assertEqual(r.side,'BUY');self.assertEqual(q.confidence,'80')
class ProtocolTests(unittest.TestCase):
    def test_unknown_timeframe_group_rejected(self):
        with self.assertRaises(ValueError):vote({'UNKNOWN':[]})
    def test_bad_results_container_rejected(self):
        with self.assertRaises(ValueError):vote([])
    def test_bad_candidate_container_rejected(self):
        with self.assertRaises(ValueError):vote({'M15':None})
    def test_supplied_timeframe_must_match_group(self):
        with self.assertRaises(ValueError):result([p(timeframe='M5')])
    def test_matching_optional_timeframe_supported(self):self.assertEqual(result([p(timeframe='M15'),p(kind='VOLUME',timeframe='M15')]).side,'BUY')
    def test_lightweight_existing_protocol_still_supported(self):self.assertEqual(result([p(),p(kind='VOLUME')]).side,'BUY')
    def test_declared_direction_must_match_signal(self):
        with self.assertRaises(ValueError):result([p(direction=Direction.BEARISH)])
    def test_unknown_declared_direction_rejected(self):
        with self.assertRaises(ValueError):result([p(direction='BULLISH')])
    def test_rich_wrong_side_geometry_rejected(self):
        q=rich();q.stop_loss=101.
        with self.assertRaises(ValueError):result([q])
    def test_partial_geometry_rejected(self):
        with self.assertRaises(ValueError):result([p(entry=100.)])
    def test_nonfinite_geometry_rejected(self):
        q=rich();q.take_profit=math.inf
        with self.assertRaises(ValueError):result([q])
    def test_boolean_geometry_rejected(self):
        q=rich();q.entry=True
        with self.assertRaises(ValueError):result([q])
    def test_unbounded_rr_geometry_rejected(self):
        q=rich();q.entry=1e-300;q.stop_loss=np.nextafter(1e-300,0);q.take_profit=1e308
        with self.assertRaises(ValueError):result([q])
    def test_valid_rich_buy_and_sell_supported(self):
        for side,signal in ((Direction.BULLISH,'BUY'),(Direction.BEARISH,'SELL')):
            self.assertEqual(result([rich(side)],1).side,signal)
class QuorumConfigTests(unittest.TestCase):
    def reject(self,value):
        with self.assertRaises(ValueError):result([p(),p(kind='VOLUME')],value)
    def test_zero_minimum_rejected(self):self.reject(0)
    def test_negative_minimum_rejected(self):self.reject(-1)
    def test_fractional_minimum_rejected(self):self.reject(1.5)
    def test_integral_float_minimum_rejected(self):self.reject(2.)
    def test_boolean_minimum_rejected(self):self.reject(True)
    def test_numpy_boolean_minimum_rejected(self):self.reject(np.bool_(True))
    def test_nan_minimum_rejected(self):self.reject(math.nan)
    def test_text_minimum_rejected(self):self.reject('2')
    def test_large_valid_minimum_still_waits(self):self.assertEqual(result([p(),p(kind='VOLUME')],100).side,'WAIT')
    def test_numpy_integer_minimum_supported(self):self.assertEqual(result([p(),p(kind='VOLUME')],np.int64(2)).side,'BUY')
class NumericAndBehaviorTests(unittest.TestCase):
    def test_small_single_side_margin_scale_invariant(self):self.assertEqual(result([p(1e-10)],1).score,1.)
    def test_small_two_side_margin_scale_invariant(self):
        a=result([p(1e-10),p(2e-11,side='SELL')],1);b=result([p(80),p(16,side='SELL')],1);self.assertAlmostEqual(a.score,b.score)
    def test_positive_strength_underflow_rejected(self):
        with self.assertRaises(ValueError):result([p(np.nextafter(0.,1.))],1)
    def test_equal_positive_evidence_no_favored_group_count(self):
        r=result([p(),p(side='SELL')],1);self.assertEqual((r.side,r.score,r.agreeing_groups,r.conflict),('WAIT',0.,0,True));self.assertIn('Balanced',r.reason)
    def test_no_evidence_not_conflict(self):
        r=result();self.assertEqual((r.side,r.score,r.conflict),('WAIT',0.,False))
    def test_conflict_boundary_unchanged(self):
        r=result([p(100,'VOLUME'),p(65,'INDICATOR','SELL')],1);self.assertEqual(r.side,'WAIT');self.assertTrue(r.conflict)
    def test_just_below_conflict_boundary_unchanged(self):
        r=result([p(100,'VOLUME'),p(64,'INDICATOR','SELL')],1);self.assertEqual(r.side,'BUY');self.assertFalse(r.conflict)
    def test_repeated_same_group_not_added(self):
        r=result([p(60),p(90,'CHART'),p(80,'VOLUME')]);self.assertEqual(r.agreeing_groups,2);self.assertAlmostEqual(r.buy_score,1.26+.8)
    def test_cross_timeframe_same_group_not_counted_twice(self):
        r=vote({'M5':[p(70)],'H1':[p(90,'CHART')]},2);self.assertEqual(r.side,'WAIT');self.assertEqual(r.agreeing_groups,1)
    def test_weaker_duplicate_never_replaces_strongest(self):
        a=result([p(90),p(60,'CHART'),p(80,'VOLUME')]);b=result([p(60,'CHART'),p(90),p(80,'VOLUME')]);self.assertEqual(a,b)
    def test_valid_vote_values_unchanged(self):
        r=result([p(80),p(80,'VOLUME')]);self.assertEqual(r.side,'BUY');self.assertAlmostEqual(r.buy_score,1.92);self.assertEqual(r.sell_score,0.);self.assertEqual(r.score,1.)
    def test_result_is_finite_json_serializable(self):
        r=result([p(80),p(80,'VOLUME')]);json.dumps(vars(r),allow_nan=False)
    def test_reason_does_not_claim_statistical_independence(self):self.assertNotIn('independent',result([p(),p(kind='VOLUME')]).reason.lower())
    def test_result_groups_do_not_alias_input(self):
        q=p();r=result([q,p(kind='VOLUME')]);q.confidence=0;self.assertAlmostEqual(r.groups['BUY']['STRUCTURE'],1.12)
class ScannerConfigTests(unittest.TestCase):
    def reject_before_resources(self,value):
        with tempfile.TemporaryDirectory() as folder:
            scope,*_=scanner_class(folder)
            with self.assertRaisesRegex(ValueError,'min_groups'):scope['XAUUSDScanner']({'min_vote_groups':value})
            scope['MT5Feed'].assert_not_called();scope['TradeLedger'].assert_not_called();scope['GUIDashboard'].assert_not_called()
    def test_zero_quorum_rejected_before_resources(self):self.reject_before_resources(0)
    def test_boolean_quorum_rejected_before_resources(self):self.reject_before_resources(True)
    def test_float_quorum_rejected_before_resources(self):self.reject_before_resources(2.)
    def test_nan_quorum_rejected_before_resources(self):self.reject_before_resources(math.nan)
    def test_text_quorum_rejected_before_resources(self):self.reject_before_resources('2')
    def test_valid_numpy_integer_normalized_at_startup(self):
        with tempfile.TemporaryDirectory() as folder:
            scope,*_=scanner_class(folder);obj=scope['XAUUSDScanner']({'min_vote_groups':np.int64(2)});self.assertIs(type(obj.cfg['min_vote_groups']),int);obj._close_resources()
