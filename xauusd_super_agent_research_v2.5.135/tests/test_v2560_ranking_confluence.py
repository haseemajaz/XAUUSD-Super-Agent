"""Direct ranking hierarchy and honest finite directional-evidence summaries."""
import copy
import math
import unittest
from datetime import datetime,timezone
import numpy as np
from patterns import Pattern,PatternType,Direction
from signal_filter import rank_patterns,compute_mtf_confluence,SignalFilter
NOW=datetime(2026,1,5,8,tzinfo=timezone.utc)
def pat(name='fixture',kind=PatternType.CHART,side=Direction.BULLISH,confidence=80.,tf='M5',grade='B'):
    p=Pattern(name,kind,side,confidence,tf,NOW,100.,99. if side==Direction.BULLISH else 101.,102. if side==Direction.BULLISH else 98.,notes='fixture',key_levels=[100.125]);p._grade=grade;return p
def summary(rows=None,bias=None):return compute_mtf_confluence({} if rows is None else rows,{'bias':'NEUTRAL','strength':0} if bias is None else bias)
class RankingTests(unittest.TestCase):
    def test_pattern_priority_precedes_confidence(self):
        lower=pat('lower',PatternType.CANDLE,confidence=100);higher=pat('higher',PatternType.PROBABILITY,confidence=20)
        self.assertEqual([p.name for p in rank_patterns([lower,higher])],['higher','lower'])
    def test_grade_remains_primary(self):
        high=pat('high',PatternType.SESSION,confidence=0,grade='A');low=pat('low',PatternType.PROBABILITY,confidence=100,grade='B')
        self.assertEqual([p.name for p in rank_patterns([low,high])],['high','low'])
    def test_same_type_confidence_orders(self):self.assertEqual([p.name for p in rank_patterns([pat('low',confidence=60),pat('high',confidence=90)])],['high','low'])
    def test_deprioritized_penalty_applies_within_type(self):self.assertEqual([p.name for p in rank_patterns([pat('Doji',PatternType.CANDLE,confidence=90),pat('other',PatternType.CANDLE,confidence=87)])],['other','Doji'])
    def test_ties_stable(self):self.assertEqual([p.name for p in rank_patterns([pat('first'),pat('second')])],['first','second'])
    def test_unknown_grade_rejected(self):
        with self.assertRaises(ValueError):rank_patterns([pat(grade='Z')])
    def test_none_grade_rejected(self):
        with self.assertRaises(ValueError):rank_patterns([pat(grade=None)])
    def test_missing_grade_keeps_c_default(self):
        p=pat();del p._grade;self.assertEqual(rank_patterns([p])[0].name,p.name)
    def test_nan_confidence_rejected(self):
        with self.assertRaises(ValueError):rank_patterns([pat(confidence=math.nan)])
    def test_out_of_range_confidence_rejected(self):
        with self.assertRaises(ValueError):rank_patterns([pat(confidence=101)])
    def test_boolean_confidence_rejected(self):
        with self.assertRaises(ValueError):rank_patterns([pat(confidence=True)])
    def test_unknown_pattern_type_rejected(self):
        p=pat();p.ptype='CHART'
        with self.assertRaises(ValueError):rank_patterns([p])
    def test_numeric_text_normalized(self):self.assertEqual(rank_patterns([pat(confidence='80')])[0].confidence,80.)
    def test_ranking_detaches_key_levels(self):
        p=pat();out=rank_patterns([p])[0];p.key_levels[0]=900.;self.assertEqual(out.key_levels,[100.125])
    def test_empty_sequence(self):self.assertEqual(rank_patterns([]),[])
class ConfluenceValidationTests(unittest.TestCase):
    def reject(self,field,value):
        p=pat();setattr(p,field,value)
        with self.assertRaises(ValueError):summary({'M5':[p]})
    def test_negative_confidence_cannot_make_100_buy_and_sell_vote(self):self.reject('confidence',-100.)
    def test_nan_confidence_rejected_explicitly(self):self.reject('confidence',math.nan)
    def test_inf_confidence_rejected_explicitly(self):self.reject('confidence',math.inf)
    def test_overflowing_confidence_rejected(self):self.reject('confidence',1e308)
    def test_boolean_confidence_rejected(self):self.reject('confidence',True)
    def test_array_confidence_rejected(self):self.reject('confidence',np.array([80.]))
    def test_complex_confidence_rejected(self):self.reject('confidence',np.complex128(80))
    def test_temporal_confidence_rejected(self):self.reject('confidence',np.timedelta64(80,'s'))
    def test_numeric_text_normalized(self):self.assertEqual(summary({'M5':[pat(confidence='80')]}),summary({'M5':[pat()]}))
    def test_invalid_direction_not_ignored(self):self.reject('direction','BUY')
    def test_invalid_geometry_not_counted(self):self.reject('stop_loss',101.)
    def test_group_timeframe_mismatch_rejected(self):
        with self.assertRaises(ValueError):summary({'M1':[pat()]})
    def test_unknown_timeframe_not_given_default_weight(self):
        with self.assertRaises(ValueError):summary({'unknown':[]})
    def test_bad_container_rejected(self):
        with self.assertRaises(ValueError):summary({'M5':None})
    def test_nan_htf_strength_rejected(self):
        with self.assertRaises(ValueError):summary(bias={'bias':'BULL','strength':math.nan})
    def test_negative_htf_strength_rejected(self):
        with self.assertRaises(ValueError):summary(bias={'bias':'BULL','strength':-1})
    def test_excessive_htf_strength_rejected(self):
        with self.assertRaises(ValueError):summary(bias={'bias':'BULL','strength':11})
    def test_boolean_htf_strength_rejected(self):
        with self.assertRaises(ValueError):summary(bias={'bias':'BULL','strength':True})
    def test_unknown_htf_bias_rejected(self):
        with self.assertRaises(ValueError):summary(bias={'bias':'UNKNOWN','strength':0})
    def test_htf_numeric_text_normalized(self):self.assertEqual(summary(bias={'bias':'BULL','strength':'4'}),summary(bias={'bias':'BULL','strength':4.}))
