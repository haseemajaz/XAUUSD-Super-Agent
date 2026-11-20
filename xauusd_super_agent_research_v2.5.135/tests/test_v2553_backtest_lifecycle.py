"""Standalone backtest lifecycle; fake feed and synthetic bars, no native MT5."""
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import ast
import copy
import io
import json
import tempfile
import unittest
from unittest.mock import Mock, patch
import numpy as np
import pandas as pd
import backtest as module
from patterns import Direction, PatternType

class RunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'results.json';self.path.write_text('{"previous": true}')
        self.before=self.path.read_bytes();self.cancelled=False
        self.feed=SimpleNamespace(connect=Mock(return_value=True),disconnect=Mock(),get_ohlcv=Mock(return_value=pd.DataFrame({'Open':[100.]*180,'High':[100.5]*180,'Low':[99.5]*180,'Close':[100.]*180},index=pd.date_range('2026-01-01',periods=180,freq='5min',tz='UTC'))))
        self.factory=Mock(return_value=self.feed);self.engine=SimpleNamespace(run=Mock(return_value=[object()]))
        self.regime={'regime':'RANGING','adx':10.,'best_strategies':[],'avoid_strategies':[],'confidence_adj':0}
        fixture=module.BacktestTrade(1,'fixture','CHART','BUY','M5',100.,99.,102.,2.,80.,1,'2026-01-01T00:00:00Z',outcome='win',pnl_r=2.)
        self.report={'generated':'2026-01-01T01:00:00Z','all_records':1,'total_trades':1,'wins':1,'losses':0,'expired':0,'win_rate':100.,'total_r':2.,'avg_win_r':2.,'avg_loss_r':0.,'profit_factor':None,'expectancy':2.,'max_drawdown_r':0.,
            'by_strategy':{'fixture':{'total':1,'wins':1,'losses':0,'win_rate':100.,'total_r':2.,'avg_r':2.}},
            'by_type':{'CHART':{'total':1,'win_rate':100.,'total_r':2.}},
            'equity_curve':[{'bar':1,'cum_r':2.,'outcome':'win'}],'trades':[fixture.to_dict()]}
        self.analyze=Mock(side_effect=lambda _:copy.deepcopy(self.report))
        self.mc=Mock(return_value={'n_simulations':500,'n_trades':100,'risk_pct':1.,'initial_balance':10000.,'seed':42,'p95':11000.,'p75':10750.,'p50':10500.,'p25':9500.,'p5':9000.,'prob_profit':80.,'prob_ruin':5.,'sample_curves':[[10000.,10100.]]})
        stack=ExitStack();self.addCleanup(stack.close)
        for target,value in [('MT5_AVAILABLE',True),('MT5Feed',self.factory),('Backtester',Mock(return_value=self.engine)),('detect_regime',Mock(return_value=self.regime)),('analyze_results',self.analyze),('monte_carlo',self.mc),('RESULTS_FILE',self.path)]:stack.enter_context(patch.object(module,target,value))
        stack.enter_context(patch('sys.stdout',io.StringIO()))
    def run_job(self,**kw):
        kw.setdefault('timeframes',['M5']);kw.setdefault('cancel_check',lambda:self.cancelled)
        return module.run_backtest(**kw)
    def set_cancel(self,result):self.cancelled=True;return result
    def old_artifact(self):self.assertEqual(self.path.read_bytes(),self.before)
    def rejected(self,**kw):
        with self.assertRaises(ValueError):self.run_job(**kw)
        self.factory.assert_not_called();self.old_artifact()
    def test_cancel_before_connect_allocates_no_feed(self):
        self.cancelled=True
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        self.factory.assert_not_called();self.old_artifact()
    def test_cancel_during_connect_cleans_without_loading(self):
        self.feed.connect.side_effect=lambda:self.set_cancel(True)
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        self.feed.disconnect.assert_called_once();self.feed.get_ohlcv.assert_not_called();self.old_artifact()
    def test_cancel_during_last_history_load_stops_before_regime(self):
        self.feed.get_ohlcv.side_effect=lambda *a,**k:self.set_cancel(pd.DataFrame({'Open':[100.]*180,'High':[100.5]*180,'Low':[99.5]*180,'Close':[100.]*180},index=pd.date_range('2026-01-01',periods=180,freq='5min',tz='UTC')))
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        module.detect_regime.assert_not_called();self.feed.disconnect.assert_called_once();self.old_artifact()
    def test_cancel_after_last_scan_never_analyzes_or_publishes(self):
        self.engine.run.side_effect=lambda *a,**k:self.set_cancel([object()])
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        self.analyze.assert_not_called();self.old_artifact()
    def test_cancel_during_analysis_prevents_monte_carlo_and_publication(self):
        self.analyze.side_effect=lambda _:self.set_cancel(copy.deepcopy(self.report))
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        self.mc.assert_not_called();self.old_artifact()
    def test_cancel_during_monte_carlo_keeps_prior_artifact(self):
        self.mc.side_effect=lambda **kw:self.set_cancel({'n_simulations':500,'n_trades':100,'risk_pct':1.,'p95':1.,'p50':1.,'p5':1.,'prob_profit':1.})
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        self.old_artifact()
    def test_cancel_during_disconnect_stops_before_analysis(self):
        self.feed.disconnect.side_effect=lambda:self.set_cancel(None)
        with self.assertRaises(module.BacktestCancelled):self.run_job()
        self.analyze.assert_not_called();self.old_artifact()
    def test_cancel_cleanup_error_does_not_mask_primary(self):
        original=module.BacktestCancelled('fixture cancelled');self.engine.run.side_effect=original;self.feed.disconnect.side_effect=OSError('fixture cleanup')
        with self.assertRaises(module.BacktestCancelled) as seen:self.run_job()
        self.assertIs(seen.exception,original);self.assertTrue(any('cleanup' in n for n in getattr(original,'__notes__',[])));self.old_artifact()
    def test_scan_error_cleanup_error_does_not_mask_primary(self):
        original=ValueError('fixture scan');self.engine.run.side_effect=original;self.feed.disconnect.side_effect=OSError('fixture cleanup')
        with self.assertRaises(ValueError) as seen:self.run_job()
        self.assertIs(seen.exception,original);self.old_artifact()
    def test_cleanup_interrupt_cannot_mask_keyboard_interrupt(self):
        original=KeyboardInterrupt('fixture primary');self.engine.run.side_effect=original;self.feed.disconnect.side_effect=SystemExit('fixture secondary')
        try:self.run_job()
        except BaseException as seen:self.assertIs(seen,original)
        else:self.fail('expected primary interrupt')
        self.old_artifact()
    def test_connect_error_is_inside_cleanup_scope(self):
        original=ValueError('fixture connect');self.feed.connect.side_effect=original
        with self.assertRaises(ValueError) as seen:self.run_job()
        self.assertIs(seen.exception,original);self.feed.disconnect.assert_called_once();self.old_artifact()
    def test_false_connect_is_cleaned_once(self):
        self.feed.connect.return_value=False;self.assertIsNone(self.run_job());self.feed.disconnect.assert_called_once();self.old_artifact()
    def test_cleanup_only_failure_prevents_analysis_and_publication(self):
        self.feed.disconnect.side_effect=OSError('fixture cleanup')
        with self.assertRaises(OSError):self.run_job()
        self.analyze.assert_not_called();self.old_artifact()
    def test_empty_timeframes_do_not_silently_select_defaults(self):self.rejected(timeframes=[])
    def test_string_timeframes_not_iterated_as_characters(self):self.rejected(timeframes='M5')
    def test_duplicate_timeframes_not_double_counted(self):self.rejected(timeframes=['M5','M5'])
    def test_unknown_timeframe_rejected_before_feed(self):self.rejected(timeframes=['BAD'])
    def test_boolean_bar_count_rejected(self):self.rejected(bars=True)
    def test_fractional_bar_count_not_truncated_in_provenance(self):self.rejected(bars=180.5)
    def test_too_short_requested_history_rejected(self):self.rejected(bars=179)
    def test_boolean_confidence_rejected(self):self.rejected(min_confidence=True)
    def test_nonfinite_confidence_rejected(self):self.rejected(min_confidence=float('nan'))
    def test_invalid_risk_rejected_before_scanning(self):self.rejected(risk_pct=0.)
    def test_boolean_balance_rejected(self):self.rejected(initial_balance=True)
    def test_noncallable_cancel_check_rejected_before_connect(self):self.rejected(cancel_check=False)
    def test_nonboolean_cancel_result_is_not_truthy_text(self):self.rejected(cancel_check=lambda:'False')
    def test_timeframe_input_is_detached_from_caller_mutation(self):
        tfs=['M5'];original_get=self.feed.get_ohlcv.return_value
        def load(*a,**k):
            if len(tfs)==1:tfs.append('H1')
            return original_get
        self.feed.get_ohlcv.side_effect=load;result=self.run_job(timeframes=tfs)
        self.assertEqual(self.feed.get_ohlcv.call_count,1);self.assertEqual(result['provenance']['configuration']['timeframes'],['M5'])
    def test_successful_run_returns_same_published_provenance(self):
        result=self.run_job(timeframes=('M5',),bars=np.int64(180));stored=json.loads(self.path.read_text())
        self.assertEqual(result,stored);self.feed.disconnect.assert_called_once();self.assertEqual(stored['provenance']['configuration']['bars_per_timeframe'],180)
    def test_valid_missing_sdk_remains_unavailable_without_feed(self):
        with patch.object(module,'MT5_AVAILABLE',False):self.assertIsNone(self.run_job())
        self.factory.assert_not_called();self.old_artifact()
    def test_publication_failure_keeps_prior_artifact_and_propagates(self):
        with patch.object(module,'atomic_write_json',side_effect=OSError('fixture publication')):
            with self.assertRaisesRegex(OSError,'fixture publication'):self.run_job()
        self.old_artifact();self.feed.disconnect.assert_called_once()
    def test_cancellation_arriving_inside_publication_does_not_retract_success(self):
        original=module.atomic_write_json
        def publish(path,payload):self.cancelled=True;return original(path,payload)
        with patch.object(module,'atomic_write_json',side_effect=publish):result=self.run_job()
        self.assertTrue(self.cancelled);self.assertEqual(result,json.loads(self.path.read_text()))
    def test_invalid_config_still_refused_when_sdk_absent(self):
        with patch.object(module,'MT5_AVAILABLE',False):self.rejected(timeframes=[])

