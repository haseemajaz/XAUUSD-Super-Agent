"""Walk-forward precision, immutable input and fold-control regressions."""
import json
import math
import unittest
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
import pandas as pd
from event_backtester import BacktestConfig
from walk_forward import chronological_folds,run_walk_forward

def frame(n=12):
    return pd.DataFrame(dict(Open=[100.]*n,High=[100.5]*n,Low=[99.5]*n,Close=[100.]*n),index=pd.date_range('2026-01-01',periods=n,freq='min',tz='UTC'))
def cfg(**kw):
    args=dict(warmup_bars=1,max_hold_bars=1,spread=0.,slippage=0.);args.update(kw);return BacktestConfig(**args)
def run(f=None,signal=None,base=None,**kw):
    args=dict(confidence_candidates=(70.,80.),train_bars=8,test_bars=4,min_selection_trades=2,min_calibrated_probability=0.)
    args.update(kw);return run_walk_forward(frame() if f is None else f,(lambda h:[]) if signal is None else signal,cfg() if base is None else base,**args)
def trade(value):
    return SimpleNamespace(pnl_r=value,exit_reason='TIME',confidence=80.,pattern='synthetic',timeframe='M1',calibrated_probability_point=.8)
def simulated_selection(samples,**kw):
    class Engine:
        def __init__(self,config,calibrator=None):self.config=config;self.calibrator=calibrator
        def run(self,f,signal,**bounds):
            if self.calibrator is not None or 'signal_start' not in bounds:return []
            return [trade(x) for x in samples[self.config.min_confidence]]
    with patch('walk_forward.EventBacktester',Engine):return run(**kw)[0]

class SelectionEvidence(unittest.TestCase):
    def test_small_score_difference_not_erased_by_display_rounding(self):
        report=simulated_selection({70.:[2.1e-7]*2,80.:[2.4e-7]*2})
        self.assertEqual(report['selected_min_confidence'],80.);self.assertGreater(report['candidate_diagnostics'][1]['selection_score'],report['candidate_diagnostics'][0]['selection_score'])
    def test_fallback_small_expectancy_not_erased_by_display_rounding(self):
        report=simulated_selection({70.:[2.1e-7],80.:[2.4e-7]},min_selection_trades=20)
        self.assertTrue(report['selection_fallback_used']);self.assertEqual(report['selected_min_confidence'],80.);self.assertGreater(report['candidate_diagnostics'][1]['expectancy_r'],report['candidate_diagnostics'][0]['expectancy_r'])
    def test_score_intermediate_overflow_does_not_disqualify_valid_candidate(self):
        report=simulated_selection({70.:[-7e307,1.7e308],80.:[-1.2e308,6e307]})
        self.assertEqual(report['selected_min_confidence'],70.);self.assertIsNotNone(report['candidate_diagnostics'][0]['selection_score']);self.assertFalse(report['selection_fallback_used'])
    def test_sem_computed_without_overflowing_sample_standard_deviation(self):
        report=simulated_selection({70.:[-1.7e308,1.7e308]},confidence_candidates=(70.,),familywise_alpha=.45)
        row=report['candidate_diagnostics'][0];self.assertTrue(math.isfinite(row['standard_error_r']));self.assertIsNotNone(row['selection_score']);self.assertFalse(report['selection_fallback_used'])
    def test_tiny_positive_alpha_has_finite_quantile(self):
        report=simulated_selection({70.:[1.,1.],80.:[2.,2.]},familywise_alpha=1e-30)
        self.assertTrue(math.isfinite(report['selection_z_score']));self.assertGreater(report['selection_z_score'],10.);self.assertEqual(report['selected_min_confidence'],80.)
    def test_unrepresentable_tail_probability_fails_explicitly(self):
        with self.assertRaisesRegex(ValueError,'tail|precision|represent'):run(familywise_alpha=5e-324,declared_trials=10)
    def test_huge_trials_fails_as_value_error_not_overflow(self):
        with self.assertRaises(ValueError):run(declared_trials=10**1000)
    def test_tiny_validation_fraction_still_has_an_entry_bar(self):
        report=run(selection_validation_fraction=1e-30)[0]
        self.assertEqual(report['selection_validation_start'],str(frame().index[6]))
    def test_nonzero_mean_cannot_silently_underflow_to_zero(self):
        with self.assertRaisesRegex(ValueError,'expectancy.*precision'):
            simulated_selection({70.:[0.,5e-324]},confidence_candidates=(70.,))
    def test_nonzero_sem_cannot_silently_underflow_to_zero(self):
        with self.assertRaisesRegex(ValueError,'standard error.*precision'):
            simulated_selection({70.:[0.,5e-324,5e-324]},confidence_candidates=(70.,))
    def test_ordinary_selection_control(self):
        report=simulated_selection({70.:[.1,.2,.3],80.:[.6,.7,.8]});self.assertEqual(report['selected_min_confidence'],80.);self.assertFalse(report['selection_fallback_used'])
    def test_stable_tie_order_control(self):
        report=simulated_selection({70.:[1.,1.],80.:[1.,1.]});self.assertEqual(report['selected_min_confidence'],70.)
    def test_singleton_uncertainty_remains_unknown_control(self):
        report=simulated_selection({70.:[1.],80.:[2.]},min_selection_trades=1);self.assertTrue(report['selection_fallback_used']);self.assertIsNone(report['candidate_diagnostics'][0]['standard_error_r'])
    def test_true_nonrepresentable_lower_bound_remains_unavailable_control(self):
        report=simulated_selection({70.:[-1.7e308,1.7e308]},confidence_candidates=(70.,))
        self.assertIsNone(report['candidate_diagnostics'][0]['selection_score']);self.assertTrue(report['selection_fallback_used'])
    def test_sparse_fallback_prefers_support_before_expectancy_control(self):
        report=simulated_selection({70.:[1.],80.:[.1,.1]},min_selection_trades=20);self.assertEqual(report['selected_min_confidence'],80.)