class ConfluenceSemanticsTests(unittest.TestCase):
    def test_no_evidence_score_unavailable_not_50(self):self.assertIsNone(summary()['score'])
    def test_no_evidence_shares_unavailable(self):
        r=summary();self.assertIsNone(r['buy_share_pct']);self.assertIsNone(r['sell_share_pct']);self.assertEqual(r['evidence_source'],'NONE')
    def test_zero_weight_signals_no_score(self):self.assertIsNone(summary({'M5':[pat(confidence=0)]})['score'])
    def test_htf_only_labelled_without_signal_confirmation(self):
        r=summary(bias={'bias':'BULL','strength':4});self.assertEqual(r['evidence_source'],'HTF_ONLY');self.assertIn('HTF-only',r['guidance']);self.assertEqual((r['buy'],r['sell']),(0,0))
    def test_signal_only_label(self):self.assertEqual(summary({'M5':[pat()]})['evidence_source'],'SIGNALS_ONLY')
    def test_signal_and_htf_label(self):self.assertEqual(summary({'M5':[pat()]}, {'bias':'BULL','strength':4})['evidence_source'],'SIGNALS_AND_HTF')
    def test_score_kind_not_win_probability(self):self.assertEqual(summary({'M5':[pat()]})['score_kind'],'DIRECTIONAL_EVIDENCE_SHARE')
    def test_no_full_direction_trade_instruction(self):
        for side in (Direction.BULLISH,Direction.BEARISH):
            guidance=summary({'M5':[pat(side=side)]})['guidance'];self.assertNotIn('Trade LONG only',guidance);self.assertNotIn('Trade SHORT only',guidance);self.assertIn('not a win probability',guidance)
    def test_valid_weight_policy_preserved(self):
        r=summary({'M1':[pat(tf='M1',confidence=80)],'H1':[pat(tf='H1',side=Direction.BEARISH,confidence=60)]},{'bias':'BULL','strength':4})
        self.assertAlmostEqual(r['buy_share_pct'],280/580*100);self.assertEqual(r['score'],51);self.assertEqual(r['bias'],'MIXED');self.assertEqual(r['tf_votes'],{'M1':'BUY','H1':'SELL'})
    def test_balanced_evidence_not_missing_evidence(self):
        r=summary({'M5':[pat(),pat(side=Direction.BEARISH)]});self.assertEqual(r['score'],50);self.assertEqual(r['evidence_source'],'SIGNALS_ONLY');self.assertEqual(r['bias'],'MIXED')
    def test_percentages_complement_exactly(self):
        r=summary({'M5':[pat(confidence=79),pat(side=Direction.BEARISH,confidence=63)]});self.assertEqual(r['buy_share_pct']+r['sell_share_pct'],100.)
    def test_bias_context_detached(self):
        b={'bias':'BULL','strength':4,'reasons':['fixture']};r=summary(bias=b);b['reasons'][0]='changed';self.assertEqual(r['htf_bias']['reasons'],['fixture'])
    def test_candidates_untouched(self):
        p=pat(confidence='80');summary({'M5':[p]});self.assertEqual(p.confidence,'80');self.assertEqual(p.key_levels,[100.125])
    def test_neutral_watch_not_directional_evidence(self):
        p=pat(side=Direction.NEUTRAL);p.entry=p.stop_loss=p.take_profit=0.;r=summary({'M5':[p]});self.assertIsNone(r['score']);self.assertEqual(r['tf_votes'],{'M5':'NEUTRAL'})
    def test_weekly_weight_preserves_existing_fallback_value(self):
        r=summary({'W1':[pat(tf='W1')],'M5':[pat(side=Direction.BEARISH)]});self.assertEqual(r['score'],50)
    def test_repeat_summaries_no_dedup_or_mutation(self):
        rows={'M5':[pat()]};self.assertEqual(summary(rows),summary(rows))
    def test_filter_still_returns_five_values_and_preserves_levels(self):
        r=SignalFilter(min_confidence=0,min_grade='D').process({'M5':[pat()]},{},as_of=NOW,apply_dedup=False);self.assertEqual(len(r),5);self.assertEqual((r[0]['M5'][0].stop_loss,r[0]['M5'][0].take_profit),(99.,102.))
