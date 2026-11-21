"""Startup, fork, worker-drain and cooperative-cleanup regressions."""
import ast
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from runtime_lease import RuntimeLease
from runtime_workers import RuntimeWorkers

ROOT = Path(__file__).resolve().parents[1]

def functions(filename, names, scope):
    tree = ast.parse((ROOT / filename).read_text())
    nodes = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name in names]
    for n in nodes:
        n.decorator_list = []
    from scope_builder import merge_scope
    exec(compile(ast.Module(body=nodes, type_ignores=[]), filename, 'exec'), merge_scope(scope))
    return scope


class LeaseForkTests(unittest.TestCase):
    @unittest.skipUnless(hasattr(os, 'fork'), 'POSIX fork only')
    def test_child_close_does_not_unlock_parent(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'lock'; lease = RuntimeLease(path).acquire()
            pid = os.fork()
            if pid == 0:
                lease.close(); os._exit(0)
            try:
                self.assertEqual(os.waitpid(pid, 0)[1], 0)
                with self.assertRaises(RuntimeError): RuntimeLease(path).acquire()
            finally: lease.close()

    @unittest.skipUnless(hasattr(os, 'fork'), 'POSIX fork only')
    def test_child_cannot_reuse_inherited_lease(self):
        with tempfile.TemporaryDirectory() as d:
            lease = RuntimeLease(Path(d)/'lock').acquire(); pid = os.fork()
            if pid == 0:
                try: lease.acquire()
                except RuntimeError: os._exit(0)
                os._exit(1)
            try: self.assertEqual(os.waitpid(pid,0)[1],0)
            finally: lease.close()

    def test_concurrent_reentrant_acquire_uses_one_handle(self):
        with tempfile.TemporaryDirectory() as d:
            lease = RuntimeLease(Path(d)/'lock'); barrier = threading.Barrier(5); handles = []
            def work(): barrier.wait();lease.acquire();handles.append(lease._handle)
            threads = [threading.Thread(target=work) for _ in range(5)]
            for t in threads: t.start()
            for t in threads: t.join(5)
            try: self.assertEqual(len({id(h) for h in handles}),1)
            finally: lease.close()

    def test_unlock_failure_still_closes_descriptor(self):
        if os.name == 'nt': self.skipTest('POSIX seam')
        with tempfile.TemporaryDirectory() as d:
            lease = RuntimeLease(Path(d)/'lock').acquire(); handle = lease._handle
            with patch('fcntl.flock',side_effect=OSError('unlock failure')):
                with self.assertRaises(OSError): lease.close()
            self.assertTrue(handle.closed); self.assertIsNone(lease._handle)


class WorkerDrainTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'lock';self.lease = RuntimeLease(self.path).acquire()
        self.addCleanup(self.lease.close);self.stop = threading.Event()
        self.workers = RuntimeWorkers(self.lease,self.stop.set)

    def test_cooperative_worker_drains_before_release(self):
        exited = threading.Event()
        def work():self.stop.wait();exited.set()
        self.workers.start(work,'fixture')
        self.assertTrue(self.workers.shutdown(2));self.assertTrue(exited.is_set())
        with RuntimeLease(self.path):pass

    def test_stuck_worker_retains_lease_then_retry_drains(self):
        release = threading.Event();self.workers.start(release.wait,'stuck')
        try:
            self.assertFalse(self.workers.shutdown(.01))
            with self.assertRaises(RuntimeError):RuntimeLease(self.path).acquire()
            with self.assertRaises(RuntimeError):self.workers.start(lambda:None,'late')
        finally:release.set()
        self.assertTrue(self.workers.shutdown(2))

    def test_active_request_retains_ownership(self):
        self.workers.enter_request();self.assertFalse(self.workers.shutdown(.01))
        with self.assertRaises(RuntimeError):RuntimeLease(self.path).acquire()
        self.workers.leave_request();self.assertTrue(self.workers.shutdown(1))

    def test_new_request_is_blocked_after_stop(self):
        self.workers.shutdown()
        with self.assertRaises(RuntimeError):self.workers.enter_request()

    def test_request_drain_wakes_shutdown(self):
        self.workers.enter_request()
        t = threading.Thread(target=lambda:(time.sleep(.02),self.workers.leave_request()))
        t.start();self.assertTrue(self.workers.shutdown(2));t.join()

    def test_unbalanced_request_release_rejected(self):
        with self.assertRaises(RuntimeError):self.workers.leave_request()

    def test_failed_thread_start_does_not_leave_phantom_worker(self):
        with patch('runtime_workers.threading.Thread.start',side_effect=RuntimeError('start failed')):
            with self.assertRaises(RuntimeError):self.workers.start(lambda:None,'broken')
        self.assertTrue(self.workers.shutdown())

    def test_stop_failure_retains_lease(self):
        self.workers.stop = Mock(side_effect=RuntimeError('cancel failed'))
        with self.assertRaises(RuntimeError):self.workers.shutdown()
        with self.assertRaises(RuntimeError):RuntimeLease(self.path).acquire()
        self.workers.stop = self.stop.set;self.assertTrue(self.workers.shutdown())

    def test_shutdown_from_worker_cannot_release_its_own_live_lease(self):
        results=[];done=threading.Event()
        def work():results.append(self.workers.shutdown(.01));done.set()
        self.workers.start(work,'self-shutdown');self.assertTrue(done.wait(2))
        self.assertEqual(results,[False]);self.assertTrue(self.workers.shutdown(2))

    def test_shutdown_is_idempotent(self):
        self.assertTrue(self.workers.shutdown());self.assertTrue(self.workers.shutdown())

    def test_invalid_timeout_does_not_release_lease(self):
        for value in (-1,float('inf'),float('nan'),True,'15'):
            with self.assertRaises(ValueError):self.workers.shutdown(value)
        with self.assertRaises(RuntimeError):RuntimeLease(self.path).acquire()

    def test_forked_runtime_rejected_before_touching_lock(self):
        with patch('runtime_workers.os.getpid',return_value=self.workers.pid+1):
            for action in (self.workers.shutdown,self.workers.enter_request,self.workers.leave_request):
                with self.assertRaises(RuntimeError):action()


class ServerLifecycleTests(unittest.TestCase):
    def scope(self, folder):
        calls=[];stop=threading.Event()
        scope={'runtime_workers':None,'runtime_start_lock':threading.Lock(),'RuntimeWorkers':RuntimeWorkers,'DB_AVAILABLE':False,'DB_IMPORTED':True,
            'atexit':SimpleNamespace(register=lambda fn:calls.append('register-drain')),
            'request_shutdown':stop.set,'init_db':lambda:calls.append('database'),
            'require_research_binding':lambda:calls.append('binding'),'AuditLogger':lambda p:object(),
            'recover_zone_tracker':lambda **kw:calls.append('recovery'), 'PROJECT_ROOT':Path(folder),'os':os,
            'recover_cycles':lambda:0,'warn_rate_limited':lambda *a,**k:None,
            '_auto_export_loop':lambda:stop.wait(),'scanner_loop':lambda:stop.wait()}
        functions('server.py',['start_runtime','_start_runtime_locked'],scope)
        return scope,calls

    def test_ownership_precedes_database_and_workers(self):
        with tempfile.TemporaryDirectory() as d:
            scope,calls=self.scope(d);lease=RuntimeLease(Path(d)/'lock')
            original=scope['init_db']
            def initialize():
                with self.assertRaises(RuntimeError):RuntimeLease(lease.path).acquire()
                original()
            scope['init_db']=initialize;workers=scope['start_runtime'](lease)
            try:self.assertEqual(calls,['register-drain','database','binding','recovery'])
            finally:self.assertTrue(workers.shutdown(2))

    def test_competing_startup_never_initializes_database(self):
        with tempfile.TemporaryDirectory() as d:
            scope,calls=self.scope(d);path=Path(d)/'lock'
            with RuntimeLease(path):
                with self.assertRaises(RuntimeError):scope['start_runtime'](RuntimeLease(path))
            self.assertEqual(calls,[]);self.assertIsNone(scope['runtime_workers'])

    def test_database_failure_releases_unused_lease(self):
        with tempfile.TemporaryDirectory() as d:
            scope,calls=self.scope(d);scope['init_db']=Mock(side_effect=ValueError('database rejected'))
            lease=RuntimeLease(Path(d)/'lock')
            with self.assertRaises(ValueError):scope['start_runtime'](lease)
            self.assertEqual(calls,['register-drain']);self.assertFalse(scope['DB_AVAILABLE'])
            with RuntimeLease(lease.path):pass

    def test_recovery_failure_does_not_start_workers(self):
        with tempfile.TemporaryDirectory() as d:
            scope,_=self.scope(d);scope['recover_zone_tracker']=Mock(side_effect=ValueError('recovery rejected'))
            with self.assertRaises(ValueError):scope['start_runtime'](RuntimeLease(Path(d)/'lock'))
            self.assertEqual(scope['runtime_workers']._threads,[])

    def test_double_initialization_blocked(self):
        with tempfile.TemporaryDirectory() as d:
            scope,_=self.scope(d);lease=RuntimeLease(Path(d)/'lock');w=scope['start_runtime'](lease)
            try:
                with self.assertRaises(RuntimeError):scope['start_runtime'](lease)
            finally:w.shutdown(2)

    def test_concurrent_startup_cannot_initialize_twice(self):
        with tempfile.TemporaryDirectory() as d:
            scope,calls=self.scope(d);lease=RuntimeLease(Path(d)/'lock');results=[]
            def start():
                try:results.append(scope['start_runtime'](lease))
                except RuntimeError:results.append('blocked')
            threads=[threading.Thread(target=start) for _ in range(2)]
            for t in threads:t.start()
            for t in threads:t.join(5)
            try:
                self.assertEqual(results.count('blocked'),1)
                self.assertEqual(calls.count('database'),1)
            finally:scope['runtime_workers'].shutdown(2)

    def test_missing_database_module_blocks_startup(self):
        with tempfile.TemporaryDirectory() as d:
            scope,calls=self.scope(d);scope['DB_IMPORTED']=False
            lease=RuntimeLease(Path(d)/'lock')
            with self.assertRaises(RuntimeError):scope['start_runtime'](lease)
            self.assertNotIn('database',calls)
            with RuntimeLease(lease.path):pass

    def test_real_server_import_has_no_database_init_or_worker_start(self):
        code='''import tempfile
from pathlib import Path
from unittest.mock import patch
import app_paths
with tempfile.TemporaryDirectory() as d:
 app_paths.PROJECT_ROOT=Path(d);app_paths.DATA_DIR=Path(d)/'data';app_paths.LOG_DIR=Path(d)/'logs'
 import database
 with patch.object(database,'init_db') as init, patch('threading.Thread.start') as start:
  import server
  assert not server.DB_AVAILABLE
  assert server.runtime_workers is None
  init.assert_not_called();start.assert_not_called()
  assert not list(Path(d).rglob('*.db'))
'''
        result=subprocess.run([sys.executable,'-c',code],cwd=ROOT,capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_stop_during_successful_connect_still_disconnects(self):
        stop=threading.Event();feed=Mock()
        def connect():stop.set();return True
        feed.connect.side_effect=connect
        scope={'MT5_AVAILABLE':True,'MT5Feed':lambda _:feed,'app_stop_event':stop}
        functions('server.py',['scanner_loop'],scope)
        scope['scanner_loop']();feed.disconnect.assert_called_once()

    def test_backtest_route_blocks_shared_mt5_connection(self):
        scope={'jsonify':lambda x:x};functions('server.py',['api_bt_run'],scope)
        body,status=scope['api_bt_run']();self.assertEqual(status,409);self.assertIn('process',body['error'])

    def test_shutdown_hook_is_one_draining_owner_not_early_lease_release(self):
        source=(ROOT/'server.py').read_text()
        self.assertNotIn('atexit.register(lease.close)',source)
        self.assertIn('atexit.register(runtime_workers.shutdown)',source)

    def test_flask_request_reservation_releases_on_exception_and_blocks_stopping(self):
        from flask import Flask, g, jsonify
        app=Flask('runtime-requests');lease=Mock();workers=RuntimeWorkers(lease,lambda:None)
        scope={'g':g,'jsonify':jsonify,'runtime_workers':workers}
        functions('server.py',['reserve_runtime_request','release_runtime_request'],scope)
        app.before_request(scope['reserve_runtime_request']);app.teardown_request(scope['release_runtime_request'])
        @app.route('/broken')
        def broken():raise ValueError('fixture')
        app.logger.disabled=True
        self.assertEqual(app.test_client().get('/broken').status_code,500)
        self.assertEqual(workers._active,0);self.assertTrue(workers.shutdown())
        self.assertEqual(app.test_client().get('/broken').status_code,503);self.assertEqual(workers._active,0)


class ScannerCleanupTests(unittest.TestCase):
    def scope(self):
        return functions('scanner.py',['_shutdown','_close_resources','start'],{})

    def test_signal_handler_does_not_close_interrupted_resources(self):
        scope=self.scope();obj=SimpleNamespace(_running=True,_stop_event=threading.Event(),feed=Mock(),ledger=Mock())
        scope['_shutdown'](obj);self.assertFalse(obj._running);self.assertTrue(obj._stop_requested);self.assertFalse(obj._stop_event.is_set())
        obj.feed.disconnect.assert_not_called();obj.ledger.close.assert_not_called()
        with patch.object(obj._stop_event, 'set', side_effect=AssertionError('signal lock')):
            scope['_shutdown'](obj)

    def test_disconnect_failure_does_not_skip_ledger_close(self):
        scope=self.scope();obj=SimpleNamespace(feed=Mock(),ledger=Mock(),dash=Mock())
        obj.feed.disconnect.side_effect=RuntimeError('disconnect failed')
        with patch('traceback.print_exc'):scope['_close_resources'](obj)
        obj.ledger.close.assert_called_once();obj.dash.invalidate.assert_called_once()

    def test_cleanup_is_idempotent(self):
        scope=self.scope();obj=SimpleNamespace(feed=Mock(),ledger=Mock(),dash=None)
        scope['_close_resources'](obj);scope['_close_resources'](obj)
        obj.feed.disconnect.assert_called_once();obj.ledger.close.assert_called_once()

    def test_start_failure_always_runs_cleanup(self):
        scope=self.scope();obj=SimpleNamespace(_start_loop=Mock(side_effect=ValueError('scan failed')),_close_resources=Mock(),
            _start_lock=threading.Lock(),_started=False,_resources_closed=False,
            _install_signal_handlers=Mock(),_restore_signal_handlers=Mock())
        with self.assertRaises(ValueError):scope['start'](obj)
        obj._close_resources.assert_called_once()
