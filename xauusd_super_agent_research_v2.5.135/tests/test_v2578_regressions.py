"""Synthetic two-point simulation precision and retained-evidence checks."""
import ast,copy,json,math,tempfile,threading,unittest
from fractions import Fraction
from pathlib import Path
from unittest.mock import patch
import numpy as np
from flask import Flask,jsonify
import backtest
from build_info import provenance
from simulation_contract import simulate,percentile,validate_declared
from backtest_artifact import _monte_carlo,validate_backtest_results,load_backtest_results
TINY=math.ulp(0.)

def run(**kw):
    args=dict(win_rate=50.,avg_win_r=1.,avg_loss_r=-1.,n_trades=3,n_simulations=3,initial_balance=100.,risk_pct=1.,seed=42)
    args.update(kw);return simulate(**args)

def exact_step(balance,risk,outcome):
    return float(Fraction.from_float(balance)*(1+Fraction.from_float(risk)*Fraction.from_float(outcome)/100))

def terminal_packet(**kw):
    args=dict(win_rate=100.,avg_win_r=1.,avg_loss_r=-1.,n_trades=2,n_simulations=2,initial_balance=100.,risk_pct=100.)
    args.update(kw);return run(**args)

def bad_summary(packet):
    result=copy.deepcopy(packet);result.update({k:1. for k in ('p5','p25','p50','p75','p95')});return result

def report_packet():
    trades=[backtest.BacktestTrade(i,'fixture','CHART','BUY','M5',100.,99.,102.,2.,80.,i,'2026-01-01T00:00:00Z',outcome=outcome,pnl_r=value)
            for i,outcome,value in [(1,'win',2.),(2,'loss',-1.)]]
    result=backtest.analyze_results(trades)
    result['provenance']=provenance({'symbol':'XAUUSD','timeframes':['M5'],'bars_per_timeframe':180})
    result['monte_carlo']=run(win_rate=50.,avg_win_r=2.,avg_loss_r=-1.,n_trades=2,n_simulations=2)
    return result

class SimulationArithmetic(unittest.TestCase):
    def test_tiny_amount_times_large_return_is_recoverable(self):
        result=run(win_rate=100.,avg_win_r=1e308,initial_balance=1e-308,risk_pct=1e-300,n_trades=1)
        expected=exact_step(1e-308,1e-300,1e308)
        self.assertGreater(expected,1e-308);self.assertEqual(result['p50'],expected)
        self.assertTrue(all(curve[-1]==expected for curve in result['sample_curves']))

    def test_risk_fraction_underflow_must_not_erase_visible_change(self):
        risk=40*TINY;result=run(win_rate=100.,avg_win_r=1e308,initial_balance=1.,risk_pct=risk,n_trades=1)
        expected=exact_step(1.,risk,1e308)
        self.assertGreater(expected,1.);self.assertEqual(result['p50'],expected)

    def test_overflowing_negative_change_can_have_finite_debt_balance(self):
        result=run(win_rate=0.,avg_loss_r=-2.,initial_balance=1e308,risk_pct=100.,n_trades=4)
        self.assertEqual(result['p50'],-1e308)
        self.assertTrue(all(curve[1:]==[-1e308]*4 for curve in result['sample_curves']))

    def test_single_step_rounds_only_final_balance(self):
        for balance,risk,outcome in [(100.,1.,.1234567),(1e-308,1e-300,1e308),(1.,40*TINY,1e308),(1e308,100.,-2.)]:
            settings=dict(win_rate=100. if outcome>=0 else 0.,avg_win_r=max(0.,outcome),avg_loss_r=min(0.,outcome),initial_balance=balance,risk_pct=risk,n_trades=1,n_simulations=1)
            with self.subTest(settings=settings):self.assertEqual(run(**settings)['sample_curves'][0][-1],exact_step(balance,risk,outcome))

    def test_seeded_paths_match_independent_fraction_reference(self):
        for seed in range(15):
            settings=dict(win_rate=55.,avg_win_r=.1234567,avg_loss_r=-.7654321,n_trades=12,n_simulations=3,initial_balance=123.4567,risk_pct=7.3,seed=seed)
            result=run(**settings);rng=np.random.default_rng(seed);expected=[]
            for _ in range(3):
                balance=settings['initial_balance'];curve=[balance]
                for _ in range(12):
                    if balance<=0:break
                    outcome=settings['avg_win_r'] if rng.random()<.55 else settings['avg_loss_r']
                    balance=exact_step(balance,7.3,outcome);curve.append(balance)
                curve.extend([balance]*(13-len(curve)));expected.append(curve)
            with self.subTest(seed=seed):self.assertEqual(result['sample_curves'],expected)

    def test_genuinely_unrepresentable_final_balance_still_refused(self):
        with self.assertRaises(ValueError):run(win_rate=100.,avg_win_r=2.,initial_balance=1e308,risk_pct=100.,n_trades=1)

    def test_zero_balance_absorption_unchanged(self):
        result=run(win_rate=0.,avg_loss_r=-1.,risk_pct=100.,n_trades=5)
        self.assertTrue(all(curve[1:]==[0.]*5 for curve in result['sample_curves']))

    def test_unreachable_overflow_branch_not_evaluated(self):
        self.assertEqual(run(win_rate=0.,avg_win_r=1e308,avg_loss_r=0.,initial_balance=1e308,n_trades=1)['p50'],1e308)

    def test_true_half_boundary_stays_strict(self):
        self.assertEqual(run(win_rate=0.,avg_loss_r=-.5,risk_pct=100.,n_trades=1)['prob_ruin'],0.)

    def test_fixed_seed_and_json_finiteness(self):
        self.assertEqual(run(),run());json.dumps(run(),allow_nan=False)

