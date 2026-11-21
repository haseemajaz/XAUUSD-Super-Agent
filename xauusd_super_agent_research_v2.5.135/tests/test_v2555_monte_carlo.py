"""Synthetic Monte Carlo accounting, bounded workload and display regression."""
import json
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
import backtest
from backtest_artifact import _monte_carlo, validate_backtest_results
ROOT=Path(backtest.__file__).parent

def run(**kw):
    args=dict(win_rate=50.,avg_win_r=1.,avg_loss_r=-1.,n_trades=3,n_simulations=3,initial_balance=100.,risk_pct=1.,seed=42)
    args.update(kw);return backtest.monte_carlo(**args)

class SimulationTests(unittest.TestCase):
    def refuses(self,**kw):
        with self.assertRaises(ValueError):run(**kw)
    def test_boolean_probability_refused(self):self.refuses(win_rate=True)
    def test_boolean_win_r_refused(self):self.refuses(avg_win_r=True)
    def test_boolean_loss_r_refused(self):self.refuses(avg_loss_r=False)
    def test_boolean_balance_refused(self):self.refuses(initial_balance=True)
    def test_boolean_risk_refused(self):self.refuses(risk_pct=True)
    def test_text_balance_refused(self):self.refuses(initial_balance='100')
    def test_text_probability_refused_consistently(self):self.refuses(win_rate='50')
    def test_boolean_seed_refused(self):self.refuses(seed=True)
    def test_numpy_boolean_seed_refused(self):self.refuses(seed=np.bool_(True))
    def test_negative_seed_refused_consistently(self):self.refuses(seed=-1)
    def test_fractional_seed_refused_consistently(self):self.refuses(seed=1.5)
    def test_oversized_workload_refused_before_rng(self):
        with patch.object(backtest.np.random,'default_rng',side_effect=AssertionError('allocated too soon')):
            self.refuses(n_trades=100000,n_simulations=100000)
    def test_tiny_actual_profit_not_lost_to_display_rounding(self):
        out=run(win_rate=100.,avg_win_r=.000001,initial_balance=1.,n_trades=1,risk_pct=1.)
        self.assertEqual(out['prob_profit'],100.);self.assertGreater(out['p50'],1.)
    def test_actual_terminal_half_loss_not_rounded_out(self):
        out=run(win_rate=0.,avg_loss_r=-.5000001,initial_balance=1.,risk_pct=100.,n_trades=1)
        self.assertEqual(out['prob_ruin'],100.);self.assertLess(out['p50'],.5)
    def test_terminal_half_comparison_does_not_underflow(self):
        out=run(win_rate=0.,avg_loss_r=-1.,initial_balance=5e-324,risk_pct=100.,n_trades=1)
        self.assertEqual(out['prob_ruin'],100.)
    def test_half_boundary_retains_strict_below_semantics(self):
        self.assertEqual(run(win_rate=0.,avg_loss_r=-.5,risk_pct=100.,n_trades=1)['prob_ruin'],0.)
    def test_samples_are_not_duplicated_for_small_sim_count(self):
        self.assertEqual(len(run(n_simulations=3)['sample_curves']),3)
    def test_absorbed_debt_curves_have_aligned_horizon(self):
        out=run(win_rate=0.,avg_loss_r=-2.,risk_pct=100.,n_trades=10)
        self.assertTrue(all(len(c)==11 for c in out['sample_curves']));self.assertTrue(all(c[1:]==[-100.]*10 for c in out['sample_curves']))
    def test_sampling_metadata_discloses_first50(self):
        out=run(n_trades=70);self.assertEqual(out['sample_trade_indices'],list(range(51)));self.assertEqual(out['display_horizon_trades'],50)
    def test_zero_probability_is_explicit_used_parameter(self):self.assertEqual(run(win_rate=0.)['win_rate_used'],0.)
    def test_numpy_parameters_are_native_json_serializable(self):
        out=run(n_trades=np.int64(3),n_simulations=np.int64(3),seed=np.int64(42),initial_balance=np.float32(100.));json.dumps(out,allow_nan=False)
    def test_nonfinite_simulated_path_refused(self):self.refuses(win_rate=100.,avg_win_r=1e308,initial_balance=1e308,risk_pct=100.)
    def test_finite_fractional_risk_not_overflowed_by_multiply_first(self):
        out=run(win_rate=100.,avg_win_r=0.,initial_balance=1e308,risk_pct=100.,n_trades=1)
        self.assertEqual(out['p50'],1e308);json.dumps(out,allow_nan=False)
    def test_percentiles_avoid_difference_overflow(self):
        class Fake:
            def __init__(self):self.i=0
            def random(self):self.i+=1;return 0. if self.i%2 else 1.
        with patch.object(backtest.np.random,'default_rng',return_value=Fake()):
            out=run(avg_win_r=1e308,avg_loss_r=-1e308,initial_balance=1.,risk_pct=100.,n_trades=1,n_simulations=2)
        self.assertEqual(out['p50'],0.);json.dumps(out,allow_nan=False)
    def test_fixed_seed_reproducible(self):self.assertEqual(run(),run())
    def test_none_seed_permitted_and_declared(self):self.assertIsNone(run(seed=None)['seed'])
    def test_percentile_not_sample_median_metadata(self):
        out=run();self.assertEqual(out['model'],'two_point_iid_fixed_fraction');self.assertEqual(out['simulation_schema_version'],1)
    def test_unrounded_sample_matches_one_simulation_terminal(self):
        out=run(win_rate=100.,avg_win_r=.1234567,n_simulations=1);self.assertEqual(out['sample_curves'][0][-1],out['p50'])

