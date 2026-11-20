"""Explicit family-routing context, stable batches and owned routed output."""
import unittest
from types import SimpleNamespace as S
from regime_router import RegimeRouter, RouteDecision

def p(kind='SMC',name='fixture',grade='A',**kw):return S(ptype=S(value=kind),name=name,_grade=grade,**kw)
class ContextTests(unittest.TestCase):
    def setUp(self):self.router=RegimeRouter()
    def reject(self,context):
        with self.assertRaises(ValueError):self.router.evaluate(p(),context)
    def test_unknown_regime_cannot_bypass_rules(self):self.reject({'name':'TYPO'})
    def test_missing_regime_not_silent_neutral(self):self.reject({})
    def test_none_regime_name_rejected(self):self.reject({'name':None})
    def test_empty_regime_name_rejected(self):self.reject({'name':''})
    def test_lowercase_regime_not_silent_allow(self):self.reject({'name':'ranging'})
    def test_boolean_regime_name_rejected(self):self.reject({'name':True})
    def test_arraylike_regime_name_rejected(self):self.reject({'name':['RANGING']})
    def test_invalid_context_container_rejected(self):self.reject(None)
    def test_unknown_context_rejected_even_for_empty_batch(self):
        with self.assertRaises(ValueError):self.router.filter_results({}, {'name':'TYPO'})
    def test_explicit_neutral_remains_valid(self):self.assertTrue(self.router.evaluate(p(),{'name':'NEUTRAL'}).allowed)
class MetadataTests(unittest.TestCase):
    def setUp(self):self.router=RegimeRouter()
    def reject(self,pattern):
        with self.assertRaises(ValueError):self.router.evaluate(pattern,{'name':'NEUTRAL'})
    def test_unknown_category_rejected_in_neutral(self):self.reject(p('FAKE'))
    def test_none_category_rejected(self):self.reject(p(None))
    def test_raw_category_text_without_value_rejected(self):
        q=p();q.ptype='SMC';self.reject(q)
    def test_missing_category_rejected(self):
        q=p();del q.ptype;self.reject(q)
    def test_unknown_grade_rejected(self):self.reject(p(grade='Z'))
    def test_none_grade_rejected(self):self.reject(p(grade=None))
    def test_boolean_grade_rejected(self):self.reject(p(grade=True))
    def test_missing_grade_preserves_c_default(self):
        q=p();del q._grade;self.assertTrue(self.router.evaluate(q,{'name':'NEUTRAL'}).allowed);self.assertFalse(self.router.evaluate(q,{'name':'VOLATILE'}).allowed)
    def test_none_name_rejected(self):self.reject(p(name=None))
    def test_empty_name_rejected(self):self.reject(p(name=''))
    def test_whitespace_name_rejected(self):self.reject(p(name=' \t\n'))
    def test_nontext_name_rejected(self):self.reject(p(name=123))
    def test_unknown_supplied_timeframe_rejected(self):self.reject(p(timeframe='unknown'))
    def test_none_supplied_timeframe_rejected(self):self.reject(p(timeframe=None))
    def test_lightweight_existing_protocol_supported(self):self.assertTrue(self.router.evaluate(p(),{'name':'TRENDING_UP'}).allowed)