class PercentileArithmetic(unittest.TestCase):
    def test_identical_positive_subnormals_stay_positive(self):
        for p in (5,25,50,75,95):
            with self.subTest(p=p):self.assertEqual(percentile([TINY,TINY],p),TINY)

    def test_identical_negative_subnormals_preserve_sign(self):
        self.assertEqual(percentile([-TINY,-TINY],50),-TINY)

    def test_constant_huge_population_keeps_exact_constant(self):
        for count in (2,3,7,11):
            for p in (5,25,50,75,95):
                with self.subTest(count=count,p=p):self.assertEqual(percentile([1e308]*count,p),1e308)

        # A deterministic ordinary positive population previously generated
        # unequal/unordered percentiles and was refused by its own reader.
        result=run(win_rate=100.,avg_win_r=.1234567,avg_loss_r=-.7654321,
                   n_trades=55,n_simulations=2,risk_pct=7.3)
        _monte_carlo(result)
        self.assertEqual(len({result[key] for key in ('p5','p25','p50','p75','p95')}),1)

    def test_exact_rank_interpolation_avoids_rounded_weight(self):
        values=[float(i) for i in range(12)]
        for p in (5,25,75,95):
            with self.subTest(p=p):self.assertEqual(percentile(values,p),float(Fraction(11*p,100)))

    def test_opposite_extrema_median_does_not_overflow(self):
        self.assertEqual(percentile([-1e308,1e308],50),0.)

    def test_endpoints_and_singleton_preserved(self):
        self.assertEqual(percentile([1.,2.],0),1.);self.assertEqual(percentile([1.,2.],100),2.)
        self.assertEqual(percentile([TINY],50),TINY)

    def test_empty_population_fails_explicitly(self):
        with self.assertRaises(ValueError):percentile([],50)

    def test_invalid_percentile_domain_fails_explicitly(self):
        for p in (True,np.bool_(True),math.inf,math.nan,-1,101,'50'):
            with self.subTest(p=repr(p)),self.assertRaises(ValueError):percentile([1.,2.],p)

    def test_subnormal_constant_simulation_matches_retained_curves(self):
        result=run(win_rate=100.,avg_win_r=0.,initial_balance=TINY,n_trades=1,n_simulations=2)
        self.assertTrue(all(result[k]==TINY for k in ('p5','p25','p50','p75','p95')))