class ReaderTests(unittest.TestCase):
    def reject(self,mutate):
        out=run();mutate(out)
        with self.assertRaises(ValueError):_monte_carlo(out)
    def test_valid_new_packet(self):_monte_carlo(run())
    def test_unknown_schema_refused(self):self.reject(lambda d:d.update(simulation_schema_version=999))
    def test_boolean_schema_refused(self):self.reject(lambda d:d.update(simulation_schema_version=True))
    def test_new_packet_misaligned_curves_refused(self):self.reject(lambda d:d['sample_curves'][0].pop())
    def test_inconsistent_initial_mark_refused(self):self.reject(lambda d:d['sample_curves'][0].__setitem__(0,1.))
    def test_inconsistent_indices_refused(self):self.reject(lambda d:d.update(sample_trade_indices=[0,2,3,4]))
    def test_inconsistent_used_probability_refused(self):self.reject(lambda d:d.update(win_rate_used=101.))
    def test_inconsistent_sample_count_refused(self):self.reject(lambda d:d['sample_curves'].append(d['sample_curves'][0]))
    def test_arbitrary_sample_step_refused(self):self.reject(lambda d:d['sample_curves'][0].__setitem__(1,999.))
    def test_zero_probability_disallows_sampled_win(self):
        out=run(win_rate=0.);out['sample_curves'][0][1]=101.
        with self.assertRaises(ValueError):_monte_carlo(out)
    def test_absorbed_balance_cannot_change(self):
        out=run(win_rate=0.,avg_loss_r=-2.,risk_pct=100.)
        out['sample_curves'][0][2]=1.
        with self.assertRaises(ValueError):_monte_carlo(out)
    def test_simulation_inputs_must_match_report_statistics(self):
        trades=[backtest.BacktestTrade(i,'fixture','CHART','BUY','M5',100.,99.,101.,1.,80.,i,'2026-01-01T00:00:00Z',outcome=o,pnl_r=v) for i,o,v in [(1,'win',1.),(2,'loss',-1.)]]
        packet=backtest.analyze_results(trades);packet['monte_carlo']=run(win_rate=60.)
        with self.assertRaises(ValueError):validate_backtest_results(packet,require_provenance=False)
    def test_legacy_shape_remains_readable(self):
        _monte_carlo(dict(n_simulations=500,n_trades=100,initial_balance=10000.,risk_pct=1.,p5=1.,p25=2.,p50=3.,p75=4.,p95=5.,prob_profit=50.,prob_ruin=20.,sample_curves=[[10000.,1.]]))

class DashboardTests(unittest.TestCase):
    def js(self,mc,assertions):
        text=(ROOT/'static/backtest_page.js').read_text();code=text[text.index('function chartAvailable'):text.index('async function loadResults')]+text[text.index('function renderMC'):text.index('function renderStratTable')]
        setup="let cfg;let mcChart=null;const note={innerHTML:'',textContent:''};const document={getElementById:id=>id==='mc-note'?note:{getContext:()=>({})}};function Chart(ctx,c){cfg=c;this.destroy=()=>{};}"
        result=subprocess.run(['node','-e',setup+code+'renderMC('+json.dumps(mc)+');'+assertions],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
    def mc(self):return dict(n_simulations=3,n_trades=2,initial_balance=1.,p5=1.,p50=1.,p95=100.,prob_profit=50.,prob_ruin=10.,win_rate_used=0.,sample_curves=[[1.,1.,1.],[1.,1.,1.],[1.,100.,100.]])
    def test_median_is_not_mean(self):self.js(self.mc(),"if(cfg.data.datasets.at(-1).data[1]!==1)throw Error('mean labelled median');")
    def test_zero_win_rate_not_question_mark(self):self.js(self.mc(),"if(!note.innerHTML.includes('0%'))throw Error('zero unknown');")
    def test_missing_curve_points_not_fabricated_zero(self):
        mc=self.mc();mc['sample_curves']=[[1.,3.],[1.],[1.,9.]];self.js(mc,"if(cfg.data.datasets.at(-1).data[1]!==6)throw Error('fabricated zero');")
    def test_terminal_risk_not_path_ruin_label(self):self.js(self.mc(),"if(!note.innerHTML.includes('Final balance below 50%'))throw Error('risk semantics');")
    def test_sample_median_not_population_claim(self):self.js(self.mc(),"if(cfg.data.datasets.at(-1).label!=='Displayed-sample median')throw Error('sample label');")
    def test_units_do_not_assume_account_currency(self):self.js(self.mc(),"if(note.innerHTML.includes('$')||!note.innerHTML.includes('balance units'))throw Error('currency');")
    def test_p95_is_not_best_outcome(self):self.js(self.mc(),"if(note.innerHTML.includes('Best (95th)')||note.innerHTML.includes('Worst (5th)'))throw Error('extremes');")

if __name__=='__main__':unittest.main()
