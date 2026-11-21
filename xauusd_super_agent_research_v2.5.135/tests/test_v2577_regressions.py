"""Modern timed artifact coherence; synthetic fills are not broker authentication."""
import ast,copy,io,json,math,tempfile,threading,unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import patch
import pandas as pd
from flask import Flask,jsonify
import backtest
from scope_builder import compile_production
from patterns import Pattern,PatternType,Direction
from backtest_artifact import validate_trade_record,validate_backtest_results,load_backtest_results
from build_info import provenance

def records(side='BUY',outcome='win'):
 f=pd.DataFrame(dict(Open=[100.]*8,High=[100.5]*8,Low=[99.5]*8,Close=[100.]*8,Volume=[10.]*8),index=pd.date_range('2026-01-01',periods=8,freq='5min',tz='UTC'))
 if outcome=='win':f.loc[f.index[2:],'High' if side=='BUY' else 'Low']=103. if side=='BUY' else 97.
 elif outcome=='loss':f.loc[f.index[2:],'Low' if side=='BUY' else 'High']=98. if side=='BUY' else 102.
 direction=Direction.BULLISH if side=='BUY' else Direction.BEARISH
 def detect(h,tf):return [Pattern('fixture',PatternType.CHART,direction,80.,tf,h.index[-1].to_pydatetime(),100.,99. if side=='BUY' else 101.,102. if side=='BUY' else 98.)]
 with patch.object(backtest,'scan_all',side_effect=detect),redirect_stdout(io.StringIO()):return backtest.Backtester(2,2).run(f,'M5')

def row(side='BUY',outcome='win'):
    return records(side,outcome)[0].to_dict()

def packet(side='BUY',outcome='win',count=1):
    sample=records(side,outcome)[0];trades=[]
    for i in range(count):
        item=copy.deepcopy(sample);item.id=i+1;trades.append(item)
    result=backtest.analyze_results(trades)
    result['provenance']=provenance({'symbol':'XAUUSD','timeframes':['M5'],'bars_per_timeframe':180})
    return result