class WalkInputOwnership(unittest.TestCase):
    def test_source_callback_mutation_cannot_change_later_fold_data(self):
        f=frame(16);seen=[]
        def signal(h):
            seen.append(float(h.Close.iloc[-1]));f.loc[:,['Open','High','Low','Close']]=110.;return []
        reports=run(f,signal);self.assertEqual(len(reports),2);self.assertTrue(seen);self.assertEqual(set(seen),{100.});self.assertEqual(f.Close.iloc[0],110.)
    def test_entire_source_is_validated_before_any_callback(self):
        f=frame().astype(object);f.iloc[-1,f.columns.get_loc('Open')]=True;calls=[]
        with self.assertRaises(ValueError):run(f,lambda h:calls.append(1) or [])
        self.assertEqual(calls,[])
    def test_no_fold_does_not_bypass_source_validation(self):
        f=frame(2);f.index=f.index.tz_localize(None)
        with self.assertRaises(ValueError):run(f)
    def test_no_fold_does_not_bypass_base_config_validation(self):
        with self.assertRaises(ValueError):run(frame(2),base=cfg(spread=float('nan')))
    def test_ohlc_text_normalized_without_caller_mutation_control(self):
        f=frame().astype(str);seen=[]
        run(f,lambda h:seen.append(type(h.Close.iloc[-1])) or []);self.assertTrue(seen);self.assertTrue(all(issubclass(x,float) for x in seen));self.assertIs(type(f.Close.iloc[0]),str)
    def test_closed_history_only_control(self):
        seen=[];run(signal=lambda h:seen.append(h.index[-1]) or []);self.assertTrue(seen);self.assertLessEqual(max(seen),frame().index[-2])
    def test_empty_valid_input_returns_no_folds_control(self):self.assertEqual(run(frame(0)),[])

class FoldControls(unittest.TestCase):
    def test_fold_count_inputs_reject_numpy_booleans(self):
        for name in ['length','train_bars','test_bars','step_bars']:
            kw=dict(length=20,train_bars=8,test_bars=4,step_bars=4);kw[name]=np.bool_(True)
            with self.subTest(name=name),self.assertRaises(ValueError):list(chronological_folds(**kw))
    def test_fold_count_inputs_require_genuine_integers(self):
        for name in ['length','train_bars','test_bars','step_bars']:
            kw=dict(length=20,train_bars=8,test_bars=4,step_bars=4);kw[name]=float(kw[name])
            with self.subTest(name=name),self.assertRaises(ValueError):list(chronological_folds(**kw))
    def test_genuine_numpy_integer_folds_control(self):self.assertEqual(list(chronological_folds(np.int64(16),np.int64(8),np.int64(4))),[(0,8,12),(4,12,16)])
    def test_custom_step_control(self):self.assertEqual(list(chronological_folds(16,8,4,2)),[(0,8,12),(2,10,14),(4,12,16)])
    def test_nonpositive_fold_sizes_rejected_control(self):
        for name in ['train_bars','test_bars','step_bars']:
            kw=dict(length=20,train_bars=8,test_bars=4,step_bars=4);kw[name]=0
            with self.subTest(name=name),self.assertRaises(ValueError):list(chronological_folds(**kw))
    def test_confidence_candidates_reject_boolean_complex_array(self):
        for value in [True,np.bool_(True),np.complex128(70.),np.array(70.)]:
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):run(confidence_candidates=(value,80.))
    def test_bare_string_candidates_rejected(self):
        with self.assertRaises(ValueError):run(confidence_candidates='70')
    def test_zero_dimensional_candidates_fail_as_value_error(self):
        with self.assertRaises(ValueError):run(confidence_candidates=np.array(70.))
    def test_invalid_control_scalars_rejected(self):
        for name in ['familywise_alpha','selection_validation_fraction','min_calibrated_probability']:
            for value in [np.complex128(.1),np.array(.1),True,np.bool_(True)]:
                with self.subTest(name=name,value=repr(value)),self.assertRaises(ValueError):run(**{name:value})
    def test_minimum_and_trial_counts_reject_integral_floats_booleans(self):
        for name in ['min_selection_trades','declared_trials']:
            for value in [2.,np.bool_(True),np.array(2),float('inf')]:
                with self.subTest(name=name,value=repr(value)),self.assertRaises(ValueError):run(**{name:value})
    def test_train_and_test_counts_reject_integral_floats(self):
        for name,value in [('train_bars',8.),('test_bars',4.)]:
            with self.subTest(name=name),self.assertRaises(ValueError):run(**{name:value})
    def test_numeric_control_adapters_normalized(self):
        report=run(familywise_alpha='0.1',selection_validation_fraction=Decimal('.3'),min_calibrated_probability='0')[0]
        self.assertIs(type(report['familywise_alpha']),float);self.assertIs(type(report['selection_validation_fraction']),float);json.dumps(report,allow_nan=False)
    def test_duplicate_and_empty_candidates_rejected_control(self):
        for values in [(),(70.,70.),(float('nan'),80.)]:
            with self.subTest(values=values),self.assertRaises(ValueError):run(confidence_candidates=values)
    def test_numeric_candidate_generator_control(self):self.assertEqual(run(confidence_candidates=(str(x) for x in [70,80]))[0]['declared_trials'],2)
    def test_trial_floor_preserved_control(self):
        with self.assertRaises(ValueError):run(declared_trials=1)
    def test_discrete_numpy_controls_normalized_control(self):
        report=run(train_bars=np.int64(8),test_bars=np.int64(4),min_selection_trades=np.int64(2),declared_trials=np.int64(2))[0]
        self.assertIs(type(report['declared_trials']),int);self.assertIs(type(report['minimum_selection_trades']),int)