class ReplayBoundaryTests(unittest.TestCase):
    def frame(self,n):
        return pd.DataFrame({'Open':[100.]*n,'High':[100.5]*n,'Low':[99.5]*n,'Close':[100.1]*n},index=pd.date_range('2026-01-01',periods=n,freq='5min',tz='UTC'))
    def test_exact_lookback_plus_horizon_has_one_valid_scan(self):
        with patch.object(module,'scan_all',return_value=[]) as scan:module.Backtester(2,3).run(self.frame(5),'M5')
        self.assertEqual(scan.call_count,1);self.assertEqual(len(scan.call_args.args[0]),2)
    def test_last_complete_scan_window_not_skipped(self):
        with patch.object(module,'scan_all',return_value=[]) as scan:module.Backtester(2,3).run(self.frame(10),'M5')
        self.assertEqual([len(call.args[0]) for call in scan.call_args_list],[2,7])
    def test_expiry_exit_index_matches_actual_mark_bar(self):
        trade=module.BacktestTrade(1,'fixture','CHART','BUY','M5',100.,99.,102.,2.,80.,2,'fixture')
        module.Backtester(2,3)._simulate(trade,self.frame(5),2)
        self.assertEqual((trade.outcome,trade.exit_bar,trade.bars_held),('expired',4,3))
    def test_cancel_set_by_last_scan_is_observed_before_return(self):
        flag=[False]
        def scan(*a):flag[0]=True;return []
        with patch.object(module,'scan_all',side_effect=scan),self.assertRaises(module.BacktestCancelled):module.Backtester(2,3).run(self.frame(6),'M5',cancel_check=lambda:flag[0])
    def test_short_replay_still_honors_precancel(self):
        with self.assertRaises(module.BacktestCancelled):module.Backtester(2,3).run(self.frame(1),'M5',cancel_check=lambda:True)
    def test_invalid_horizon_not_silently_zero(self):
        with self.assertRaises(ValueError):module.Backtester(2,0)
    def test_boolean_lookback_rejected(self):
        with self.assertRaises(ValueError):module.Backtester(True,3)
    def test_precancel_does_not_leave_prior_run_results_on_instance(self):
        engine=module.Backtester(2,3);engine.trades=[object()]
        with self.assertRaises(module.BacktestCancelled):engine.run(self.frame(6),'M5',cancel_check=lambda:True)
        self.assertEqual(engine.trades,[])
    def test_detector_cancellation_not_swallowed_as_scan_warning(self):
        original=module.BacktestCancelled('fixture detector cancellation')
        with patch.object(module,'scan_all',side_effect=original),self.assertRaises(module.BacktestCancelled) as seen:
            module.Backtester(2,3).run(self.frame(6),'M5')
        self.assertIs(seen.exception,original)
    def test_live_server_backtest_api_stays_disabled(self):
        source=(Path(module.__file__).parent/'server.py').read_text();tree=ast.parse(source)
        func=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='api_bt_run');func.decorator_list=[]
        scope={'jsonify':lambda obj:obj};exec(compile(ast.fix_missing_locations(ast.Module(body=[func],type_ignores=[])),'fixture','exec'),scope)
        result,status=scope['api_bt_run']();self.assertEqual(status,409);self.assertIn('offline',result['error'])

if __name__=='__main__':unittest.main()
