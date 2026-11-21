from detector_health import strict_detector_failures, DetectorFailure
import ast
import json
import tempfile
import unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app_paths import atomic_write_json
from audit_log import AuditLogger
from candle_matrix import candle_gate
from fib_fvg_tracker import update_zone_tracker
from patterns import Pattern, PatternType, Direction
from signal_lifecycle import evaluate_signal

ROOT=Path(__file__).resolve().parents[1]
UTC=timezone.utc

def node_from(filename, predicate):
    return next(n for n in ast.walk(ast.parse((ROOT/filename).read_text())) if predicate(n))

def run_nodes(nodes, scope):
    from scope_builder import merge_scope
    exec(compile(ast.fix_missing_locations(ast.Module(body=nodes,type_ignores=[])),str(ROOT),'exec'),merge_scope(scope))

def sample(direction=Direction.NEUTRAL):
    return Pattern('fixture',PatternType.CANDLE,direction,90,'M5',datetime.now(UTC)-timedelta(seconds=1),100.,99.,102.)

class RuntimeReproductionTests(unittest.TestCase):
    def test_entire_gui_construction_with_mock_widgets(self):
        import importlib.util, sys
        spec=importlib.util.spec_from_file_location('_gui_hotfix_test',ROOT/'gui_dashboard.py')
        gui=importlib.util.module_from_spec(spec)
        # Linux environment lacks Tk; exercise real construction with fake widgets.
        with patch.dict(sys.modules,{'tkinter':MagicMock()}):
            spec.loader.exec_module(gui)
        dash=gui.GUIDashboard();dash.root=MagicMock();dash._build_ui()
        self.assertTrue(hasattr(dash,'guide_context'))
        self.assertTrue(hasattr(dash,'hist_text'))

    def test_actual_scanner_event_consumer_with_real_tracker_and_audit(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);audit=AuditLogger(path/'audit.jsonl')
            snapshot=update_zone_tracker({'timeframes':{}},path/'state.json',path/'events.json',audit_logger=audit)
            self.assertEqual(snapshot['latest_events']['event_count'],0)
            self.assertEqual(AuditLogger.verify(path/'audit.jsonl')['records'],0)

    def test_changed_zone_event_reaches_audit_as_object(self):
        from test_fib_fvg_tracker import packet
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);audit=AuditLogger(path/'audit.jsonl')
            update_zone_tracker(packet(),path/'state.json',path/'events.json',audit_logger=audit)
            records=AuditLogger.read_verified(path/'audit.jsonl')
            self.assertEqual(len(records),1);self.assertEqual(records[0]['event'],'NEW_ZONE')

    def test_actual_web_pattern_loop_skips_watch_but_retains_buy_sell(self):
        node=node_from('server.py',lambda n:isinstance(n,ast.For) and isinstance(n.target,ast.Tuple) and
            ast.unparse(n.target)=='(tf, df)' and isinstance(n.iter,ast.Call) and
            ast.unparse(n.iter)=='chart_data.items()' and any(isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id=='scan_all' for x in ast.walk(n)))
        scope={'strict_detector_failures':strict_detector_failures, 'DetectorFailure':DetectorFailure, 'chart_data':{'M5':None},'scan_all':lambda *a:[sample(),sample(Direction.BULLISH),
            Pattern('sell',PatternType.CANDLE,Direction.BEARISH,90,'M5',datetime.now(UTC)-timedelta(seconds=1),100.,101.,98.)],
            'candle_gate':candle_gate,'candle_matrix':SimpleNamespace(coverage_pct=100,frames={},consensus_score=0),
            'tick':{'bid':100.,'ask':100.2,'time':datetime.now(UTC)},'cur':100.1,
            'evaluate_signal':evaluate_signal,'datetime':datetime,'timezone':UTC,'all_signals':[],
            'session_context':[],'alligator_context':[],'collect_session_context':lambda *a:[],
            'collect_alligator_context':lambda *a:[], 'warn_rate_limited':lambda *a:None}
        run_nodes([node],scope)
        self.assertEqual([s['signal'] for s in scope['all_signals']],['BUY','SELL'])

    def test_paper_alert_loop_never_sends_watch_to_directional_gate(self):
        node=node_from('scanner.py',lambda n:isinstance(n,ast.For) and isinstance(n.iter,ast.Call) and ast.unparse(n.iter)=='filtered.items()')
        p=sample();p._grade='A';calls=[]
        def gate(*args):calls.append(args);return candle_gate(*args)
        scope={'filtered':{'M5':[p]},'getattr':getattr,'self':SimpleNamespace(dedup=SimpleNamespace(should_alert=lambda _:True)),
            'candle_gate':gate,'candle_matrix':SimpleNamespace(coverage_pct=100,frames={},consensus_score=0)}
        run_nodes([node],scope);self.assertEqual(calls,[])

    def test_web_event_state_is_list_not_envelope(self):
        node=node_from('server.py',lambda n:isinstance(n,ast.Assign) and any(isinstance(t,ast.Subscript) and ast.unparse(t)=="published['fib_fvg_events']" for t in n.targets))
        scope={'published':{},'tracker_snapshot':{'latest_events':{'events':[{'event':'NEW_ZONE'}],'event_count':1}}}
        run_nodes([node],scope);self.assertEqual(scope['published']['fib_fvg_events'],[{'event':'NEW_ZONE'}])

    def test_scanner_banner_uses_build_version(self):
        source=(ROOT/'scanner.py').read_text()
        self.assertFalse('Research v0.6.3' in source)
        self.assertIn('Research v{VERSION}',source)