class BatchTests(unittest.TestCase):
    def setUp(self):self.router=RegimeRouter()
    def test_group_pattern_timeframe_mismatch_rejected(self):
        with self.assertRaises(ValueError):self.router.filter_results({'H1':[p(timeframe='M5')]},{'name':'NEUTRAL'})
    def test_unknown_timeframe_group_rejected_even_when_empty(self):
        with self.assertRaises(ValueError):self.router.filter_results({'unknown':[]},{'name':'NEUTRAL'})
    def test_invalid_results_container_rejected(self):
        with self.assertRaises(ValueError):self.router.filter_results([],{'name':'NEUTRAL'})
    def test_invalid_candidate_container_rejected(self):
        with self.assertRaises(ValueError):self.router.filter_results({'M5':None},{'name':'NEUTRAL'})
    def test_matching_optional_timeframe_supported(self):
        out,reasons=self.router.filter_results({'M5':[p(timeframe='M5')]},{'name':'NEUTRAL'});self.assertEqual(len(out['M5']),1);self.assertEqual(reasons[0]['timeframe'],'M5')
    def test_regime_value_captured_once_for_whole_batch(self):
        class Moving(dict):
            calls=0
            def get(self,key,default=None):
                if key=='name':self.calls+=1;return 'NEUTRAL' if self.calls==1 else 'VOLATILE'
                return super().get(key,default)
        context=Moving(name='NEUTRAL');out,_=self.router.filter_results({'M5':[p(name='one',grade='B'),p(name='two',grade='B')]},context)
        self.assertEqual(context.calls,1);self.assertEqual(len(out['M5']),2)
    def test_routed_name_detached_from_input(self):
        q=p();out,reasons=self.router.filter_results({'M5':[q]},{'name':'NEUTRAL'});q.name='changed';self.assertEqual(out['M5'][0].name,'fixture');self.assertEqual(reasons[0]['pattern'],'fixture')
    def test_routed_category_detached_from_input(self):
        q=p();out,_=self.router.filter_results({'M5':[q]},{'name':'NEUTRAL'});q.ptype.value='FAKE';self.assertEqual(out['M5'][0].ptype.value,'SMC')
    def test_routed_nested_evidence_detached_from_input(self):
        q=p(key_levels=[100.125],context={'fixture':[1]});out,_=self.router.filter_results({'M5':[q]},{'name':'NEUTRAL'});q.key_levels[0]=900.;q.context['fixture'][0]=2
        self.assertEqual(out['M5'][0].key_levels,[100.125]);self.assertEqual(out['M5'][0].context,{'fixture':[1]})
    def test_output_mutation_cannot_change_input(self):
        q=p(key_levels=[100.125]);out,_=self.router.filter_results({'M5':[q]},{'name':'NEUTRAL'});out['M5'][0].key_levels[0]=900.;self.assertEqual(q.key_levels,[100.125])
    def test_rejected_group_does_not_mutate_prior_input(self):
        q=p();before=vars(q).copy()
        with self.assertRaises(ValueError):self.router.filter_results({'M5':[q],'H1':[p(timeframe='M5')]},{'name':'NEUTRAL'})
        self.assertEqual(vars(q),before)
    def test_order_empty_groups_and_reason_pairing_preserved(self):
        out,reasons=self.router.filter_results({'M5':[p(name='allowed'),p('SESSION',name='blocked')],'H1':[]},{'name':'TRENDING_UP'})
        self.assertEqual(list(out),['M5','H1']);self.assertEqual([x.name for x in out['M5']],['allowed']);self.assertEqual(out['H1'],[]);self.assertEqual([r['allowed'] for r in reasons],[True,False])
    def test_tuple_candidates_supported(self):self.assertEqual(len(self.router.filter_results({'M5':(p(),)},{'name':'NEUTRAL'})[0]['M5']),1)
