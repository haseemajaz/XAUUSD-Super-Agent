"""Calibration numeric, uncertainty-contract and ranking regressions."""
import json
import math
import tempfile
import unittest
from decimal import Decimal,localcontext
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from calibration import BinnedCalibrator,HierarchicalBinnedCalibrator,calibration_metrics
from event_backtester import BacktestConfig,EventBacktester

def p(**kw):
    v=dict(signal='BUY',entry=100.,stop_loss=99.,take_profit=102.,confidence=80.,name='candidate',timeframe='M5');v.update(kw);return SimpleNamespace(**v)
def select(model,**kw):return EventBacktester(BacktestConfig(**kw),model)._select([p()])
def custom(prob=.8,lower=.6,upper=.9,total=20,**kw):
    v=dict(probability=prob,lower_bound=lower,upper_bound=upper,total=total);v.update(kw)
    return SimpleNamespace(predict_estimate=lambda c:SimpleNamespace(**v))
def oracle_wilson(wins,total,prior_wins,prior_total,z):
    with localcontext() as c:
        c.prec=2500
        n=Decimal(total)+Decimal.from_float(float(prior_total));success=Decimal(wins)+Decimal.from_float(float(prior_wins));prob=success/n;zz=Decimal.from_float(float(z))**2
        # Algebraically independent centre/width form; no floating n multipliers.
        denom=2*(n+zz);centre=(2*success+zz)/denom
        half=(zz*(4*success*(1-prob)+zz)).sqrt()/denom
        return round(float(centre-half),6),round(float(centre+half),6)

class CalibratorScalars(unittest.TestCase):
    def test_complex_and_array_edges_rejected(self):
        for x in [np.complex128(0),np.array(0.)]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):BinnedCalibrator(edges=(x,101))
    def test_numpy_boolean_edges_rejected(self):
        with self.assertRaises(ValueError):BinnedCalibrator(edges=(np.bool_(False),101))
    def test_bad_prior_scalars_rejected(self):
        for key in ['prior_wins','prior_total']:
            for x in [np.bool_(True),np.complex128(1),np.array(1.)]:
                with self.subTest(key=key,x=repr(x)),self.assertRaises(ValueError):BinnedCalibrator(**{key:x})
    def test_numeric_configuration_adapters_control(self):
        model=BinnedCalibrator(edges=('0','101'),prior_wins=Decimal('1'),prior_total='2').fit([]);self.assertEqual(model.predict('80'),.5)
    def test_invalid_fit_scalar_rejected(self):
        for x in [np.bool_(True),np.complex128(80),np.array(80.)]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):BinnedCalibrator().fit([dict(confidence=x,won=True)])
    def test_invalid_prediction_scalar_rejected(self):
        model=BinnedCalibrator().fit([])
        for x in [np.bool_(True),np.complex128(80),np.array(80.)]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):model.predict(x)
    def test_invalid_z_scalars_rejected(self):
        for x in [np.bool_(True),np.complex128(1),np.array(1.)]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):BinnedCalibrator().fit([]).predict_estimate(80,z=x)
    def test_min_samples_requires_integral_nonbool(self):
        for x in [np.bool_(True),1.,np.array(1),True]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):BinnedCalibrator().fit([]).predict_estimate(80,min_samples=x)
    def test_group_minimum_requires_integral_nonbool(self):
        for x in [np.bool_(True),1.,np.array(1),True]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):HierarchicalBinnedCalibrator(min_group_samples=x)
    def test_numeric_prediction_adapters_control(self):
        estimate=BinnedCalibrator().fit([dict(confidence='80',won=True)]).predict_estimate(Decimal('80'),z='1.644854',min_samples=np.int64(1));self.assertTrue(estimate.adequate_sample)
    def test_metrics_reject_nonreal_probability(self):
        for x in [np.complex128(.8),np.array(.8),np.bool_(True)]:
            with self.subTest(x=repr(x)),self.assertRaises(ValueError):calibration_metrics([dict(probability=x,won=True)])
    def test_metrics_numeric_text_control(self):self.assertEqual(calibration_metrics([dict(probability='.8',won=True)])['brier_score'],.04)
    def test_huge_integer_confidence_raises_value_error(self):
        with self.assertRaises(ValueError):BinnedCalibrator().fit([dict(confidence=10**1000,won=True)])
    def test_failed_fit_preserves_prior_model(self):
        model=BinnedCalibrator().fit([dict(confidence=80,won=True)],fitted_through='before');prior=model.predict_estimate(80)
        with self.assertRaises(ValueError):model.fit([dict(confidence=80,won=False),dict(confidence=np.complex128(80),won=True)],fitted_through='after')
        self.assertEqual(model.predict_estimate(80),prior);self.assertEqual(model.fitted_through,'before')
    def test_generator_fit_and_binary_outcomes_control(self):
        model=BinnedCalibrator().fit(iter([dict(confidence=80,won=True),dict(confidence=80,won=0.)]));self.assertEqual(model.predict(80),.5)