class AtomicReplaceBoundaryTests(unittest.TestCase):
    def error(self,code):
        error=PermissionError('simulated Windows replace refusal');error.winerror=code;return error

    def test_transient_windows_replace_refusal_recovers(self):
        import app_paths
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'packet.json';target.write_text('{"old":true}')
            real=app_paths.os.replace;calls=[]
            def replace(a,b):
                calls.append(1)
                if len(calls)<3:raise self.error(5 if len(calls)==1 else 32)
                return real(a,b)
            with patch.object(app_paths.os,'replace',side_effect=replace),patch('time.sleep'):
                atomic_write_json(target,{'new':True})
            self.assertEqual(len(calls),3);self.assertEqual(json.loads(target.read_text()),{'new':True})
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_persistent_windows_denial_preserves_destination_and_cleans_temp(self):
        import app_paths
        with tempfile.TemporaryDirectory() as folder:
            target=Path(folder)/'packet.json';target.write_text('{"old":true}')
            with patch.object(app_paths.os,'replace',side_effect=self.error(5)) as replace,patch('time.sleep'):
                with self.assertRaises(PermissionError):atomic_write_json(target,{'new':True})
            self.assertGreater(replace.call_count,1);self.assertLessEqual(replace.call_count,8)
            self.assertEqual(json.loads(target.read_text()),{'old':True})
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def test_non_windows_permission_error_is_not_retried(self):
        import app_paths
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(app_paths.os,'replace',side_effect=PermissionError('actual permission')) as replace:
                with self.assertRaises(PermissionError):atomic_write_json(Path(folder)/'p.json',{})
            self.assertEqual(replace.call_count,1)

    def test_other_windows_error_is_not_retried(self):
        import app_paths
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(app_paths.os,'replace',side_effect=self.error(112)) as replace:
                with self.assertRaises(PermissionError):atomic_write_json(Path(folder)/'p.json',{})
            self.assertEqual(replace.call_count,1)


