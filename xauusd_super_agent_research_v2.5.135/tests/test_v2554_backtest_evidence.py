"""Finite legacy statistics and untrusted artifact HTTP reads; synthetic only."""
import ast
import copy
import json
import tempfile
import threading
import subprocess
import pandas as pd
from pathlib import Path
from unittest.mock import patch
import unittest
import numpy as np
from flask import Flask, jsonify
import backtest
from backtest import BacktestTrade, analyze_results
from build_info import provenance

ROOT=Path(backtest.__file__).parent

def trade(value=2.,outcome=None,ident=1,**kw):
    item=BacktestTrade(ident,'fixture','CHART','BUY','M5',100.,99.,102.,2.,80.,ident,'2026-01-01T00:00:00Z',outcome=outcome or ('win' if value>0 else 'loss'),pnl_r=value)
    for k,v in kw.items():setattr(item,k,v)
    return item

def packet():
    # Explicit valid legacy-shaped result so baseline tests do not depend on
    # a missing new module or changed producer output.
    return {'generated':'2026-01-01T01:00:00Z','all_records':2,'total_trades':2,'wins':1,'losses':1,'expired':0,'win_rate':50.,'total_r':1.,'avg_win_r':2.,'avg_loss_r':-1.,'profit_factor':2.,'expectancy':.5,'max_drawdown_r':1.,
        'by_strategy':{'fixture':{'total':2,'wins':1,'losses':1,'win_rate':50.,'total_r':1.,'avg_r':.5}},
        'by_type':{'CHART':{'total':2,'win_rate':50.,'total_r':1.}},
        'equity_curve':[{'bar':1,'cum_r':2.,'outcome':'win'},{'bar':2,'cum_r':1.,'outcome':'loss'}],
        'trades':[trade().to_dict(),trade(-1.,ident=2).to_dict()],
        'provenance':provenance({'symbol':'XAUUSD','timeframes':['M5'],'bars_per_timeframe':500})}

class AnalyzerEvidenceTests(unittest.TestCase):
    def refuses(self,records):
        with self.assertRaises(ValueError):analyze_results(records)
    def test_nan_resolved_outcome_refused(self):self.refuses([trade(float('nan'),'win')])
    def test_infinite_resolved_outcome_refused(self):self.refuses([trade(float('inf'),'win')])
    def test_boolean_resolved_outcome_refused(self):self.refuses([trade(True,'win')])
    def test_win_negative_outcome_refused(self):self.refuses([trade(-1.,'win')])
    def test_loss_positive_outcome_refused(self):self.refuses([trade(1.,'loss')])
    def test_zero_resolved_outcome_refused(self):self.refuses([trade(0.,'win')])
    def test_unknown_terminal_status_not_silently_dropped(self):self.refuses([trade(1.,'ERROR')])
    def test_pending_record_not_complete_report_evidence(self):self.refuses([trade(0.,'pending')])
    def test_expired_nonfinite_mark_not_serialized(self):self.refuses([trade(float('inf'),'expired')])
    def test_nonfinite_price_in_trade_tail_refused(self):self.refuses([trade(entry=float('nan'))])
    def test_nonfinite_excursion_refused(self):self.refuses([trade(max_adverse=float('inf'))])
    def test_duplicate_identity_within_timeframe_refused(self):self.refuses([trade(),trade()])
    def test_same_numeric_id_in_different_timeframes_supported(self):
        result=analyze_results([trade(),trade(-1.,timeframe='H1')]);self.assertEqual(result['total_trades'],2)
    def test_all_expired_support_is_unknown_not_zero_win_rate(self):
        result=analyze_results([trade(1.,'expired')]);self.assertIsNone(result['win_rate']);self.assertIsNone(result['expectancy']);self.assertEqual(result['expired'],1)
    def test_compensated_equity_keeps_small_residual(self):
        result=analyze_results([trade(1e16,ident=1),trade(1.,ident=2),trade(-1e16,ident=3)])
        self.assertEqual(result['total_r'],1.);self.assertEqual(result['equity_curve'][-1]['cum_r'],1.);self.assertEqual(result['by_strategy']['fixture']['total_r'],1.)
    def test_profit_factor_avoids_gross_sum_overflow(self):
        vals=[1e308,-1e308,1e308,-1e308,1e308]
        result=analyze_results([trade(v,ident=i+1) for i,v in enumerate(vals)])
        self.assertEqual(result['profit_factor'],1.5);self.assertEqual(result['total_r'],1e308);self.assertEqual(result['max_drawdown_r'],1e308);json.dumps(result,allow_nan=False)
    def test_unrepresentable_total_refused(self):self.refuses([trade(1e308,ident=1),trade(1e308,ident=2)])
    def test_unrepresentable_equity_prefix_not_hidden_by_final_cancellation(self):self.refuses([trade(1e308,ident=1),trade(1e308,ident=2),trade(-1e308,ident=3)])
    def test_group_overflow_refused_even_if_global_sum_finite(self):
        self.refuses([trade(1e308,ident=1,strategy='a'),trade(-1e308,ident=2,strategy='b'),trade(1e308,ident=3,strategy='a')])
    def test_invalid_scalar_labels_refused(self):self.refuses([trade(strategy='')])
    def test_numpy_numeric_fields_normalize_to_finite_json(self):
        result=analyze_results([trade(np.float32(2.),confidence=np.float32(80.))]);json.dumps(result,allow_nan=False)
        self.assertIs(type(result['trades'][0]['pnl_r']),float)
    def test_empty_analysis_keeps_existing_no_result_contract(self):self.assertEqual(analyze_results([]),{})
    def test_valid_censored_mark_remains_excluded(self):
        result=analyze_results([trade(2.,ident=1),trade(-1.,ident=2),trade(10.,'expired',ident=3)]);self.assertEqual((result['total_trades'],result['total_r'],result['win_rate']),(2,1.,50.))
    def test_loss_only_profit_factor_is_zero(self):self.assertEqual(analyze_results([trade(-1.)])['profit_factor'],0.)

class ResultEndpointTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.path=Path(self.temp.name)/'results.json'
        self.app=Flask('backtest-evidence');self.app.logger.disabled=True
        scope={'jsonify':jsonify,'bt_lock':threading.Lock(),'bt_state':{'results':None},'RESULTS_FILE':self.path}
        # Import the new helper only when present; baseline remains executable.
        try:
            import backtest_artifact
            scope.update(validate_backtest_results=backtest_artifact.validate_backtest_results,load_backtest_results=backtest_artifact.load_backtest_results)
        except ImportError:pass
        node=next(n for n in ast.parse((ROOT/'server.py').read_text()).body if isinstance(n,ast.FunctionDef) and n.name=='api_bt_results');node.decorator_list=[]
        exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),'fixture-api','exec'),scope)
        self.scope=scope;self.app.add_url_rule('/api/backtest/results',view_func=scope['api_bt_results']);self.client=self.app.test_client()
    def write(self,payload):self.path.write_text(json.dumps(payload),encoding='utf-8')
    def rejects(self):
        before=self.path.read_bytes() if self.path.exists() else None
        response=self.client.get('/api/backtest/results');body=response.get_json()
        self.assertEqual(response.status_code,422);self.assertIs(body['ready'],False);self.assertIn('error',body)
        if before is not None:self.assertEqual(self.path.read_bytes(),before)
        return body
    def test_nan_json_is_not_served_as_result(self):
        self.write(packet());self.path.write_text(self.path.read_text().replace('"total_r": 1.0','"total_r": NaN',1));self.rejects()
    def test_duplicate_root_key_is_not_last_value_wins(self):
        raw=json.dumps(packet());self.path.write_text(raw[:-1]+',"wins":99}');self.rejects()
    def test_duplicate_nested_key_refused(self):
        raw=json.dumps(packet());self.path.write_text(raw.replace('"symbol": "XAUUSD"','"symbol":"GOLD","symbol":"XAUUSD"',1));self.rejects()
    def test_list_root_is_not_a_completed_result(self):self.write([]);self.rejects()
    def test_empty_root_is_not_a_completed_result(self):self.write({});self.rejects()
    def test_inconsistent_win_loss_counts_refused(self):
        data=packet();data['wins']=10;self.write(data);self.rejects()
    def test_inconsistent_win_rate_refused(self):
        data=packet();data['win_rate']=99.;self.write(data);self.rejects()
    def test_boolean_trade_count_refused(self):
        data=packet();data['total_trades']=True;self.write(data);self.rejects()
    def test_missing_provenance_not_presented_as_verified(self):
        data=packet();del data['provenance'];self.write(data);self.rejects()
    def test_configuration_hash_mismatch_refused(self):
        data=packet();data['provenance']['configuration']['symbol']='GOLD';self.write(data);self.rejects()
    def test_nonfinite_nested_monte_carlo_refused(self):
        data=packet();data['monte_carlo']={'p95':float('inf')};self.write(data);self.rejects()
    def test_invalid_memory_cache_does_not_fall_back_to_disk(self):
        self.write(packet());self.scope['bt_state']['results']={'wins':99};self.rejects()
    def test_invalid_falsey_memory_cache_not_ignored(self):
        self.write(packet());self.scope['bt_state']['results']={};self.rejects()
    def test_invalid_trade_tail_not_treated_as_good_aggregate(self):
        data=packet();data['trades'][0]['pnl_r']=-2.;self.write(data);self.rejects()
    def test_bom_utf8_file_is_read_consistently(self):
        self.path.write_text('\ufeff'+json.dumps(packet()),encoding='utf-8');response=self.client.get('/api/backtest/results');self.assertEqual(response.get_json()['total_trades'],2)
    def test_valid_historical_result_has_explicit_source(self):
        self.write(packet());response=self.client.get('/api/backtest/results');body=response.get_json()
        self.assertEqual(response.status_code,200);self.assertIs(body['ready'],True);self.assertEqual(body['result_source'],'saved_file')
    def test_valid_memory_result_has_explicit_source(self):
        self.scope['bt_state']['results']=packet();body=self.client.get('/api/backtest/results').get_json();self.assertIs(body['ready'],True);self.assertEqual(body['result_source'],'memory')
    def test_missing_file_keeps_unavailable_contract(self):
        body=self.client.get('/api/backtest/results').get_json();self.assertIs(body['ready'],False)
    def test_validation_does_not_mutate_memory_payload(self):
        data=packet();before=copy.deepcopy(data);self.scope['bt_state']['results']=data;self.client.get('/api/backtest/results');self.assertEqual(data,before)
    def test_impossible_type_win_rate_refused(self):
        data=packet();data['by_type']['CHART']['win_rate']=33.3;self.write(data);self.rejects()
    def test_finite_total_contradicting_complete_tail_refused(self):
        data=packet();data['total_r']=10.;data['equity_curve'][-1]['cum_r']=10.;self.write(data);self.rejects()
    def test_group_total_contradicting_complete_tail_refused(self):
        data=packet();data['by_strategy']['fixture']['total_r']=42.;self.write(data);self.rejects()
    def test_group_average_contradicting_complete_tail_refused(self):
        data=packet();data['by_strategy']['fixture']['avg_r']=42.;self.write(data);self.rejects()
    def test_partial_simulation_is_not_ready_evidence(self):
        data=packet();data['monte_carlo']={'p5':1.,'p50':2.,'p95':3.};self.write(data);self.rejects()
    def test_incomplete_runtime_provenance_refused(self):
        data=packet();data['provenance']['runtime']={};self.write(data);self.rejects()
    def test_file_reader_enforces_open_handle_byte_bound(self):
        self.write(packet())
        try:import backtest_artifact
        except ImportError:
            self.rejects();return
        with patch.object(backtest_artifact,'MAX_RESULT_BYTES',64):self.rejects()
    def test_unreadable_file_not_success(self):
        with patch.object(Path,'open',side_effect=PermissionError('fixture unreadable')):
            response=self.client.get('/api/backtest/results')
        self.assertEqual(response.status_code,503);self.assertIs(response.get_json()['ready'],False)
    def test_cyclic_cache_is_invalid_not_disk_fallback(self):
        self.write(packet());data=packet();data['cycle']=data;self.scope['bt_state']['results']=data;self.rejects()
    def test_valid_all_expired_result_has_unknown_support(self):
        data=analyze_results([trade(.1,'expired')]);data['provenance']=packet()['provenance'];self.write(data)
        body=self.client.get('/api/backtest/results').get_json();self.assertIs(body['ready'],True);self.assertIsNone(body['win_rate']);self.assertIsNone(body['expectancy'])
    def test_encoded_overflow_not_finite_json_evidence(self):
        raw=json.dumps(packet());self.path.write_text(raw.replace('"total_r": 1.0','"total_r": 1e400',1));self.rejects()