class TimedRecordChecks(unittest.TestCase):
    def reject(self,**updates):
        for side in ('BUY','SELL'):
            with self.subTest(side=side,updates=updates):
                value=row(side);value.update(updates)
                with self.assertRaises(ValueError):validate_trade_record(value)

    def test_exit_before_entry_bar_refused(self):self.reject(exit_bar=0)
    def test_holding_count_must_match_exit_bar(self):self.reject(bars_held=999)
    def test_zero_observed_bars_refused(self):self.reject(bars_held=0)
    def test_win_exit_must_match_target(self):self.reject(exit_price=101.)
    def test_zero_exit_price_refused(self):self.reject(exit_price=0.)
    def test_pnl_must_match_exit_geometry(self):self.reject(pnl_r=42.)
    def test_rr_must_match_displayed_geometry(self):self.reject(rr=999.)
    def test_win_excursion_must_cover_exit(self):self.reject(max_favorable=0.)

    def test_loss_exit_must_match_stop(self):
        for side in ('BUY','SELL'):
            value=row(side,'loss');value['exit_price']=100.
            with self.subTest(side=side),self.assertRaises(ValueError):validate_trade_record(value)

    def test_loss_pnl_must_match_stop_geometry(self):
        for side in ('BUY','SELL'):
            value=row(side,'loss');value['pnl_r']=-42.
            with self.subTest(side=side),self.assertRaises(ValueError):validate_trade_record(value)

    def test_loss_excursion_must_cover_exit(self):
        value=row(outcome='loss');value['max_adverse']=0.
        with self.assertRaises(ValueError):validate_trade_record(value)

    def test_expired_mark_must_match_exit(self):
        for side in ('BUY','SELL'):
            value=row(side,'expired');value['pnl_r']=.5
            with self.subTest(side=side),self.assertRaises(ValueError):validate_trade_record(value)

    def test_expired_exit_must_be_inside_unhit_bracket(self):
        for side in ('BUY','SELL'):
            for field in ('take_profit','stop_loss'):
                value=row(side,'expired');value['exit_price']=value[field]
                value['pnl_r']=(value['exit_price']-100.)*(1 if side=='BUY' else -1)
                value['max_favorable']=10.;value['max_adverse']=10.
                with self.subTest(side=side,field=field),self.assertRaises(ValueError):validate_trade_record(value)

    def test_expired_excursion_must_cover_positive_mark(self):
        value=row(outcome='expired');value.update(exit_price=100.25,pnl_r=.25,max_favorable=.1)
        with self.assertRaises(ValueError):validate_trade_record(value)

    def test_expired_excursion_must_cover_negative_mark(self):
        value=row(outcome='expired');value.update(exit_price=99.75,pnl_r=-.25,max_adverse=.1)
        with self.assertRaises(ValueError):validate_trade_record(value)

    def test_valid_engine_records_both_sides_all_outcomes(self):
        for side in ('BUY','SELL'):
            for outcome in ('win','loss','expired'):
                with self.subTest(side=side,outcome=outcome):
                    value=row(side,outcome);self.assertEqual(validate_trade_record(value),value)

    def test_valid_multi_bar_holding(self):
        value=row(outcome='expired');self.assertEqual(value['bars_held'],2)
        self.assertEqual(validate_trade_record(value)['exit_bar'],value['bar_index']+1)

    def test_valid_signed_expired_marks(self):
        for side in ('BUY','SELL'):
            for sign in (-1,1):
                value=row(side,'expired');value.update(exit_price=100.+.25*sign*(1 if side=='BUY' else -1),pnl_r=.25*sign)
                with self.subTest(side=side,sign=sign):self.assertEqual(validate_trade_record(value),value)

    def test_tiny_positive_win_keeps_raw_pnl_and_rounded_rr(self):
        value=row();target=math.nextafter(100.,math.inf)
        value.update(take_profit=target,exit_price=target,pnl_r=target-100.,rr=0.)
        self.assertGreater(validate_trade_record(value)['pnl_r'],0.)

    def test_one_decimal_rr_policy_preserved(self):
        value=row();value.update(take_profit=102.04,exit_price=102.04,pnl_r=102.04-100.,rr=2.)
        self.assertEqual(validate_trade_record(value)['rr'],2.)

    def test_wrong_unrounded_rr_not_substitute_for_display_contract(self):
        value=row();value.update(take_profit=102.04,exit_price=102.04,pnl_r=102.04-100.,rr=102.04-100.)
        with self.assertRaises(ValueError):validate_trade_record(value)

    def test_missing_one_timing_field_remains_invalid(self):
        for field in ('decision_time_utc','entry_bar_open_utc'):
            value=row();value[field]=None
            with self.subTest(field=field),self.assertRaises(ValueError):validate_trade_record(value)

    def test_untimed_legacy_placeholder_fields_still_supported(self):
        value=row();value.update(decision_time_utc=None,entry_bar_open_utc=None,exit_bar=0,bars_held=0,exit_price=0.,rr=999.)
        self.assertEqual(validate_trade_record(value),value)

    def test_valid_caller_not_mutated(self):
        value=row();before=copy.deepcopy(value);validate_trade_record(value);self.assertEqual(value,before)

    def test_invalid_caller_not_mutated(self):
        value=row();value['pnl_r']=42.;before=copy.deepcopy(value)
        with self.assertRaises(ValueError):validate_trade_record(value)
        self.assertEqual(value,before)