class RetainedPopulationChecks(unittest.TestCase):
    def test_all_observed_terminal_quantiles_must_match(self):
        with self.assertRaises(ValueError):_monte_carlo(bad_summary(terminal_packet()))

    def test_all_observed_profit_probability_must_match(self):
        value=terminal_packet();value['prob_profit']=0.
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_all_observed_terminal_risk_probability_must_match(self):
        value=terminal_packet();value['prob_ruin']=100.
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_zero_median_not_accepted_for_positive_subnormals(self):
        value=terminal_packet(initial_balance=TINY,avg_win_r=0.,risk_pct=1.);value.update({k:0. for k in ('p5','p25','p50','p75','p95')})
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_absorbed_population_terminal_known_past_display_horizon(self):
        value=terminal_packet(win_rate=0.,avg_loss_r=-2.,n_trades=70);value.update({k:-50. for k in ('p5','p25','p50','p75','p95')})
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_zero_absorbed_population_terminal_known_past_display_horizon(self):
        value=terminal_packet(win_rate=0.,avg_loss_r=-1.,n_trades=70);value.update({k:1. for k in ('p5','p25','p50','p75','p95')})
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_valid_complete_population_and_direct_reader(self):
        value=terminal_packet();_monte_carlo(value);self.assertIsNone(validate_declared(value))

    def test_full_ten_simulation_population_verified(self):
        value=terminal_packet(n_simulations=10);value['prob_profit']=0.
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_more_than_ten_simulations_not_falsely_complete(self):
        value=terminal_packet(n_simulations=11);value=bad_summary(value)
        _monte_carlo(value)

    def test_positive_prefix_not_mistaken_for_terminal_population(self):
        value=terminal_packet(n_trades=70);value=bad_summary(value)
        _monte_carlo(value)

    def test_legacy_packet_retains_separate_compatibility(self):
        value=dict(n_simulations=500,n_trades=100,initial_balance=10000.,risk_pct=1.,p5=1.,p25=2.,p50=3.,p75=4.,p95=5.,prob_profit=50.,prob_ruin=20.,sample_curves=[[10000.,1.]])
        _monte_carlo(value)

    def test_old_recoverably_flat_path_now_rejected(self):
        value=terminal_packet(win_rate=100.,avg_win_r=1e308,initial_balance=1e-308,risk_pct=1e-300,n_trades=1)
        value['sample_curves']=[[1e-308,1e-308] for _ in value['sample_curves']]
        with self.assertRaises(ValueError):_monte_carlo(value)

    def test_reader_and_producer_share_recoverable_debt_transition(self):
        _monte_carlo(terminal_packet(win_rate=0.,avg_loss_r=-2.,initial_balance=1e308,n_trades=2))

    def test_accepted_caller_not_mutated(self):
        value=terminal_packet();before=copy.deepcopy(value);_monte_carlo(value);self.assertEqual(value,before)

    def test_rejected_caller_not_mutated(self):
        value=bad_summary(terminal_packet());before=copy.deepcopy(value)
        with self.assertRaises(ValueError):_monte_carlo(value)
        self.assertEqual(value,before)

class ReportConsumerChecks(unittest.TestCase):
    def test_completed_report_rejects_simulation_summary_contradiction(self):
        value=report_packet();value['monte_carlo']=bad_summary(value['monte_carlo'])
        with self.assertRaises(ValueError):validate_backtest_results(value)

    def test_saved_reader_rejects_without_rewriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'result.json';value=report_packet();value['monte_carlo']=bad_summary(value['monte_carlo']);path.write_text(json.dumps(value));before=path.read_bytes()
            with self.assertRaises(ValueError):load_backtest_results(path)
            self.assertEqual(path.read_bytes(),before)

    def test_valid_completed_report_still_supported(self):
        value=report_packet();self.assertEqual(validate_backtest_results(value),value)