class ReplayPrecisionTests(unittest.TestCase):
    def simulate(self,side,target,close):
        item=trade(direction=side,stop_loss=99. if side=='BUY' else 101.,take_profit=target)
        frame=pd.DataFrame({'High':[100.002],'Low':[99.998],'Close':[close]})
        backtest.Backtester(2,1)._simulate(item,frame,0)
        return item
    def test_tiny_buy_win_not_zeroed(self):
        item=self.simulate('BUY',100.001,100.)
        self.assertEqual(item.outcome,'win');self.assertGreater(item.pnl_r,0.);self.assertAlmostEqual(item.pnl_r,.001)
    def test_tiny_sell_win_not_zeroed(self):
        item=self.simulate('SELL',99.999,100.)
        self.assertEqual(item.outcome,'win');self.assertGreater(item.pnl_r,0.);self.assertAlmostEqual(item.pnl_r,.001)
    def test_expired_signed_mark_not_zeroed(self):
        item=self.simulate('BUY',102.,99.999)
        self.assertEqual(item.outcome,'expired');self.assertLess(item.pnl_r,0.);self.assertAlmostEqual(item.pnl_r,-.001)
    def test_subcent_excursion_peaks_not_zeroed(self):
        item=self.simulate('BUY',102.,100.)
        self.assertGreater(item.max_favorable,0.);self.assertGreater(item.max_adverse,0.)