class ArtifactConsumerChecks(unittest.TestCase):
    def test_analyzer_refuses_contradictory_pnl_before_aggregating(self):
        value=records()[0];value.pnl_r=42.
        with self.assertRaises(ValueError):backtest.analyze_results([value])

    def test_analyzer_refuses_contradictory_holding(self):
        value=records()[0];value.bars_held=999
        with self.assertRaises(ValueError):backtest.analyze_results([value])

    def test_complete_packet_timing_contradiction_refused(self):
        value=packet();value['trades'][0]['exit_bar']=0
        with self.assertRaises(ValueError):validate_backtest_results(value)

    def test_partial_tail_pnl_contradiction_refused(self):
        value=packet(count=101);self.assertEqual(len(value['trades']),100)
        value['trades'][0]['pnl_r']=42.
        with self.assertRaises(ValueError):validate_backtest_results(value)

    def test_partial_tail_fill_contradiction_refused(self):
        value=packet(count=101);value['trades'][0]['exit_price']=0.
        with self.assertRaises(ValueError):validate_backtest_results(value)

    def test_partial_tail_rr_contradiction_refused(self):
        value=packet(count=101);value['trades'][0]['rr']=999.
        with self.assertRaises(ValueError):validate_backtest_results(value)

    def test_partial_tail_valid_supported(self):
        value=packet(count=101);self.assertEqual(validate_backtest_results(value)['all_records'],101)

    def test_saved_reader_refuses_contradiction_without_rewriting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'result.json';value=packet();value['trades'][0]['bars_held']=999
            path.write_text(json.dumps(value));before=path.read_bytes()
            with self.assertRaises(ValueError):load_backtest_results(path)
            self.assertEqual(path.read_bytes(),before)

    def test_no_resolved_support_expired_packet_stays_unknown(self):
        result=validate_backtest_results(packet(outcome='expired'))
        self.assertIsNone(result['expectancy']);self.assertIsNone(result['win_rate']);self.assertEqual(result['total_trades'],0)

    def test_packet_validation_detaches_accepted_rows(self):
        value=packet();result=validate_backtest_results(value);result['trades'][0]['pnl_r']=42.
        self.assertEqual(value['trades'][0]['pnl_r'],2.)

    def test_existing_std_half_ulp_rounding_contract_not_reclassified(self):
        from research_geometry import price_std
        tiny=math.ulp(0.);self.assertEqual(price_std([tiny,2*tiny]),0.)

class EndpointChecks(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'result.json';self.app=Flask('timed-artifact-checks')
        self.scope=dict(jsonify=jsonify,bt_lock=threading.Lock(),bt_state={'results':None},RESULTS_FILE=self.path,
                        validate_backtest_results=validate_backtest_results,load_backtest_results=load_backtest_results)
        source=Path(backtest.__file__).with_name('server.py').read_text()
        node=next(x for x in ast.parse(source).body if isinstance(x,ast.FunctionDef) and x.name=='api_bt_results');node.decorator_list=[]
        exec(compile_production([node],Path(backtest.__file__).with_name('server.py')),self.scope)
        self.app.add_url_rule('/result',view_func=self.scope['api_bt_results']);self.client=self.app.test_client()

    def test_saved_timed_contradiction_http422_and_file_unchanged(self):
        value=packet();value['trades'][0]['exit_bar']=0;self.path.write_text(json.dumps(value));before=self.path.read_bytes()
        response=self.client.get('/result');self.assertEqual(response.status_code,422);self.assertFalse(response.get_json()['ready'])
        self.assertEqual(self.path.read_bytes(),before)

    def test_bad_memory_does_not_fall_back_to_valid_disk(self):
        self.path.write_text(json.dumps(packet()));bad=packet();bad['trades'][0]['rr']=999.
        self.scope['bt_state']['results']=bad;response=self.client.get('/result')
        self.assertEqual(response.status_code,422);self.assertFalse(response.get_json()['ready'])

    def test_valid_timed_saved_artifact_served(self):
        self.path.write_text(json.dumps(packet()));response=self.client.get('/result')
        self.assertEqual(response.status_code,200);self.assertTrue(response.get_json()['ready'])

    def test_valid_memory_timed_artifact_served(self):
        self.scope['bt_state']['results']=packet();response=self.client.get('/result')
        self.assertEqual(response.status_code,200);self.assertTrue(response.get_json()['ready'])

if __name__=='__main__':unittest.main()