class WilsonAndPersistence(unittest.TestCase):
    def test_extreme_finite_prior_and_z_interval_matches_oracle(self):
        model=BinnedCalibrator(prior_wins=9e307,prior_total=1e308).fit([]);estimate=model.predict_estimate(80,z=1e154)
        self.assertEqual((estimate.lower_bound,estimate.upper_bound),oracle_wilson(0,0,9e307,1e308,1e154));self.assertLessEqual(estimate.lower_bound,estimate.probability);self.assertGreaterEqual(estimate.upper_bound,estimate.probability)
    def test_tiny_prior_and_large_z_no_clamped_nan_artifact(self):
        model=BinnedCalibrator(prior_wins=5e-301,prior_total=1e-300).fit([]);estimate=model.predict_estimate(80,z=1e154)
        self.assertEqual((estimate.lower_bound,estimate.upper_bound),oracle_wilson(0,0,5e-301,1e-300,1e154));json.dumps(estimate.__dict__,allow_nan=False)
    def test_ordinary_wilson_oracle_control(self):
        rows=[dict(confidence=80,won=i<12) for i in range(20)];estimate=BinnedCalibrator().fit(rows).predict_estimate(80)
        self.assertEqual((estimate.lower_bound,estimate.upper_bound),oracle_wilson(12,20,1,2,1.644854))
    def test_extreme_z_domain_remains_rejected(self):
        with self.assertRaises(ValueError):BinnedCalibrator().fit([]).predict_estimate(80,z=1e308)
    def test_mutated_configuration_bad_scalar_rejected_on_predict(self):
        model=BinnedCalibrator().fit([]);model.prior_total=np.complex128(2)
        with self.assertRaises(ValueError):model.predict(80)
    def test_mutated_bin_boolean_edge_rejected(self):
        model=BinnedCalibrator(edges=(0,101)).fit([]);model.bins[0].low=np.bool_(False)
        with self.assertRaises(ValueError):model.predict(80)
    def test_near_tolerance_out_of_range_stored_probability_rejected(self):
        for prior_wins,value in [(0.,-4e-7),(1.,1.0000004)]:
            model=BinnedCalibrator(edges=(0,101),prior_wins=prior_wins,prior_total=1.).fit([])
            model.bins[0].probability=value
            with self.subTest(value=value),self.assertRaises(ValueError):model.predict(80)
    def test_invalid_refit_configuration_does_not_clear_bins(self):
        model=BinnedCalibrator().fit([dict(confidence=80,won=True)]);before=list(model.bins);model.prior_total=-1
        with self.assertRaises(ValueError):model.fit([dict(confidence=80,won=False)],fitted_through='bad')
        self.assertEqual(model.bins,before)
    def test_extreme_model_round_trip_control(self):
        model=BinnedCalibrator(prior_wins=9e307,prior_total=1e308).fit([])
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'cal.json';model.save(path);loaded=BinnedCalibrator.load(path);self.assertEqual(model.predict_estimate(80,z=1e154),loaded.predict_estimate(80,z=1e154))