class DashboardEvidenceTests(unittest.TestCase):
    def run_js(self,body):
        source=(ROOT/'static/backtest_page.js').read_text()
        funcs=source[source.index('function fR('):source.index('function renderEquity')]
        table=source[source.index('function renderStratTable'):source.index('function renderTypeChart')]
        fixture="const elements={};const document={getElementById:id=>elements[id]||(elements[id]={style:{},textContent:'',innerHTML:''})};const esc=v=>v;"
        result=subprocess.run(['node','-e',fixture+funcs+table+body],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
    def test_no_support_displays_unknown_not_zeros(self):
        self.run_js("renderStats({wins:0,losses:0,expired:1,total_trades:0,win_rate:null,profit_factor:null,expectancy:null,total_r:0,avg_win_r:0,avg_loss_r:0,max_drawdown_r:0});for(const id of ['s-wr','s-pf','s-exp','s-aw','s-al','s-dd']){if(elements[id].textContent!=='—')throw Error(id);}")
    def test_real_zero_statistics_not_hidden(self):
        self.run_js("renderStats({wins:0,losses:1,total_trades:1,win_rate:0,profit_factor:0,expectancy:-1,total_r:-1,avg_loss_r:-1,max_drawdown_r:1});if(elements['s-wr'].textContent!=='0.0%'||elements['s-pf'].textContent!=='0.00')throw Error('zero');")
    def test_high_winrate_negative_r_not_profitability_verdict(self):
        self.run_js("renderStratTable({fixture:{win_rate:90,total:10,total_r:-5,avg_r:-.5}});const text=elements['strat-tbody'].innerHTML;if(!text.includes('NEGATIVE R')||text.includes('PROFITABLE'))throw Error('verdict');")
    def test_empty_equity_destroys_prior_chart(self):
        source=(ROOT/'static/backtest_page.js').read_text();code=source[source.index('function renderEquity'):source.index('function renderMC')]
        result=subprocess.run(['node','-e',"let destroyed=false;let eqChart={destroy:()=>destroyed=true};"+code+"renderEquity({equity_curve:[]});if(!destroyed||eqChart!==null)throw Error('stale chart');"],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)

if __name__=='__main__':unittest.main()