class PhraseAndPolicyTests(unittest.TestCase):
    def setUp(self):self.router=RegimeRouter()
    def test_tab_ema_stack_phrase_cannot_bypass_range(self):self.assertFalse(self.router.evaluate(p(name='SMC EMA\tstack'),{'name':'RANGING'}).allowed)
    def test_multiple_spaces_phrase_cannot_bypass_range(self):self.assertFalse(self.router.evaluate(p(name='SMC trendline   break'),{'name':'RANGING'}).allowed)
    def test_newline_phrase_cannot_bypass_range(self):self.assertFalse(self.router.evaluate(p(name='SMC trendline\nbreak'),{'name':'RANGING'}).allowed)
    def test_nbsp_phrase_cannot_bypass_range(self):self.assertFalse(self.router.evaluate(p(name='SMC EMA\u00a0stack'),{'name':'RANGING'}).allowed)
    def test_existing_case_insensitive_phrase_rule_preserved(self):self.assertFalse(self.router.evaluate(p(name='SMC eMa StAcK'),{'name':'RANGING'}).allowed)
    def test_all_existing_phrases_still_block_allowed_range_families(self):
        for phrase in ('breakout','trendline break','continuation','ema stack'):
            with self.subTest(phrase=phrase):self.assertFalse(self.router.evaluate(p(name='SMC '+phrase),{'name':'RANGING'}).allowed)
    def test_unrelated_range_name_allowed(self):self.assertTrue(self.router.evaluate(p(name='SMC sweep retest'),{'name':'RANGING'}).allowed)
    def test_same_breakout_name_still_allowed_in_trend(self):self.assertTrue(self.router.evaluate(p(name='SMC EMA stack'),{'name':'TRENDING_UP'}).allowed)
    def test_family_policy_matrix_unchanged(self):
        kinds={'CHART','CANDLE','SR','INDICATOR','VOLUME','SMC','BILLWILLIAMS','SESSION','GOLD','KILLZONE','HTF_BIAS','FIBONACCI','PROBABILITY'}
        expected={'NEUTRAL':kinds,'TRENDING_UP':{'SMC','CHART','INDICATOR','HTF_BIAS','PROBABILITY'},'TRENDING_DOWN':{'SMC','CHART','INDICATOR','HTF_BIAS','PROBABILITY'},'RANGING':{'SR','CANDLE','SMC','FIBONACCI','PROBABILITY'},'VOLATILE':{'SMC','HTF_BIAS','PROBABILITY'}}
        for context,allowed in expected.items():
            for kind in kinds:
                with self.subTest(regime=context,kind=kind):self.assertEqual(self.router.evaluate(p(kind),{'name':context}).allowed,kind in allowed)
    def test_volatile_all_non_a_grades_still_blocked(self):
        for grade in ('B','C','D','X'):self.assertFalse(self.router.evaluate(p(grade=grade),{'name':'VOLATILE'}).allowed)
    def test_neutral_family_permission_not_grade_admission(self):
        for grade in ('A','B','C','D','X'):self.assertTrue(self.router.evaluate(p(grade=grade),{'name':'NEUTRAL'}).allowed)
    def test_routing_does_not_change_other_numeric_fields(self):
        q=p(entry=100.12345,stop_loss=99.01234,take_profit=102.54321,confidence=80.);out,_=self.router.filter_results({'M5':[q]},{'name':'NEUTRAL'})
        self.assertEqual((out['M5'][0].entry,out['M5'][0].stop_loss,out['M5'][0].take_profit,out['M5'][0].confidence),(100.12345,99.01234,102.54321,80.))

class ExtensionTests(unittest.TestCase):
    def test_custom_evaluate_override_preserved(self):
        class Custom(RegimeRouter):
            def evaluate(self, pattern, regime):
                if pattern.name == 'custom block':return RouteDecision(False,'Custom policy block')
                return super().evaluate(pattern,regime)
        routed,reasons=Custom().filter_results({'M5':[p(name='custom block'),p(name='other')]},{'name':'NEUTRAL'})
        self.assertEqual([q.name for q in routed['M5']],['other']);self.assertEqual(reasons[0]['reason'],'Custom policy block')
    def test_nonboolean_custom_permission_rejected(self):
        class Custom(RegimeRouter):
            def evaluate(self, pattern, regime):return RouteDecision('False','Custom policy')
        with self.assertRaises(ValueError):Custom().filter_results({'M5':[p()]},{'name':'NEUTRAL'})
    def test_invalid_custom_reason_rejected(self):
        class Custom(RegimeRouter):
            def evaluate(self, pattern, regime):return RouteDecision(True,None)
        with self.assertRaises(ValueError):Custom().filter_results({'M5':[p()]},{'name':'NEUTRAL'})