class FoldTimingAndCensorControls(unittest.TestCase):
    def candidate(self):return SimpleNamespace(signal='BUY',confidence=80.,entry=100.,stop_loss=99.,take_profit=102.,name='timing',timeframe='M1')
    def test_final_training_close_can_enter_first_test_bar_control(self):
        from event_backtester import EventBacktester as Original
        captures=[]
        class Engine(Original):
            def run(self,f,signal,**kw):
                result=super().run(f,signal,**kw)
                if self.calibrator is not None:captures.extend(result)
                return result
        with patch('walk_forward.EventBacktester',Engine):run(signal=lambda h:[self.candidate()] if len(h)==8 else [],base=cfg(min_calibration_samples=0),confidence_candidates=(70.,))
        self.assertEqual(len(captures),1);self.assertEqual(captures[0].signal_time,frame().index[7]);self.assertEqual(captures[0].entry_time,frame().index[8])
    def test_future_tail_is_outcome_only_never_a_decision_control(self):
        from event_backtester import EventBacktester as Original
        captures=[]
        class Engine(Original):
            def run(self,f,signal,**kw):
                seen=[]
                result=super().run(f,lambda h:seen.append(h.index[-1]) or signal(h),**kw)
                if self.calibrator is not None:captures.append((f.index[-1],seen,kw))
                return result
        with patch('walk_forward.EventBacktester',Engine):run(frame(15),base=cfg(max_hold_bars=4))
        last,seen,bounds=captures[0];self.assertEqual(last,frame(15).index[14]);self.assertEqual(max(seen),frame(15).index[10]);self.assertEqual(bounds['signal_start'],7);self.assertEqual(bounds['signal_end'],10)
    def test_incomplete_test_horizon_is_censored_not_a_loss_control(self):
        report=run(signal=lambda h:[self.candidate()] if len(h)==11 else [],base=cfg(max_hold_bars=4,min_calibration_samples=0),confidence_candidates=(70.,))[0]
        self.assertEqual(report['test']['all_records'],1);self.assertEqual(report['test']['censored'],1);self.assertEqual(report['test']['losses'],0);self.assertEqual(report['test']['trades'],0);self.assertEqual(report['test_calibration']['samples'],0)
    def test_complete_outcome_tail_resolves_without_future_decision_control(self):
        f=frame(15);f.iloc[14]=103.;seen=[]
        def signal(h):seen.append(h.index[-1]);return [self.candidate()] if len(h)==11 else []
        report=run(f,signal,base=cfg(max_hold_bars=4,min_calibration_samples=0),confidence_candidates=(70.,))[0]
        self.assertEqual(report['test']['wins'],1);self.assertEqual(report['test']['censored'],0);self.assertEqual(report['test_calibration']['samples'],1);self.assertLessEqual(max(seen),f.index[10])
    def test_censored_training_rows_do_not_supply_calibration_control(self):
        report=run(signal=lambda h:[self.candidate()] if len(h)==7 else [],base=cfg(max_hold_bars=4,min_calibration_samples=0),confidence_candidates=(70.,))[0]
        self.assertEqual(report['train']['censored'],1);self.assertEqual(report['train']['trades'],0);self.assertEqual(report['calibration_global_samples'],0)

if __name__=='__main__':unittest.main()