class EndpointChecks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'result.json'
        self.app=Flask('simulation-evidence-checks');self.scope=dict(jsonify=jsonify,bt_lock=threading.Lock(),bt_state={'results':None},RESULTS_FILE=self.path,
            validate_backtest_results=validate_backtest_results,load_backtest_results=load_backtest_results)
        source=Path(backtest.__file__).with_name('server.py').read_text();node=next(x for x in ast.parse(source).body if isinstance(x,ast.FunctionDef) and x.name=='api_bt_results');node.decorator_list=[]
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'simulation-http-probe','exec'),self.scope)
        self.app.add_url_rule('/result',view_func=self.scope['api_bt_results']);self.client=self.app.test_client()

    def test_bad_memory_summary_not_hidden_by_valid_saved_file(self):
        self.path.write_text(json.dumps(report_packet()));bad=report_packet();bad['monte_carlo']=bad_summary(bad['monte_carlo']);self.scope['bt_state']['results']=bad
        response=self.client.get('/result');self.assertEqual(response.status_code,422);self.assertFalse(response.get_json()['ready'])

    def test_bad_saved_summary_http422_without_rewriting(self):
        bad=report_packet();bad['monte_carlo']=bad_summary(bad['monte_carlo']);self.path.write_text(json.dumps(bad));before=self.path.read_bytes()
        response=self.client.get('/result');self.assertEqual(response.status_code,422);self.assertFalse(response.get_json()['ready']);self.assertEqual(self.path.read_bytes(),before)

    def test_valid_simulation_artifact_still_ready(self):
        self.path.write_text(json.dumps(report_packet()));response=self.client.get('/result');self.assertEqual(response.status_code,200);self.assertTrue(response.get_json()['ready'])

class DashboardMedianChecks(unittest.TestCase):
    def check_pairs(self,pairs):
        import subprocess
        text=Path(backtest.__file__).with_name('backtest.html').read_text()
        code=text[text.index('function chartAvailable'):text.index('async function loadResults')]+text[text.index('function renderMC'):text.index('function renderStratTable')]
        setup="let cfg;let mcChart=null;const note={innerHTML:'',textContent:''};const document={getElementById:id=>id==='mc-note'?note:{getContext:()=>({})}};function Chart(ctx,c){cfg=c;this.destroy=()=>{};}"
        examples=[[a,b,float((Fraction.from_float(a)+Fraction.from_float(b))/2)] for a,b in pairs]
        execute="const pairs="+json.dumps(examples,allow_nan=False)+";for(const [a,b,expected] of pairs){renderMC({sample_curves:[[a],[b]],n_simulations:2,n_trades:0});const actual=cfg.data.datasets.at(-1).data[0];if(actual!==expected)throw Error(JSON.stringify({a,b,actual,expected}));}"
        result=subprocess.run(['node','-e',setup+code+execute],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_positive_subnormal_sample_median_not_zero(self):
        self.check_pairs([(TINY,TINY),(TINY,2*TINY),(3*TINY,4*TINY)])

    def test_negative_subnormal_sample_median_keeps_sign(self):
        self.check_pairs([(-TINY,-TINY),(-TINY,-2*TINY),(-3*TINY,-4*TINY)])

    def test_extreme_and_seeded_midpoints_match_fraction_oracle(self):
        import random,sys
        pairs=[(sys.float_info.max,sys.float_info.max),(1e308,-1e308),(TINY,2*TINY),
               (100.,math.nextafter(100.,math.inf)),(0.,TINY),(sys.float_info.max,TINY)]
        rng=random.Random(2578)
        pairs += [(math.ldexp(rng.uniform(-1.,1.),rng.randrange(-1073,1025)),
                   math.ldexp(rng.uniform(-1.,1.),rng.randrange(-1073,1025))) for _ in range(100)]
        self.check_pairs(pairs)

if __name__=='__main__':unittest.main()