class RuntimeLeaseTests(unittest.TestCase):
    def test_second_instance_rejected_then_released(self):
        from runtime_lease import RuntimeLease
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'live.lock';first=RuntimeLease(path);second=RuntimeLease(path)
            first.acquire()
            try:
                with self.assertRaises(RuntimeError):second.acquire()
            finally:first.close()
            with second:self.assertTrue(path.exists())
            second.close();self.assertIsNone(second._handle)

    def test_independent_process_exit_releases_lock(self):
        import subprocess,sys
        from runtime_lease import RuntimeLease
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'live.lock'
            child=subprocess.Popen([sys.executable,'-u','-c',
                "from runtime_lease import RuntimeLease; import sys,time; lease=RuntimeLease(sys.argv[1]); lease.acquire(); print('READY',flush=True); time.sleep(60)",str(path)],
                cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertEqual(child.stdout.readline().strip(),'READY')
                with self.assertRaises(RuntimeError):RuntimeLease(path).acquire()
            finally:
                child.terminate();child.wait(timeout=10);child.stdout.close();child.stderr.close()
            with RuntimeLease(path):pass

    def test_mock_windows_byte_range_lock_lifecycle(self):
        import sys,runtime_lease
        fake=SimpleNamespace(LK_NBLCK=1,LK_UNLCK=2,locking=MagicMock())
        with tempfile.TemporaryDirectory() as folder:
            lease=runtime_lease.RuntimeLease(Path(folder)/'live.lock')
            with patch.object(runtime_lease.os,'name','nt'),patch.dict(sys.modules,{'msvcrt':fake}):
                with lease:self.assertIsNotNone(lease._handle)
            self.assertEqual([c.args[1:] for c in fake.locking.call_args_list],[(1,1),(2,1)])

    def test_mock_windows_lock_conflict_closes_handle(self):
        import sys,runtime_lease
        error=OSError(13,'locked');error.winerror=33
        fake=SimpleNamespace(LK_NBLCK=1,LK_UNLCK=2,locking=MagicMock(side_effect=error))
        with tempfile.TemporaryDirectory() as folder:
            lease=runtime_lease.RuntimeLease(Path(folder)/'live.lock')
            with patch.object(runtime_lease.os,'name','nt'),patch.dict(sys.modules,{'msvcrt':fake}):
                with self.assertRaises(RuntimeError):lease.acquire()
            self.assertIsNone(lease._handle)

    def test_both_live_entrypoints_acquire_before_starting(self):
        for filename in ('scanner.py','server.py'):
            module=ast.parse((ROOT/filename).read_text())
            main=next(n for n in module.body if isinstance(n,ast.If) and ast.unparse(n.test)=="__name__ == '__main__'")
            body=ast.unparse(main)
            self.assertIn('lease.acquire()',body)
            started='XAUUSDScanner(config=config, runtime_owner=owner).start()' if filename=='scanner.py' else 'start_runtime(lease)'
            self.assertLess(body.index('lease.acquire()'),body.index(started))
            if filename == 'scanner.py':
                self.assertIn('scanner_runtime(lease, register_exit=atexit.register)',body)
            else:
                self.assertNotIn('atexit.register(lease.close)',body)
                self.assertIn('workers.shutdown()',body)

    def test_non_connection_errors_do_not_force_reconnect(self):
        for filename in ('scanner.py','server.py'):
            node=node_from(filename,lambda n:isinstance(n,ast.ExceptHandler) and isinstance(n.type,ast.Name) and n.type.id=='Exception' and n.name=='e' and 'Error #' in ast.unparse(n))
            body=ast.unparse(node)
            self.assertIn('traceback.print_exc()',body)
            self.assertNotIn('feed.disconnect()',body)
            self.assertNotIn('feed.connect()',body)

class WholeCycleIntegrationTests(unittest.TestCase):
    def frame(self, tf="M5"):
        import pandas as pd
        minutes={'M5':5,'H1':60}[tf]
        index=pd.date_range(end=pd.Timestamp.now(tz='UTC').floor('min')-pd.Timedelta(minutes=minutes+1),periods=60,freq=f'{minutes}min')
        return pd.DataFrame({'Open':100.,'High':101.,'Low':99.,'Close':100.2,'Volume':10.},index=index)

    def packet(self):return SimpleNamespace(to_dict=lambda:{})

    def scope_packets(self,scope,folder):
        # These older cycle tests isolate publication/readiness; separate suites test real context collectors.
        scope.update(collect_session_context=lambda *a:[], collect_alligator_context=lambda *a:[], warn_rate_limited=lambda *a:None)
        packet=self.packet();matrix=SimpleNamespace(coverage_pct=100,frames={},consensus_score=0,to_dict=lambda:{})
        for name in ('build_fib_fvg_analysis','build_smc_price_action','build_ma_rsi_analysis','build_gold_intelligence','scan_trade_radar'):
            scope[name]=lambda *a,**kw:packet
        for name in ('save_candle_matrix','save_fib_fvg','save_smc_price_action','save_ma_rsi','save_gold_intelligence','save_fib_fvg_research','save_radar','save_export_snapshot'):
            scope[name]=lambda *a,**kw:None
        scope.update(build_candle_matrix=lambda *a:matrix,load_gold_context=lambda *a,**kw:None,
            build_fib_fvg_research=lambda *a:{},build_export_snapshot=lambda **kw:{},candle_gate=candle_gate)
        from test_fib_fvg_tracker import packet as zones
        scope['update_zone_tracker']=lambda *a,**kw:update_zone_tracker(zones(),Path(folder)/'zones.json',Path(folder)/'events.json',audit_logger=kw.get('audit_logger'))

    def test_paper_cycle_completes_with_real_tracker_audit_and_watch(self):
        import test_v2516_profile_quote_integrity as fixtures
        harness=fixtures.scanner_harness();scope=harness._loop.__func__.__globals__;df=self.frame()
        with tempfile.TemporaryDirectory() as folder:
            self.scope_packets(scope,folder)
            scope.update(scan_all=lambda *a:[sample()],detect_playbooks=lambda *a:[],build_market_context=lambda *a:{},
                vote=lambda *a,**kw:SimpleNamespace(side='NONE'),compute_mtf_confluence=lambda *a:{})
            account={'account_identity_sha256':'a'*64,'equity':10000}
            harness.feed=SimpleNamespace(symbol='XAUUSDm',get_account=lambda:account,
                get_tick=lambda:{'bid':100.,'ask':100.2,'time':datetime.now(UTC),'symbol':'XAUUSDm'},
                get_ohlcv=lambda *a,**kw:df,get_source_identity=lambda:{})
            harness._running=True;harness._scan_errors=0;harness._health_counter=0
            harness._flush_audit_outbox=lambda:None;harness._validate_runtime_account=lambda _:None
            harness._fetch_htf_data=lambda:{};harness._record_latest_candle=lambda *a:None
            harness.cfg={'timeframes':['M5'],'htf_timeframes':[],'bars':60,'enable_asian_studies':False,'min_vote_groups':2,'scan_interval':1}
            harness._print_status=lambda *a:None;harness._load_news=lambda:SimpleNamespace(evaluate=lambda _:None)
            harness.sf=SimpleNamespace(process=lambda *a,**kw:({'M5':[sample()]},{},{},False,''))
            harness.router=SimpleNamespace(filter_results=lambda filtered,regime:(filtered,[]))
            harness.checker=SimpleNamespace(check_tick=lambda _:[])
            harness.audit=AuditLogger(Path(folder)/'audit.jsonl')
            harness.health=SimpleNamespace(tick=MagicMock(),cycle=MagicMock(),error=MagicMock())
            harness.dash=SimpleNamespace(update=MagicMock())
            scope['time']=SimpleNamespace(time=lambda:0.,sleep=lambda _:setattr(harness,'_running',False))
            harness._loop()
            harness.health.error.assert_not_called();harness.health.cycle.assert_called_once();harness.dash.update.assert_called_once()
            self.assertEqual(AuditLogger.verify(Path(folder)/'audit.jsonl')['records'],1)

    def test_web_cycle_publishes_after_mixed_direction_patterns(self):
        import threading,time
        from runtime_identity import require_same_account,require_fresh_tick
        source=ast.parse((ROOT/'server.py').read_text())
        nodes=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in {'scanner_loop','_invalidate_live_state','_publish_live_cycle'}]
        with tempfile.TemporaryDirectory() as folder:
            stop=threading.Event();account={'account_identity_sha256':'a'*64}
            feed=SimpleNamespace(symbol='XAUUSDm',connect=lambda:True,disconnect=lambda:None,get_account=lambda:account,
                get_tick=lambda:{'bid':100.,'ask':100.2,'mid':100.1,'spread':.2,'time':datetime.now(UTC),'symbol':'XAUUSDm'},get_ohlcv=lambda tf,**kw:self.frame(tf))
            state={'scan_count':0};scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'app_stop_event':SimpleNamespace(is_set=stop.is_set,wait=lambda _:stop.set() or True),
                'AuditLogger':AuditLogger,'os':__import__('os'),'PROJECT_ROOT':Path(folder),'state_lock':threading.Lock(),'chart_store_lock':threading.Lock(),'state':state,'chart_store':{},'datetime':datetime,'timezone':UTC,'time':time,
                'require_same_account':require_same_account,'require_fresh_tick':require_fresh_tick,'TIMEFRAMES':['M5','H1'],
                'BARS_TO_FETCH':60,'BARS_FOR_CHART':30,'MIN_BARS_REQUIRED':50,'SCAN_INTERVAL':1,'DB_AVAILABLE':False,
                'data_path':lambda name:Path(folder)/name,'scan_all':lambda *a:[sample(),sample(Direction.BULLISH)],'evaluate_signal':evaluate_signal,
                'build_opportunity_radar':lambda *a,**kw:[],'state_change_events':lambda *a:({},[])}
            self.scope_packets(scope,folder);run_nodes(nodes,scope);scope['scanner_loop']()
            self.assertTrue(state['connected']);self.assertEqual(state['scan_count'],1)
            self.assertEqual(len(state['signals']),2)
            self.assertTrue(all(s['signal']=='BUY' for s in state['signals']))
            self.assertEqual(state['fib_fvg_events'][0]['event'],'NEW_ZONE')


if __name__=='__main__':unittest.main()