class ConsumerContracts(unittest.TestCase):
    def test_none_custom_probability_cannot_bypass_threshold(self):
        model=SimpleNamespace(predict=lambda c:None,sample_count=lambda p:20)
        with self.assertRaises(ValueError):select(model,min_calibrated_probability=.5)
    def test_nonreal_custom_probability_rejected(self):
        for value in [np.bool_(True),np.complex128(.9),np.array(.9)]:
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):select(SimpleNamespace(predict=lambda c:value,sample_count=lambda p:20))
    def test_lower_bound_mode_cannot_silently_use_point_predictor(self):
        with self.assertRaises(ValueError):select(SimpleNamespace(predict=lambda c:.9,sample_count=lambda p:20),calibration_probability_mode='lower_bound')
    def test_estimate_none_point_rejected(self):
        with self.assertRaises(ValueError):select(custom(prob=None))
    def test_estimate_none_lower_rejected_in_lower_mode(self):
        with self.assertRaises(ValueError):select(custom(lower=None),calibration_probability_mode='lower_bound')
    def test_lower_above_point_rejected(self):
        with self.assertRaises(ValueError):select(custom(lower=.95))
    def test_upper_below_point_rejected(self):
        with self.assertRaises(ValueError):select(custom(upper=.7))
    def test_invalid_optional_upper_rejected(self):
        for v in [float('nan'),True,np.array(.9),1.1]:
            with self.subTest(value=repr(v)),self.assertRaises(ValueError):select(custom(upper=v))
    def test_invalid_optional_wins_rejected(self):
        for v in [True,-1,21,1.5]:
            with self.subTest(value=v),self.assertRaises(ValueError):select(custom(wins=v))
    def test_valid_estimate_point_and_lower_controls(self):
        self.assertEqual(select(custom())[1],.8);self.assertEqual(select(custom(),calibration_probability_mode='lower_bound')[1],.6)
    def test_minimal_custom_estimate_adapter_control(self):
        model=SimpleNamespace(predict_estimate=lambda c:SimpleNamespace(probability='.8',lower_bound='.6',total=20));self.assertEqual(select(model)[1],.8)
    def test_missing_estimate_falls_back_in_point_mode_control(self):
        model=SimpleNamespace(predict_estimate=lambda c:None,predict=lambda c:'.8',sample_count=lambda p:20);self.assertEqual(select(model)[1],.8)
    def test_uncalibrated_training_control(self):self.assertIsNotNone(select(None)[0])
    def test_sparse_bin_control(self):self.assertIsNone(select(BinnedCalibrator().fit([]))[0])
    def test_hierarchical_fallback_control(self):
        model=HierarchicalBinnedCalibrator(min_group_samples=30).fit([dict(confidence=80,won=i<15,pattern='different',timeframe='M5') for i in range(20)])
        self.assertIsNotNone(select(model)[0]);self.assertEqual(model.model_scope(p()),'GLOBAL')

class RankingArithmetic(unittest.TestCase):
    def test_extreme_cost_cannot_create_nan_first_candidate_winner(self):
        model=SimpleNamespace(predict=lambda c:1.,sample_count=lambda p:20)
        first=p(entry=1e-300,stop_loss=5e-301,take_profit=2e-300,name='tiny')
        second=p(entry=5e307,stop_loss=1e307,take_profit=1.7e308,name='positive EV')
        selected=EventBacktester(BacktestConfig(spread=1e308,slippage=0,selection_metric='calibrated_ev'),model)._select([first,second])[0]
        self.assertEqual(selected.name,'positive EV')
    def test_ordinary_ev_ranking_control(self):
        model=SimpleNamespace(predict=lambda c:.8,sample_count=lambda p:20)
        first=p(take_profit=101.);second=p(take_profit=103.,name='better')
        self.assertEqual(EventBacktester(BacktestConfig(selection_metric='calibrated_ev'),model)._select([first,second])[0].name,'better')
    def test_confidence_tie_order_preserved_control(self):
        model=SimpleNamespace(predict=lambda c:.8,sample_count=lambda p:20)
        self.assertEqual(EventBacktester(BacktestConfig(),model)._select([p(name='first'),p(name='second')])[0].name,'first')


class TickOutcomeRatioPeers(unittest.TestCase):
    def ticks(self,prices):
        import pandas as pd
        return pd.DataFrame({'bid':prices,'ask':prices},index=pd.date_range('2026-01-01',periods=len(prices),freq='s',tz='UTC'))
    def test_completed_nonzero_tick_r_must_not_underflow_to_zero(self):
        from tick_replay import replay_trade
        ticks=self.ticks([1e-308,5e-309])
        with self.assertRaises(ValueError):replay_trade(ticks,side='SELL',entry_not_before=ticks.index[0],stop_loss=1e308,take_profit=5e-309)
    def test_censored_nonzero_excursion_must_not_underflow_to_zero(self):
        from tick_replay import replay_trade
        ticks=self.ticks([1e-308,8e-309])
        with self.assertRaises(ValueError):replay_trade(ticks,side='SELL',entry_not_before=ticks.index[0],stop_loss=1e308,take_profit=5e-309)
    def test_true_zero_tick_return_and_excursions_control(self):
        from tick_replay import replay_trade
        ticks=self.ticks([100.,100.]);out=replay_trade(ticks,side='SELL',entry_not_before=ticks.index[0],stop_loss=101.,take_profit=99.,exit_not_after=ticks.index[-1])
        self.assertEqual((out.pnl_r,out.mae_r,out.mfe_r),(0.,0.,0.))
    def test_representable_tiny_tick_r_control(self):
        from tick_replay import replay_trade
        ticks=self.ticks([1e-300,5e-301]);out=replay_trade(ticks,side='SELL',entry_not_before=ticks.index[0],stop_loss=1.,take_profit=5e-301)
        self.assertGreater(out.pnl_r,0.);self.assertEqual(out.pnl_r,5e-301)

if __name__=='__main__':unittest.main()

